"""Testes do coletor de pessoas, sem rede: zip mínimo no layout do Portal."""

import zipfile

from coletores import pessoas

CAB_C = ["Id_SERVIDOR_PORTAL", "NOME", "CPF", "MATRICULA", "DESCRICAO_CARGO", "CLASSE_CARGO", "REFERENCIA_CARGO",
         "PADRAO_CARGO", "NIVEL_CARGO", "SIGLA_FUNCAO", "NIVEL_FUNCAO", "FUNCAO", "CODIGO_ATIVIDADE", "ATIVIDADE",
         "OPCAO_PARCIAL", "COD_UORG_LOTACAO", "UORG_LOTACAO", "COD_ORG_LOTACAO", "ORG_LOTACAO",
         "COD_ORGSUP_LOTACAO", "ORGSUP_LOTACAO", "COD_UORG_EXERCICIO", "UORG_EXERCICIO", "COD_ORG_EXERCICIO",
         "ORG_EXERCICIO", "COD_ORGSUP_EXERCICIO", "ORGSUP_EXERCICIO", "COD_TIPO_VINCULO", "TIPO_VINCULO",
         "SITUACAO_VINCULO", "DATA_INICIO_AFASTAMENTO", "DATA_TERMINO_AFASTAMENTO", "REGIME_JURIDICO",
         "JORNADA_DE_TRABALHO", "DATA_INGRESSO_CARGOFUNCAO", "DATA_NOMEACAO_CARGOFUNCAO", "DATA_INGRESSO_ORGAO",
         "DOCUMENTO_INGRESSO_SERVICOPUBLICO", "DATA_DIPLOMA_INGRESSO_SERVICOPUBLICO", "DIPLOMA_INGRESSO_CARGOFUNCAO",
         "DIPLOMA_INGRESSO_ORGAO", "DIPLOMA_INGRESSO_SERVICOPUBLICO", "UF_EXERCICIO"]
CAB_R = ["ANO", "MES", "Id_SERVIDOR_PORTAL", "CPF", "NOME"] + list(pessoas.VALORES.values())


def cad(idp, cargo, tipo, sit, regime, org_lot="40701", org_exe="40701", uorg="DIPRO", uf="DF", sigla="-1",
        nivel="-1", ingresso="01/02/2010"):
    d = {c: "" for c in CAB_C}
    d.update({"Id_SERVIDOR_PORTAL": idp, "NOME": "FULANO DE TAL", "CPF": "***.123.456-**", "DESCRICAO_CARGO": cargo,
              "TIPO_VINCULO": tipo, "SITUACAO_VINCULO": sit, "REGIME_JURIDICO": regime, "COD_ORG_LOTACAO": org_lot,
              "COD_ORG_EXERCICIO": org_exe, "UORG_EXERCICIO": uorg, "COD_UORG_EXERCICIO": "40701000000001",
              "UF_EXERCICIO": uf, "SIGLA_FUNCAO": sigla, "NIVEL_FUNCAO": nivel, "DATA_INGRESSO_ORGAO": ingresso,
              "DATA_DIPLOMA_INGRESSO_SERVICOPUBLICO": "01/02/1990"})
    return ";".join(f'"{d[c]}"' for c in CAB_C)


def montar(caminho):
    c = [";".join(f'"{x}"' for x in CAB_C),
         cad("1", "ANALISTA AMBIENTAL", "Cargo", "ATIVO PERMANENTE", "REGIME JURIDICO UNICO"),
         cad("1", "Sem informação", "Função", "ATIVO PERMANENTE", "REGIME JURIDICO UNICO", sigla="FEX", nivel="0107",
             uf="-1"),
         cad("2", "Inválido", "Outros", "CONTRATO TEMPORARIO", "CONTRATO TEMPORARIO", uorg="BRIGADA PORTO VELHO-RO",
             uf="RO", ingresso="03/11/2026"),
         cad("3", "TECNICO AMBIENTAL", "Cargo", "ATIVO EM OUTRO ORGAO", "REGIME JURIDICO UNICO", org_exe="20113"),
         cad("4", "PROFESSOR", "Cargo", "ATIVO PERMANENTE", "REGIME JURIDICO UNICO", org_lot="26405", org_exe="26405")]
    vals = lambda v: ";".join(f'"{v}"' for _ in pessoas.VALORES)
    r = [";".join(f'"{x}"' for x in CAB_R), f'"2026";"11";"1";"***";"FULANO";{vals("10.000,00")}',
         f'"2026";"11";"2";"***";"OUTRO";{vals("2.000,00")}']
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("202611_Cadastro.csv", ("\n".join(c) + "\n").encode("cp1252"))
        z.writestr("202611_Remuneracao.csv", ("\n".join(r) + "\n").encode("cp1252"))


