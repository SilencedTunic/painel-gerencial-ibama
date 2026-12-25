"""Contratações do Ibama pela Lei 14.133/2021 (Compras.gov.br, módulo contratações, dados do PNCP).

Filtro: por CNPJ (orgaoEntidadeCnpj), para cada CNPJ da raiz do Ibama que tem unidade no PNCP
(lista em cadastro/cnpjs_pncp.csv). Filtrar só pelo código do órgão ou só pelo CNPJ da sede devolve
dados incompletos (testado em 22/12/2026).

Modalidades na tabela do Compras.gov.br (manual da API v2.0, seção 10.1), não na do PNCP.

Complemento: as compras pequenas feitas pela plataforma Contrata+Brasil estão no PNCP, mas não na API do Compras.gov.br
(50 das 452 contratações de 2026, vistas em 25/12/2026). A numeração do PNCP é sequencial por CNPJ e ano, então os números que
faltam na sequência são buscados um a um no PNCP (0,3 s cada; a consulta por período leva 30 s ou não responde). Se o PNCP
falhar, a coleta segue sem as novas, com aviso. As já publicadas são reaproveitadas: são compras concluídas.

Incremental: a cada execução recoleta o ano corrente e o anterior (situação e valor homologado mudam
meses depois da publicação); anos mais antigos são mantidos do arquivo já publicado.

Trava contra resposta vazia indevida: se um CNPJ tinha 20 ou mais contratações num ano recoletado e
agora volta zero, a coleta falha e a versão anterior continua publicada.
"""

from __future__ import annotations

import os
import re
import time
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from .comum import (COMPRAS, PNCP_CONSULTA, ErroFonte, Saida, buscar_compras, data_iso,
                    dividir_por_data, get_json, hoje, ler_csv)

MODALIDADES = {
    3: "Concorrência",
    4: "Concorrência internacional",
    5: "Pregão",
    6: "Dispensa de licitação",
    7: "Inexigibilidade de licitação",
    12: "Credenciamento",
    20: "Concurso",
}
CONTRATACAO_DIRETA = {6, 7}
# código no PNCP -> código no Compras.gov.br
MODALIDADE_PNCP = {3: 20, 4: 3, 5: 3, 6: 5, 7: 5, 8: 6, 9: 7, 12: 12}
FOLGA_SEQUENCIA = 3   # números seguidos sem contratação, depois do último conhecido, que encerram a busca
PAUSA_PNCP = float(os.environ.get("PAUSA_PNCP", "1.5"))   # além da pausa padrão: o PNCP responde 429 a rajadas
PLATAFORMA = "Compras.gov.br"
ANO_INICIAL = 2023  # Lei 14.133 obrigatória a partir de 2024; 2023 entra parcial (transição)

ARQUIVO = "licitacoes/contratacoes_14133.csv"
COLUNAS = [
    "numero_controle_pncp", "ano", "cnpj", "codigo_uasg", "nome_uasg", "uf", "municipio",
    "codigo_modalidade", "modalidade", "contratacao_direta", "modo_disputa", "amparo_legal", "srp",
    "numero_compra", "processo", "objeto", "situacao", "existe_resultado", "orcamento_sigiloso",
    "data_publicacao", "data_abertura_propostas", "data_encerramento_propostas", "data_atualizacao",
    "valor_estimado", "valor_homologado", "alerta_qualidade", "plataforma",
]
LIMITE_RAZAO = 20         # estimado sobre homologado: R$ 264 mi x R$ 4,4 mi num contrato com os Correios (11/2026)
LIMITE_ESTIMADO = 10e9   # acima disso é erro de digitação: o orçamento anual inteiro do Ibama não passa de R$ 3 bi


def alertas(estimado, homologado) -> str:
    """Sinaliza valores incoerentes sem alterar o dado de origem (defeito 9: R$ 36 bi estimados numa
    inexigibilidade homologada por R$ 6 mil). O painel deixa os sinalizados fora das somas de valor estimado."""
    e, h = float(estimado or 0), float(homologado or 0)
    a = []
    if e > LIMITE_ESTIMADO:
        a.append("valor estimado acima de R$ 10 bi")
    if h > 0 and e > LIMITE_RAZAO * h:
        a.append(f"valor estimado mais de {LIMITE_RAZAO}x o homologado")
    return "; ".join(a)


