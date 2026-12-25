"""Valida o PBIP gerado antes de abrir no Desktop ou entregar.

    python powerbi/validar.py            # sai 1 se houver erro

1. Cada JSON contra o esquema oficial que ele declara (github.com/microsoft/json-schemas, baixado uma vez e
   guardado em powerbi/.esquemas/, fora do git).
2. Todo campo e toda medida citados nos visuais existem no modelo.
3. Toda relação liga colunas que existem; o lado "um" é a chave da dimensão.
4. Toda referência DAX das medidas ([Medida], 'Tabela'[coluna]) existe.
5. Nenhum visual sai da página (1280 de largura, altura do page.json) e não há medidas com nome repetido.

O TMDL é conferido à parte por powerbi/validar_tmdl.ps1 (biblioteca do próprio Power BI Desktop).
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from gerador.base import NOME  # noqa: E402
from gerador.modelo import MEDIDAS, POR_NOME, RELACOES, montar_medidas  # noqa: E402

CACHE = RAIZ / ".esquemas"


def baixar(url: str) -> dict:
    arq = CACHE / re.sub(r"[^A-Za-z0-9.]+", "_", url.split("json-schemas/")[-1])
    if not arq.exists():
        CACHE.mkdir(exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r:
            arq.write_bytes(r.read())
    return json.loads(arq.read_text(encoding="utf-8"))


def validar_esquemas(pasta: Path) -> list[str]:
    from jsonschema import Draft7Validator
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT7

    registro = Registry(retrieve=lambda uri: Resource.from_contents(baixar(uri), default_specification=DRAFT7))
    erros = []
    for f in sorted(pasta.rglob("*")):
        if f.suffix not in (".json", ".pbir", ".pbism", ".pbip") or "RegisteredResources" in f.parts \
                or ".pbi" in f.parts or ".esquemas" in f.parts or "recursos" in f.parts:
            continue
        doc = json.loads(f.read_text(encoding="utf-8"))
        url = doc.get("$schema")
        if not url:
            erros.append(f"{f.name}: sem $schema")
            continue
        esquema = baixar(url)
        reg = registro.with_resource(url, Resource.from_contents(esquema, default_specification=DRAFT7))
        for e in Draft7Validator(esquema, registry=reg).iter_errors(doc):
            erros.append(f"{f.relative_to(pasta)} :: {'/'.join(map(str, e.absolute_path))} :: {e.message[:200]}")
    return erros


def campos(no, achados, apelidos=None):
    """apelidos: {"t": "Tabela"} do "From" de um filtro; dentro dele a coluna cita a tabela pelo apelido."""
    if isinstance(no, dict):
        if isinstance(no.get("From"), list):
            apelidos = {f["Name"]: f["Entity"] for f in no["From"]}
        if "Column" in no and isinstance(no["Column"], dict):
            c = no["Column"]
            origem = c["Expression"]["SourceRef"]
            achados.append(("coluna", origem.get("Entity") or (apelidos or {}).get(origem.get("Source")), c["Property"]))
        if "Measure" in no and isinstance(no["Measure"], dict):
            mm = no["Measure"]
            achados.append(("medida", mm["Expression"]["SourceRef"]["Entity"], mm["Property"]))
        for v in no.values():
            campos(v, achados, apelidos)
    elif isinstance(no, list):
        for v in no:
            campos(v, achados, apelidos)


def validar_referencias(pasta: Path) -> list[str]:
    montar_medidas()
    nomes_medidas = [n for n, _, _ in MEDIDAS]
    erros = [f"medida repetida: {n}" for n in set(nomes_medidas) if nomes_medidas.count(n) > 1]
    medidas = set(nomes_medidas)
    colunas = {t: {c for c, _ in tab.todas()} for t, tab in POR_NOME.items()}
    for v in sorted((pasta / f"{NOME}.Report" / "definition" / "pages").rglob("visual.json")):
        doc = json.loads(v.read_text(encoding="utf-8"))
        achados = []
        campos(doc.get("visual", {}), achados)
        for tipo, ent, prop in achados:
            if tipo == "medida" and (ent != "Medidas" or prop not in medidas):
                erros.append(f"{v.parent.name}: medida inexistente {ent}[{prop}]")
            if tipo == "coluna" and prop not in colunas.get(ent, set()):
                erros.append(f"{v.parent.name}: coluna inexistente {ent}[{prop}]")
        pos = doc["position"]
        pagina = json.loads((v.parent.parent.parent / "page.json").read_text(encoding="utf-8"))
        if (pos["x"] < 0 or pos["y"] < 0 or pos["x"] + pos["width"] > pagina["width"]
                or pos["y"] + pos["height"] > pagina["height"]):
            erros.append(f"{v.parent.name}: fora da página {pos}")
    for de, cde, para, cpara, _ in RELACOES:
        for t, c in ((de, cde), (para, cpara)):
            if c not in colunas.get(t, set()):
                erros.append(f"relação {de}.{cde} -> {para}.{cpara}: coluna {t}.{c} inexistente")
        if POR_NOME[para].chave != cpara:
            erros.append(f"relação {de}.{cde} -> {para}.{cpara}: {para}.{cpara} não é a chave da dimensão")
    padrao = r"(?:'([^']+)'|\b([A-Za-zÀ-ú_]+))\[([^\]]+)\]"
    for nome, dax, _ in MEDIDAS:
        sem_textos = re.sub(r'"[^"]*"', "", dax)
        for a, b, col in re.findall(padrao, sem_textos):
            tab = a or b
            if tab not in colunas:
                erros.append(f"medida {nome}: tabela inexistente {tab}")
            elif col not in colunas[tab]:
                erros.append(f"medida {nome}: coluna inexistente {tab}[{col}]")
        for ref in re.findall(r"\[([^\]@][^\]]*)\]", re.sub(padrao, "", sem_textos)):   # [@x] é coluna temporária
            if ref not in medidas:
                erros.append(f"medida {nome}: referência a medida inexistente [{ref}]")
    return erros


def main() -> int:
    pasta = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ   # opcional: outra pasta com o PBIP
    erros = validar_referencias(pasta)
    print(f"referências: {len(erros)} erro(s)")
    esquema = validar_esquemas(pasta)
    print(f"esquemas: {len(esquema)} erro(s)")
    for e in (erros + esquema)[:60]:
        print("  ", e)
    return 1 if erros or esquema else 0


if __name__ == "__main__":
    sys.exit(main())
