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


def test_erro_da_conferencia_vai_para_a_mensagem_e_falha_a_execucao(monkeypatch, tmp_path):
    codigo, _ = _rodar(monkeypatch, tmp_path, {"siorg": agora_iso()}, [("lai", "erro", "não bate")])
    status = {l["fonte"]: l for l in atualizar.ler_csv(tmp_path / "_status.csv")}
    assert codigo == 1 and "conferência, erro: não bate" in status["lai"]["mensagem"]
    assert _rodar(monkeypatch, tmp_path, {"siorg": agora_iso()}, [("lai", "aviso", "alto")])[0] == 0