def transformar(x: dict, cod_modalidade: int) -> dict:
    data_pub = data_iso(x.get("dataPublicacaoPncp"))
    return {
        "numero_controle_pncp": x.get("numeroControlePNCP") or x.get("idCompra") or "",
        "ano": data_pub[:4],
        "cnpj": x.get("orgaoEntidadeCnpj") or "",
        "codigo_uasg": str(x.get("unidadeOrgaoCodigoUnidade") or ""),
        "nome_uasg": (x.get("unidadeOrgaoNomeUnidade") or "").strip(),
        "uf": x.get("unidadeOrgaoUfSigla") or "",
        "municipio": x.get("unidadeOrgaoMunicipioNome") or "",
        "codigo_modalidade": cod_modalidade,
        "modalidade": MODALIDADES[cod_modalidade],
        "contratacao_direta": cod_modalidade in CONTRATACAO_DIRETA,
        "modo_disputa": x.get("modoDisputaNomePncp") or "",
        "amparo_legal": x.get("amparoLegalNome") or "",
        "srp": x.get("srp"),
        "numero_compra": x.get("numeroCompra") or "",
        "processo": x.get("processo") or "",
        "objeto": " ".join((x.get("objetoCompra") or "").split()),
        "situacao": x.get("situacaoCompraNomePncp") or "",
        "existe_resultado": x.get("existeResultado"),
        "orcamento_sigiloso": x.get("orcamentoSigilosoDescricao") or "",
        "data_publicacao": data_pub,
        "data_abertura_propostas": data_iso(x.get("dataAberturaPropostaPncp")),
        "data_encerramento_propostas": data_iso(x.get("dataEncerramentoPropostaPncp")),
        "data_atualizacao": data_iso(x.get("dataAtualizacaoPncp")),
        "valor_estimado": x.get("valorTotalEstimado"),
        "valor_homologado": x.get("valorTotalHomologado"),
        "alerta_qualidade": alertas(x.get("valorTotalEstimado"), x.get("valorTotalHomologado")),
        "plataforma": PLATAFORMA,
    }


def transformar_pncp(x: dict) -> dict:
    """Registro da consulta do PNCP no formato da API do Compras.gov.br."""
    u, amparo = x.get("unidadeOrgao") or {}, x.get("amparoLegal") or {}
    linha = transformar({
        **x, "orgaoEntidadeCnpj": (x.get("orgaoEntidade") or {}).get("cnpj"),
        "unidadeOrgaoCodigoUnidade": u.get("codigoUnidade"), "unidadeOrgaoNomeUnidade": u.get("nomeUnidade"),
        "unidadeOrgaoUfSigla": u.get("ufSigla"), "unidadeOrgaoMunicipioNome": u.get("municipioNome"),
        "modoDisputaNomePncp": x.get("modoDisputaNome"), "amparoLegalNome": amparo.get("nome"),
        "situacaoCompraNomePncp": x.get("situacaoCompraNome"), "dataAberturaPropostaPncp": x.get("dataAberturaProposta"),
        "dataEncerramentoPropostaPncp": x.get("dataEncerramentoProposta"), "dataAtualizacaoPncp": x.get("dataAtualizacao"),
    }, MODALIDADE_PNCP[x["modalidadeId"]])
    return {**linha, "plataforma": x.get("usuarioNome") or "Não informada"}


def compra_pncp(cnpj: str, ano: int, seq: int) -> dict | None:
    time.sleep(PAUSA_PNCP)
    try:
        return get_json(f"{PNCP_CONSULTA}/v1/orgaos/{cnpj}/compras/{ano}/{seq}", timeout=60)
    except ErroFonte as e:
        if str(e).startswith(("HTTP 404", "HTTP 410")):   # número ainda não usado ou compra excluída
            return None
        raise


def complemento_pncp(anos: list[int], cnpjs: list[str], linhas: list[dict]) -> Iterator[dict]:
    """Contratações dos números que faltam na sequência do PNCP (<cnpj>-1-<sequencial>/<ano>)."""
    presentes: dict[tuple, set[int]] = {(c, a): set() for c in cnpjs for a in anos}
    for l in linhas:
        m = re.fullmatch(r"(\d{14})-1-(\d+)/(\d{4})", l["numero_controle_pncp"])
        if m and int(m[3]) >= min(anos):   # a compra do ano seguinte pode ser publicada em dezembro
            presentes.setdefault((m[1], int(m[3])), set()).add(int(m[2]))
    for (cnpj, ano), tem in sorted(presentes.items()):
        ultimo, seq, vazios = max(tem, default=0), 0, 0
        while seq < ultimo or vazios < FOLGA_SEQUENCIA:
            seq += 1
            if seq in tem:
                continue
            x = compra_pncp(cnpj, ano, seq)
            vazios = vazios + 1 if x is None and seq > ultimo else 0
            if x and x.get("modalidadeId") in MODALIDADE_PNCP:
                yield transformar_pncp(x)


