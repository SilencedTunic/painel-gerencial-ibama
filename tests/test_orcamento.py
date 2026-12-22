"""Testes do coletor de orçamento, sem rede."""

from datetime import date

import pytest

from coletores import orcamento
from coletores.comum import ErroFonte

orcamento.PAUSA_PORTAL = 0


def test_numero_br_aceita_texto_e_numero():
    assert orcamento.numero_br("2.450.621.020,15") == 2450621020.15
    assert orcamento.numero_br(1234.5) == 1234.5
    assert orcamento.numero_br("") == 0.0
    assert orcamento.numero_br("10.5") == 10.5
    with pytest.raises(ErroFonte):
        orcamento.numero_br("abc")


def test_sem_chave_falha_com_mensagem_clara(monkeypatch):
    monkeypatch.delenv("PORTAL_API_KEY", raising=False)
    with pytest.raises(ErroFonte, match="PORTAL_API_KEY"):
        orcamento.portal("orcamento-despesa", {"ano": 2026})


def test_paginacao_do_portal_para_na_pagina_vazia_e_detecta_repeticao(monkeypatch):
    monkeypatch.setenv("PORTAL_API_KEY", "x")
    paginas = {1: [{"id": 1}, {"id": 2}], 2: [{"id": 3}], 3: []}
    monkeypatch.setattr(orcamento, "get_json", lambda url, params, headers=None: paginas[params["pagina"]])
    assert [x["id"] for x in orcamento.portal("e", {})] == [1, 2, 3]

    repetida = {1: [{"id": 1}], 2: [{"id": 1}]}
    monkeypatch.setattr(orcamento, "get_json", lambda url, params, headers=None: repetida[params["pagina"]])
    with pytest.raises(ErroFonte, match="repetiu"):
        orcamento.portal("e", {})


def test_deflacao_leva_a_precos_do_ultimo_mes():
    # 2025: índice 1,0 o ano todo; 2026: 1,1 em jan e 1,21 em fev (último mês)
    indice = {(2025, m): 1.0 for m in range(1, 13)}
    indice.update({(2026, 1): 1.1, (2026, 2): 1.21})
    fatores, base = orcamento.fatores_deflacao(indice)
    assert base == "02/2026"
    assert fatores[2025] == pytest.approx(1.21)
    assert fatores[2026] == pytest.approx(1.21 / 1.155)


def test_ano_que_zerou_e_falha_da_fonte():
    anteriores = [{"ano": "2025"}, {"ano": "2026"}]
    with pytest.raises(ErroFonte, match="2025"):
        orcamento.conferir_vazios(anteriores, [{"ano": 2026}], [2025, 2026])
    orcamento.conferir_vazios(anteriores, [{"ano": 2025}, {"ano": 2026}], [2025, 2026])


def test_acompanhamento_substitui_o_retrato_do_mesmo_dia():
    det = [{"ano": 2026, "dotacao_inicial": 100.0, "dotacao_atualizada": 200.0}]
    serie = [{"ano": 2026, "empenhado": 150.0, "liquidado": 100.0, "pago": 50.0}]
    ant = [{"data_coleta": "2026-12-21", "ano": "2026"}, {"data_coleta": "2026-12-22", "ano": "2026"}]
    linhas = orcamento.acompanhamento(ant, det, serie, 2026, date(2026, 12, 22))
    assert [l["data_coleta"] for l in linhas] == ["2026-12-21", "2026-12-22"]
    assert linhas[-1]["pct_empenhado"] == 75.0 and linhas[-1]["pct_pago"] == 25.0


def test_transformar_detalhe():
    x = {"id": 9, "ano": 2026, "acao": {"codigo": "214M", "descricao": "Incêndios"},
         "valLoa": 10, "valAtualizado": "1.000,50", "valEmpenhado": 5, "valExecutado": None}
    l = orcamento.transformar_detalhe(x)
    assert l["acao_codigo"] == "214M" and l["dotacao_atualizada"] == 1000.5
    assert l["executado"] == 0.0 and l["programa_codigo"] == ""
