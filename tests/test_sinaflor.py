"""Testes do Sinaflor, sem rede: emissor Ibama, UF e área da Superintendência emissora."""

from coletores import sinaflor as sf
from coletores.areas import Areas


def test_emissor_ibama():
    assert sf.eh_ibama("Superintendência do Ibama no Estado do Pará - PA")
    assert sf.eh_ibama("Instituto Brasileiro do Meio Ambiente e dos Recursos Naturais Renováveis")
    assert not sf.eh_ibama("Companhia Ambiental do Estado de São Paulo")
    assert not sf.eh_ibama("Fundação Ibamaxx")


def test_preparar_marca_ibama_e_area():
    areas = Areas([{"codigo": "1", "nome": "Superintendência no MS", "sigla_nivel1": "Supes-MS",
                    "nome_nivel1": "Superintendência no MS", "nivel": "1"}])
    linhas = sf.preparar([
        {"ano": 2025, "mes": 3, "uf": "ms", "orgao_emissor": "Superintendência do Ibama no Estado do Mato Grosso "
         "do Sul - ", "tipo_atividade": "ASV", "situacao": "Autorização Emitida", "bioma": None,
         "em_terra_indigena": "Não", "em_uc_federal": None, "em_uc_estadual": "Sim", "n": 2, "area_ha": 10.456,
         "alerta": "N"},
        {"ano": 2025, "mes": 3, "uf": "SP", "orgao_emissor": "Companhia Ambiental do Estado de São Paulo",
         "tipo_atividade": "ASV", "situacao": "Autorização Emitida", "bioma": "Mata Atlântica",
         "em_terra_indigena": None, "em_uc_federal": None, "em_uc_estadual": None, "n": 5, "area_ha": None,
         "alerta": "S"},
    ], areas)
    ibama, sp = linhas
    assert ibama["emissor_ibama"] == "Sim" and ibama["uf_emissor_ibama"] == "MS" and ibama["area_sigla"] == "Supes-MS"
    assert ibama["mes_ref"] == "2025-03" and ibama["uf"] == "MS" and ibama["area_ha"] == 10.46
    assert ibama["bioma"] == sf.SEM_INFORMACAO and ibama["autorizacoes"] == 2
    assert sp["emissor_ibama"] == "Não" and sp["area_sigla"] == "" and sp["area_ha"] == 0
    assert ibama["alerta_qualidade"] == "" and sp["alerta_qualidade"] == sf.ALERTA_AREA
    assert "alerta" not in ibama


def test_regra_do_alerta_separa_manejo():
    assert f"> {sf.LIMITE_AREA_MANEJO_HA}" in sf.EXPR_ALERTA and f"> {sf.LIMITE_AREA_HA}" in sf.EXPR_ALERTA
    assert sf.GRUPOS[-1] == ("alerta", sf.EXPR_ALERTA)


def test_colunas_da_saida_batem_com_as_linhas():
    linha = sf.preparar([{"ano": 2025, "mes": 1, "uf": "PA", "orgao_emissor": "X", "n": 1, "area_ha": 1,
                          "alerta": "N"}], None)[0]
    assert set(sf.COLUNAS) == set(linha)
