from coletores.textos import frase, legivel, orgao, receita


def test_acao_ganha_acento_e_perde_a_caixa_alta():
    assert legivel("PREVENCAO E CONTROLE DE INCENDIOS FLORESTAIS NAS AREAS FEDERAIS PRIORITARIAS") == \
        "Prevenção e controle de incêndios florestais nas áreas federais prioritárias"
    assert legivel("BENEFICIO ESPECIAL - LEI N. 12.618, DE 2012") == "Benefício especial - Lei nº 12.618, de 2012"
    assert legivel("CONTROLE E FISCALIZACAO AMBIENTAL") == "Controle e fiscalização ambiental"
    assert legivel("UNIVERSIDADE ABERTA E A DISTANCIA") == "Universidade aberta e a distância"


def test_texto_ja_legivel_nao_muda():
    for t in ("Prevenção e controle", "", "Receitas Correntes - a classificar"):
        assert legivel(t) == receita(t) == t
    for t in ("CONTROLE E FISCALIZACAO AMBIENTAL", "SERVICOS ADMINISTRATIVOS"):
        assert legivel(legivel(t)) == legivel(t)


def test_receita_por_extenso_sem_a_parcela():
    for t in ("TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL", "TX.CONTROLE E FISC.AMBIENTAL-DÍV.AT.-MUL.JUR",
              "TAXA DE CONTROLE E FISCALIZACAO AMBIENTAL"):
        assert receita(t) == "Taxa de controle e fiscalização ambiental"
    assert receita("SERV.ADMIN.E COMERCIAIS GERAIS-PRINC.-INTRA").endswith("(entre órgãos)")
    assert receita("ALUGUEIS E ARRENDAMENTOS-PRINCIPAL") == "Aluguéis e arrendamentos"


def test_orgao_emissor():
    assert orgao("INSTITUTO DE MEIO AMBIENTE DO ACRE") == "Instituto de Meio Ambiente do Acre"
    assert orgao("SECRETARIA DE ESTADO DE MEIO AMBIENTE DO AMAPÁ / AP") == "Secretaria de Estado de Meio Ambiente do Amapá/AP"
    assert orgao("Ief - Urfbio Triângulo") == "IEF - URFBio Triângulo"
    assert orgao("Superintendência Estadual de Meio Ambiente - Semace/Ce").endswith("Semace/CE")
    assert orgao("Companhia Ambiental do Estado de São Paulo") == "Companhia Ambiental do Estado de São Paulo"


def test_frase():
    assert frase("Acesso Parcialmente Concedido") == "Acesso parcialmente concedido"


def test_para_preposicao_nao_vira_o_estado():
    assert legivel("Educação ambiental pará grupos") == "Educação ambiental para grupos"
    assert legivel("EDUCACAO AMBIENTAL PARA GRUPOS") == "Educação ambiental para grupos"
    assert orgao("SECRETARIA DE MEIO AMBIENTE DO PARA") == "Secretaria de Meio Ambiente do Pará"
    assert orgao("INSTITUTO PARA A CONSERVACAO") == "Instituto para a Conservação"