def test_consolida_por_pessoa_classifica_e_anonimiza(tmp_path):
    montar(tmp_path / "s.zip")
    forca, unidade, folha, extra = pessoas.processar(tmp_path / "s.zip", "202611")
    assert extra["pessoas"] == 3  # o professor de outro órgão fica fora; o servidor com função conta uma vez
    cats = {s["categoria"]: s for s in extra["serie"]}
    assert set(cats) == {"Efetivo", "Temporário: brigadista", "Cedido a outro órgão"}
    assert cats["Temporário: brigadista"]["ingressos_no_mes"] == 1
    ef = next(l for l in forca if l["categoria"] == "Efetivo")
    assert ef["tipo_funcao"] == "FEX" and ef["nivel_funcao"] == "0107" and ef["uf_exercicio"] == "DF"
    assert ef["faixa_tempo_ibama"] == "4. 16 a 20 anos" and ef["faixa_tempo_servico_publico"] == "7. mais de 30 anos"
    f = next(l for l in folha if l["categoria"] == "Efetivo")
    assert f["remuneracao_basica_bruta"] == 10000.0 and "uf_exercicio" not in f  # folha sem UF
    tudo = str(forca) + str(unidade) + str(folha)
    assert "FULANO" not in tudo and "123.456" not in tudo


def test_mes_anterior_e_grupos():
    assert pessoas.mes_anterior("202601") == "202512" and pessoas.mes_anterior("202611", 3) == "202608"
    assert pessoas.grupo_cargo("Inválido") == "Sem cargo efetivo"
    assert pessoas.grupo_cargo("PROCURADOR FEDERAL") == "Procurador federal"


def linha(ref, unidade, ingresso, n):
    return {"mes_ref": ref, "uf": "", "unidade": unidade, "mes_ingresso": ingresso, "brigadistas": n}


def test_brigadistas_so_contagem_e_contratos_pelo_maior_retrato(tmp_path):
    montar(tmp_path / "s.zip")
    *_, extra = pessoas.processar(tmp_path / "s.zip", "202611")
    assert extra["brigadas"] == [linha("2026-11", "BRIGADA PORTO VELHO-RO", "2026-11", 1)]
    # o mesmo contrato em três retratos, um deles no ano seguinte: conta uma vez, no mês de início
    ls = pessoas.completar_brigadas([linha("2025-08", "BRIGADA PORTO VELHO-RO", "2025-07", 30),
                                     linha("2025-09", "BRIGADA PORTO VELHO-RO", "2025-07", 28),
                                     linha("2025-09", "PREVFOGO-HUMAITA/AM", "2025-07", 5),
                                     linha("2026-01", "BRIGADA PORTO VELHO-RO", "2025-07", 10),
                                     linha("2025-09", "BRIGADA PORTO VELHO-RO", "", 2)])
    assert {tuple(l) for l in ls} == {tuple(pessoas.COLUNAS_BRIGADAS)}  # nenhum campo pessoal
    assert {l["uf"] for l in ls} == {"RO", "AM"}
    assert pessoas.contratos_brigada(ls) == [{"mes_ingresso": "2025-07", "uf": "AM", "contratos": 5},
                                             {"mes_ingresso": "2025-07", "uf": "RO", "contratos": 30}]


def test_meses_de_brigada_ausentes():
    faltam = pessoas.meses_de_brigada_ausentes({"2013-02", "2013-04"}, "201304")
    assert faltam == ["201303", "201301"]


def test_mes_sem_brigadista_fica_registrado():
    linhas = pessoas.completar_brigadas(pessoas.linhas_brigadas([], "201703"))
    assert [(l["mes_ref"], l["brigadistas"], l["brigada"]) for l in linhas] == [("2017-03", 0, "")]
    assert pessoas.contratos_brigada(linhas) == []


def folha(categoria, grupo, pagas, valor, pessoas_=None):
    return {"mes": "202611", "categoria": categoria, "grupo_cargo": grupo, "pessoas": pessoas_ or pagas,
            "pessoas_com_pagamento": pagas, **{k: valor for k in pessoas.VALORES}}


def serie(categoria, n, valor):
    return {"mes": "202611", "categoria": categoria, "pessoas": n, "ingressos_no_mes": 0,
            "remuneracao_basica_bruta": valor}


