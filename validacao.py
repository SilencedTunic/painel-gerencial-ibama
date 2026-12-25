"""Decide se uma tabela recém-coletada pode substituir a versão publicada.

Regras (nesta ordem):
1. tem pelo menos `minimo_linhas` linhas;
2. todas as colunas do contrato existem nas linhas;
3. o relatório consegue ler: colunas, tipos e chaves das dimensões (contrato.py);
4. não caiu mais do que o tolerado em relação à versão anterior (padrão: queda > 30% recusa).

Recusada, a versão anterior continua publicada e a fonte é marcada como desatualizada.
Falha de fonte nunca vira "zero" no painel.
"""

from __future__ import annotations

from pathlib import Path

from coletores.comum import Saida, ler_csv
from contrato import conferir_tabela


def contar_linhas(caminho: Path) -> int:
    return len(ler_csv(caminho))


def validar(saida: Saida, dir_dados: Path) -> tuple[bool, str]:
    n = len(saida.linhas)
    if n < saida.minimo_linhas:
        return False, f"{n} linhas, abaixo do mínimo de {saida.minimo_linhas}"
    # todas as linhas: linhas mantidas de uma versão anterior podem não ter uma coluna nova
    faltando = sorted({c for linha in saida.linhas for c in saida.colunas if c not in linha})
    if faltando:
        return False, f"colunas ausentes: {faltando}"
    quebras = conferir_tabela(saida.arquivo, saida.linhas, saida.colunas)
    if quebras:
        return False, "quebraria o relatório: " + "; ".join(quebras)
    anterior = dir_dados / saida.arquivo
    if saida.tolerancia_queda is not None and anterior.exists():
        n_ant = contar_linhas(anterior)
        if n_ant and n < saida.tolerancia_queda * n_ant:
            return False, (f"queda de {n_ant} para {n} linhas (mais de "
                           f"{round((1 - saida.tolerancia_queda) * 100)}%); mantida a versão anterior")
    return True, f"{n} linhas"
