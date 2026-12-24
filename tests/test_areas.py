"""Testes da dedução de área (unidade de 1º nível do Siorg), com uma estrutura mínima."""

from coletores.areas import (ANTIGA_ICMBIO, NAO_IDENTIFICADA, SEDE, UFS, Areas, carregar_brigadas, e_brigada,
                             municipio_da_brigada, norm, uf_do_nome)


def unidade(codigo, sigla, nome, nivel, sigla1, nome1):
    return {"codigo": codigo, "sigla": sigla, "nome": nome, "nivel": nivel, "sigla_nivel1": sigla1,
            "nome_nivel1": nome1}


SIORG = [
    unidade("1812", "IBAMA", "Instituto Brasileiro do Meio Ambiente", "0", "IBAMA", "Ibama"),
    unidade("10", "Dilic", "Diretoria de Licenciamento Ambiental", "1", "Dilic", "Diretoria de Licenciamento"),
    unidade("11", "Copeg", "Coordenação de Licenciamento Ambiental de Produção de Petróleo e Gás", "3", "Dilic",
            "Diretoria de Licenciamento"),
    unidade("20", "Dipro", "Diretoria de Proteção Ambiental", "1", "Dipro", "Diretoria de Proteção"),
    unidade("21", "Prevfogo", "Centro Nacional de Prevenção e Combate aos Incêndios Florestais", "2", "Dipro",
            "Diretoria de Proteção"),
    unidade("30", "Supes-PA", "Superintendência no estado do Pará", "1", "Supes-PA", "Superintendência no Pará"),
    unidade("31", "Dipam-PA", "Divisão de Proteção Ambiental", "2", "Supes-PA", "Superintendência no Pará"),
    unidade("40", "Supes-MS", "Superintendência no estado de Mato Grosso do Sul", "1", "Supes-MS", "Supes MS"),
    unidade("41", "Dipam-MS", "Divisão de Proteção Ambiental", "2", "Supes-MS", "Supes MS"),
    unidade("50", "Supes-MT", "Superintendência no estado de Mato Grosso", "1", "Supes-MT", "Supes MT"),
]


def test_uorg_por_regra():
    a = Areas(SIORG, correcoes={"GABINETE DA PRESIDENCIA": "Gabin"})
    assert a.de_uorg("BRIGADA PORTO VELHO-RO") == ("Dipro", "brigada")
    assert a.de_uorg("DIVISAO DE PROTECAO AMBIENTAL-PA") == ("Supes-PA", "UF no nome")
    assert a.de_uorg("SUP. DO IBAMA NO MATO GROSSO DO SUL") == ("Supes-MS", "UF no nome")
    assert a.de_uorg("SUP. DO IBAMA NO MATO GROSSO") == ("Supes-MT", "UF no nome")
    assert a.de_uorg("COOR. DE LIC. AMB. DE PROD. DE PETR E GA") == ("Dilic", "prefixo")
    assert a.de_uorg("Gabinete da Presidência") == ("Gabin", "correção manual")
    # nome igual em duas Superintendências e sem UF: não chuta
    assert a.de_uorg("DIVISAO DE PROTECAO AMBIENTAL")[0] == NAO_IDENTIFICADA
    assert a.de_uorg("Sigiloso") == (NAO_IDENTIFICADA, "sem unidade")
    assert a.de_uorg("CETAS EM BRASILIA-DF")[0] == NAO_IDENTIFICADA  # não há Supes-DF


def test_uf_do_nome():
    assert uf_do_nome("BRIGADA-QUIXERAMOBIM-CE") == "CE"
    assert uf_do_nome("SUP. DO IBAMA EM SANTA CATARINA") == "SC"
    assert uf_do_nome("COORD. DE LIC. AMB. DE TRANSPORTES") == ""


def test_uasg():
    a = Areas(SIORG, correcoes={})
    assert a.de_uasg({"codigo_uasg": "193099", "tipo_unidade": "Sede e unidades centrais", "uf": "DF"}) == SEDE
    assert a.de_uasg({"codigo_uasg": "193114", "tipo_unidade": "Superintendência", "uf": "PA",
                      "codigo_siorg": "1812"}) == "Supes-PA"  # código Siorg do cadastro aponta o Ibama inteiro
    assert a.de_uasg({"codigo_uasg": "1", "tipo_unidade": "Superintendência", "uf": "MS",
                      "codigo_siorg": "00041"}) == "Supes-MS"  # zeros à esquerda
    assert a.de_uasg({"codigo_uasg": "2", "tipo_unidade": "Unidade de conservação (antiga, hoje no ICMBio)",
                      "uf": "MT"}) == ANTIGA_ICMBIO
    assert a.de_uasg({"codigo_uasg": "3", "tipo_unidade": "Centro especializado", "uf": "DF"}) == SEDE


def test_brigadas_pelos_varios_nomes():
    for nome in ("BRIGADA PORTO VELHO-RO", "PREVFOGO-HUMAITA/AM", "PREVFOG-BRIG MUN CAMPO NOVO PARECIS/MT",
                 "PREFO-BRIG PORTO VELHO PRONTO EMPREGO/RO", "prevfogo-brigada municipal jurema"):
        assert e_brigada(nome), nome
    assert not e_brigada("DIVISAO DE PROTECAO AMBIENTAL-PA")
    assert municipio_da_brigada("BRIGADA PORTO VELHO-RO") == "Porto Velho"
    assert municipio_da_brigada("PREVFOGO-MUNICÍPIO DE PORTO MURTINHO/MS") == "Porto Murtinho"
    assert municipio_da_brigada("PREVFOGO MUNICÍPIO DE PAU D'ARCO") == "Pau D Arco"
    assert municipio_da_brigada("BRIGADA SAO FELIX DO ARAGUAIA-MT") == "Sao Felix do Araguaia"


def test_config_das_brigadas():
    brigadas = carregar_brigadas()
    assert brigadas and all(uf in UFS or uf == "" for uf, _ in brigadas.values())
    # grafias diferentes, a mesma brigada
    assert brigadas[norm("PREVFOGO-CARCERES/MT")] == ("MT", "Cáceres")
    assert brigadas[norm("PREVFOGO-RIO DE JANEIRO")] == ("RJ", "Rio de Janeiro")
