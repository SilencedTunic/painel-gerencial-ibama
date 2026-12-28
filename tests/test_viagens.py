"""Testes do coletor de viagens, sem rede: um zip mínimo no layout do Portal."""

import zipfile

from coletores import viagens

CAB_V = ("Identificador do processo de viagem;Número da Proposta (PCDP);Situação;Viagem Urgente;"
         "Justificativa Urgência Viagem;Código do órgão superior;Nome do órgão superior;Código órgão solicitante;"
         "Nome órgão solicitante;CPF viajante;Nome;Cargo;Função;Descrição Função;Período - Data de início;"
         "Período - Data de fim;Destinos;Motivo;Valor diárias;Valor passagens;Valor devolução;Valor outros gastos")
CAB_P = ("Identificador do processo de viagem;Número da Proposta (PCDP);Código do órgão superior;"
         "Nome do órgão superior;Codigo do órgão pagador;Nome do órgao pagador;Código da unidade gestora pagadora;"
         "Nome da unidade gestora pagadora;Tipo de pagamento;Valor")
CAB_T = ("Identificador do processo de viagem ;Número da Proposta (PCDP);Sequência Trecho;Origem - Data;"
         "Origem - País;Origem - UF;Origem - Cidade;Destino - Data;Destino - País;Destino - UF;Destino - Cidade;"
         "Meio de transporte;Número Diárias;Missao?")
CAB_A = ("Identificador do processo de viagem;Número da Proposta (PCDP);Meio de transporte;País - Origem ida;"
         "UF - Origem ida;Cidade - Origem ida;País - Destino ida;UF - Destino ida;Cidade - Destino ida;"
         "País - Origem volta;UF - Origem volta;Cidade - Origem volta;Pais - Destino volta;UF - Destino volta;"
         "Cidade - Destino volta;Valor da passagem;Taxa de serviço;Data da emissão/compra;Hora da emissão/compra")


def linha(*campos):
    return ";".join(f'"{c}"' for c in campos)


def montar_zip(caminho):
    v = [CAB_V,
         linha("1", "a", "Realizada", "SIM", "x", "44000", "MMA", "20701", "Ibama", "***.111.222-**", "FULANO",
               "ANALISTA AMBIENTAL", "-1", "-1", "10/03/2026", "12/03/2026", "Porto Velho/RO", "motivo",
               "1.000,50", "2.000,00", "100,00", "0,00"),
         linha("2", "b", "Realizada", "NÃO", "", "44000", "MMA", "44207", "ICMBio", "***", "OUTRO", "X", "", "",
               "10/03/2026", "11/03/2026", "", "", "500,00", "0,00", "0,00", "0,00"),
         linha("3", "c", "Realizada", "NÃO", "", "44000", "MMA", "20701", "Ibama", "***", "SIGILO",
               "Informações protegidas por sigilo", "", "", "05/04/2026", "06/04/2026", "", "", "10,00", "0,00",
               "0,00", "0,00")]
    p = [CAB_P, linha("1", "a", "44000", "MMA", "20701", "Ibama", "193121", "SUPES RO", "DIÁRIAS", "1.000,50"),
         linha("1", "a", "44000", "MMA", "20701", "Ibama", "193099", "SEDE", "PASSAGEM", "50,00"),
         linha("3", "c", "44000", "MMA", "-11", "Sigilo", "-11", "Sigilo", "DIÁRIAS", "10,00")]
    t = [CAB_T, linha("1", "a", "1", "10/03/2026", "Brasil", "DF", "Brasília", "10/03/2026", "Brasil", "Rondônia",
                      "Porto Velho", "Aéreo", "2,50", "Não"),
         linha("1", "a", "2", "12/03/2026", "Brasil", "RO", "Porto Velho", "12/03/2026", "Brasil",
               "Distrito Federal", "Brasília", "Aéreo", "0,00", "Não")]
    a = [CAB_A, linha("1", "a", "Aéreo", "Brasil", "DF", "Brasília", "Brasil", "RO", "Porto Velho", "", "", "",
                      "", "", "", "2.000,00", "0,00", "02/03/2026", "10:00")]
    with zipfile.ZipFile(caminho, "w") as z:
        for nome, linhas in (("2026_Viagem.csv", v), ("2026_Pagamento.csv", p), ("2026_Trecho.csv", t),
                             ("2026_Passagem.csv", a)):
            z.writestr(nome, ("\n".join(linhas) + "\n").encode("cp1252"))


