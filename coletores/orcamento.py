"""Orçamento do Ibama pela API do Portal da Transparência, com deflação pelo IPCA (Banco Central).

Recorte: órgão SIAFI 20701 (Ibama) e unidade orçamentária 44201. A chave da API vem do segredo
PORTAL_API_KEY (cabeçalho `chave-api-dados`); nunca vai para o código nem para o log.

Tabelas:
- orcamento/serie_anual.csv: empenhado, liquidado e pago por ano desde 2014 (despesas/por-orgao), em
  valores correntes e a preços do último IPCA publicado. Recoletada inteira a cada execução, porque o
  Portal corrige anos passados.
- orcamento/orcamento_despesa.csv: dotação inicial (LOA), dotação atualizada, empenhado e executado por
  função, programa, ação, grupo e elemento de despesa (orcamento-despesa). Recoleta o ano corrente e o
  anterior; na carga inicial, desde 2014.
- historico/orcamento_acompanhamento.csv: um retrato por dia de coleta do ano corrente (dotação,
  empenhado, liquidado, pago). O Portal só dá o acumulado do dia; sem esse retrato não há
  "execução na mesma data do ano anterior".

Defeitos e cuidados da API do Portal:
- valores de despesas/por-orgao chegam como texto no formato brasileiro ("2.450.621.020,15");
  orcamento-despesa traz número. `numero_br` aceita os dois.
- paginação sem total: pagina até a primeira página vazia, com teto, e confere ids repetidos.
- limite de 90 requisições por minuto (das 6h às 24h) e 300 de madrugada: pausa extra entre chamadas;
  o 429 já é tratado em comum.get_json.
"""

from __future__ import annotations

import os
import time
from datetime import date
from pathlib import Path

from .comum import ErroFonte, Saida, _assinatura, agora_iso, get_json, hoje, ler_csv
from .textos import legivel

PORTAL = "https://api.portaldatransparencia.gov.br/api-de-dados"
BCB_IPCA = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados"  # IPCA, variação % mensal
ORGAO_SIAFI = "20701"
UO_IBAMA = "44201"
ANO_INICIAL = 2014  # primeiro ano de despesas no Portal da Transparência
PAUSA_PORTAL = 0.25  # somada à pausa de comum: fica abaixo de 90 chamadas por minuto
MAX_PAGINAS = 300

ARQ_SERIE = "orcamento/serie_anual.csv"
ARQ_DETALHE = "orcamento/orcamento_despesa.csv"
ARQ_ACOMP = "historico/orcamento_acompanhamento.csv"

COLUNAS_SERIE = ["ano", "empenhado", "liquidado", "pago", "ipca_fator", "base_precos",
                 "empenhado_real", "liquidado_real", "pago_real", "ano_parcial"]
DIMENSOES = [("orgaoSIAFI", "orgao"), ("unidadeOrcamentaria", "uo"), ("funcao", "funcao"),
             ("subFuncao", "subfuncao"), ("programa", "programa"), ("acao", "acao"),
             ("categoriaEconomicaDespesa", "categoria_economica"), ("grupoDespesa", "grupo_despesa"),
             ("elementoDespesa", "elemento_despesa")]
COLUNAS_DETALHE = (["id", "ano"] + [f"{p}_{s}" for _, p in DIMENSOES for s in ("codigo", "nome")]
                   + ["dotacao_inicial", "dotacao_atualizada", "empenhado", "executado"])
COLUNAS_ACOMP = ["data_coleta", "ano", "dotacao_inicial", "dotacao_atualizada", "empenhado",
                 "liquidado", "pago", "pct_empenhado", "pct_pago"]


def numero_br(valor) -> float:
    """'2.450.621.020,15' -> 2450621020.15; número passa direto; vazio vira 0."""
    if valor is None or valor == "":
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip().replace("R$", "").replace(" ", "")
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return float(texto)
    except ValueError as e:
        raise ErroFonte(f"valor numérico inesperado do Portal: {valor!r}") from e


def _cabecalho() -> dict:
    chave = os.environ.get("PORTAL_API_KEY", "").strip()
    if not chave:
        raise ErroFonte("segredo PORTAL_API_KEY ausente; a API do Portal da Transparência exige chave")
    return {"chave-api-dados": chave, "Accept": "application/json"}