def anos_a_coletar(carga_inicial: bool) -> list[int]:
    ref = hoje()
    if carga_inicial:
        return list(range(ANO_INICIAL, ref.year + 1))
    # o ano anterior é sempre recoletado: situação e valor homologado mudam meses depois da publicação
    return [ref.year - 1, ref.year]


def coletar_ano(ano: int, cnpjs: list[str]) -> list[dict]:
    ref = hoje()
    fim = ref.isoformat() if ano == ref.year else f"{ano}-12-31"
    linhas = []
    for cnpj in cnpjs:
        for cod in MODALIDADES:
            for x in buscar_compras(f"{COMPRAS}/modulo-contratacoes/1_consultarContratacoes_PNCP_14133",
                                    {"orgaoEntidadeCnpj": cnpj, "codigoModalidade": cod,
                                     "dataPublicacaoPncpInicial": f"{ano}-01-01",
                                     "dataPublicacaoPncpFinal": fim},
                                    divisor=dividir_por_data("dataPublicacaoPncpInicial",
                                                             "dataPublicacaoPncpFinal")):
                if x.get("contratacaoExcluida"):
                    continue
                linhas.append(transformar(x, cod))
    return linhas


def conferir_quedas(anteriores: list[dict], novas: list[dict], anos: list[int], minimo: int = 20) -> None:
    def contar(linhas):
        c = Counter()
        for l in linhas:
            if l.get("ano") and int(l["ano"]) in anos:
                c[(l["cnpj"], int(l["ano"]))] += 1
        return c
    antes, agora = contar(anteriores), contar(novas)
    sumiram = [f"{cnpj}/{ano} ({n})" for (cnpj, ano), n in antes.items() if n >= minimo and not agora[(cnpj, ano)]]
    if sumiram:
        raise ErroFonte(f"CNPJs que tinham contratações e voltaram vazios: {', '.join(sumiram)}")


def coletar(contexto: dict) -> list[Saida]:
    # todos os CNPJs da raiz, sem filtrar por unidade no PNCP (o 0021-56 não tem e publica)
    cnpjs = [c["cnpj"] for c in contexto["cnpjs"]]
    if not cnpjs:
        raise ErroFonte("cadastro de CNPJs do Ibama vazio; rode a fonte 'cadastro' primeiro")
    anos = anos_a_coletar(contexto.get("carga_inicial", False))
    anteriores = ler_csv(Path(contexto["dir_dados"]) / ARQUIVO)
    for l in anteriores:
        l["plataforma"] = l.get("plataforma") or PLATAFORMA
    novas, avisos = [], []
    for ano in anos:
        novas += coletar_ano(ano, cnpjs)
    # só os CNPJs que contratam: a raiz tem mais de 60
    que_contratam = sorted({l["cnpj"] for l in novas} | {o["cnpj_orgao"] for o in contexto.get("orgaos", [])
                                                         if o.get("cnpj_orgao")})
    ja = {l["numero_controle_pncp"] for l in novas}
    novas += [l for l in anteriores if l["ano"] and int(l["ano"]) in anos and l["plataforma"] != PLATAFORMA
              and l["numero_controle_pncp"] not in ja]
    try:
        for l in complemento_pncp(anos, que_contratam, list(novas)):   # uma a uma: a falha no meio não perde as já lidas
            if int(l["ano"]) in anos:
                novas.append(l)
    except ErroFonte as e:
        avisos.append(f"aviso: complemento do PNCP incompleto ({e})"[:300])
    conferir_quedas(anteriores, novas, anos)
    mantidas = [l for l in anteriores if l.get("ano") and int(l["ano"]) not in anos]
    for l in mantidas:  # anos não recoletados também recebem colunas calculadas novas
        l["alerta_qualidade"] = alertas(l.get("valor_estimado"), l.get("valor_homologado"))
    por_chave = {}
    for l in mantidas + novas:  # a coleta nova prevalece
        por_chave[(l["numero_controle_pncp"], str(l["codigo_modalidade"]))] = l
    linhas = sorted(por_chave.values(), key=lambda l: (l["data_publicacao"], l["numero_controle_pncp"]))
    return [Saida(ARQUIVO, linhas, COLUNAS, minimo_linhas=50, referencia=hoje().isoformat(),
                  observacao=f"anos recoletados: {anos}; mantidos do arquivo anterior: {len(mantidas)}"
                             + "".join(f"; {a}" for a in avisos))]
