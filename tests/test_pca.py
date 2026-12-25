"""Testes do PCA pelo PNCP, sem rede."""

from datetime import date

import pytest

from coletores import contratos, pca
from coletores.comum import ErroFonte

CAB = ("Unidade Responsável;UASG;Id do item no PCA;Categoria do Item;Identificador da Futura Contratação;"
       "Nome da Futura Contratação;Catálogo Utilizado;Classificação do Catálogo;"
       "Código da Classificação Superior (Classe/Grupo);Nome da Classificação Superior (Classe/Grupo);"
       "Código do PDM do Item;Nome do PDM do Item;Código do Item;Descrição do Item;Unidade de Fornecimento;"
       "Quantidade Estimada;Valor Unitário Estimado (R$);Valor Total Estimado (R$);"
       "Valor orçamentário estimado para o exercício (R$);Data Desejada")


def linha(item, descricao, valor="1.000,5000"):
    return (f"NOME DA ORIGEM;193099;{item};Material;193099-1/2026;Peças;Catálogo;Material;10;PEÇAS;1;PEÇA;5;{descricao};UN;"
            f"2,0000;500,2500;{valor};0,0000;30/09/2026")


# aspas soltas (polegadas) não podem juntar linhas
TEXTO = "\ufeff" + "\n".join([CAB, linha(1, 'TUBO 2"'), linha(2, "LUVA"), linha(3, '"IN VITRO"')]) + "\n"


def test_aspas_nao_juntam_linhas():
    itens = pca.ler_itens(TEXTO)
    assert [x["Id do item no PCA"] for x in itens] == ["1", "2", "3"] and itens[0]["Descrição do Item"] == 'TUBO 2"'
    with pytest.raises(ErroFonte):
        pca.ler_itens(TEXTO + "linha;quebrada\n")
    with pytest.raises(ErroFonte):
        pca.ler_itens("<html>fora do ar</html>")


def test_transforma_com_nome_e_uf_do_cadastro():
    l = pca.transformar(pca.ler_itens(TEXTO)[0], "03659166001931", 2026, "2026-12-17",
                        {"193099": {"nome_uasg": "IBAMA SEDE", "uf": "DF"}})
    assert set(l) == set(pca.COLUNAS)
    assert (l["nome_uasg"], l["uf"], l["valor_total"], l["quantidade"]) == ("IBAMA SEDE", "DF", 1000.5, 2.0)
    assert l["data_prevista_formalizacao"] == "2026-09-30" and l["chave"] == "03659166001931-2026-193099-1"


def test_so_vale_se_fechar_com_o_resumo_do_pncp():
    itens = pca.ler_itens(TEXTO)
    pca.conferir(itens, {"quantidade": 3, "valorTotal": 3001.5}, "x")
    for resumo in ({"quantidade": 4, "valorTotal": 3001.5}, {"quantidade": 3, "valorTotal": 9000}):
        with pytest.raises(ErroFonte, match="no resumo do PNCP"):
            pca.conferir(itens, resumo, "x")


def test_anos(monkeypatch):
    monkeypatch.setattr(pca, "hoje", lambda: date(2026, 12, 25))
    assert pca.anos_a_coletar(set()) == [2023, 2024, 2025, 2026, 2027, 2028]
    assert pca.anos_a_coletar({2023, 2024, 2025, 2026}) == [2026, 2027, 2028]
    monkeypatch.setattr(pca, "hoje", lambda: date(2027, 1, 5))   # o plano de 2026 ainda muda em dezembro
    assert pca.anos_a_coletar({2023, 2024, 2025, 2026}) == [2026, 2027, 2028, 2029]


def test_coleta_descarta_a_fonte_antiga(monkeypatch, tmp_path):
    from coletores.comum import gravar_csv
    antiga = {**dict.fromkeys(pca.COLUNAS, ""), "ano_pca": 2025, "chave": "abcdef0123456789"}
    guardada = {**antiga, "chave": "03659166001931-2025-193099-7"}
    gravar_csv(tmp_path / pca.ARQUIVO, [antiga, guardada], pca.COLUNAS)
    monkeypatch.setattr(pca, "hoje", lambda: date(2026, 12, 25))
    monkeypatch.setattr(pca, "plano", lambda cnpj, ano, uasgs: [
        {**antiga, "ano_pca": ano, "chave": f"{cnpj}-{ano}-1-1"}] if ano == 2026 else [])
    contexto = {"cnpjs": [{"cnpj": "03659166001931"}], "dir_dados": tmp_path}
    linhas = pca.coletar(contexto)[0].linhas
    assert [l["chave"] for l in linhas] == ["03659166001931-2025-193099-7", "03659166001931-2026-1-1"]
    monkeypatch.setattr(pca, "plano", lambda cnpj, ano, uasgs: [])
    with pytest.raises(ErroFonte):
        pca.coletar(contexto)


def test_contrato_por_prazo_indeterminado_entra():
    c = {"dataVigenciaFinal": "2099-12-31T00:00:00", "valorGlobal": 10}
    assert contratos.VIGENCIA_MAXIMA > "2099-12-31" and contratos.transformar(c, {}, date(2026, 12, 25))
