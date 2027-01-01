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


def _paginas():
    sys.path.insert(0, str(RAIZ))
    from gerador.paginas import paginas
    return paginas()


def test_toda_pagina_tem_familia_na_navegacao():
    from gerador.visuais import FAMILIA_DA_PAGINA, ORDEM_PAGINAS
    ps = _paginas()
    assert [p.nome for p in ps] == ORDEM_PAGINAS
    assert all(p.nome in FAMILIA_DA_PAGINA for p in ps)
    assert FAMILIA_DA_PAGINA["sinaflor"] == "fim" and FAMILIA_DA_PAGINA["lai"] == "gestao"


def test_verde_nunca_em_texto():
    """A cor da atividade-fim só entra em preenchimento: verde em texto pequeno não tem contraste (skill)."""
    import json
    from gerador.base import VERDE
    for p in _paginas():
        for v in p.visuais:
            texto = json.dumps(v["visual"].get("objects", {}).get("text", [])) + json.dumps(
                v["visual"].get("objects", {}).get("general", [])) + json.dumps(
                v["visual"].get("visualContainerObjects", {}).get("title", []))
            assert VERDE not in texto, f"{p.nome}/{v['name']}"


def test_coluna_lateral_cabe_na_pagina():
    for p in _paginas():
        fim = max(v["position"]["y"] + v["position"]["height"] for v in p.visuais if v["position"]["x"] < 220)
        assert fim <= p.altura, p.nome


def test_painel_de_filtros_oculto(tmp_path):
    """O painel "Filtros" nativo aparece para todo leitor (Service e Publicar na Web): fica oculto, porque os
    filtros do painel estão na coluna lateral."""
    import json
    pytest.importorskip("PIL")
    sys.path.insert(0, str(RAIZ))
    from gerador import gerar_pbip
    gerar_pbip(tmp_path, None)
    rel = json.loads((tmp_path / "PainelGerencialIbama.Report" / "definition" / "report.json").read_text(encoding="utf-8"))
    props = rel["objects"]["outspacePane"][0]["properties"]
    assert props["visible"]["expr"]["Literal"]["Value"] == "false"


def test_paginas_nao_citam_o_repositorio():
    """O repositório fica na conta pessoal de Adriano: nenhuma página mostra o endereço nem o GitHub."""
    import json
    for p in _paginas():
        for v in p.visuais:
            texto = json.dumps(v, ensure_ascii=False).lower()
            assert "github" not in texto and "silencedtunic" not in texto, f"{p.nome}/{v['name']}"


def test_contornos_do_mapa_iguais_a_dimensao_uf():
    """O mapa casa pela sigla: uma UF sem contorno sumiria sem erro nenhum."""
    import json
    from coletores.areas import UFS
    from gerador.modelo import M_UF
    mapa = json.loads((RAIZ / "recursos" / "brasil_uf.json").read_text(encoding="utf-8"))
    siglas = [g["properties"]["uf"] for o in mapa["objects"].values() for g in o["geometries"]]
    assert sorted(siglas) == sorted(UFS)
    assert all(f'"{uf}"' in M_UF for uf in siglas)


def test_multas_na_atividade_fim_e_focos_com_brigadas():
    import json
    from gerador.visuais import FAMILIA_DA_PAGINA
    ps = {p.nome: json.dumps([v["visual"] for v in p.visuais], ensure_ascii=False) for p in _paginas()}
    assert FAMILIA_DA_PAGINA["multas"] == "fim"
    assert "Brigadistas contratados no ano" in ps["focos"] and "shapeMap" in ps["focos"]
    assert "rigadista" in ps["pessoas"]   # os brigadistas continuam também em Pessoas


def test_recorte_do_orcamento_abre_nas_discricionarias_e_e_o_mesmo_nas_paginas():
    """O filtro abre marcado, num grupo só; na Visão geral e nas Superintendências, todo visual que muda com ele diz o recorte."""
    import json
    import filtros
    from gerador.modelo import RECORTE
    com = {}
    for p in _paginas():
        for v in p.visuais:
            vis = v["visual"]
            if vis["visualType"] == "slicer" and f'"Entity": "{RECORTE}"' in json.dumps(vis, ensure_ascii=False):
                assert "'Ações discricionárias'" in json.dumps(vis["objects"], ensure_ascii=False)
                assert "strictSingleSelect" in json.dumps(vis["objects"]) and p.nome not in com
                com[p.nome] = vis["syncGroup"]["groupName"]
    assert com == dict.fromkeys(("visao", "superintendencias", "orcamento"), "global_recorte")
    for p in (p for p in _paginas() if p.nome in ("visao", "superintendencias")):
        for i, v in enumerate(p.visuais):
            bruto = json.dumps(v["visual"], ensure_ascii=False)
            nomes = [n for n in __import__("re").findall(r'"Property": "([^"]+)"', bruto) if n in filtros.medidas()]
            if "(12 meses)" in bruto or not any(filtros.responde(n, RECORTE) for n in nomes) or '"Var ' in bruto:
                continue
            perto = bruto + (json.dumps(p.visuais[i - 1]["visual"], ensure_ascii=False) if i else "")
            assert "Rótulo " in perto or "Subtítulo " in perto or "Gestão das Superintendências" in perto, (p.nome, nomes)


def test_lista_de_acoes_do_recorte():
    import csv
    linhas = list(csv.DictReader((RAIZ.parent / "config" / "acoes_discricionarias.csv").open(encoding="utf-8")))
    por = {r: {l["acao_codigo"] for l in linhas if l["recorte"] == r} for r in ("Discricionária", "Antecessora", "Demais")}
    assert por["Discricionária"] == set("214M 218R 6925 20WH 214N 214O 2000 21I5 168N".split())   # Adriano, 01/01/2027
    assert por["Antecessora"] == set("6307 6037 20WE 6074 6329 4969 8296 20WG 21EK 21AB".split())
    assert all(l["sucessora"] in por["Discricionária"] for l in linhas if l["recorte"] == "Antecessora")
    assert sum(map(len, por.values())) == len(linhas) and {"20TP", "09HB", "0181", "21BS"} <= por["Demais"]


def test_nenhum_filtro_mostra_em_branco():
    import json
    for p in _paginas():
        for v in p.visuais:
            if v["visual"]["visualType"] == "slicer":
                assert '"Value": "null"' in json.dumps(v["filterConfig"]), f"{p.nome}/{v['name']}"


def test_relatorio_de_gestao_com_fonte():
    import csv
    linhas = list(csv.DictReader((RAIZ.parent / "config" / "multas_relatorio_gestao.csv").open(encoding="utf-8")))
    assert [l["ano"] for l in linhas] == sorted({l["ano"] for l in linhas})
    assert all("p." in l["fonte"] for l in linhas)