def portal(caminho: str, params: dict) -> list[dict]:
    """Todas as páginas de um endpoint do Portal (lista simples, sem total): para na primeira vazia."""
    cab, itens, vistos = _cabecalho(), [], set()
    for pagina in range(1, MAX_PAGINAS + 1):
        time.sleep(PAUSA_PORTAL)
        try:
            lote = get_json(f"{PORTAL}/{caminho}", {**params, "pagina": pagina}, headers=cab)
        except ErroFonte as e:
            if "401" in str(e) or "403" in str(e) or "inválida" in str(e).lower():
                raise ErroFonte("chave da API do Portal recusada; confira o segredo PORTAL_API_KEY") from None
            raise
        if not lote:
            return itens
        if not isinstance(lote, list):
            raise ErroFonte(f"resposta inesperada de {caminho}: {str(lote)[:200]}")
        novos = [x for x in lote if _assinatura(x) not in vistos]
        if not novos:  # página repetida inteira: a paginação não está avançando
            raise ErroFonte(f"{caminho} repetiu a página {pagina - 1} na página {pagina}; coleta abortada")
        vistos.update(_assinatura(x) for x in novos)
        itens += novos
    raise ErroFonte(f"{caminho} passou de {MAX_PAGINAS} páginas; ampliar o teto ou dividir a consulta")


# ----------------------------------------------------------------------------------------- IPCA

def ipca_indices(inicio: int) -> dict[tuple[int, int], float]:
    """Número-índice mensal (base 1 no mês anterior a `inicio`) a partir da variação % do IPCA."""
    dados = get_json(BCB_IPCA, {"formato": "json", "dataInicial": f"01/01/{inicio}",
                                "dataFinal": hoje().strftime("%d/%m/%Y")}, timeout=60)
    if not dados:
        raise ErroFonte("série do IPCA veio vazia do Banco Central")
    indice, acum = {}, 1.0
    for x in dados:
        dia, mes, ano = (int(p) for p in x["data"].split("/"))
        acum *= 1 + float(x["valor"]) / 100
        indice[(ano, mes)] = acum
    return indice


def fatores_deflacao(indice: dict[tuple[int, int], float]) -> tuple[dict[int, float], str]:
    """Fator que leva o valor de cada ano a preços do último mês publicado.

    O valor nominal do ano é dividido pela média do índice nos meses do ano (no ano corrente, só os
    meses já publicados) e multiplicado pelo índice do último mês: valor_real = nominal * fator.
    """
    ultimo = max(indice)
    por_ano: dict[int, list[float]] = {}
    for (ano, _), v in indice.items():
        por_ano.setdefault(ano, []).append(v)
    fatores = {ano: indice[ultimo] / (sum(vs) / len(vs)) for ano, vs in por_ano.items()}
    return fatores, f"{ultimo[1]:02d}/{ultimo[0]}"


# ------------------------------------------------------------------------------------ coletas

def serie_anual(ano_atual: int) -> tuple[list[dict], str]:
    linhas = []
    for ano in range(ANO_INICIAL, ano_atual + 1):
        for x in portal("despesas/por-orgao", {"ano": ano, "orgao": ORGAO_SIAFI}):
            if str(x.get("codigoOrgao")) != ORGAO_SIAFI:
                continue
            linhas.append({"ano": ano, "empenhado": numero_br(x.get("empenhado")),
                           "liquidado": numero_br(x.get("liquidado")), "pago": numero_br(x.get("pago")),
                           "ano_parcial": "sim" if ano == ano_atual else "não"})
    aviso = ""
    try:
        fatores, base = fatores_deflacao(ipca_indices(ANO_INICIAL))
    except ErroFonte as e:  # sem IPCA, publica os nominais e avisa; não derruba a série
        fatores, base, aviso = {}, "", f"IPCA indisponível ({e}); série só em valores correntes"
    for l in linhas:
        f = fatores.get(l["ano"])
        l["ipca_fator"] = round(f, 6) if f else ""
        l["base_precos"] = base if f else ""
        for c in ("empenhado", "liquidado", "pago"):
            l[f"{c}_real"] = round(l[c] * f, 2) if f else ""
    return linhas, aviso


def transformar_detalhe(x: dict) -> dict:
    linha = {"id": x.get("id"), "ano": x.get("ano")}
    for campo, prefixo in DIMENSOES:
        obj = x.get(campo) or {}
        linha[f"{prefixo}_codigo"] = obj.get("codigo", "")
        linha[f"{prefixo}_nome"] = obj.get("descricao", "")
    linha.update({"dotacao_inicial": numero_br(x.get("valLoa")),
                  "dotacao_atualizada": numero_br(x.get("valAtualizado")),
                  "empenhado": numero_br(x.get("valEmpenhado")),
                  "executado": numero_br(x.get("valExecutado"))})
    return linha