def test_folha_nunca_mostra_menos_de_cinco_pessoas():
    linhas = [folha("Efetivo", "Analista ambiental", 100, 1000.0), folha("Efetivo", "Auxiliar administrativo", 9, 90.0),
              folha("Efetivo", "Agente administrativo", 1, 7.0),
              folha("Efetivo", "Outros cargos", 2, 20.0, pessoas_=8),   # 8 pessoas, só 2 pagas: também revela
              folha("Temporário: outros", "Sem cargo efetivo", 1, 1621.0)]
    s = [serie("Efetivo", 118, 1117.0), serie("Temporário: outros", 1, 1621.0)]
    f, s2 = pessoas.proteger_folha(linhas, s)
    assert {(l["grupo_cargo"], l["pessoas_com_pagamento"]) for l in f} == {("Analista ambiental", 100),
                                                                          (pessoas.CARGOS_REUNIDOS, 12)}
    assert sum(l["remuneracao_basica_bruta"] for l in f) == 1117.0      # o total da categoria não muda
    assert [l["remuneracao_basica_bruta"] for l in s2] == [1117.0, ""]  # a categoria pequena não sai por outra tabela
    assert [l["pessoas"] for l in s2] == [118, 1]                       # a contagem de pessoas continua
    assert pessoas.proteger_folha(f, s2) == (f, s2)                     # vale também para o que já estava publicado


def test_forca_de_trabalho_sem_nivel_da_funcao():
    base = dict.fromkeys(pessoas.COLUNAS_FORCA, "x")
    linhas = pessoas.sem_nivel_da_funcao([base | {"nivel_funcao": "0107", "pessoas": "1"},
                                          base | {"nivel_funcao": "0110", "pessoas": 2}])
    assert linhas == [base | {"nivel_funcao": "", "pessoas": 3}]


def _retrato(n):
    return {"efetivos": n, "cedidos": 9, "nas_supes": 5, "com_local": 8, "mais_30_anos": 1, "com_tempo": 8}


def test_efetivos_de_junho_usam_a_serie_e_param_na_primeira_recusa(monkeypatch):
    pedidos = []

    def falso(mes, areas):
        pedidos.append(mes)
        return (None, "HTTP 405") if mes == "202206" else (_retrato(2000 + int(mes[2:4])), "")
    monkeypatch.setattr(pessoas, "efetivos_do_mes", falso)

    def linhas_de(campos, *linhas):
        return [{"mes": "202506", **dict(zip(campos, l))} for l in linhas]
    forca = linhas_de(("categoria", "faixa_tempo_servico_publico", "pessoas"), ("Efetivo", "7. mais de 30 anos", "10"),
                      ("Efetivo", "1. até 5 anos", "20"), ("Efetivo", "Sem informação", "3"),
                      ("Cedido a outro órgão", "1. até 5 anos", "4"), ("Temporário: brigadista", "1. até 5 anos", "50"))
    unidades = linhas_de(("categoria", "uorg", "area_sigla", "pessoas"), ("Efetivo", "DITEC-PA", "Supes-PA", "10"),
                         ("Efetivo", "DIPRO", "Dipro", "20"), ("Efetivo", "NUCLEO X", "Não identificada", "3"),
                         ("Cedido a outro órgão", "X", "Dipro", "4"))
    antigos = [{"ano": "2024", **_retrato(2875)}, {"ano": "2021", "efetivos": "2497"}]   # 2021: publicado sem as colunas novas
    linhas, avisos = pessoas.completar_efetivos(antigos, forca, unidades, "202605", areas=object())
    assert pedidos == ["202306", "202206"]          # 06/2026 ainda não existe; depois da recusa, nada mais é pedido
    por_ano = {l["ano"]: l for l in linhas}
    assert sorted(por_ano) == [2021, 2023, 2024, 2025]
    assert por_ano[2025] == {"ano": 2025, "efetivos": 33, "cedidos": 4, "nas_supes": 10, "com_local": 30, "mais_30_anos": 10,
                             "com_tempo": 30}
    assert por_ano[2021]["efetivos"] == 2497 and por_ano[2021]["nas_supes"] == ""
    assert len(avisos) == 1 and "06/2022" in avisos[0]


def test_local_da_unidade_so_o_inequivoco():
    ni = "Não identificada"
    assert pessoas.local_da_unidade("SUPERINTENDENCIA DO IBAMA EM TOCANTIS", ni) == "Supes"
    assert pessoas.local_da_unidade("UNIDADE TECNICA 46", ni) == "Supes"
    assert pessoas.local_da_unidade("SUPERINTENDENCIA DE APUR. DE INFR. AMBIE", ni) == "Nacional"
    assert pessoas.local_da_unidade("COORD. DE OPERACOES DE FISCALIZACAO", ni) == "Nacional"
    assert pessoas.local_da_unidade("NUCLEO FINANCAS, ARRECADACAO E CONTRATOS", ni) == ""
