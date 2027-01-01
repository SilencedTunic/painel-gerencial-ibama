"""Gerador do projeto Power BI (PBIP) do Painel Gerencial do Ibama.

- base.py: constantes, paleta e utilitários de expressão;
- modelo.py: tabelas, dimensões, relações e medidas (TMDL);
- tema.py: tema do relatório e régua de cinco cores;
- visuais.py: página com coluna lateral, indicadores, gráficos, tabelas e filtros (PBIR);
- paginas.py: as vinte páginas, em três famílias (gestão, atividade-fim e indicadores);
- relatorio.py: grava o relatório.
"""

from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent.parent.parent))   # raiz do projeto: o catálogo de indicadores

from .base import NOME, SCHEMA
from .modelo import MEDIDAS, TABELAS, gerar_modelo
from .relatorio import gerar_relatorio


def gerar_pbip(destino: Path, logo: Path | None) -> str:
    imagem = io.BytesIO(logo.read_bytes()) if logo else None   # antes de limpar: o logo pode estar na própria pasta do relatório
    for sufixo in (".SemanticModel", ".Report"):
        alvo = destino / f"{NOME}{sufixo}"
        identidade = alvo / ".platform"   # criado pelo Desktop, com o identificador do item: não é gerado aqui
        guardada = identidade.read_bytes() if identidade.exists() else None
        if alvo.exists():
            # o OneDrive às vezes trava pasta vazia (ex.: cultures, criada pelo Desktop): pasta vazia pode ficar,
            # arquivo velho não
            shutil.rmtree(alvo, ignore_errors=True)
            restos = [f for f in alvo.rglob("*") if f.is_file()] if alvo.exists() else []
            if restos:
                raise RuntimeError(f"não consegui apagar {len(restos)} arquivo(s) antigos em {alvo}, ex.: {restos[0]}")
        if guardada:
            alvo.mkdir(parents=True, exist_ok=True)
            identidade.write_bytes(guardada)
    destino.mkdir(parents=True, exist_ok=True)
    gerar_modelo(destino)
    escritos = gerar_relatorio(destino, imagem)
    (destino / f"{NOME}.pbip").write_text(json.dumps({
        "$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{NOME}.Report"}}], "settings": {"enableAutoRecovery": True}}, indent=2),
        encoding="utf-8")
    return (f"PBIP gerado em {destino}: {len(TABELAS)} tabelas, {len(MEDIDAS)} medidas, "
            f"{sum(1 for e in escritos if e.name == 'visual.json')} visuais")
