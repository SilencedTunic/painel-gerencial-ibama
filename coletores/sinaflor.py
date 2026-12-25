"""Autorizações do Sinaflor (supressão de vegetação, uso alternativo do solo, manejo florestal), pelo PAMGIA.

Fonte: camada SINAFLORGEO/sinaflor_proj_externo_merge_a (polígonos das autorizações, atualizada todo dia), agregada
no servidor. Sem nome do detentor, CPF/CNPJ, número de recibo ou CAR: só contagem e área.

Exceção ao recorte "só o Ibama", por decisão de Adriano (23/12/2026): o Sinaflor é sistema coordenado pelo Ibama,
mas quase todas as autorizações são emitidas por órgãos estaduais e municipais. A tabela traz o país inteiro e marca
o que foi emitido pelo Ibama (emissor_ibama = "Sim"); só essas linhas têm área do Ibama (Superintendência emissora).

Tabela atividade_fim/sinaflor.csv: por ano e mês do início da validade (a camada não tem data de emissão), UF do
empreendimento, órgão emissor, tipo de atividade, situação, bioma e sobreposição com terra indígena e unidades de
conservação: autorizações e área em hectares (área do polígono calculada pelo PAMGIA). Área de PMFS/POA é área de
manejo, não de supressão.

Defeito da origem (23/12/2026): há autorizações isoladas com polígonos de milhões de hectares (uma de uso alternativo
do solo com 16,5 milhões de ha no RS; 14 acima de 1 milhão de ha), que somam mais que todas as outras juntas. Ficam
na tabela com alerta_qualidade = "Área implausível" (acima de 100 mil ha em supressão, uso alternativo ou floresta
plantada; acima de 1 milhão de ha em manejo) e o painel as deixa fora das somas de área; o dado não é alterado.
"""

from __future__ import annotations

from pathlib import Path

from . import pamgia
from .areas import Areas, norm, uf_do_nome
from .comum import ErroFonte, Saida, hoje, ler_csv
from .textos import orgao as nome_do_orgao

CAMADA = "SINAFLORGEO/sinaflor_proj_externo_merge_a/MapServer/6"
CAMPO_DATA = "dt_valid_inicio"
ANO_INICIAL = 2013
ARQ = "atividade_fim/sinaflor.csv"
LIMITE_AREA_HA = 100_000          # supressão, uso alternativo do solo e floresta plantada
LIMITE_AREA_MANEJO_HA = 1_000_000  # PMFS/POA
ALERTA_AREA = "Área implausível"
EXPR_ALERTA = (f"CASE WHEN tipo_atividade = 'PMFS/POA' AND area_pamgia_ha > {LIMITE_AREA_MANEJO_HA} THEN 'S' "
               f"WHEN tipo_atividade <> 'PMFS/POA' AND area_pamgia_ha > {LIMITE_AREA_HA} THEN 'S' ELSE 'N' END")
GRUPOS = [("uf", "uf"), ("orgao_emissor", "nm_orgao"), ("tipo_atividade", "tipo_atividade"),
          ("situacao", "status_autorizacao"), ("bioma", "bioma_pamgia"), ("em_terra_indigena", "presen_ti"),
          ("em_uc_federal", "presen_uc_fed"), ("em_uc_estadual", "presen_uc_est"), ("alerta", EXPR_ALERTA)]
SOMAS = {"area_ha": "area_pamgia_ha"}
COLUNAS = (["ano", "mes", "mes_ref"] + [g for g, _ in GRUPOS if g != "alerta"]
           + ["emissor_ibama", "uf_emissor_ibama", "area_sigla", "autorizacoes", "area_ha", "alerta_qualidade"])
SEM_INFORMACAO = "Sem informação"


def eh_ibama(orgao: str) -> bool:
    n = norm(orgao)
    return "IBAMA" in n.split() or "INSTITUTO BRASILEIRO DO MEIO AMBIENTE" in n


def preparar(linhas: list[dict], areas: Areas | None) -> list[dict]:
    saida = []
    for l in linhas:
        orgao = (l.get("orgao_emissor") or "").strip()
        ibama = eh_ibama(orgao)
        uf_emissor = (uf_do_nome(orgao) or (l.get("uf") or "")) if ibama else ""
        nova = {
            "ano": l.get("ano", ""), "mes": l.get("mes", ""),
            "mes_ref": f"{l['ano']}-{int(l['mes']):02d}" if l.get("ano") and l.get("mes") else "",
            "uf": (l.get("uf") or "").strip().upper(),
            "orgao_emissor": nome_do_orgao(orgao) or SEM_INFORMACAO,
            "emissor_ibama": "Sim" if ibama else "Não",
            "uf_emissor_ibama": uf_emissor,
            "area_sigla": (areas.supes(uf_emissor) if areas and uf_emissor else "") if ibama else "",
            "autorizacoes": l[pamgia.CONTAGEM],
            "area_ha": round(float(l.get("area_ha") or 0), 2),
            "alerta_qualidade": ALERTA_AREA if l.get("alerta") == "S" else "",
        }
        for g, _ in GRUPOS[2:-1]:
            nova[g] = (str(l.get(g)).strip() if l.get(g) not in (None, "") else SEM_INFORMACAO)
        saida.append(nova)
    return saida


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    siorg = ler_csv(dir_dados / "siorg/unidades.csv")
    areas = Areas(siorg) if siorg else None
    obs = [] if areas else ["aviso: siorg/unidades.csv ausente; autorizações do Ibama sem área"]
    serie, fora = pamgia.agrupar_por_periodo(CAMADA, CAMPO_DATA, ANO_INICIAL, ref.year, GRUPOS, SOMAS)
    if not serie:
        raise ErroFonte("Sinaflor sem nenhuma autorização na série; camada ou filtro mudou")
    linhas = preparar(serie, areas)
    n_fora = sum(l[pamgia.CONTAGEM] for l in fora)
    if n_fora:
        obs.append(f"aviso: {n_fora} autorizações sem data de validade ou fora de {ANO_INICIAL} a {ref.year} "
                   "ficaram fora da série")
    linhas.sort(key=lambda l: (l["mes_ref"], l["uf"], l["orgao_emissor"], l["tipo_atividade"], l["situacao"],
                               l["bioma"], l["em_terra_indigena"], l["em_uc_federal"], l["em_uc_estadual"]))
    total = sum(l["autorizacoes"] for l in linhas)
    ibama = sum(l["autorizacoes"] for l in linhas if l["emissor_ibama"] == "Sim")
    ultimo = max(l["mes_ref"] for l in linhas)
    alertas = sum(l["autorizacoes"] for l in linhas if l["alerta_qualidade"])
    if alertas:
        obs.append(f"{alertas} autorizações com área implausível fora das somas de área")
    obs.insert(0, f"{total} autorizações na série, {ibama} emitidas pelo Ibama")
    return [Saida(ARQ, linhas, COLUNAS, minimo_linhas=1000, referencia=ultimo, observacao="; ".join(obs))]
