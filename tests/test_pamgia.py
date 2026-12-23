"""Testes do acesso ao PAMGIA (ArcGIS), sem rede: get_json é substituído por respostas montadas."""

import json

import pytest

from coletores import pamgia
from coletores.comum import DivisaoIncompleta, ErroFonte


def resposta(grupos, linhas, somas=()):
    campos = [{"name": n} for n in grupos] + [{"name": "n"}] + [{"name": s} for s in somas]
    return {"fields": campos, "features": [{"attributes": dict(zip([c["name"] for c in campos], l))}
                                           for l in linhas]}


def test_erro_em_http_200_vira_erro_da_fonte(monkeypatch):
    monkeypatch.setattr(pamgia, "get_json", lambda url, params: {"error": {"code": 400, "message": "Invalid"}})
    with pytest.raises(ErroFonte):
        pamgia.contar("X/MapServer/0")


def test_resultado_no_limite_pede_divisao(monkeypatch):
    monkeypatch.setattr(pamgia, "get_json",
                        lambda url, params: resposta(["uf"], [("AC", 1)] * pamgia.LIMITE))
    assert pamgia.agrupar("X/MapServer/0", [("uf", "uf")]) is None
    monkeypatch.setattr(pamgia, "get_json",
                        lambda url, params: {**resposta(["uf"], [("AC", 1)]), "exceededTransferLimit": True})
    assert pamgia.agrupar("X/MapServer/0", [("uf", "uf")]) is None


def test_expressao_recebe_o_nome_pedido(monkeypatch):
    monkeypatch.setattr(pamgia, "get_json",
                        lambda url, params: resposta(["expr1", "uf"], [(3.0, "PA", 7)], ["area"]))
    linhas = pamgia.agrupar("X/MapServer/0", [("mes", "EXTRACT(MONTH FROM d)"), ("uf", "uf")], somas={"area": "a"})
    assert linhas[0]["mes"] == 3.0 and linhas[0]["uf"] == "PA"
    assert linhas[0]["n"] == 7


def falso_servidor(total, ano_cheio=None):
    """Simula a camada: 2 registros por ano em 2024 e 2025, 1 sem data; ano_cheio estoura o limite."""
    chamadas = []

    def get_json(url, params):
        chamadas.append(params)
        w = params.get("where", "")
        if params.get("returnCountOnly"):
            return {"count": total}
        if "IS NULL" in w:
            return resposta(["uf"], [("AC", 1)])
        if ano_cheio and f"DATE '{ano_cheio}-01-01'" in w and "EXTRACT" in params["groupByFieldsForStatistics"]:
            return resposta(["expr1", "uf"], [(1.0, "AC", 1)] * pamgia.LIMITE)
        if ano_cheio and f"'{ano_cheio}-" in w:   # consulta de um mês só
            return resposta(["uf"], [("AC", 1)] if f"'{ano_cheio}-01-01'" in w else [])
        return resposta(["expr1", "uf"], [(1.0, "AC", 1), (2.0, "PA", 1)])
    return get_json, chamadas


def test_por_periodo_confere_o_total(monkeypatch):
    fake, _ = falso_servidor(total=5)
    monkeypatch.setattr(pamgia, "get_json", fake)
    serie, fora = pamgia.agrupar_por_periodo("X/MapServer/0", "d", 2024, 2025, [("uf", "uf")])
    assert len(serie) == 4 and {l["ano"] for l in serie} == {2024, 2025} and {l["mes"] for l in serie} == {1, 2}
    assert sum(l["n"] for l in fora) == 1


def test_por_periodo_recusa_soma_menor_que_o_total(monkeypatch):
    fake, _ = falso_servidor(total=9)
    monkeypatch.setattr(pamgia, "get_json", fake)
    with pytest.raises(DivisaoIncompleta):
        pamgia.agrupar_por_periodo("X/MapServer/0", "d", 2024, 2025, [("uf", "uf")])


def test_ano_acima_do_limite_vai_mes_a_mes(monkeypatch):
    fake, chamadas = falso_servidor(total=4, ano_cheio=2024)
    monkeypatch.setattr(pamgia, "get_json", fake)
    serie, _ = pamgia.agrupar_por_periodo("X/MapServer/0", "d", 2024, 2025, [("uf", "uf")])
    de_2024 = [l for l in serie if l["ano"] == 2024]
    assert de_2024 == [{"uf": "AC", "n": 1, "mes": 1, "ano": 2024}]
    assert sum(1 for c in chamadas if "groupByFieldsForStatistics" in c and "'2024-" in c["where"]
               and "IS NULL" not in c["where"]) == 13
    assert json.loads(chamadas[0]["outStatistics"])[0]["statisticType"] == "count"
