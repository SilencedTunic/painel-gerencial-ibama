"""Testes dos autos de infração, sem rede: bioma, objeto, cancelados, soma após normalizar e dado pessoal."""

import json

import pytest

from coletores import autos, pamgia

BASE = {"ano": 2025, "mes": 3, "uf": "pa", "tipo_infracao": "Flora", "objeto": "Desmatamento", "bioma": "Amazonia",
        "cancelado": "N", "com_embargo": "S", "n": 2, "valor_multas": 100.004}


@pytest.mark.parametrize("texto,esperado", [
    ("Amazonia", "Amazônia"), ("Amazonia, Amazonia", "Amazônia"), ("Amazonia, Cerrado", "Mais de um bioma"),
    ("Mata Atlantica", "Mata Atlântica"), ("Costeiro e Marinho", "Costeiro e Marinho"),
    ("", "Sem informação"), (None, "Sem informação")])
def test_bioma_normalizado(texto, esperado):
    assert pamgia.bioma_normalizado(texto) == esperado


def test_objeto_normalizado():
    f = autos.objeto_normalizado
    assert f("Desmatamento e Queimada") == "Desmatamento e queimada"
    assert f("Desmatamento") == "Desmatamento" and f("Queimada") == "Queimada"
    assert f("Não se Aplica") == f("Atividade") == "Outros" and f(None) == f("") == "Sem informação"


def test_soma_o_que_ficou_igual_e_separa_cancelado():
    linhas = autos.preparar([BASE, {**BASE, "bioma": "Amazonia, Amazonia", "n": 3, "valor_multas": None},
                             {**BASE, "cancelado": "S", "n": 7}])
    assert len(linhas) == 2 and sum(l["autos"] for l in linhas) == 12
    valido = next(l for l in linhas if l["cancelado"] == "Não")
    assert valido["autos"] == 5 and valido["valor_multas"] == 100.0
    assert valido["mes_ref"] == "2025-03" and valido["uf"] == "PA" and valido["com_embargo"] == "Sim"
    assert set(valido) == set(autos.COLUNAS)


def test_consulta_so_pede_agregados_sem_dado_pessoal(monkeypatch):
    pedidos = []

    def falso(url, params=None, **k):
        pedidos.append(params)
        return {"count": 0} if "returnCountOnly" in params else {"features": [], "fields": [
            {"name": f"c{i}"} for i in range(12)]}
    monkeypatch.setattr(pamgia, "get_json", falso)
    with pytest.raises(Exception, match="nenhum auto"):
        autos.coletar({})
    texto = json.dumps(pedidos).lower()
    assert "outfields" not in texto
    for campo in ("nome_", "cpf", "cnpj", "num_auto", "processo", "num_pessoa"):
        assert campo not in texto
