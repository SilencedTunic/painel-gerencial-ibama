"""Testes dos contornos aos defeitos conhecidos da API do Compras.gov.br e das regras de validação.

Rodam sem rede: as respostas da API são simuladas.
"""

from datetime import date
from pathlib import Path

import pytest

from coletores import comum, contratos, licitacoes
from coletores.comum import ErroFonte, Saida, buscar_compras, dividir_por_data, mascarar_ni, nome_sem_cpf
from validacao import validar


def item(i):
    return {"id": i, "dataVigenciaFinal": "2027-01-01"}


def api_falsa(monkeypatch, registros_por_consulta):
    """Simula _pagina_compras. registros_por_consulta(params) -> lista completa daquela consulta.

    Reproduz o defeito real: a página 2 repete parte da página 1 e omite registros.
    """
    def pagina(url, params, pagina=1):
        todos = registros_por_consulta(params)
        total = len(todos)
        if pagina == 1:
            return todos[:500], total
        # defeito: página 2 começa 62 registros antes, repetindo e omitindo
        return todos[438:438 + 500][: max(0, total - 500)], total
    monkeypatch.setattr(comum, "_pagina_compras", pagina)


def test_paginacao_instavel_sem_divisor_falha(monkeypatch):
    api_falsa(monkeypatch, lambda p: [item(i) for i in range(800)])
    with pytest.raises(ErroFonte, match="Paginação instável"):
        buscar_compras("url", {})


def test_divisao_por_data_evita_paginacao(monkeypatch):
    registros = [{"id": i, "fim": date(2027, 1, 1).toordinal() + i} for i in range(900)]

    def consulta(params):
        ini = date.fromisoformat(params["min"]).toordinal()
        fim = date.fromisoformat(params["max"]).toordinal()
        return [r for r in registros if ini <= r["fim"] <= fim]

    api_falsa(monkeypatch, consulta)
    saida = buscar_compras("url", {"min": "2027-01-01", "max": "2030-12-31"},
                           divisor=dividir_por_data("min", "max"))
    assert sorted(r["id"] for r in saida) == list(range(900))


def test_registros_identicos_sao_removidos(monkeypatch):
    api_falsa(monkeypatch, lambda p: [item(1), item(1), item(2)])
    assert len(buscar_compras("url", {})) == 2


def test_mascara_cpf_e_preserva_cnpj():
    assert mascarar_ni("12345678901") == ("***.456.789-**", True)
    assert mascarar_ni("03659166000102") == ("03659166000102", False)


def test_razao_social_de_mei_sai_sem_o_cpf():
    assert nome_sem_cpf("FULANO DE TAL 12345678901") == "FULANO DE TAL"
    assert nome_sem_cpf("FULANO DE TAL - 123.456.789-01") == "FULANO DE TAL"
    assert nome_sem_cpf("  POSTO  BR 101 LTDA 03659166000102 ") == "POSTO BR 101 LTDA 03659166000102"   # CNPJ não é CPF
    assert nome_sem_cpf(None) == ""


def test_faixas_de_vencimento():
    assert contratos.faixa_vencimento(0).startswith("1.")
    assert contratos.faixa_vencimento(45).startswith("2.")
    assert contratos.faixa_vencimento(400).startswith("6.")


def test_contrato_excluido_ou_vencido_fica_de_fora():
    ref = date(2026, 12, 22)
    base = {"dataVigenciaFinal": "2027-06-30", "codigoUnidadeGestora": "193099", "valorGlobal": 10}
    assert contratos.transformar({**base, "contratoExcluido": True}, {}, ref) is None
    assert contratos.transformar({**base, "dataVigenciaFinal": "2026-12-01"}, {}, ref) is None
    assert contratos.transformar(base, {}, ref) is not None


def test_fornecedor_pessoa_fisica_e_anonimizado():
    ref = date(2026, 12, 22)
    c = {"dataVigenciaFinal": "2027-06-30", "niFornecedor": "12345678901",
         "nomeRazaoSocialFornecedor": "FULANO DE TAL", "valorGlobal": 10}
    t = contratos.transformar(c, {}, ref)
    assert t["fornecedor_nome"] == "Pessoa física" and "FULANO" not in str(t)


