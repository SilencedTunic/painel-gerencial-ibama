"""Relatório em PBIR: definição, tema, recursos (régua e logo) e páginas."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .base import FUNDO, NOME, SCHEMA, V_PAGE, V_REPORT, V_VISUAL, cor, lit
from .paginas import paginas
from .tema import regua, tema
from .visuais import ARQ_MAPA

RECURSOS = Path(__file__).resolve().parent.parent / "recursos"


def gerar_relatorio(destino: Path, logo: Path | None) -> list[Path]:
    d = destino / f"{NOME}.Report"
    defs = d / "definition"
    recursos = d / "StaticResources" / "RegisteredResources"
    recursos.mkdir(parents=True, exist_ok=True)
    (defs / "pages").mkdir(parents=True, exist_ok=True)
    escritos = []

    def gravar(caminho: Path, dados: dict):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        escritos.append(caminho)

    gravar(d / "definition.pbir", {"$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json",
                                   "version": "4.0",
                                   "datasetReference": {"byPath": {"path": f"../{NOME}.SemanticModel"}}})
    gravar(defs / "version.json", {"$schema": SCHEMA + "item/report/definition/versionMetadata/1.0.0/schema.json",
                                   "version": "2.0.0"})
    gravar(recursos / "Ibama.json", tema())
    regua(recursos / "regua_ibama.png")
    itens = [{"name": "Ibama.json", "path": "Ibama.json", "type": "CustomTheme"},
             {"name": "regua_ibama.png", "path": "regua_ibama.png", "type": "Image"}]
    shutil.copyfile(RECURSOS / ARQ_MAPA, recursos / ARQ_MAPA)
    itens.append({"name": ARQ_MAPA, "path": ARQ_MAPA, "type": "ShapeMap"})
    if logo:
        from PIL import Image
        im = Image.open(logo)
        alto = 160
        im.resize((round(im.width * alto / im.height), alto), Image.LANCZOS).save(recursos / "logo_ibama.png")
        itens.append({"name": "logo_ibama.png", "path": "logo_ibama.png", "type": "Image"})
    gravar(defs / "report.json", {
        "$schema": f"{SCHEMA}item/report/definition/report/{V_REPORT}/schema.json",
        "themeCollection": {"customTheme": {"name": "Ibama.json", "type": "RegisteredResources",
                                            "reportVersionAtImport": {"visual": V_VISUAL, "page": V_PAGE,
                                                                      "report": V_REPORT}}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": itens}],
        # painel "Filtros" nativo oculto para o leitor: os filtros ficam na coluna lateral de cada página
        "objects": {"outspacePane": [{"properties": {"visible": lit(False), "expanded": lit(False)}}]},
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True},
    })
    ps = paginas()
    gravar(defs / "pages" / "pages.json", {"$schema": SCHEMA + "item/report/definition/pagesMetadata/1.0.0/schema.json",
                                           "pageOrder": [p.nome for p in ps], "activePageName": ps[0].nome})
    for p in ps:
        gravar(defs / "pages" / p.nome / "page.json", {
            "$schema": f"{SCHEMA}item/report/definition/page/{V_PAGE}/schema.json",
            "name": p.nome, "displayName": p.exibicao, "displayOption": "FitToWidth", "height": p.altura, "width": 1280,
            **({"visualInteractions": p.interacoes} if p.interacoes else {}),
            "objects": {"background": [{"properties": {"color": cor(FUNDO), "transparency": lit(0)}}],
                        "outspace": [{"properties": {"color": cor(FUNDO)}}]}})
        for v in p.visuais:
            if not logo and "logo_ibama.png" in json.dumps(v):
                continue
            gravar(defs / "pages" / p.nome / "visuals" / v["name"] / "visual.json", v)
    return escritos
