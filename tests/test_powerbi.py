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


def test_relatorio_de_gestao_com_fonte():
    import csv
    linhas = list(csv.DictReader((RAIZ.parent / "config" / "multas_relatorio_gestao.csv").open(encoding="utf-8")))
    assert [l["ano"] for l in linhas] == sorted({l["ano"] for l in linhas})
    assert all("p." in l["fonte"] for l in linhas)
