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


def _rodar(monkeypatch, tmp_path, ok_em):
    chamadas = []
    monkeypatch.setattr(atualizar, "FONTES", {"siorg": lambda c: chamadas.append("siorg") or [],
                                               "lai": lambda c: chamadas.append("lai") or []})
    gravar_csv(tmp_path / "_status.csv", [{"fonte": f, "situacao": "atualizado", "ultima_coleta_ok": d}
                                          for f, d in ok_em.items()], atualizar.COLUNAS_STATUS)
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--pendentes", "--dir-dados", str(tmp_path)])
    return atualizar.main(), chamadas


def test_sem_pendencia_nao_coleta_nem_regrava(monkeypatch, tmp_path):
    codigo, chamadas = _rodar(monkeypatch, tmp_path, {"siorg": agora_iso(), "lai": agora_iso()})
    assert (codigo, chamadas) == (0, [])
    assert not (tmp_path / "_meta.json").exists()


def test_com_pendencia_coleta_so_ela(monkeypatch, tmp_path):
    codigo, chamadas = _rodar(monkeypatch, tmp_path, {"siorg": agora_iso(), "lai": "2020-01-01T05:00:00-03:00"})
    assert (codigo, chamadas) == (0, ["lai"])