def detalhe_ano(ano: int) -> list[dict]:
    return [transformar_detalhe(x)
            for x in portal("orcamento-despesa", {"ano": ano, "codUnidadeOrcamentaria": UO_IBAMA})
            if str((x.get("unidadeOrcamentaria") or {}).get("codigo")) == UO_IBAMA]


def anos_detalhe(carga_inicial: bool, ano_atual: int) -> list[int]:
    return list(range(ANO_INICIAL if carga_inicial else ano_atual - 1, ano_atual + 1))


def conferir_vazios(anteriores: list[dict], novas: list[dict], anos: list[int]) -> None:
    """Ano que tinha dotação publicada e voltou vazio é falha da fonte, não 'orçamento zero'."""
    tinha = {int(l["ano"]) for l in anteriores if l.get("ano")}
    tem = {int(l["ano"]) for l in novas}
    sumiram = sorted(a for a in anos if a in tinha and a not in tem)
    if sumiram:
        raise ErroFonte(f"orcamento-despesa voltou vazio para anos que tinham dados: {sumiram}")


def acompanhamento(anteriores: list[dict], detalhe: list[dict], serie: list[dict], ano: int,
                   data_coleta: date) -> list[dict]:
    """Acrescenta (ou substitui) o retrato do dia no acompanhamento do ano corrente."""
    do_ano = [l for l in detalhe if int(l["ano"]) == ano]
    tot = next((l for l in serie if int(l["ano"]) == ano), None)
    if not do_ano or not tot:
        return anteriores
    dot_ini = round(sum(l["dotacao_inicial"] for l in do_ano), 2)
    dot_atu = round(sum(l["dotacao_atualizada"] for l in do_ano), 2)
    novo = {"data_coleta": data_coleta.isoformat(), "ano": ano, "dotacao_inicial": dot_ini,
            "dotacao_atualizada": dot_atu, "empenhado": tot["empenhado"], "liquidado": tot["liquidado"],
            "pago": tot["pago"],
            "pct_empenhado": round(100 * tot["empenhado"] / dot_atu, 2) if dot_atu else "",
            "pct_pago": round(100 * tot["pago"] / dot_atu, 2) if dot_atu else ""}
    linhas = [l for l in anteriores if l.get("data_coleta") != novo["data_coleta"]] + [novo]
    return sorted(linhas, key=lambda l: l["data_coleta"])


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    _cabecalho()  # falha cedo e com mensagem clara se o segredo não existir

    serie, aviso_ipca = serie_anual(ref.year)

    anos = anos_detalhe(contexto.get("carga_inicial", False), ref.year)
    novas = [l for ano in anos for l in detalhe_ano(ano)]
    anteriores = ler_csv(dir_dados / ARQ_DETALHE)
    conferir_vazios(anteriores, novas, anos)
    mantidas = [l for l in anteriores if l.get("ano") and int(l["ano"]) not in anos]
    for l in mantidas + novas:   # só a grafia: a chave é o código da ação
        l["acao_nome"] = legivel(l["acao_nome"])
    detalhe = sorted(mantidas + novas, key=lambda l: (int(l["ano"]), str(l["acao_codigo"]), str(l["id"])))

    # conferência entre os dois endpoints (definições do Portal podem diferir: só aviso)
    obs = [f"anos recoletados: {anos}; mantidos do arquivo anterior: {len(mantidas)}"]
    tot = next((l for l in serie if l["ano"] == ref.year), None)
    emp_det = sum(l["empenhado"] for l in novas if int(l["ano"]) == ref.year)
    if tot and tot["empenhado"] and abs(emp_det - tot["empenhado"]) > 0.01 * tot["empenhado"]:
        obs.append(f"aviso: empenhado {ref.year} difere entre orcamento-despesa ({emp_det:,.2f}) "
                   f"e despesas/por-orgao ({tot['empenhado']:,.2f})")
    if aviso_ipca:
        obs.append(f"aviso: {aviso_ipca}")
    for o in obs:
        print(f"  {o}", flush=True)

    acomp = acompanhamento(ler_csv(dir_dados / ARQ_ACOMP), novas, serie, ref.year, ref)
    data = agora_iso()[:10]
    return [
        Saida(ARQ_SERIE, serie, COLUNAS_SERIE, minimo_linhas=ref.year - ANO_INICIAL, referencia=data,
              observacao="; ".join(obs)),
        Saida(ARQ_DETALHE, detalhe, COLUNAS_DETALHE, minimo_linhas=20, referencia=data),
        Saida(ARQ_ACOMP, acomp, COLUNAS_ACOMP, minimo_linhas=1, tolerancia_queda=1.0, referencia=data),
    ]