def test_alerta_de_qualidade():
    ref = date(2026, 12, 22)
    c = {"valorGlobal": 100, "valorAcumulado": 1000}
    assert "5x" in contratos.alertas(c, "2025-01-01", "2027-01-01", ref)
    assert "10 anos" in contratos.alertas({"valorGlobal": 1}, "2025-01-01", "2045-01-01", ref)


def test_trava_de_cnpj_que_zerou():
    antes = [{"cnpj": "X", "ano": "2026"}] * 25
    with pytest.raises(ErroFonte, match="voltaram vazios"):
        licitacoes.conferir_quedas(antes, [], [2026])
    licitacoes.conferir_quedas(antes, [{"cnpj": "X", "ano": "2026"}], [2026])  # não levanta


def test_validacao_recusa_queda_brusca(tmp_path: Path):
    colunas = ["a"]
    comum.gravar_csv(tmp_path / "t.csv", [{"a": i} for i in range(100)], colunas)
    ok, motivo = validar(Saida("t.csv", [{"a": 1}] * 50, colunas), tmp_path)
    assert not ok and "queda" in motivo
    ok, _ = validar(Saida("t.csv", [{"a": 1}] * 90, colunas), tmp_path)
    assert ok


def test_validacao_recusa_vazio(tmp_path: Path):
    ok, motivo = validar(Saida("t.csv", [], ["a"], minimo_linhas=1), tmp_path)
    assert not ok and "mínimo" in motivo


def test_disjuntor_para_de_chamar_servidor_fora(monkeypatch):
    chamadas = []

    def falha(*a, **k):
        chamadas.append(1)
        raise comum.requests.ConnectionError("recusado")

    monkeypatch.setattr(comum.SESSAO, "get", falha)
    comum.SERVIDORES_FORA.clear()
    for _ in range(3):
        with pytest.raises(ErroFonte):
            comum.get_json("https://exemplo.gov.br/api")
    assert len(chamadas) == 1
    comum.SERVIDORES_FORA.clear()


def test_limite_de_taxa_espera_e_nao_aciona_disjuntor(monkeypatch):
    class Resp:
        def __init__(self, status):
            self.status_code, self.content, self.text = status, b'{"ok": 1}', '{"ok": 1}'

        def json(self):
            return {"ok": 1}

    respostas = iter([Resp(429), Resp(429), Resp(200)])
    monkeypatch.setattr(comum.SESSAO, "get", lambda *a, **k: next(respostas))
    monkeypatch.setattr(comum, "ESPERAS_429", (0, 0, 0))
    comum.SERVIDORES_FORA.clear()
    assert comum.get_json("https://exemplo.gov.br/api") == {"ok": 1}
    assert not comum.SERVIDORES_FORA


def test_400_passageiro_e_repetido(monkeypatch):
    class Resp:
        def __init__(self, status, texto):
            self.status_code, self.text, self.content = status, texto, texto.encode()

        def json(self):
            return {"ok": 1}

    respostas = iter([Resp(400, '{"detail":"Erro ao efetuar a consulta "}'), Resp(200, '{"ok": 1}')])
    monkeypatch.setattr(comum.SESSAO, "get", lambda *a, **k: next(respostas))
    monkeypatch.setattr(comum, "ESPERAS_400_PASSAGEIRO", (0,))
    comum.SERVIDORES_FORA.clear()
    assert comum.get_json("https://exemplo.gov.br/api") == {"ok": 1}


def test_400_de_parametro_falha_na_hora(monkeypatch):
    class Resp:
        status_code, text, content = 400, '{"detail":"campo obrigatório"}', b"x"

    monkeypatch.setattr(comum.SESSAO, "get", lambda *a, **k: Resp())
    comum.SERVIDORES_FORA.clear()
    with pytest.raises(ErroFonte, match="HTTP 400"):
        comum.get_json("https://exemplo.gov.br/api")


