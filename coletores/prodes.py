"""Desmatamento anual mapeado pelo PRODES (INPE) nos seis biomas, pelo WFS do TerraBrasilis.

Contexto da atividade-fim, não ação do Ibama; Brasil inteiro (decisão de Adriano, 23/12/2026).

A soma dos polígonos é a área MAPEADA, não a taxa oficial: a taxa anual da Amazônia é uma estimativa do INPE com
correção de nuvens e difere da soma. O ano PRODES vai de agosto do ano anterior a julho do ano (data_ref = 31/07).
Nos primeiros anos, o PRODES dos biomas além da Amazônia é bienal (por exemplo, o Pantanal tem 2004, 2006, 2008, 2010
e só vira anual depois): o ano traz o acumulado do período.

A camada tem 6,9 milhões de polígonos nos seis biomas (cerca de 25 minutos). O PRODES só muda uma vez por ano: a
execução diária pede só a contagem de cada bioma e baixa de novo apenas o bioma cuja contagem mudou; os demais
seguem da versão anterior. A contagem de polígonos da camada (feicoes_camada) vai em cada linha da própria tabela,
para nunca ficar fora de sincronia com ela.

Tabela atividade_fim/prodes_desmatamento.csv: por ano PRODES, bioma e UF: área desmatada em km² e polígonos. Só a
classe principal "desmatamento"; as outras (reservatório, hidrografia etc., que existem em alguns biomas) ficam fora,
com a contagem no status.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from . import terrabrasilis
from .areas import UFS, norm
from .comum import ErroFonte, Saida, ler_csv

ARQ = "atividade_fim/prodes_desmatamento.csv"
CAMADA = "yearly_deforestation"
CAMPOS = ["state", "main_class", "year", "area_km"]
BIOMAS = [("prodes-legal-amz", "Amazônia Legal"), ("prodes-cerrado-nb", "Cerrado"),
          ("prodes-caatinga-nb", "Caatinga"), ("prodes-mata-atlantica-nb", "Mata Atlântica"),
          ("prodes-pampa-nb", "Pampa"), ("prodes-pantanal-nb", "Pantanal")]
COLUNAS = ["ano_prodes", "data_ref", "bioma", "uf", "area_km2", "poligonos", "feicoes_camada"]
SEM_INFORMACAO = "Sem informação"
UF_DO_ESTADO = {nome: uf for uf, nome in UFS.items()}


def uf(estado: str) -> str:
    """O PRODES traz a sigla (Amazônia, Caatinga) ou o nome do estado em maiúsculas (Cerrado)."""
    e = norm(estado)
    return e if e in UFS else UF_DO_ESTADO.get(e, "")


def agregar(feicoes, bioma: str) -> tuple[list[dict], dict[str, int], dict[str, int]]:
    """Soma por ano e UF só o desmatamento. Devolve as linhas, as outras classes e os estados não reconhecidos."""
    soma: dict[tuple, list] = defaultdict(lambda: [0.0, 0])
    outras: dict[str, int] = defaultdict(int)
    sem_uf: dict[str, int] = defaultdict(int)
    for l in feicoes:
        classe = norm(l.get("main_class"))
        if classe != "DESMATAMENTO":
            outras[classe or SEM_INFORMACAO] += 1
            continue
        sigla = uf(l.get("state"))
        if not sigla:
            sem_uf[l.get("state") or SEM_INFORMACAO] += 1
        try:
            ano = int(float(l.get("year") or 0))
            area = float(l.get("area_km") or 0)
        except ValueError:
            ano, area = 0, 0.0
        s = soma[(ano, sigla or SEM_INFORMACAO)]
        s[0] += area
        s[1] += 1
    linhas = [{"ano_prodes": a, "data_ref": f"{a}-07-31" if a else "", "bioma": bioma, "uf": u,
               "area_km2": round(km, 4), "poligonos": n} for (a, u), (km, n) in soma.items()]
    return linhas, dict(outras), dict(sem_uf)


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    carga = contexto.get("carga_inicial", False)
    anteriores = ler_csv(dir_dados / ARQ)
    todas, obs = [], []
    for ws, bioma in BIOMAS:
        total = terrabrasilis.contar(ws, CAMADA)
        if not total:
            raise ErroFonte(f"PRODES {bioma} sem nenhum polígono")
        linhas_ant = [l for l in anteriores if l["bioma"] == bioma]
        if not carga and linhas_ant and all(str(l.get("feicoes_camada")) == str(total) for l in linhas_ant):
            todas += linhas_ant
            continue
        linhas, outras, sem_uf = agregar(terrabrasilis.baixar_por_fid(ws, CAMADA, CAMPOS, total), bioma)
        if not linhas:
            raise ErroFonte(f"PRODES {bioma}: nenhum polígono de desmatamento")
        for l in linhas:
            l["feicoes_camada"] = total
        todas += linhas
        ultimo = max(l["ano_prodes"] for l in linhas)
        obs.append(f"{bioma} baixado ({total} polígonos, até {ultimo})")
        if outras:
            obs.append(f"{bioma}: outras classes fora da soma {outras}")
        if sem_uf:
            obs.append(f"aviso: PRODES {bioma} com estado não reconhecido {sem_uf}")
        print(f"  PRODES {bioma}: {total} polígonos, até {ultimo}", flush=True)
    if not obs:
        obs.append("sem mudança no INPE; mantida a versão anterior")
    todas.sort(key=lambda l: (int(l["ano_prodes"]), l["bioma"], l["uf"]))
    ultimo = max(int(l["ano_prodes"]) for l in todas)
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=200, referencia=f"{ultimo}-07-31", observacao="; ".join(obs))]
