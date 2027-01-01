"""Testes do coletor de execução mensal, sem rede: um zip mínimo no layout do Portal."""

import zipfile
from datetime import date

import pytest

from coletores import orcamento_mensal as om
from coletores.comum import ErroFonte

CAB = ("Ano e mês do lançamento;Código Órgão Superior;Nome Órgão Superior;Código Órgão Subordinado;"
       "Nome Órgão Subordinado;Código Unidade Gestora;Nome Unidade Gestora;Código Gestão;Nome Gestão;"
       "Código Unidade Orçamentária;Nome Unidade Orçamentária;Código Função;Nome Função;Código Subfução;"
       "Nome Subfução;Código Programa Orçamentário;Nome Programa Orçamentário;Código Ação;Nome Ação;"
       "Código Plano Orçamentário;Plano Orçamentário;Código Programa Governo;Nome Programa Governo;UF;Município;"
       "Código Subtítulo;Nome Subtítulo;Código Localizador;Nome Localizador;Sigla Localizador;"
       "Descrição Complementar Localizador;Código Autor Emenda;Nome Autor Emenda;Código Categoria Econômica;"
       "Nome Categoria Econômica;Código Grupo de Despesa;Nome Grupo de Despesa;Código Elemento de Despesa;"
       "Nome Elemento de Despesa;Código Modalidade da Despesa;Modalidade da Despesa;Valor Empenhado (R$);"
       "Valor Liquidado (R$);Valor Pago (R$);Valor Restos a Pagar Inscritos (R$);"
       "Valor Restos a Pagar Cancelado (R$);Valor Restos a Pagar Pagos (R$)")


def linha(orgao, ug, acao, emenda, empenhado, pago, rap_pagos="0,00", mes="2026/03"):
    campos = [mes, "44000", "MMA", orgao, "Órgão", ug, f"UG {ug}", "19211", "G", "44201", "Ibama", "18", "F",
              "125", "S", "6114", "Programa", acao, f"Ação {acao}", "0003", "PO 3", "00", "Sem informação", "", "",
              f"{acao}0001", "Sub", "0001", "Loc", "-1", "Sem informação", emenda,
              "SEM EMENDA" if not emenda else "Fulano de Tal", "3", "Correntes", "3", "ODC", "39", "Serviços PJ",
              "90", "Aplicações Diretas", empenhado, "0,00", pago, "0,00", "0,00", rap_pagos]
    return ";".join(f'"{c}"' for c in campos)


def montar_zip(caminho, linhas):
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("202603_Despesas.csv", "\n".join([CAB] + linhas).encode("cp1252"))


def test_agrega_so_ibama_soma_valores_e_traz_uf_do_cadastro(tmp_path):
    zp = tmp_path / "d.zip"
    montar_zip(zp, [linha("20701", "193099", "214N", "", "1.000,50", "10,00"),
                    linha("20701", "193099", "214N", "", "-200,50", "5,00", "3,25"),  # anulação soma com sinal
                    linha("20701", "193121", "20WI", "37120001", "300,00", "0,00"),
                    linha("44207", "443033", "214N", "", "9.999,00", "9.999,00")])  # ICMBio fica de fora
    cad = {"193099": {"uf": "DF"}, "193121": {"uf": "RO"}}
    linhas = om.processar(zp, "202603", cad)
    assert len(linhas) == 2
    sede = next(l for l in linhas if l["codigo_ug"] == "193099")
    assert sede["mes"] == "2026-03" and sede["uf_ug"] == "DF"
    assert sede["empenhado"] == 800.0 and sede["pago"] == 15.0 and sede["rap_pagos"] == 3.25
    assert sede["acao_codigo"] == "214N" and sede["acao_nome"] == "Ação 214N"
    assert sede["po_codigo"] == "0003" and sede["po_nome"] == "PO 3"
    assert sede["emenda_autor"] == "SEM EMENDA"
    ro = next(l for l in linhas if l["codigo_ug"] == "193121")
    assert ro["emenda_codigo"] == "37120001" and ro["emenda_autor"] == "Fulano de Tal" and ro["uf_ug"] == "RO"


def test_coluna_ausente_falha(tmp_path):
    zp = tmp_path / "d.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("x.csv", "Ano e mês do lançamento;Código Órgão Subordinado\n2026/03;20701".encode("cp1252"))
    with pytest.raises(ErroFonte):
        om.processar(zp, "202603", {})


