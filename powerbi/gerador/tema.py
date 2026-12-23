"""Tema do relatório (desenho executivo com a identidade do Ibama) e imagem da régua de cinco cores."""

from __future__ import annotations

from pathlib import Path

from .base import (AGUA, AMARELO, AZUL_ACO, BORDA, BRANCO, CINZA_CLARO, CINZA_ESCURO, FONTE, FUNDO, NAVY,
                   NAVY_CLARO, PRETO, TERRA, VERDE)

# séries: navy primeiro (série única fica sempre navy); depois água, verde, terra e tons claros
CORES_SERIES = [NAVY, AGUA, VERDE, TERRA, AZUL_ACO, NAVY_CLARO, "#7CC4EA", "#7FD18F", "#C98A6A", CINZA_ESCURO,
                "#B9C3DC", "#A7D8F3"]


def solido(c: str) -> dict:
    return {"solid": {"color": c}}


def tema() -> dict:
    return {
        "name": "Ibama executivo",
        "dataColors": CORES_SERIES,
        "background": BRANCO, "foreground": PRETO, "tableAccent": NAVY,
        "good": VERDE, "neutral": AGUA, "bad": TERRA, "maximum": NAVY, "center": AGUA, "minimum": "#E8EEF8",
        "textClasses": {
            "title": {"fontFace": FONTE, "fontSize": 11, "color": NAVY},
            "callout": {"fontFace": FONTE, "fontSize": 24, "color": NAVY},
            "label": {"fontFace": FONTE, "fontSize": 9, "color": CINZA_ESCURO},
            "header": {"fontFace": FONTE, "fontSize": 11, "color": NAVY},
            "largeTitle": {"fontFace": FONTE, "fontSize": 18, "color": NAVY},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": True, "color": solido(BRANCO), "transparency": 0}],
                "border": [{"show": True, "color": solido(BORDA), "radius": 8, "width": 1}],
                "dropShadow": [{"show": False}],
                "visualHeader": [{"show": False}],
                "padding": [{"top": 8, "bottom": 8, "left": 12, "right": 12}],
                "title": [{"show": True, "fontColor": solido(NAVY), "fontSize": 11, "bold": True,
                           "fontFamily": FONTE, "alignment": "left"}],
                "subTitle": [{"fontColor": solido(CINZA_ESCURO), "fontSize": 9, "fontFamily": FONTE}],
                "valueAxis": [{"gridlineColor": solido("#EDF0F5"), "labelColor": solido(CINZA_ESCURO),
                               "fontSize": 9, "showAxisTitle": False}],
                "categoryAxis": [{"labelColor": solido(CINZA_ESCURO), "fontSize": 9, "showAxisTitle": False}],
                "legend": [{"labelColor": solido(CINZA_ESCURO), "fontSize": 9, "position": "Top"}],
                "labels": [{"color": solido(CINZA_ESCURO), "fontSize": 9}],
            }},
            "page": {"*": {"background": [{"color": solido(FUNDO), "transparency": 0}],
                           "outspace": [{"color": solido(FUNDO)}]}},
            "tableEx": {"*": {
                "columnHeaders": [{"fontColor": solido(NAVY), "backColor": solido(BRANCO), "bold": True,
                                   "fontSize": 9, "outline": "BottomOnly", "outlineColor": solido(NAVY)}],
                "values": [{"fontColorPrimary": solido(PRETO), "backColorPrimary": solido(BRANCO),
                            "fontColorSecondary": solido(PRETO), "backColorSecondary": solido("#F7F9FC"),
                            "fontSize": 9}],
                "grid": [{"gridVertical": False, "gridHorizontal": True, "gridHorizontalColor": solido("#EDF0F5"),
                          "outlineColor": solido(CINZA_CLARO)}],
            }},
            "slicer": {"*": {
                "border": [{"show": False}],
                "background": [{"show": False}],
                "header": [{"fontColor": solido(CINZA_ESCURO), "fontSize": 9, "fontFamily": FONTE}],
                "items": [{"fontColor": solido(PRETO), "fontSize": 9, "fontFamily": FONTE}],
            }},
        },
    }


def regua(caminho: Path, largura: int = 1280, altura: int = 6) -> None:
    from PIL import Image
    cores = [VERDE, AGUA, AMARELO, TERRA, AZUL_ACO]
    im = Image.new("RGB", (largura, altura))
    passo = largura // len(cores)
    for i, c in enumerate(cores):
        rgb = tuple(int(c[k:k + 2], 16) for k in (1, 3, 5))
        im.paste(rgb, (i * passo, 0, largura if i == len(cores) - 1 else (i + 1) * passo, altura))
    im.save(caminho)