def test_recorte_agregacao_e_anonimizacao(tmp_path):
    montar_zip(tmp_path / "v.zip")
    cad = {"193121": {"nome_uasg": "Superintendência RO", "uf": "RO"}}
    resumo, destinos, *_ = viagens.processar(tmp_path / "v.zip", 2026, cad)
    assert sum(l["viagens"] for l in resumo) == 2  # a do ICMBio fica de fora
    l = next(x for x in resumo if x["codigo_ug"] == "193121")
    assert l["uf_unidade"] == "RO" and l["urgente"] == "Sim" and l["grupo_cargo"] == "Analista ambiental"
    assert l["antecedencia_passagem"] == "2. 6 a 10 dias" and l["qtde_diarias"] == 2.5
    assert l["valor_total"] == 2900.5  # diárias + passagens + outros - devolução
    s = next(x for x in resumo if x["codigo_ug"] == "-11")
    assert s["nome_ug"] == "Informação protegida por sigilo" and s["grupo_cargo"] == "Protegido por sigilo"
    assert all("FULANO" not in str(v) and "111.222" not in str(v) for x in resumo for v in x.values())
    assert [(d["cidade"], d["viagens"]) for d in destinos] == [("Porto Velho", 1)]  # a volta não conta


def test_faixas_e_numeros():
    assert viagens.cargo_legivel("AUXILIAR DE SERVIçOS GERAIS") == "Auxiliar de serviços gerais"   # grafia da origem
    assert viagens.faixa_antecedencia(None) == "Sem passagem"
    assert viagens.faixa_antecedencia(10) == "2. 6 a 10 dias"
    assert viagens.faixa_antecedencia(45) == "5. mais de 30 dias"
    assert viagens.numero("1.749,88") == 1749.88 and viagens.numero("") == 0.0


def test_ano_sem_marcacao_de_urgencia_nem_data_de_emissao(tmp_path):
    montar_zip(tmp_path / "v.zip")
    import zipfile as zf
    with zf.ZipFile(tmp_path / "v.zip") as z:
        arquivos = {n: z.read(n).decode("cp1252") for n in z.namelist()}
    arquivos["2026_Viagem.csv"] = arquivos["2026_Viagem.csv"].replace('"SIM"', '"NÃO"')
    arquivos["2026_Passagem.csv"] = arquivos["2026_Passagem.csv"].replace('"02/03/2026"', '""')
    with zf.ZipFile(tmp_path / "w.zip", "w") as z:
        for n, t in arquivos.items():
            z.writestr(n, t.encode("cp1252"))
    resumo, *_ = viagens.processar(tmp_path / "w.zip", 2026, {})
    assert {l["urgente"] for l in resumo} == {"Sem informação"}
    assert "Sem data de emissão" in {l["antecedencia_passagem"] for l in resumo}


def test_viagem_marcada_para_depois_da_coleta_fica_fora(tmp_path):
    from datetime import date
    montar_zip(tmp_path / "v.zip")
    resumo, *_ = viagens.processar(tmp_path / "v.zip", 2026, {}, date(2026, 3, 31))
    assert sum(l["viagens"] for l in resumo) == 1   # a de abril ainda não aconteceu


