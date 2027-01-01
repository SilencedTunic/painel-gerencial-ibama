"""Confere se cada filtro visível numa página muda cada número dela, ou se o próprio visual avisa que não muda.

Análise estática: a partir das relações e do DAX, descobre que tabelas alimentam cada medida e se o filtro chega até elas
(o filtro desce da dimensão para o fato, pelas relações ativas, e para onde houver REMOVEFILTERS). Aproximação deliberada:
serve para achar filtro sem efeito e sem aviso; a conferência de valores é feita no Power BI Desktop.

Uso: python powerbi/filtros.py     (lista os visuais que não respondem e o aviso de cada um)
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache

from gerador import modelo
from gerador.paginas import paginas
from gerador.visuais import FILTROS_DA_PAGINA, FILTROS_GLOBAIS, UNICO

CAL = modelo.CALENDARIO
# palavra que o aviso precisa conter para cada campo de filtro
ROTULOS = {"Ano PRODES (texto)"}   # cartões que dizem o período, e não um número: não precisam de aviso
PALAVRA = {"ano": ("ano", "período"), "mes_nome": ("mês", "período"), "regiao": ("UF",), "uf": ("UF",),
           "tipo_area": ("área",), "area_sigla": ("área",)}
COLUNA = re.compile(r"(?:'([^']+)'|(\b[A-Za-z]\w*))\[([^\]]+)\]")
MEDIDA = re.compile(r"(?<![\w'\]])\[([^\]]+)\]")


def tabela_de(casado) -> str:
    return casado.group(1) or casado.group(2)


@lru_cache(None)
def medidas() -> dict[str, str]:
    modelo.montar_medidas()
    return {nome: dax for nome, dax, _ in modelo.MEDIDAS}


def removidas(dax: str) -> set[str]:
    return {a or b for a, b in re.findall(r"REMOVEFILTERS\((?:'([^']+)'|(\w+))\)", dax)}


def chega(origem: str, fato: str, barrada: frozenset) -> bool:
    """O filtro sobre `origem` chega à tabela `fato` pelas relações ativas, sem passar por tabela com filtro removido?"""
    if origem in barrada:
        return False
    if origem == fato:
        return True
    return any(chega(de, fato, barrada) for de, _, para, _, ativa in
               modelo.RELACOES + [(*r, True) for r in modelo.RELACOES_NN] if para == origem and ativa)


def tabelas_usadas(dax: str) -> set[str]:
    usadas = {tabela_de(c) for c in COLUNA.finditer(dax)} | {
        a or b for a, b in re.findall(r"(?:COUNTROWS|FILTER|SUMX|MAXX)\((?:'([^']+)'|(\w+))[,)]", dax)}
    if CAL in usadas:   # coluna do calendário só é "dado" quando a medida lê o valor dela, não quando filtra por ela
        if not re.search(r"(?:MAX|MIN|VALUES|SELECTEDVALUE)\('" + CAL + r"'\[", dax):
            usadas.discard(CAL)
    return usadas & set(modelo.POR_NOME)


def separar(dax: str) -> tuple[str, list[str]]:
    """(texto fora de CALCULATE e CALCULATETABLE, [conteúdo de cada chamada de 1º nível]): REMOVEFILTERS só vale lá dentro."""
    fora, dentro, pos = [], [], 0
    for c in re.finditer(r"\bCALCULATE(?:TABLE)?\(", dax):
        if c.start() < pos:   # já está dentro da chamada anterior
            continue
        fim, nivel = c.end(), 1
        while nivel:
            nivel += {"(": 1, ")": -1}.get(dax[fim], 0)
            fim += 1
        fora.append(dax[pos:c.start()])
        dentro.append(dax[c.end():fim - 1])
        pos = fim
    return " ".join(fora + [dax[pos:]]), dentro


def expressao_responde(dax: str, tabela: str, barrada: frozenset) -> bool:
    fora, dentro = separar(dax)
    barrada = barrada | removidas(fora)
    if any(chega(tabela, f, barrada) for f in tabelas_usadas(fora)):
        return True
    for outra in set(MEDIDA.findall(fora)) & set(medidas()):
        if outra.startswith(("Ref ", "Fechado ", "Completo ", "Ano do ")) and tabela != CAL:
            continue   # a data de referência não é o número: não conta como resposta a UF, área etc.
        if responde(outra, tabela, barrada):
            return True
    return any(expressao_responde(d, tabela, barrada) for d in dentro)


@lru_cache(None)
def responde(medida: str, tabela: str, barrada: frozenset = frozenset()) -> bool:
    return expressao_responde(re.sub(r"ISFILTERED\([^)]*\)", "", medidas()[medida]), tabela, barrada)


def filtros_da(pagina) -> list[tuple[str, str]]:
    campos = FILTROS_DA_PAGINA[pagina.nome][0]
    # o recorte fica fora: o nome dele já diz que só muda o orçamento, e um teste exige o recorte escrito nesses visuais
    return [(t, c) for _, t, c in FILTROS_GLOBAIS if c in campos and c not in UNICO] + [(t, c) for _, t, c in pagina.filtros_pagina]


def rotulos(pagina) -> dict[tuple[str, str], tuple[str, ...]]:
    r = {(t, c): PALAVRA[c] for _, t, c in FILTROS_GLOBAIS if c not in UNICO}
    r.update({(t, c): (rot.lower().split()[0], "filtros") for rot, t, c in pagina.filtros_pagina})
    return r


def sem_efeito(pagina):
    """(visual, título, filtros sem efeito, texto do aviso) de cada visual da página."""
    vs = pagina.visuais
    for i, v in enumerate(vs):
        vis = v["visual"]
        if vis["visualType"] == "slicer":
            continue
        bruto = json.dumps(vis, ensure_ascii=False)
        nomes = [n for n in re.findall(r'"queryRef": "Medidas\.([^"]+)"', bruto) if n in medidas()]
        cartao = vis["visualType"] == "shape" and re.search(r'"Property": "([^"]+ \(texto\))"', bruto)
        if cartao:
            nome = cartao.group(1)
            if nome.startswith("Var ") or nome in ROTULOS:
                continue
            seguinte = json.dumps(vs[i + 1]["visual"], ensure_ascii=False) if i + 1 < len(vs) else ""
            var = re.search(r'"Property": "(Var [^"]+ \(texto\))"', seguinte)
            aviso, titulo, nomes = (medidas()[var.group(1)] if var else ""), nome, [nome]
        elif vis["visualType"] == "tableEx" and not nomes:   # tabela só de colunas: responde pela tabela delas
            tabs = set(re.findall(r'"Entity": "([^"]+)"', bruto))
            titulo, aviso = textos(vis)
            faltam = [(t, c) for t, c in filtros_da(pagina) if not any(chega(t, x, frozenset()) for x in tabs)]
            if faltam:
                yield v["name"], titulo, faltam, aviso
            continue
        elif nomes and "title" in vis.get("visualContainerObjects", {}):
            titulo, aviso = textos(vis)
        else:
            continue
        if not titulo:   # minigráfico do cartão: acompanha o cartão
            continue
        faltam = [(t, c) for t, c in filtros_da(pagina) if not all(responde(n, t) for n in nomes)]
        if faltam:
            yield v["name"], titulo, faltam, aviso


def textos(vis) -> tuple[str, str]:
    c = vis.get("visualContainerObjects", {})

    def ler(chave):
        try:
            return c[chave][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
        except (KeyError, IndexError, TypeError):
            return ""
    return ler("title"), ler("subTitle")


def problemas() -> list[str]:
    saida = []
    for p in paginas():
        palavras = rotulos(p)
        for nome, titulo, faltam, aviso in sem_efeito(p):
            avisado = re.findall(r"[Nn]ão muda com[^.;\"]*|não é separada por[^.;\"]*", aviso)
            for f in faltam:
                if not any(w.lower() in a.lower() for a in avisado for w in (*palavras[f], "com os filtros")):
                    saida.append(f"{p.nome} · {titulo}: não responde a {f[1]} e não avisa")
    return saida


if __name__ == "__main__":
    for p in paginas():
        for nome, titulo, faltam, aviso in sem_efeito(p):
            print(f"{p.nome:13} {titulo[:60]:60} {','.join(c for _, c in faltam)}")
    ruins = problemas()
    print(f"\n{len(ruins)} sem aviso")
    print("\n".join(ruins))
    sys.exit(bool(ruins))
