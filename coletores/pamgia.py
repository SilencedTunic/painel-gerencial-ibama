"""Consultas agregadas ao PAMGIA, o ArcGIS Server público do Ibama (pamgia.ibama.gov.br).

Usado pelas bases da atividade-fim que saíram do antigo portal de dados abertos (desativado em 2026). O servidor
agrega por conta própria (groupByFieldsForStatistics + outStatistics): o pipeline recebe só contagens e somas,
nunca nome, CPF ou CNPJ dos registros.

Defeitos do servidor tratados aqui (vistos em 23/12/2026):
- recusa o User-Agent padrão do Python (403): a sessão de comum.py manda o do projeto;
- devolve erro como HTTP 200 com {"error": ...}: vira ErroFonte, nunca resultado vazio;
- corta toda resposta em 2.000 linhas (maxRecordCount): quem passa disso é dividido por ano e, se preciso, por mês,
  e a soma das partes é conferida com a contagem total da camada.
"""

from __future__ import annotations

import json
from datetime import date

from .comum import DivisaoIncompleta, ErroFonte, get_json

BASE = "https://pamgia.ibama.gov.br/server/rest/services/"
LIMITE = 2000
CONTAGEM = "n"


def consultar(camada: str, **params) -> dict:
    """GET em <camada>/query. camada: 'PASTA/servico/MapServer/<id>'."""
    r = get_json(BASE + camada + "/query", {"f": "json", **params})
    if not isinstance(r, dict):
        raise ErroFonte(f"PAMGIA {camada}: resposta vazia ou fora do formato")
    if "error" in r:
        e = r["error"]
        raise ErroFonte(f"PAMGIA {camada}: erro {e.get('code')} {e.get('message')} {e.get('details') or ''}")
    return r


def contar(camada: str, where: str = "1=1") -> int:
    r = consultar(camada, where=where, returnCountOnly="true")
    if "count" not in r:
        raise ErroFonte(f"PAMGIA {camada}: contagem ausente na resposta")
    return int(r["count"])


def _estatisticas(campo_contagem: str, somas: dict[str, str]) -> str:
    est = [{"statisticType": "count", "onStatisticField": campo_contagem, "outStatisticFieldName": CONTAGEM}]
    est += [{"statisticType": "sum", "onStatisticField": campo, "outStatisticFieldName": nome}
            for nome, campo in somas.items()]
    return json.dumps(est)


def agrupar(camada: str, grupos: list[tuple[str, str]], where: str = "1=1", somas: dict[str, str] | None = None,
            campo_contagem: str = "objectid") -> list[dict] | None:
    """Uma consulta agregada. grupos: [(nome na saída, campo ou expressão SQL)]. Devolve None se o resultado
    pode ter sido cortado no limite do servidor (quem chamou deve dividir)."""
    somas = somas or {}
    r = consultar(camada, where=where, groupByFieldsForStatistics=",".join(g for _, g in grupos),
                  outStatistics=_estatisticas(campo_contagem, somas))
    feicoes = r.get("features") or []
    if r.get("exceededTransferLimit") or len(feicoes) >= LIMITE:
        return None
    # expressões voltam como expr1, expr2...: o nome sai da ordem dos campos da resposta, que segue a dos grupos
    campos = [c["name"] for c in r.get("fields") or []]
    if len(campos) < len(grupos) + 1 + len(somas):
        raise ErroFonte(f"PAMGIA {camada}: campos da resposta não batem com o pedido ({campos})")
    nomes = dict(zip(campos[:len(grupos)], (n for n, _ in grupos)))
    saida = []
    for f in feicoes:
        a = f.get("attributes") or {}
        linha = {nomes.get(k, k): v for k, v in a.items()}
        linha[CONTAGEM] = int(linha.get(CONTAGEM) or 0)
        saida.append(linha)
    return saida


