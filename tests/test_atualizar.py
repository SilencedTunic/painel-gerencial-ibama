"""Escolha das fontes nas tentativas agendadas (sem rede)."""

import sys

import atualizar
from coletores.comum import agora_iso, gravar_csv


def test_pendentes_so_sem_coleta_boa_hoje():
    status = {"contratos": {"ultima_coleta_ok": "2026-12-24T05:20:00-03:00"},
              "pca": {"ultima_coleta_ok": "2026-12-23T05:20:00-03:00"},
              "lai": {"ultima_coleta_ok": ""}}
    assert atualizar.fontes_pendentes(["contratos", "pca", "lai", "focos"], status, "2026-12-24") == [
        "pca", "lai", "focos"]


def _rodar(monkeypatch, tmp_path, ok_em, achados=()):
    chamadas = []
    monkeypatch.setattr(atualizar, "FONTES", {"siorg": lambda c: chamadas.append("siorg") or [],
                                               "lai": lambda c: chamadas.append("lai") or []})
    monkeypatch.setattr(atualizar.calcular, "coletar", lambda c: [])
    monkeypatch.setattr(atualizar, "conferir", lambda pasta, status: achados)
    gravar_csv(tmp_path / "_status.csv", [{"fonte": f, "situacao": "atualizado", "ultima_coleta_ok": d}
                                          for f, d in ok_em.items()], atualizar.COLUNAS_STATUS)
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--pendentes", "--dir-dados", str(tmp_path)])
    return atualizar.main(), chamadas


def test_sem_pendencia_nao_coleta_nem_regrava(monkeypatch, tmp_path):
    codigo, chamadas = _rodar(monkeypatch, tmp_path, {"siorg": agora_iso(), "lai": agora_iso(),
                                                       "indicadores": agora_iso()})
    assert (codigo, chamadas) == (0, [])
    assert not (tmp_path / "_meta.json").exists()


def test_com_pendencia_coleta_so_ela(monkeypatch, tmp_path):
    codigo, chamadas = _rodar(monkeypatch, tmp_path, {"siorg": agora_iso(), "lai": "2020-01-01T05:00:00-03:00"})
    assert (codigo, chamadas) == (0, ["lai"])


def test_erro_da_conferencia_vai_para_a_mensagem_e_avisa_na_hora(monkeypatch, tmp_path):
    codigo, _ = _rodar(monkeypatch, tmp_path, {"siorg": agora_iso()}, [("lai", "erro", "não bate")])
    status = {l["fonte"]: l for l in atualizar.ler_csv(tmp_path / "_status.csv")}
    assert codigo == 2 and "conferência, erro: não bate" in status["lai"]["mensagem"]
    assert _rodar(monkeypatch, tmp_path, {"siorg": agora_iso()}, [("lai", "aviso", "alto")])[0] == 0


def _de_novo(monkeypatch, tmp_path, achados):
    """Outra execução sobre o _status.csv que a anterior deixou, com uma fonte ainda pendente."""
    linhas = atualizar.ler_csv(tmp_path / "_status.csv")
    for l in linhas:
        if l["fonte"] == "siorg":
            l["ultima_coleta_ok"] = ""
    gravar_csv(tmp_path / "_status.csv", linhas, atualizar.COLUNAS_STATUS)
    monkeypatch.setattr(atualizar, "conferir", lambda pasta, status: achados)
    return atualizar.main(), {l["fonte"]: l["mensagem"] for l in atualizar.ler_csv(tmp_path / "_status.csv")}


def test_mesmo_erro_avisa_uma_vez_por_dia_e_erro_novo_avisa_de_novo(monkeypatch, tmp_path):
    erro = [("lai", "erro", "não bate")]
    assert _rodar(monkeypatch, tmp_path, {"siorg": agora_iso()}, erro)[0] == 2
    codigo, mensagem = _de_novo(monkeypatch, tmp_path, erro)
    assert codigo == 0 and mensagem["lai"].count("não bate") == 1
    assert _de_novo(monkeypatch, tmp_path, erro + [("siorg", "erro", "outro")])[0] == 2
    monkeypatch.setattr(atualizar, "agora_iso", lambda: "2099-01-01T05:00:00-03:00")   # no dia seguinte, avisa outra vez
    assert _de_novo(monkeypatch, tmp_path, erro)[0] == 2


def test_achado_resolvido_sai_da_mensagem(monkeypatch, tmp_path):
    _rodar(monkeypatch, tmp_path, {"siorg": agora_iso()}, [("lai", "erro", "não bate"), ("lai", "aviso", "alto, 3 vezes")])
    assert _de_novo(monkeypatch, tmp_path, []) == (0, {"siorg": "", "lai": "", "indicadores": ""})
