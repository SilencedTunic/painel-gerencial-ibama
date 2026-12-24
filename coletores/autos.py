"""Autos de infração do Ibama, pelo PAMGIA (camada app_dadosabertos/adm_auto_infracao_p, atualizada todo dia).

Agregado no servidor: nome, CPF/CNPJ, número do auto e do processo nunca são pedidos. Só o Ibama lavra os autos desta
camada; a UF é a da infração, não a da unidade que autuou.

Tabela atividade_fim/autos_infracao.csv, desde 2008 (primeiro ano do PRODES da Amazônia Legal): por mês do auto, UF,
tipo de infração, objeto (desmatamento, queimada), bioma, cancelado e se o auto cita termo de embargo: autos e valor
das multas aplicadas (valor do auto, não o pago).

Cuidados com a origem (24/12/2026):
- seq_auto_infracao é nulo em 7.372 autos distintos: contar linhas, nunca o sequencial;
- o objeto (infracao_area) falta em boa parte dos autos de 2016 a 2019: a série comparável é a do tipo "Flora";
- a descrição da camada avisa de autos repetidos desde 10/2019; em 2018 e 2025 não havia nenhum registro repetido.
"""

from __future__ import annotations

from . import pamgia
from .comum import ErroFonte, Saida, hoje

CAMADA = "app_dadosabertos/adm_auto_infracao_p/MapServer/0"
CAMPO_DATA = "dat_hora_auto_infracao"
ANO_INICIAL = 2008
ARQ = "atividade_fim/autos_infracao.csv"
EXPR_EMBARGO = "CASE WHEN cd_termos_embargos IS NOT NULL AND cd_termos_embargos <> '' THEN 'S' ELSE 'N' END"
GRUPOS = [("uf", "uf"), ("tipo_infracao", "tipo_infracao"), ("objeto", "infracao_area"),
          ("bioma", "ds_biomas_atingidos"), ("cancelado", "sit_cancelado"), ("com_embargo", EXPR_EMBARGO)]
SOMAS = {"valor_multas": "val_auto_infracao"}
CHAVES = ["mes_ref", "uf", "tipo_infracao", "objeto", "bioma", "cancelado", "com_embargo"]
VALORES = ["autos", "valor_multas"]
COLUNAS = CHAVES + VALORES
SIM_NAO = {"S": "Sim", "N": "Não"}


def objeto_normalizado(texto: str | None) -> str:
    t = (texto or "").strip().lower()
    if not t:
        return pamgia.SEM_INFORMACAO
    desmatamento, queimada = "desmatamento" in t, "queimada" in t
    if desmatamento and queimada:
        return "Desmatamento e queimada"
    return "Desmatamento" if desmatamento else "Queimada" if queimada else "Outros"


def preparar(linhas: list[dict]) -> list[dict]:
    novas = [{"mes_ref": f"{l['ano']}-{int(l['mes']):02d}",
              "uf": (l.get("uf") or "").strip().upper(),
              "tipo_infracao": (l.get("tipo_infracao") or "").strip() or pamgia.SEM_INFORMACAO,
              "objeto": objeto_normalizado(l.get("objeto")),
              "bioma": pamgia.bioma_normalizado(l.get("bioma")),
              "cancelado": SIM_NAO.get(l.get("cancelado"), pamgia.SEM_INFORMACAO),
              "com_embargo": SIM_NAO[l["com_embargo"]],
              "autos": l[pamgia.CONTAGEM],
              "valor_multas": float(l.get("valor_multas") or 0)} for l in linhas]
    saida = pamgia.somar_iguais(novas, CHAVES, VALORES)
    for l in saida:
        l["valor_multas"] = round(l["valor_multas"], 2)
    return saida


def coletar(contexto: dict) -> list[Saida]:
    ref = hoje()
    serie, fora = pamgia.agrupar_por_periodo(CAMADA, CAMPO_DATA, ANO_INICIAL, ref.year, GRUPOS, SOMAS,
                                             filtro=f"{CAMPO_DATA} >= DATE '{ANO_INICIAL}-01-01'")
    if not serie:
        raise ErroFonte("nenhum auto de infração na série; camada ou filtro mudou")
    linhas = preparar(serie)
    validos = sum(l["autos"] for l in linhas if l["cancelado"] == "Não")
    obs = [f"{sum(l['autos'] for l in linhas)} autos desde {ANO_INICIAL}, {validos} não cancelados"]
    sem_situacao = sum(l["autos"] for l in linhas if l["cancelado"] == pamgia.SEM_INFORMACAO)
    if sem_situacao:   # as medidas só contam "Não": um código novo na origem sumiria do painel sem aviso
        obs.append(f"aviso: {sem_situacao} autos com situação de cancelamento desconhecida")
    n_fora = sum(l[pamgia.CONTAGEM] for l in fora)
    if n_fora:
        obs.append(f"aviso: {n_fora} autos com data depois de {ref.year} ficaram fora da série")
    return [Saida(ARQ, linhas, COLUNAS, minimo_linhas=10000, referencia=max(l["mes_ref"] for l in linhas),
                  observacao="; ".join(obs))]
