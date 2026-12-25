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
    resumo, destinos = viagens.processar(tmp_path / "v.zip", 2026, cad)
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
    resumo, _ = viagens.processar(tmp_path / "w.zip", 2026, {})
    assert {l["urgente"] for l in resumo} == {"Sem informação"}
    assert "Sem data de emissão" in {l["antecedencia_passagem"] for l in resumo}


def test_viagem_marcada_para_depois_da_coleta_fica_fora(tmp_path):
    from datetime import date
    montar_zip(tmp_path / "v.zip")
    resumo, _ = viagens.processar(tmp_path / "v.zip", 2026, {}, date(2026, 3, 31))
    assert sum(l["viagens"] for l in resumo) == 1   # a de abril ainda não aconteceu
