"""Contrato entre as tabelas publicadas e o relatório: o que derrubaria a atualização do Power BI é barrado antes."""

import csv
import shutil

import pytest

import contrato
from coletores.comum import Saida, gravar_csv
from validacao import validar

EXEMPLO = {"int": "202611", "num": "1.5", "data": "2026-12-25", "dh": "2026-12-25T05:17:00-03:00", "bool": "True",
           "txt": "x"}


def linha_valida(tabela) -> dict:
    l = {}
    for s in tabela.colunas:
        c, _, tipo = s.partition(":")
        l[c] = EXEMPLO[tipo or "txt"]
        if any(f"Text.Start([{c}], 4)), " in e for _, _, e in tabela.derivadas):
            l[c] = "2026-11"
    return l


@pytest.fixture()
def pasta(tmp_path):
    """Uma pasta de dados mínima com todos os arquivos que o relatório lê."""
    for t in contrato.TABELAS:
        if t.arquivo:
            l = linha_valida(t)
            if t.arquivo == contrato.ARQ_AREAS:
                l |= {"nivel": "1", "sigla": "Dipro"}
            gravar_csv(tmp_path / "novo" / t.arquivo, [l], list(l))
    return tmp_path / "novo"


def alterar(caminho, muda):
    with caminho.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    linhas = muda(linhas)
    gravar_csv(caminho, linhas, list(linhas[0]))


def test_pasta_completa_passa(pasta):
    assert contrato.conferir_pasta(pasta) == ([], [])


@pytest.mark.parametrize("arquivo, muda, trecho", [
    ("contratos/contratos_vigentes.csv", lambda ls: [{k: v for k, v in l.items() if k != "objeto"} for l in ls],
     "colunas que não vieram: ['objeto']"),
    ("cadastro/uasgs.csv", lambda ls: ls + [ls[0] | {"codigo_uasg": "X "}], "chave repetida"),
    ("cadastro/uasgs.csv", lambda ls: ls + [ls[0] | {"codigo_uasg": ""}], "chave vazia"),
    ("siorg/unidades.csv", lambda ls: ls + [ls[0] | {"sigla": "DIPRO"}], "chave repetida: DIPRO"),
    ("siorg/unidades.csv", lambda ls: [l | {"nivel": "2"} for l in ls], "nenhuma unidade de 1º nível"),
    ("viagens/viagens_resumo.csv", lambda ls: [l | {"valor_total": "1.749,88"} for l in ls], "valor_total (num)"),
    ("contratos/contratos_vigentes.csv", lambda ls: [l | {"vigencia_fim": "31/12/2026"} for l in ls], "vigencia_fim (data)"),
    ("atividade_fim/focos_calor.csv", lambda ls: [l | {"mes_ref": "2026-13"} for l in ls], "AAAA-MM"),
    ("_status.csv", lambda ls: [l | {"ultima_tentativa": "2026-12-25 05:17"} for l in ls], "ultima_tentativa (dh)"),
])
def test_quebras_sao_barradas(pasta, arquivo, muda, trecho):
    alterar(pasta / arquivo, muda)
    problemas, _ = contrato.conferir_pasta(pasta)
    assert len(problemas) == 1 and problemas[0].startswith(arquivo) and trecho in problemas[0], problemas


def test_arquivo_ausente_ou_sumido(pasta, tmp_path):
    shutil.copytree(pasta, tmp_path / "anterior")
    gravar_csv(tmp_path / "anterior" / "historico/retrato.csv", [{"a": 1}], ["a"])
    (pasta / "pca/pca_itens.csv").unlink()
    assert contrato.conferir_pasta(pasta, tmp_path / "anterior") == ([
        "pca/pca_itens.csv: arquivo ausente", "historico/retrato.csv: estava publicado e sumiu",
        "pca/pca_itens.csv: estava publicado e sumiu"], [])
    # tabela nova no relatório, que ainda não existia no ar: avisa, mas não trava a publicação
    (tmp_path / "anterior/pca/pca_itens.csv").unlink()
    (tmp_path / "anterior/historico/retrato.csv").unlink()
    assert contrato.conferir_pasta(pasta, tmp_path / "anterior") == ([], ["pca/pca_itens.csv: arquivo ausente"])


def test_validacao_recusa_tabela_fora_do_contrato(tmp_path):
    t = next(t for t in contrato.TABELAS if t.nome == "Focos")
    boa = linha_valida(t)
    assert validar(Saida(t.arquivo, [boa], list(boa)), tmp_path)[0]
    ok, motivo = validar(Saida(t.arquivo, [boa | {"focos": "muitos"}], list(boa)), tmp_path)
    assert not ok and "quebraria o relatório" in motivo
