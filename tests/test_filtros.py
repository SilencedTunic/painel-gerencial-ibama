"""Filtro visível tem de mudar o que a página mostra, ou o próprio visual avisa que não muda (sem rede)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "powerbi"))

import filtros  # noqa: E402


def test_nenhum_filtro_sem_efeito_e_sem_aviso():
    assert filtros.problemas() == []


def test_a_analise_reconhece_quem_responde_e_quem_nao():
    assert filtros.responde("Empenhado no ano", "UF") and filtros.responde("Empenhado no ano", "Área")
    assert not filtros.responde("Dotação atualizada", "UF")           # a dotação é do Ibama inteiro
    assert filtros.responde("Dotação atualizada", "Execução")          # mas segue ação e grupo de despesa
    assert not filtros.responde("Folha do mês", "UF")
    assert not filtros.responde("Contratos vigentes", filtros.CAL)     # retrato de hoje
    assert filtros.responde("Pessoas no Ibama", filtros.CAL)           # pela data de referência
    assert filtros.responde("Multas no FNMA (mês)", "Arrecadação")     # segue os filtros de grupo e parcela
    assert filtros.responde("Focos no ano", "Bioma") and not filtros.responde("Brigadistas em campo", "Bioma")


def test_toda_pagina_declara_os_seus_filtros():
    from gerador.visuais import FILTROS_DA_PAGINA, ORDEM_PAGINAS
    assert set(FILTROS_DA_PAGINA) == set(ORDEM_PAGINAS)


def _limpeza():
    from gerador.paginas import paginas
    from gerador.visuais import RESUMO
    ps = paginas()
    resumo = next(p for p in ps if p.nome == RESUMO)
    return ps, resumo, [v for v in resumo.visuais if "_espelho" in v["name"]]


def _grupo(v):
    return v["visual"].get("syncGroup", {}).get("groupName")


def test_limpar_todas_alcanca_todo_filtro_proprio():
    """Cada filtro próprio de uma página tem um só espelho na Visão geral, do mesmo campo e só dele."""
    ps, resumo, espelhos = _limpeza()
    por_grupo = {_grupo(e): e for e in espelhos}
    assert len(por_grupo) == len(espelhos)
    originais = [(p, v) for p in ps for v in p.visuais if v["visual"]["visualType"] == "slicer"
                 and v not in espelhos and not (_grupo(v) or "").startswith("global_")]
    sem_grupo = [v["name"] for _, v in originais if not _grupo(v)]
    assert len(sem_grupo) == 1 and sem_grupo[0].startswith("ficha_")   # seleção única: o indicador fica
    com_grupo = [(p, v) for p, v in originais if _grupo(v)]
    assert len(com_grupo) == len(espelhos)
    for p, v in com_grupo:
        e = por_grupo[_grupo(v)]
        assert _grupo(v).startswith(f"pagina_{p.nome}_")
        assert e["visual"] == v["visual"]


def test_espelhos_cobertos_e_sem_efeito_na_visao_geral():
    import json
    _, resumo, espelhos = _limpeza()
    fundo = resumo.visuais[0]["position"]
    nomes = {e["name"] for e in espelhos}
    for e in espelhos:
        pos = e["position"]
        assert "isHidden" not in e and pos["z"] < fundo["z"]
        assert pos["x"] >= fundo["x"] and pos["x"] + pos["width"] <= fundo["x"] + fundo["width"]
        assert pos["y"] >= fundo["y"] and pos["y"] + pos["height"] <= fundo["y"] + fundo["height"]
    assert all(v["position"]["z"] > fundo["z"] for v in resumo.visuais[1:] if v["name"] not in nomes)
    com_dado = {v["name"] for v in resumo.visuais if '"SourceRef"' in json.dumps(v)}
    barrados = {(i["source"], i["target"]) for i in resumo.interacoes if i["type"] == "NoFilter"}
    assert barrados == {(o, d) for o in nomes for d in com_dado if o != d}


def test_toda_pagina_com_filtro_tem_o_botao_de_limpar():
    import json
    from gerador.visuais import LIMPAR_PAGINA, LIMPAR_TODAS
    ps, resumo, _ = _limpeza()
    for p in ps:
        botoes = [json.dumps(v["visual"], ensure_ascii=False) for v in p.visuais if "ClearAllSlicers" in json.dumps(v)]
        tem_filtro = any(v["visual"]["visualType"] == "slicer" for v in p.visuais)
        assert len(botoes) == tem_filtro, p.nome
        if botoes:
            assert (LIMPAR_TODAS if p is resumo else LIMPAR_PAGINA) in botoes[0], p.nome