def zip_de_pessoas(caminho, viagens_, trechos=()):
    """viagens_: (id, nome, cpf, cargo, função, situação, urgente, início, fim, diárias)."""
    v = [CAB_V] + [linha(i, "PCDP-" + i, sit, urg, "justificativa secreta", "44000", "MMA", "20701", "Ibama", cpf, nome, cargo,
                         fun, fun, ini, fim, "", "motivo secreto", val, "0,00", "0,00", "0,00")
                   for i, nome, cpf, cargo, fun, sit, urg, ini, fim, val in viagens_]
    p = [CAB_P] + [linha(x[0], "a", "44000", "MMA", "20701", "Ibama", "193121", "SUPES RO", "DIÁRIAS", x[-1]) for x in viagens_]
    t = [CAB_T] + [linha(i, "a", str(n), "10/03/2026", "Brasil", "DF", "Brasília", "10/03/2026", pais, uf, cid, "Aéreo", "1", "Não")
                   for i, n, pais, uf, cid in trechos]
    with zipfile.ZipFile(caminho, "w") as z:
        for nome, linhas in (("2026_Viagem.csv", v), ("2026_Pagamento.csv", p), ("2026_Trecho.csv", t),
                             ("2026_Passagem.csv", [CAB_A])):
            z.writestr(nome, ("\n".join(linhas) + "\n").encode("cp1252"))


ANA = ("ANA D'AVILA DOS SANTOS", "***.111.222-**", "TECNICO AMBIENTAL")
CASO = [
    ("1", *ANA, "-1", "Realizada", "SIM", "10/03/2026", "12/03/2026", "300,00"),
    ("2", *ANA, "FEX-0105", "Realizada", "NÃO", "12/03/2026", "14/03/2026", "300,00"),   # 12/03 é comum às duas
    ("3", *ANA, "FEX-0105", "Não realizada", "NÃO", "20/03/2026", "22/03/2026", "50,00"),
    ("4", "ANA D'AVILA DOS SANTOS", "***.999.888-**", "", "-1", "Realizada", "NÃO", "01/03/2026", "01/03/2026", "10,00"),
    ("5", "Informações protegidas por sigilo", "ID123456789", "Informações protegidas por sigilo", "-11", "Realizada", "NÃO",
     "05/03/2026", "06/03/2026", "70,00"),
    ("6", "Informações protegidas por sigilo", "ID987654321", "Informações protegidas por sigilo", "-11", "Realizada", "NÃO",
     "05/03/2026", "06/03/2026", "30,00"),
]
TRECHOS = [("1", 1, "Brasil", "Rondônia", "Porto Velho"), ("1", 2, "Brasil", "Distrito Federal", "Brasília"),
           ("2", 1, "Peru", "", "Lima"), ("3", 1, "Brasil", "AC", "Rio Branco")]


def test_viajantes_dias_homonimos_e_sigilo(tmp_path):
    zip_de_pessoas(tmp_path / "v.zip", CASO, TRECHOS)
    resumo, _, pessoas, meses, destinos = viagens.processar(tmp_path / "v.zip", 2026, {})
    ana = viagens.chave_pessoa(ANA[0], ANA[1])
    a = next(l for l in meses if l["chave"] == ana)
    assert (a["viagens"], a["realizadas"], a["urgentes"], a["com_urgencia"]) == (3, 2, 1, 3)
    assert a["dias_fora"] == 5                      # 10 a 14/03, com o dia 12 uma vez só; a não realizada não conta
    assert a["valor_total"] == 650.0                # o que a não realizada custou entra
    s = [l for l in meses if l["chave"] == "sigilo"]
    assert len(s) == 1 and s[0]["viagens"] == 2 and s[0]["dias_fora"] == 4 and s[0]["valor_total"] == 100.0
    por_chave = {p["chave"]: p for p in pessoas}
    assert por_chave["sigilo"]["na_lista"] == "Não" and por_chave["sigilo"]["nome"] == "Protegido por sigilo"
    assert por_chave[ana]["nome"] == "Ana D'Avila dos Santos" and por_chave[ana]["cargo"] == "Técnico ambiental"
    assert por_chave[ana]["funcao"] == "FEX-0105"   # a da viagem mais recente
    outra = por_chave[viagens.chave_pessoa(ANA[0], "***.999.888-**")]
    assert outra["cargo"] == outra["grupo_cargo"] == "Sem cargo efetivo"
    assert sum(l["viagens"] for l in meses) == sum(l["viagens"] for l in resumo) == 6
    assert round(sum(l["valor_total"] for l in meses), 2) == round(sum(l["valor_total"] for l in resumo), 2)
    assert {(d["destino"], d["viagens"]) for d in destinos} == {("Porto Velho/RO", 1), ("Lima (Peru)", 1)}
    nomes = sorted(p["nome"] for p in viagens.separar_homonimos(viagens.separar_homonimos(pessoas)))
    assert nomes == ["Ana D'Avila dos Santos (1)", "Ana D'Avila dos Santos (2)", "Protegido por sigilo"]


