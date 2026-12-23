"""Alertas do DETER (INPE): Amazônia Legal desde 08/2016 e Cerrado desde 05/2018, pelo WFS do TerraBrasilis.

Contexto da atividade-fim, não ação do Ibama: o DETER é o sistema de alerta que orienta a fiscalização. Exceção ao
recorte "só o Ibama", como o Sinaflor: a tabela traz o país inteiro (decisão de Adriano, 23/12/2026).

Tabela atividade_fim/deter_alertas.csv: por mês da imagem (view_date), bioma, UF e classe do alerta: número de
alertas (polígonos, divididos por município na origem) e área em km² (areamunkm, a área do polígono dentro do
município) e a parte dela em unidade de conservação. Recoleta tudo a cada execução (cerca de 1 a 2 minutos): o
INPE reclassifica e audita os alertas recentes.
"""

from __future__ import annotations

from collections import defaultdict

from . import terrabrasilis
from .comum import ErroFonte, Saida

ARQ = "atividade_fim/deter_alertas.csv"
CAMADAS = [("deter-amz", "deter_amz", "Amazônia Legal"), ("deter-cerrado-nb", "deter_cerrado", "Cerrado")]
CAMPOS = ["classname", "view_date", "areamunkm", "areauckm", "uf"]
# (rótulo, grupo): o INPE soma como desmatamento o corte raso (com solo exposto ou com vegetação) e a mineração
CLASSES = {
    "DESMATAMENTO_CR": ("Desmatamento com solo exposto", "Desmatamento"),
    "DESMATAMENTO_VEG": ("Desmatamento com vegetação", "Desmatamento"),
    "MINERACAO": ("Mineração", "Desmatamento"),
    "DEGRADACAO": ("Degradação", "Degradação e outros"),
    "CICATRIZ_DE_QUEIMADA": ("Cicatriz de queimada", "Degradação e outros"),
    "CS_DESORDENADO": ("Corte seletivo desordenado", "Degradação e outros"),
    "CS_GEOMETRICO": ("Corte seletivo geométrico", "Degradação e outros"),
    "CORTE_SELETIVO": ("Corte seletivo", "Degradação e outros"),
}
SEM_INFORMACAO = "Sem informação"
COLUNAS = ["mes_ref", "bioma", "uf", "classe", "grupo", "alertas", "area_km2", "area_uc_km2"]


def numero(texto) -> float:
    try:
        return float(texto or 0)
    except ValueError:
        return 0.0


def agregar(linhas: list[dict], bioma: str) -> tuple[list[dict], dict[str, int]]:
    """Soma por mês, UF e classe. Devolve as linhas e as classes sem rótulo (com a contagem)."""
    soma: dict[tuple, list] = defaultdict(lambda: [0, 0.0, 0.0])
    sem_rotulo: dict[str, int] = defaultdict(int)
    for l in linhas:
        data = (l.get("view_date") or "")[:7]
        if len(data) != 7:
            data = ""
        cod = (l.get("classname") or "").strip().upper()
        rotulo, grupo = CLASSES.get(cod, (cod or SEM_INFORMACAO, "Degradação e outros"))
        if cod not in CLASSES:
            sem_rotulo[cod or SEM_INFORMACAO] += 1
        chave = (data, bioma, (l.get("uf") or "").strip().upper() or SEM_INFORMACAO, rotulo, grupo)
        s = soma[chave]
        s[0] += 1
        s[1] += numero(l.get("areamunkm"))
        s[2] += numero(l.get("areauckm"))
    saida = [dict(zip(COLUNAS[:5], k), alertas=n, area_km2=round(a, 4), area_uc_km2=round(uc, 4))
             for k, (n, a, uc) in soma.items()]
    return saida, dict(sem_rotulo)


def coletar(contexto: dict) -> list[Saida]:
    todas, obs, refs = [], [], []
    for ws, camada, bioma in CAMADAS:
        brutas = terrabrasilis.baixar_inteira(ws, camada, CAMPOS)
        if not brutas:
            raise ErroFonte(f"DETER {bioma} sem nenhum alerta")
        linhas, sem_rotulo = agregar(brutas, bioma)
        todas += linhas
        refs.append(max(l["view_date"] for l in brutas if l.get("view_date")))
        obs.append(f"{bioma}: {len(brutas)} alertas")
        if sem_rotulo:
            obs.append(f"aviso: classes do DETER {bioma} sem rótulo: {sem_rotulo}")
        sem_data = sum(l["alertas"] for l in linhas if not l["mes_ref"])
        if sem_data:
            obs.append(f"aviso: {sem_data} alertas de {bioma} sem data da imagem")
        print(f"  DETER {bioma}: {len(brutas)} alertas", flush=True)
    todas.sort(key=lambda l: (l["mes_ref"], l["bioma"], l["uf"], l["classe"]))
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=1000, referencia=min(refs), observacao="; ".join(obs))]
