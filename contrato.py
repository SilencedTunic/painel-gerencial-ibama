"""Contrato entre as tabelas do branch `dados` e o relatório do Power BI.

A atualização do Power BI é tudo ou nada: uma coluna ausente ou uma chave repetida numa dimensão derruba todas as
tabelas, e quatro falhas seguidas suspendem o agendamento. Por isso o que o modelo lê (TABELAS e RELACOES em
powerbi/gerador/modelo.py) é conferido em dois momentos:
- em validacao.validar, antes de gravar cada tabela: fora do contrato, fica a versão anterior;
- no workflow, antes de publicar: a pasta inteira, contra a versão publicada.

Uso:
    python contrato.py <pasta de dados> [--anterior <pasta com a versão publicada>]

Sai 1 se algo quebraria o relatório ou se um arquivo já publicado sumiu.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "powerbi"))

from gerador.modelo import RELACOES, TABELAS  # noqa: E402

from coletores.comum import ler_csv  # noqa: E402

ARQ_AREAS = "siorg/unidades.csv"   # a dimensão Área é montada no Power Query com o 1º nível deste arquivo
MAX_EXEMPLOS = 3


def _numero(v: str) -> bool:
    return math.isfinite(float(v))


def _mes(v: str) -> bool:
    return bool(re.fullmatch(r"\d{4}-\d{2}", v)) and 1 <= int(v[5:]) <= 12


CONVERSORES = {
    "int": _numero, "num": _numero,
    "data": lambda v: bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) and date.fromisoformat(v)),
    "dh": lambda v: datetime.fromisoformat(v).tzinfo is not None,   # o Power Query lê com DateTimeZone.FromText
    "bool": lambda v: v.lower() in ("true", "false"),
}


def _vale(teste, valor: str) -> bool:
    try:
        return teste(valor)
    except ValueError:
        return False


def _ruins(linhas: list[dict], coluna: str, teste) -> list[str]:
    distintos = {"" if l.get(coluna) is None else str(l.get(coluna)) for l in linhas} - {""}
    return sorted(v for v in distintos if not _vale(teste, v))


def _chave(linhas: list[dict], coluna: str) -> list[str]:
    """Lado "um" de uma relação: sem vazio e sem repetição. O Power BI ignora caixa e espaço no fim ao comparar."""
    vistos, erros = set(), []
    for l in linhas:
        v = str(l.get(coluna) or "").rstrip().casefold()
        if not v:
            erros.append("chave vazia")
        elif v in vistos:
            erros.append(f"chave repetida: {l[coluna]}")
        vistos.add(v)
    return erros


def conferir_tabela(arquivo: str, linhas: list[dict], colunas: list[str]) -> list[str]:
    """Problemas que derrubariam ou estragariam a leitura deste arquivo pelo relatório (vazio = pode publicar)."""
    problemas = []
    for t in (t for t in TABELAS if t.arquivo == arquivo):
        lidas = [s.partition(":")[::2] for s in t.colunas]
        ausentes = [c for c, _ in lidas if c not in colunas]
        if ausentes:
            problemas.append(f"o relatório lê colunas que não vieram: {ausentes}")
            continue
        for c, tipo in lidas:
            ruins = _ruins(linhas, c, CONVERSORES[tipo]) if tipo in CONVERSORES else []
            if ruins:
                problemas.append(f"{c} ({tipo}) com valor inválido: {ruins[:MAX_EXEMPLOS]}")
        for _, _, expressao in t.derivadas:   # texto "AAAA-MM" que vira data no Power Query
            mes = re.search(r"Text\.Start\(\[(\w+)\], 4\)\), ", expressao)
            ruins = _ruins(linhas, mes.group(1), _mes) if mes else []
            if ruins:
                problemas.append(f"{mes.group(1)} fora do formato AAAA-MM: {ruins[:MAX_EXEMPLOS]}")
        for c in {cp for _, _, para, cp, _ in RELACOES if para == t.nome}:
            problemas += [f"{c}: {e}" for e in _chave(linhas, c)[:MAX_EXEMPLOS]]
    if arquivo == ARQ_AREAS:
        nivel1 = list({l["sigla"]: l for l in linhas if str(l["nivel"]) in ("0", "1")}.values())
        problemas += [f"sigla de 1º nível: {e}" for e in _chave(nivel1, "sigla")[:MAX_EXEMPLOS]]
        if not nivel1:
            problemas.append("nenhuma unidade de 1º nível: a dimensão Área ficaria vazia")
    return problemas


RETIRADAS = {"indicadores/cobertura.csv"}   # tabelas tiradas do ar de propósito: o relatório nunca as leu


def conferir_pasta(pasta: Path, anterior: Path | None = None) -> tuple[list[str], list[str]]:
    """(problemas que impedem publicar, avisos). O que já estava assim na versão publicada vira aviso: publicar não
    piora, e travar impediria a chegada da primeira coleta de uma tabela que o relatório ainda vai ler."""
    problemas = _problemas(pasta)
    if not (anterior and anterior.exists()):
        return problemas, []
    antigos = set(_problemas(anterior)) if problemas else set()

    def publicados(p: Path) -> set[str]:
        return {f.relative_to(p).as_posix() for f in p.rglob("*.csv")}
    sumidos = [f"{a}: estava publicado e sumiu" for a in sorted(publicados(anterior) - publicados(pasta) - RETIRADAS)]
    return [p for p in problemas if p not in antigos] + sumidos, [p for p in problemas if p in antigos]


def _problemas(pasta: Path) -> list[str]:
    problemas = []
    for arquivo in sorted({t.arquivo for t in TABELAS if t.arquivo}):
        caminho = pasta / arquivo
        if not caminho.exists():
            problemas.append(f"{arquivo}: arquivo ausente")
            continue
        with caminho.open(encoding="utf-8", newline="") as f:
            colunas = f.readline().strip().split(",")
        problemas += [f"{arquivo}: {p}" for p in conferir_tabela(arquivo, ler_csv(caminho), colunas)]
    return problemas


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pasta", type=Path)
    ap.add_argument("--anterior", type=Path)
    args = ap.parse_args()
    problemas, avisos = conferir_pasta(args.pasta, args.anterior)
    for a in avisos:
        print(f"aviso (já estava assim no ar): {a}")
    for p in problemas:
        print(f"CONTRATO QUEBRADO: {p}")
    print("contrato: " + (f"{len(problemas)} problema(s); não publicar" if problemas else "ok"))
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
