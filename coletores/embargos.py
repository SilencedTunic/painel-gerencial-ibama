"""Termos de embargo do Ibama, pelo PAMGIA (camada 01_Publicacoes_Bases/adm_embargos_ibama_a, atualizada todo dia).

Agregado no servidor: nome, CPF/CNPJ, imóvel, número do termo e do processo nunca são pedidos.

Tabela atividade_fim/embargos.csv, desde 2008: por mês do embargo, UF, bioma, objeto e se é de desmatamento: termos,
termos com área informada e área embargada (ha).

Cuidados com a origem (24/12/2026):
- qtd_area_desmatada não é usada: 58 termos somam 10,8 dos 13,3 milhões de ha (valores implausíveis);
- a área embargada falta em cerca de um terço dos termos (31% em 2023, 7% em 2025): a área vai sempre com a cobertura;
- o bioma falta em 38% dos termos (os que não citam o auto de infração);
- a camada parece perder os embargos encerrados: dos termos citados nos autos, estão nela 98% dos de 2026 e 77% dos de
  2012 (a confirmar com a área técnica). Os anos antigos ficam subestimados;
- seq_tad é zero em centenas de termos distintos: contar linhas, nunca o sequencial.
"""

from __future__ import annotations

from . import pamgia
from .autos import SIM_NAO, objeto_normalizado
from .comum import ErroFonte, Saida, hoje

CAMADA = "01_Publicacoes_Bases/adm_embargos_ibama_a/MapServer/0"
CAMPO_DATA = "dat_embargo"
ANO_INICIAL = 2008
ARQ = "atividade_fim/embargos.csv"
EXPR_AREA = "CASE WHEN qtd_area_embargada > 0 THEN 'S' ELSE 'N' END"
GRUPOS = [("uf", "uf"), ("bioma", "des_tipo_bioma"), ("objeto", "tipo_area"), ("desmatamento", "sit_desmatamento"),
          ("com_area", EXPR_AREA)]
SOMAS = {"area_ha": "qtd_area_embargada"}
CHAVES = ["mes_ref", "uf", "bioma", "objeto", "desmatamento"]
VALORES = ["termos", "termos_com_area", "area_ha"]
COLUNAS = CHAVES + VALORES
DESMATAMENTO = {"D": "Sim", "N": "Não"}


def preparar(linhas: list[dict]) -> list[dict]:
    novas = [{"mes_ref": f"{l['ano']}-{int(l['mes']):02d}",
              "uf": (l.get("uf") or "").strip().upper(),
              "bioma": pamgia.bioma_normalizado(l.get("bioma")),
              "objeto": objeto_normalizado(l.get("objeto")),
              "desmatamento": DESMATAMENTO.get(l.get("desmatamento"), pamgia.SEM_INFORMACAO),
              "termos": l[pamgia.CONTAGEM],
              "termos_com_area": l[pamgia.CONTAGEM] if SIM_NAO[l["com_area"]] == "Sim" else 0,
              "area_ha": float(l.get("area_ha") or 0)} for l in linhas]
    saida = pamgia.somar_iguais(novas, CHAVES, VALORES)
    for l in saida:
        l["area_ha"] = round(l["area_ha"], 2)
    return saida


def coletar(contexto: dict) -> list[Saida]:
    ref = hoje()
    serie, fora = pamgia.agrupar_por_periodo(CAMADA, CAMPO_DATA, ANO_INICIAL, ref.year, GRUPOS, SOMAS,
                                             filtro=f"{CAMPO_DATA} >= DATE '{ANO_INICIAL}-01-01'")
    if not serie:
        raise ErroFonte("nenhum termo de embargo na série; camada ou filtro mudou")
    linhas = preparar(serie)
    termos, com_area = (sum(l[c] for l in linhas) for c in ("termos", "termos_com_area"))
    obs = [f"{termos} termos desde {ANO_INICIAL}, {com_area} com área informada"]
    n_fora = sum(l[pamgia.CONTAGEM] for l in fora)
    if n_fora:
        obs.append(f"aviso: {n_fora} termos com data depois de {ref.year} ficaram fora da série")
    return [Saida(ARQ, linhas, COLUNAS, minimo_linhas=5000, referencia=max(l["mes_ref"] for l in linhas),
                  observacao="; ".join(obs))]
