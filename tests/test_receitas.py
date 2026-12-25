"""Testes do coletor de arrecadação, sem rede: um zip mínimo no layout do Portal."""

import zipfile

from coletores import receitas as rc

CAB = ("CÓDIGO ÓRGÃO SUPERIOR;NOME ÓRGÃO SUPERIOR;CÓDIGO ÓRGÃO;NOME ÓRGÃO;CÓDIGO UNIDADE GESTORA;"
       "NOME UNIDADE GESTORA;CATEGORIA ECONÔMICA;ORIGEM RECEITA;ESPÉCIE RECEITA;DETALHAMENTO;"
       "VALOR PREVISTO ATUALIZADO;VALOR LANÇADO;VALOR REALIZADO;PERCENTUAL REALIZADO;DATA LANÇAMENTO;ANO EXERCÍCIO")


def linha(orgao, detalhamento, realizado, data="27/01/2025", previsto="0,00"):
    campos = ["44000", "MMA", orgao, "Ibama", "193034", "MATRIZ", "Receitas Correntes", "Taxas", "Taxas",
              detalhamento, previsto, "0,00", realizado, "0,00", data, "2025"]
    return ";".join(f'"{c}"' for c in campos)


def test_agrega_por_mes_e_detalhamento_so_do_ibama(tmp_path):
    zp = tmp_path / "r.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("2025_Receitas.csv", "\n".join([CAB,
            linha("20701", "TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL", "1.000,50"),
            linha("20701", "TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL", "99,50", data="30/01/2025"),
            linha("20701", "TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL", "0,00", data="", previsto="5.000,00"),
            linha("20701", "MULTAS PREV.EM LEG.ESPECIFICA-DIV.AT-MUL.JUR.", "10,00", data="03/02/2025"),
            linha("44207", "TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL", "9.999,00"),
            linha("44204", "MULTAS ADMINIST.POR DANOS AMBIENTAIS-PRINC.", "300,00"),
            linha("44204", "MULTAS JUDICIAIS POR DANOS AMBIENTAIS-PRINC.", "7,00"),
            linha("44204", "OUTRAS RESTITUICOES-PRINCIPAL", "8,00"),
            linha("25000", "TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL", "471,64"),
            linha("25000", "TAXAS INSPECAO,CONTROLE E FISCALIZACAO-PRINC.", "5.000,00"),
            linha("25000", "TX.CONTROLE E FISCALIZ.PROD.QUIMICOS-PRINC.", "6.000,00"),
            linha("25000", "MULTAS PREV.EM LEG.ESPECIFICA-PRINC.", "9,00")]).encode("cp1252"))
    linhas, outros = rc.processar(zp, 2025)
    assert len(linhas) == 2
    tcfa = next(l for l in linhas if l["grupo"] == "TCFA")
    assert tcfa["mes"] == "2025-01" and tcfa["realizado"] == 1100.0 and tcfa["previsto"] == 5000.0
    assert tcfa["parcela"] == "Principal"
    multa = next(l for l in linhas if l["grupo"] != "TCFA")
    assert multa["mes"] == "2025-02" and multa["grupo"] == "Multas (legislação específica)"
    assert multa["parcela"] == "Multas e juros"
    # só multa ambiental no FNMA e TCFA no Ministério da Fazenda, fora da tabela do Ibama
    assert {(l["orgao"], l["grupo"], l["realizado"]) for l in outros} == {
        ("Fundo Nacional do Meio Ambiente", "Multas ambientais", 300.0), ("União (Ministério da Fazenda)", "TCFA", 471.64)}
    assert set(outros[0]) | {"ipca_fator"} == set(rc.COLUNAS_OUTROS)


def test_grupos_e_parcelas():
    assert rc.grupo("MULTAS ADMINIST.POR DANOS AMBIENTAIS-PRINC.") == "Multas ambientais"
    assert rc.grupo("BENS,DIR.VAL.PERD.POD.PUB-DEM.INFR.-PRINC.") == "Bens perdidos por infração"
    assert rc.grupo("COMPENS.FIN.EXPL.REC.MINERAIS-DIV.AT.-MUL.JUR") == "CFEM"
    assert rc.grupo("OUTRAS RESTITUICOES-PRINCIPAL") == "Outras"
    for nome in ("TAXA DE CONTROLE E FISCALIZACAO AMBIENTAL", "TX.CONTROLE E FISC.AMBIENTAL-DIV.AT.-MUL.JUR."):
        assert rc.grupo(nome) == "TCFA"
    assert rc.grupo("TAXAS INSPEÇÃO,CONTROLE E FISCALIZAÇÃO-PR") == "Outras"
    assert rc.parcela("TAXA DE CONTROLE E FISC.AMBIENTAL-DIV.ATIVA") == "Dívida ativa"
    assert rc.parcela("TAXA DE CONTROLE E FISC.AMBIENTAL-DÍV.ATIVA") == "Dívida ativa"
    assert rc.parcela("MULTAS PREVISTAS EM LEGISL.ESPECIFICA-DIV.AT.") == "Dívida ativa"


def test_anos_a_coletar():
    from datetime import date
    assert rc.anos_a_coletar(False, date(2026, 2, 10)) == [2025, 2026]
    assert rc.anos_a_coletar(False, date(2026, 7, 1)) == [2026]
    assert rc.anos_a_coletar(True, date(2026, 7, 1))[0] == 2013