def _periodo(campo: str, inicio: date, fim: date) -> str:
    return f"{campo} >= DATE '{inicio.isoformat()}' AND {campo} < DATE '{fim.isoformat()}'"


def agrupar_por_periodo(camada: str, campo_data: str, ano_inicial: int, ano_final: int,
                        grupos: list[tuple[str, str]], somas: dict[str, str] | None = None,
                        filtro: str = "") -> tuple[list[dict], list[dict]]:
    """Agrega ano a ano (e mês a mês, se um ano passar do limite), com o ano e o mês na saída.

    Devolve (linhas na série, linhas fora da série): as de fora são os registros sem data ou com data fora de
    ano_inicial..ano_final, agregadas sem ano e mês. Confere que tudo somado dá a contagem total da camada.
    """
    base = f"({filtro}) AND " if filtro else ""
    mes = ("mes", f"EXTRACT(MONTH FROM {campo_data})")
    serie = []
    for ano in range(ano_inicial, ano_final + 1):
        linhas = agrupar(camada, [mes] + grupos, base + _periodo(campo_data, date(ano, 1, 1), date(ano + 1, 1, 1)),
                         somas)
        if linhas is None:   # o ano passou do limite: mês a mês
            linhas = []
            for m in range(1, 13):
                fim = date(ano + 1, 1, 1) if m == 12 else date(ano, m + 1, 1)
                parte = agrupar(camada, grupos, base + _periodo(campo_data, date(ano, m, 1), fim), somas)
                if parte is None:
                    raise ErroFonte(f"PAMGIA {camada}: {m:02d}/{ano} passa de {LIMITE} grupos mesmo num mês só")
                for l in parte:
                    l["mes"] = m
                linhas += parte
        for l in linhas:
            l["ano"] = ano
            l["mes"] = int(l["mes"]) if l.get("mes") is not None else None
        serie += linhas
    fora_where = (f"{base}({campo_data} IS NULL OR {campo_data} < DATE '{ano_inicial}-01-01' "
                  f"OR {campo_data} >= DATE '{ano_final + 1}-01-01')")
    fora = agrupar(camada, grupos, fora_where, somas)
    if fora is None:
        raise ErroFonte(f"PAMGIA {camada}: registros fora da série passam de {LIMITE} grupos")
    total = contar(camada, filtro or "1=1")
    soma = sum(l[CONTAGEM] for l in serie) + sum(l[CONTAGEM] for l in fora)
    if soma != total:
        raise DivisaoIncompleta(f"PAMGIA {camada}: partes somam {soma}, total da camada {total}")
    return serie, fora


# ------------------------------------------------------------------------------- fiscalização (autos e embargos)
SEM_INFORMACAO = "Sem informação"
VARIOS_BIOMAS = "Mais de um bioma"
_ACENTOS_BIOMA = {"Amazonia": "Amazônia", "Mata Atlantica": "Mata Atlântica"}


def bioma_normalizado(texto: str | None) -> str:
    """'Amazonia, Amazonia' -> 'Amazônia'; dois biomas diferentes -> 'Mais de um bioma'; vazio -> 'Sem informação'."""
    partes = {p.strip() for p in (texto or "").replace(";", ",").split(",") if p.strip()}
    nomes = {_ACENTOS_BIOMA.get(p, p) for p in partes}
    if not nomes:
        return SEM_INFORMACAO
    return nomes.pop() if len(nomes) == 1 else VARIOS_BIOMAS


def somar_iguais(linhas: list[dict], chaves: list[str], valores: list[str]) -> list[dict]:
    """Junta as linhas que ficaram com a mesma chave depois de normalizar os textos, somando os valores."""
    acumulado: dict[tuple, dict] = {}
    for l in linhas:
        k = tuple(l[c] for c in chaves)
        if k in acumulado:
            for v in valores:
                acumulado[k][v] += l[v]
        else:
            acumulado[k] = {c: l[c] for c in chaves + valores}
    return [acumulado[k] for k in sorted(acumulado)]
