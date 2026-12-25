"""Testes do complemento das licitações pela numeração do PNCP, sem rede."""

from datetime import date

import pytest

from coletores import licitacoes as lic
from coletores.comum import ErroFonte

CNPJ = "03659166002156"


def compra(seq, modalidade=9, ano=2026):
    return {"numeroControlePNCP": f"{CNPJ}-1-{seq:06d}/{ano}", "modalidadeId": modalidade, "usuarioNome": "Contrata+Brasil",
            "dataPublicacaoPncp": f"{ano}-09-28T16:00:12", "orgaoEntidade": {"cnpj": CNPJ}, "objetoCompra": " Chaveiro ",
            "unidadeOrgao": {"codigoUnidade": "193113", "nomeUnidade": "SUPES MT", "ufSigla": "MT", "municipioNome": "Cuiabá"},
            "amparoLegal": {"nome": "Lei 14.133/2021, Art. 74, IV"}, "situacaoCompraNome": "Divulgada no PNCP",
            "valorTotalEstimado": 340.0, "valorTotalHomologado": 340.0}


@pytest.fixture
def pncp(monkeypatch):
    """No PNCP: 1 a 6, com a 4 excluída; 2 e 3 já vieram do Compras.gov.br."""
    chamadas = []
    monkeypatch.setattr(lic, "PAUSA_PNCP", 0)

    def buscar(url, **k):
        seq, ano = int(url.split("/")[-1]), int(url.split("/")[-2])
        chamadas.append((ano, seq))
        if ano != 2026 or seq > 6:
            raise ErroFonte("HTTP 404 em ...")
        if seq == 4:
            raise ErroFonte("HTTP 410 em ...")
        return compra(seq, modalidade=8 if seq == 5 else 13 if seq == 6 else 9)

    monkeypatch.setattr(lic, "get_json", buscar)
    return chamadas


def existentes(*seqs):
    return [{"numero_controle_pncp": f"{CNPJ}-1-{s:06d}/2026"} for s in seqs]


def test_busca_so_os_numeros_que_faltam(pncp):
    r = list(lic.complemento_pncp([2026], [CNPJ], existentes(2, 3)))
    assert [(l["numero_controle_pncp"][-11:], l["modalidade"]) for l in r] == [
        ("000001/2026", "Inexigibilidade de licitação"), ("000005/2026", "Dispensa de licitação")]   # a 6 é leilão
    assert (2026, 2) not in pncp and max(pncp) == (2026, 9)   # para depois de três números sem compra
    assert set(r[0]) == set(lic.COLUNAS)
    assert (r[0]["uf"], r[0]["contratacao_direta"], r[0]["plataforma"], r[0]["objeto"]) == (
        "MT", True, "Contrata+Brasil", "Chaveiro")


def test_pncp_fora_nao_derruba_a_fonte(monkeypatch, tmp_path):
    from coletores.comum import gravar_csv
    guardada = {**lic.transformar_pncp(compra(1)), "ano": "2026"}
    gravar_csv(tmp_path / lic.ARQUIVO, [guardada], lic.COLUNAS)
    monkeypatch.setattr(lic, "hoje", lambda: date(2026, 12, 25))
    monkeypatch.setattr(lic, "coletar_ano", lambda ano, cnpjs: [])
    monkeypatch.setattr(lic, "PAUSA_PNCP", 0)

    def fora(url, **k):
        raise ErroFonte("pncp.gov.br fora do ar")

    monkeypatch.setattr(lic, "get_json", fora)
    s = lic.coletar({"cnpjs": [{"cnpj": CNPJ}], "orgaos": [{"cnpj_orgao": CNPJ}], "dir_dados": tmp_path})[0]
    assert [l["numero_controle_pncp"] for l in s.linhas] == [guardada["numero_controle_pncp"]]
    assert "complemento do PNCP incompleto" in s.observacao