def test_viajantes_sem_cpf_motivo_numero_nem_data(tmp_path):
    zip_de_pessoas(tmp_path / "v.zip", CASO, TRECHOS)
    tabelas = viagens.processar(tmp_path / "v.zip", 2026, {})[2:]
    colunas = {c for t in tabelas for l in t for c in l}
    assert colunas == set(viagens.COLUNAS_VIAJANTES + viagens.COLUNAS_VIAJANTES_MES + viagens.COLUNAS_VIAJANTES_DESTINOS)
    texto = str(tabelas)
    for proibido in ("111.222", "111222", "***", "ID123", "secret", "PCDP", "/2026", "2026-"):
        assert proibido not in texto, proibido


def test_viagem_em_curso_so_conta_os_dias_que_passaram(tmp_path):
    from datetime import date
    zip_de_pessoas(tmp_path / "v.zip", CASO[:1])
    meses = viagens.processar(tmp_path / "v.zip", 2026, {}, date(2026, 3, 11))[3]
    assert meses[0]["dias_fora"] == 2


def test_coletar_mantem_os_anos_nao_recoletados(tmp_path, monkeypatch):
    from datetime import date
    from coletores.comum import gravar_csv
    zip_de_pessoas(tmp_path / "v.zip", CASO, TRECHOS)
    antigo = {"chave": "abc", "nome": "Bia Lima", "cargo": "x", "grupo_cargo": "x", "funcao": "x", "na_lista": "Sim"}
    gravar_csv(tmp_path / viagens.ARQ_VIAJANTES, [antigo, antigo | {"chave": "orfa"}], viagens.COLUNAS_VIAJANTES)
    zero = dict.fromkeys(viagens.COLUNAS_VIAJANTES_MES, 0)
    gravar_csv(tmp_path / viagens.ARQ_VIAJANTES_MES, [zero | {"ano": 2025, "mes": 1, "chave": "abc"},
                                                     zero | {"ano": 2026, "mes": 1, "chave": "orfa"}], viagens.COLUNAS_VIAJANTES_MES)
    monkeypatch.setattr(viagens, "hoje", lambda: date(2026, 12, 28))

    def baixar(ano, pasta):
        import shutil
        shutil.copy(tmp_path / "v.zip", pasta / "c.zip")
        return pasta / "c.zip", "2026-12-20"
    monkeypatch.setattr(viagens, "baixar", baixar)
    saidas = {s.arquivo: s for s in viagens.coletar({"dir_dados": str(tmp_path), "uasgs": []})}
    chaves = {l["chave"] for l in saidas[viagens.ARQ_VIAJANTES].linhas}
    assert "abc" in chaves and "orfa" not in chaves and "sigilo" in chaves   # quem não viaja em ano nenhum sai
    assert {str(l["ano"]) for l in saidas[viagens.ARQ_VIAJANTES_MES].linhas} == {"2025", "2026"}
