"""Primeiros dias de janeiro: arquivo do ano novo ausente ou vazio não derruba a fonte, e o ano que fechou segue em coleta."""

from datetime import date

import pytest

from coletores import focos, lai, orcamento, orcamento_mensal, pca, receitas, viagens
from coletores.comum import gravar_csv
from conferencia import conferir

VIRADA = [date(2027, 1, d) for d in range(1, 6)]


@pytest.mark.parametrize("ref", VIRADA)
def test_o_ano_que_fechou_continua_sendo_coletado(ref, monkeypatch):
    for modulo in (viagens, receitas, lai):
        assert modulo.anos_a_coletar(False, ref) == [2026, 2027], modulo.__name__
    assert orcamento.anos_detalhe(False, ref.year) == [2026, 2027]
    meses = orcamento_mensal.meses_a_coletar(False, ref)
    assert (meses[0], meses[-2:]) == ("202601", ["202612", "202701"])   # os dois últimos podem não ter arquivo
    anteriores = [{"mes_ref": f"2026-{m:02d}", "arquivo": "mensal"} for m in range(1, 13)]
    assert focos.plano(False, ref, anteriores) == ([2026], [(2026, 12), (2027, 1)])
    monkeypatch.setattr(pca, "hoje", lambda: ref)
    assert pca.anos_a_coletar({2023, 2024, 2025, 2026, 2027}) == [2026, 2027, 2028, 2029]


@pytest.mark.parametrize("ref", VIRADA)
@pytest.mark.parametrize("vazio", [True, False])
def test_receitas_com_arquivo_do_ano_novo_ausente_ou_vazio(ref, vazio, monkeypatch, tmp_path):
    linha = dict.fromkeys(receitas.COLUNAS, "") | {"mes": "2026-12", "ano": "2026", "detalhamento": "x"}
    gravar_csv(tmp_path / receitas.ARQ_OUTROS, [], receitas.COLUNAS_OUTROS)
    monkeypatch.setattr(receitas, "hoje", lambda: ref)
    monkeypatch.setattr(receitas, "PAUSA_DOWNLOADS", 0)

    def baixar(ano, pasta):
        if ano == 2027 and not vazio:
            return None
        (pasta / "a.zip").write_text("")
        return pasta / "a.zip"
    monkeypatch.setattr(receitas, "baixar", baixar)
    monkeypatch.setattr(receitas, "processar", lambda c, ano: ([dict(linha)], []) if ano == 2026 else ([], []))
    monkeypatch.setattr(receitas, "fatores_ipca", lambda: ({}, "aviso: teste"))
    monkeypatch.setattr(receitas, "conferir_api", lambda todas, ano: "")
    saida = receitas.coletar({"dir_dados": str(tmp_path)})[0]
    assert [l["mes"] for l in saida.linhas] == ["2026-12"] and "2027" in saida.observacao


def test_dotacao_ainda_sem_loa_nao_e_erro(tmp_path):
    def gravar(arquivo, l):
        gravar_csv(tmp_path / arquivo, [l], list(l))
    gravar("orcamento/execucao_mensal.csv", {"mes": "2027-01", "codigo_uo": "44201", "empenhado": 10, "pago": 1})
    for dotacao, erros in ((0, 0), (5, 1)):
        gravar("orcamento/orcamento_despesa.csv", {"ano": 2027, "dotacao_atualizada": dotacao})
        assert len([1 for f, n, t in conferir(tmp_path, {}) if "dotação" in t]) == erros