def test_meses_a_coletar():
    assert len(om.meses_a_coletar(True, date(2026, 12, 22))) == 156
    assert om.meses_a_coletar(False, date(2026, 12, 22))[0] == "202601"
    feb = om.meses_a_coletar(False, date(2027, 2, 3))
    assert feb[0] == "202601" and feb[-1] == "202702" and len(feb) == 14


def test_conferencia_com_serie_anual_so_em_ano_completo():
    linhas = [{"mes": f"2025-{m:02d}", "empenhado": 100, "liquidado": 50, "pago": 50} for m in range(1, 13)]
    linhas += [{"mes": "2026-01", "empenhado": 1, "liquidado": 1, "pago": 1}]
    serie = [{"ano": "2025", "empenhado": "1200", "liquidado": "600", "pago": "700"},
             {"ano": "2026", "empenhado": "999", "liquidado": "999", "pago": "999"}]
    avisos = om.conferir_serie_anual(linhas, serie)
    assert len(avisos) == 1 and "pago de 2025" in avisos[0]


def test_arquivo_de_outro_mes_falha(tmp_path):
    zp = tmp_path / "d.zip"
    montar_zip(zp, [linha("20701", "193099", "214N", "", "1,00", "0,00", mes="2026/02")])
    with pytest.raises(ErroFonte, match="2026/02"):
        om.processar(zp, "202603", {})


def test_coletar_recoleta_meses_mantem_antigos_e_tolera_mes_corrente_ausente(tmp_path, monkeypatch):
    from coletores.comum import gravar_csv
    dados = tmp_path / "dados"
    antigo = {c: "" for c in om.COLUNAS} | {"mes": "2025-12", "codigo_ug": "193099", "empenhado": "5"}
    gravar_csv(dados / om.ARQ, [antigo, antigo | {"mes": "2026-01", "empenhado": "1"}], om.COLUNAS)

    def falso_baixar(mes, pasta):
        if mes == "202602":
            return None  # mês corrente ainda sem arquivo
        zp = pasta / f"{mes}.zip"
        montar_zip(zp, [linha("20701", "193099", "214N", "", "7,00", "0,00", mes=f"{mes[:4]}/{mes[4:]}")] * 400)
        return zp

    monkeypatch.setattr(om, "baixar", falso_baixar)
    monkeypatch.setattr(om, "PAUSA_DOWNLOADS", 0)
    monkeypatch.setattr(om, "meses_a_coletar", lambda carga, ref: ["202601", "202602"])
    monkeypatch.setattr(om, "MES_INICIAL", "202512")
    monkeypatch.setattr(om, "hoje", lambda: date(2026, 2, 5))   # janeiro ainda aberto: pode mudar à vontade
    saida, _ = om.coletar({"dir_dados": str(dados), "uasgs": []})
    por_mes = {l["mes"]: l for l in saida.linhas}
    assert sorted(por_mes) == ["2025-12", "2026-01"]
    assert por_mes["2026-01"]["empenhado"] == 2800.0  # recoletado, substitui o valor antigo
    assert por_mes["2025-12"]["empenhado"] == "5"  # fora da janela: mantido
    assert "ainda não publicado" in saida.observacao and saida.referencia == "2026-01"


def test_coletar_mes_antigo_ausente_falha(tmp_path, monkeypatch):
    monkeypatch.setattr(om, "baixar", lambda mes, pasta: None)
    monkeypatch.setattr(om, "meses_a_coletar", lambda carga, ref: ["202601", "202602", "202603"])
    with pytest.raises(ErroFonte, match="202601"):
        om.coletar({"dir_dados": str(tmp_path), "uasgs": []})