def test_divisao_que_nao_cobre_tudo_e_detectada(monkeypatch):
    registros = [{"id": i, "uasg": "A" if i < 400 else "B"} for i in range(700)]

    def consulta(params):
        u = params.get("uasg")
        return [r for r in registros if u is None or r["uasg"] == u]

    api_falsa(monkeypatch, consulta)
    with pytest.raises(comum.DivisaoIncompleta):
        buscar_compras("url", {}, divisor=comum.dividir_por_valores("uasg", ["A"]))  # falta a UASG B
    assert len(buscar_compras("url", {}, divisor=comum.dividir_por_valores("uasg", ["A", "B"]))) == 700


def test_download_repete_405_passageiro_e_reconhece_ausente(monkeypatch, tmp_path):
    class Resp:
        def __init__(self, status):
            self.status_code, self.url = status, "https://x/arquivo.zip"
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def iter_content(self, n):
            yield b"PK"
    respostas = iter([405, 200])
    monkeypatch.setattr(comum.SESSAO, "get", lambda *a, **k: Resp(next(respostas)))
    monkeypatch.setattr(comum.time, "sleep", lambda s: None)
    assert comum.baixar_arquivo("https://x", tmp_path / "a.zip") == "https://x/arquivo.zip"
    monkeypatch.setattr(comum.SESSAO, "get", lambda *a, **k: Resp(403))
    assert comum.baixar_arquivo("https://x", tmp_path / "b.zip") is None


def test_serie_de_contratos_substitui_o_mes_corrente():
    from datetime import date
    from coletores.contratos import serie_mensal
    anteriores = [{"mes_referencia": "2026-11", "codigo_ug": "193099", "qtde_contratos": "10"},
                  {"mes_referencia": "2026-12", "codigo_ug": "193099", "qtde_contratos": "99"}]
    linhas = [{"codigo_ug": "193099", "uf": "DF", "categoria": "Serviços", "eh_empenho": "False", "valor_global": "10"},
              {"codigo_ug": "193099", "uf": "DF", "categoria": "Serviços", "eh_empenho": "False", "valor_global": "5"}]
    serie = serie_mensal(linhas, date(2026, 12, 22), anteriores)
    assert [l["mes_referencia"] for l in serie] == ["2026-11", "2026-12"]
    assert serie[-1]["qtde_contratos"] == 2 and serie[-1]["valor_global"] == 15.0


def test_licitacao_com_valor_estimado_incoerente_e_sinalizada():
    from coletores.licitacoes import alertas
    assert alertas(36e9, 6000) == "valor estimado acima de R$ 10 bi; valor estimado mais de 20x o homologado"
    assert alertas(19.5e9, 16e6) == "valor estimado acima de R$ 10 bi; valor estimado mais de 20x o homologado"
    assert "20x" in alertas(264e6, 4.4e6)   # Correios, 11/2026
    assert alertas(5e6, 0) == "" and alertas(5e6, 4e6) == "" and alertas(None, None) == ""


def test_validacao_recusa_coluna_ausente_em_qualquer_linha(tmp_path):
    s = Saida("x.csv", [{"a": 1, "b": 2}, {"a": 1}], ["a", "b"], minimo_linhas=1)
    ok, msg = validar(s, tmp_path)
    assert not ok and "b" in msg


def test_licitacoes_mantidas_recebem_alerta(tmp_path, monkeypatch):
    import csv
    arq = tmp_path / licitacoes.ARQUIVO
    arq.parent.mkdir(parents=True)
    antigas = [{"numero_controle_pncp": f"x-{i}", "codigo_modalidade": "8", "ano": "2024",
                "data_publicacao": "2024-05-01", "valor_estimado": "36000000000", "valor_homologado": "6000"}
               for i in range(60)]
    with arq.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(antigas[0]))
        w.writeheader(); w.writerows(antigas)
    monkeypatch.setattr(licitacoes, "anos_a_coletar", lambda carga: [2026])
    monkeypatch.setattr(licitacoes, "coletar_ano", lambda ano, cnpjs: [])
    monkeypatch.setattr(licitacoes, "conferir_quedas", lambda *a: None)
    saida = licitacoes.coletar({"cnpjs": [{"cnpj": "03659166000102"}], "dir_dados": tmp_path})[0]
    assert all("acima de R$ 10 bi" in l["alerta_qualidade"] for l in saida.linhas)
    assert "alerta_qualidade" not in validar(saida, tmp_path)[1]
