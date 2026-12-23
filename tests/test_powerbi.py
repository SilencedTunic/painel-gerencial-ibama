"""O gerador do Power BI produz um projeto coerente: campos, medidas, relações e DAX existem (sem rede)."""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent / "powerbi"


def test_pbip_gerado_sem_referencias_quebradas(tmp_path):
    pytest.importorskip("PIL")
    sys.path.insert(0, str(RAIZ))
    from gerador import gerar_pbip
    import validar

    gerar_pbip(tmp_path, None)
    assert validar.validar_referencias(tmp_path) == []
    assert (tmp_path / "PainelGerencialIbama.SemanticModel" / "definition" / "relationships.tmdl").exists()