def test_lacunas_antigas_sao_retomadas_aos_poucos(tmp_path, monkeypatch):
    from coletores.comum import gravar_csv
    dados = tmp_path / "dados"
    base = {c: "" for c in om.COLUNAS} | {"codigo_ug": "193099", "empenhado": "5"}
    gravar_csv(dados / om.ARQ, [base | {"mes": m} for m in ("2025-09", "2025-11", "2026-01")], om.COLUNAS)
    monkeypatch.setattr(om, "MES_INICIAL", "202508")
    assert om.lacunas({"2025-09", "2025-11"}, "202601", limite=5) == ["202508", "202510", "202512"]

    pedidos = []

    def falso_baixar(mes, pasta):
        pedidos.append(mes)
        if mes == "202510":
            raise ErroFonte("HTTP 405")  # recusado de novo: vira aviso, não derruba a fonte
        zp = pasta / f"{mes}.zip"
        montar_zip(zp, [linha("20701", "193099", "214N", "", "7,00", "0,00", mes=f"{mes[:4]}/{mes[4:]}")] * 400)
        return zp

    monkeypatch.setattr(om, "baixar", falso_baixar)
    monkeypatch.setattr(om, "PAUSA_DOWNLOADS", 0)
    monkeypatch.setattr(om, "meses_a_coletar", lambda carga, ref: ["202601"])
    saida, _ = om.coletar({"dir_dados": str(dados), "uasgs": []})
    assert pedidos == ["202508", "202510", "202512", "202601"]
    meses = {l["mes"] for l in saida.linhas}
    assert {"2025-08", "2025-12"} <= meses and "2025-10" not in meses
    assert "202510 não baixou" in saida.observacao and "1 meses antigos ainda sem dado (202510)" in saida.observacao


def mes_de(mes, valores):
    """Uma linha por ação: (empenhado, liquidado, pago)."""
    return [{c: "" for c in om.COLUNAS} | {"mes": mes, "acao_codigo": str(i), "empenhado": e, "liquidado": l, "pago": p}
            for i, (e, l, p) in enumerate(valores)]


HOJE = date(2027, 1, 1)
BOM = [(100.5 + i, 50.0, 40.0) for i in range(20)]


def test_republicacao_em_dobro_fica_retida_mesmo_mudando_pouco_o_total():
    dobro = [(2 * e, l, p) if i < 5 else (e, l, p) for i, (e, l, p) in enumerate([(1.0, 50.0, 40.0)] * 5 + BOM)]
    antes = mes_de("2026-04", [(1.0, 50.0, 40.0)] * 5 + BOM)
    linhas, [r] = om.reter(mes_de("2026-04", dobro), antes, [], HOJE)
    assert linhas == antes and r["motivo"] == "5 valores em dobro"
    assert r["empenhado_portal"] - r["empenhado_mantido"] == 5


def test_salto_em_mes_encerrado_fica_retido_e_ajuste_pequeno_passa():
    antes = mes_de("2026-03", BOM)
    salto = mes_de("2026-03", BOM + [(9000.0, 0.0, 0.0)])
    assert om.reter(salto, antes, [], HOJE)[0] == antes
    ajuste = mes_de("2026-03", BOM + [(100.0, 0.0, 0.0)])
    assert om.reter(ajuste, antes, [], HOJE) == (ajuste, [])


def test_mes_ainda_aberto_nunca_e_retido():
    salto = mes_de("2026-12", BOM + [(9000.0, 0.0, 0.0)])
    assert om.reter(salto, mes_de("2026-12", BOM), [], HOJE) == (salto, [])
    assert om.reter(salto, mes_de("2026-12", BOM), [], date(2027, 1, 16))[1]
    assert [om.encerrado(m, date(2026, 12, 15)) for m in ("2026-10", "2026-11", "2026-12")] == [True, False, False]


def test_versao_boa_vale_mais_que_a_publicada_ate_o_portal_corrigir(monkeypatch):
    bom, ruim = mes_de("2026-03", BOM), mes_de("2026-03", BOM + [(9000.0, 0.0, 0.0)])
    linhas, retidos = om.reter(ruim, ruim, bom, HOJE)   # a publicada já estava contaminada
    assert linhas == bom and len(retidos) == 1
    assert om.reter(bom, ruim, bom, HOJE) == (bom, [])   # corrigido na origem: entra sozinho
    monkeypatch.setattr(om, "REVISOES_ACEITAS", {"2026-03"})
    assert om.reter(ruim, bom, bom, HOJE) == (ruim, [])


def test_serie_anual_com_mes_retido_ainda_confere():
    linhas = [{"mes": f"2026-{m:02d}", "empenhado": 100, "liquidado": 50, "pago": 50} for m in range(1, 13)]
    serie = [{"ano": "2026", "empenhado": "1700", "liquidado": "600", "pago": "600"}]
    retido = {"mes": "2026-03", "empenhado_portal": "600", "empenhado_mantido": "100", "liquidado_portal": "50",
              "liquidado_mantido": "50", "pago_portal": "50", "pago_mantido": "50"}
    assert om.conferir_serie_anual(linhas, serie, [retido]) == []
    assert len(om.conferir_serie_anual(linhas, serie)) == 1
