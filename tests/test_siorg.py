"""Testes do coletor do Siorg, sem rede."""

import pytest

from coletores import siorg
from coletores.comum import ErroFonte

U = "https://estruturaorganizacional.dados.gov.br/id/unidade-organizacional/"


def bruta(cod, pai, sigla, cat="8"):
    return {"codigoUnidade": U + cod, "codigoUnidadePai": U + pai, "sigla": sigla, "nome": f"Unidade {sigla}",
            "codigoTipoUnidade": ".../tipo-unidade/unidade-administrativa",
            "codigoCategoriaUnidade": f".../categoria-unidade/{cat}", "endereco": [{"uf": "DF"}]}


ARVORE = [bruta("1812", "1927", "IBAMA"), bruta("10", "1812", "Dilic"), bruta("11", "10", "CGTef"),
          bruta("12", "11", "Cotef"), bruta("50", "1927", "OUTRO")]  # 50 é do MMA, fora do Ibama


def test_arvore_nivel_caminho_e_recorte():
    linhas = {l["codigo"]: l for l in siorg.montar(ARVORE, {"8": "Específico Singular"})}
    assert "50" not in linhas  # só o Ibama e subordinadas
    assert linhas["12"]["nivel"] == 3 and linhas["12"]["caminho"] == "IBAMA > Dilic > CGTef > Cotef"
    assert linhas["12"]["sigla_nivel1"] == "Dilic" and linhas["12"]["categoria"] == "Específico Singular"
    assert linhas["1812"]["codigo_pai"] == ""


def test_sem_a_raiz_falha():
    with pytest.raises(ErroFonte):
        siorg.montar(ARVORE[1:], {})


def test_alteracoes_detectadas():
    antes = siorg.montar(ARVORE, {})
    depois_brutas = [bruta("1812", "1927", "IBAMA"), bruta("10", "1812", "Dilic"),
                     bruta("11", "1812", "CGTef"), bruta("13", "10", "Nova")]
    depois_brutas[1]["nome"] = "Diretoria renomeada"
    alt = siorg.alteracoes(antes, siorg.montar(depois_brutas, {}), "2026-12-22")
    tipos = {(a["codigo"], a["alteracao"]) for a in alt}
    assert tipos == {("13", "criada"), ("12", "extinta"), ("10", "renomeada"), ("11", "nova subordinação")}
    sub = next(a for a in alt if a["alteracao"] == "nova subordinação")
    assert sub["antes"] == "IBAMA > Dilic > CGTef" and sub["depois"] == "IBAMA > CGTef"


def test_retrato_que_encolhe_nao_gera_extincoes(monkeypatch, tmp_path):
    from coletores.comum import gravar_csv
    antigas = [{c: "" for c in siorg.COLUNAS} | {"codigo": str(i)} for i in range(500)]
    gravar_csv(tmp_path / siorg.ARQ_UNIDADES, antigas, siorg.COLUNAS)
    monkeypatch.setattr(siorg, "get_json", lambda *a, **k: {"unidades": ARVORE})
    with pytest.raises(ErroFonte):
        siorg.coletar({"dir_dados": str(tmp_path)})
