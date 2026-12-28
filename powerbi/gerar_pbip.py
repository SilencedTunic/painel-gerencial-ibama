"""Gera o projeto Power BI (PBIP) do Painel Gerencial do Ibama a partir da especificação em powerbi/gerador/.

Uso:
    python powerbi/gerar_pbip.py --logo <png>    # usa o logo oficial (skill ibama-visual-identity)
    python powerbi/validar.py                    # esquemas oficiais, campos, medidas e relações

O que sai:
- PainelGerencialIbama.pbip: atalho que o Power BI Desktop abre;
- PainelGerencialIbama.SemanticModel/: modelo em estrela em TMDL. Cada tabela lê um CSV do branch `dados` por URL
  literal (fonte de nuvem anônima: o Power BI Service agenda a atualização sem gateway);
- PainelGerencialIbama.Report/: dezenove páginas em PBIR, com coluna lateral de navegação e filtros sincronizados.

Não edite os arquivos gerados à mão: mude o gerador e gere de novo. Se o Desktop salvar por cima, traga o ajuste
para o gerador. Sem IA no ciclo: isto só roda quando o painel muda, nunca na atualização diária.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from gerador import gerar_pbip  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--destino", default=str(RAIZ))
    ap.add_argument("--logo", help="PNG do logo oficial (assets/logo_ibama.png da skill ibama-visual-identity)")
    args = ap.parse_args()
    print(gerar_pbip(Path(args.destino), Path(args.logo) if args.logo else None))


if __name__ == "__main__":
    main()
