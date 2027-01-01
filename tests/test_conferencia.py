"""Conferência entre tabelas: cada defeito plantado tem de ser acusado, e série normal não."""

from coletores.comum import gravar_csv
from conferencia import comparar, conferir, conferir_serie, meses_entre


def serie(ate="2026-12", valor=lambda m: 100.0):
    return {m: valor(m) for m in meses_entre("2018-01", ate)}


def test_serie_normal_e_sazonal_passa():
    assert conferir_serie(serie(valor=lambda m: 1000.0 if m.endswith("09") else 100.0), "2018-01", "2026-12") == []


def test_mes_faltando_no_meio():
    s = serie()
    del s["2024-05"]
    assert conferir_serie(s, "2018-01", "2026-12") == [("erro", "1 mês(es) sem dado no meio da série: 2024-05")]


def test_salto_no_ultimo_mes_encerrado_vira_aviso_e_o_mes_em_curso_nao():
    for valor, esperado in ((301, "aviso"), (33, "aviso"), (299, None)):
        s = serie() | {"2026-11": valor}
        assert [n for n, _ in conferir_serie(s, "2018-01", "2026-12")] == ([esperado] if esperado else [])
    assert conferir_serie(serie() | {"2026-12": 9999}, "2018-01", "2026-12") == []


def test_serie_curta_nao_julga_salto():
    s = {m: 100.0 for m in meses_entre("2024-01", "2026-10")} | {"2026-11": 9999}
    assert conferir_serie(s, "2024-01", "2026-12") == []


def test_acao_orcamentaria_sem_classificacao_vira_aviso(tmp_path):
    linha = {"mes": "2027-01", "codigo_uo": "44201", "empenhado": 1, "pago": 1}
    gravar_csv(tmp_path / "orcamento/execucao_mensal.csv", [linha | {"acao_codigo": a} for a in ("214N", "99ZZ")],
               [*linha, "acao_codigo"])
    avisos = [t for f, n, t in conferir(tmp_path, {}) if f == "orcamento" and n == "aviso"]
    assert len(avisos) == 1 and avisos[0].endswith(": 99ZZ")


def test_soma_que_nao_bate():
    assert comparar("x", {"2024": 100, "2025": 100}, {"2024": 100.5, "2025": 103}, 0.01) == [("erro", "x: não bate em 2025")]


def test_entre_arquivos(tmp_path):
    def gravar(arquivo, linhas):
        gravar_csv(tmp_path / arquivo, linhas, list(linhas[0]))
    gravar("pessoas/forca_trabalho.csv", [{"mes": "202611", "categoria": "Temporário: brigadista", "pessoas": 10}])
    gravar("historico/pessoas_serie.csv", [{"mes": "202611", "categoria": "Temporário: brigadista", "pessoas": 10}])
    gravar("atividade_fim/brigadistas.csv", [{"mes_ref": "2026-11", "brigadistas": 9}])
    assert conferir(tmp_path, {}) == [("pessoas", "erro", "brigadistas x força de trabalho: não bate em 202611")]


def test_viajantes_tem_de_bater_com_o_resumo(tmp_path):
    def gravar(arquivo, viagens, valor):
        gravar_csv(tmp_path / arquivo, [{"ano": 2026, "mes": 11, "viagens": viagens, "valor_total": valor}],
                   ["ano", "mes", "viagens", "valor_total"])

    def achados():
        return [t for f, n, t in conferir(tmp_path, {}) if "por pessoa" in t]
    gravar("viagens/viagens_resumo.csv", 10, 1000)
    gravar("viagens/viajantes_mes.csv", 10, 1000)
    assert achados() == []
    gravar("viagens/viajantes_mes.csv", 9, 1010)
    assert achados() == ["viagens por pessoa x resumo: não bate em 2026-11", "valor_total por pessoa x resumo: não bate em 2026-11"]
