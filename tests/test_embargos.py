"""Testes dos termos de embargo, sem rede: área informada, soma após normalizar e dado pessoal."""

import json

import pytest

from coletores import embargos, pamgia

BASE = {"ano": 2025, "mes": 1, "uf": "MT", "bioma": "Amazonia", "objeto": "Desmatamento", "desmatamento": "D",
        "com_area": "S", "n": 4, "area_ha": 10.5}


def test_termos_com_area_e_soma():
    linhas = embargos.preparar([BASE, {**BASE, "com_area": "N", "n": 6, "area_ha": None}])
    assert linhas == [{"mes_ref": "2025-01", "uf": "MT", "bioma": "Amazônia", "objeto": "Desmatamento",
                       "desmatamento": "Sim", "termos": 10, "termos_com_area": 4, "area_ha": 10.5}]
    assert set(linhas[0]) == set(embargos.COLUNAS)


def test_consulta_so_pede_agregados_sem_dado_pessoal(monkeypatch):
    pedidos = []

    def falso(url, params=None, **k):
        pedidos.append(params)
        return {"count": 0} if "returnCountOnly" in params else {"features": [], "fields": [
            {"name": f"c{i}"} for i in range(12)]}
    monkeypatch.setattr(pamgia, "get_json", falso)
    with pytest.raises(Exception, match="nenhum termo"):
        embargos.coletar({})
    texto = json.dumps(pedidos).lower()
    assert "outfields" not in texto and "qtd_area_desmatada" not in texto
    for campo in ("nome_", "cpf", "cnpj", "num_tad", "processo", "imovel"):
        assert campo not in texto
