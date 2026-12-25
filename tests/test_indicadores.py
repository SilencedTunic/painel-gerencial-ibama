"""Indicadores institucionais: cálculo, comparação no mesmo período e a regra que obriga fonte nova a entrar no painel."""

import re

import pytest

import atualizar
from coletores.comum import gravar_csv
from gerador.modelo import FONTES_DA_PAGINA, NOMES
from gerador.paginas import SOBRE
from indicadores import calcular
from indicadores.catalogo import DIMENSOES, FONTES_SEM_INDICADOR, INDICADORES, LACUNAS

STATUS = {f: {"ultima_coleta_ok": "2026-12-10T05:00:00-03:00"} for f in atualizar.FONTES}


def dados(tmp_path, **tabelas):
    for arquivo, linhas in tabelas.items():
        gravar_csv(tmp_path / f"{arquivo.replace('__', '/')}.csv", linhas, list(linhas[0]))
    return calcular.Dados(tmp_path, STATUS)


def test_fonte_nova_tem_nome_pagina_e_indicador_ou_motivo():
    com_indicador = {f for i in INDICADORES for f in i.fontes}
    nas_paginas = {f for pagina, fontes in FONTES_DA_PAGINA.items() if pagina != "visão" for f in fontes}
    for f in atualizar.FONTES:
        assert f in NOMES, f"{f}: sem nome em modelo.NOMES"
        assert f in nas_paginas or f == "cadastro", f"{f}: sem página em modelo.FONTES_DA_PAGINA"
        assert (f in com_indicador) != (f in FONTES_SEM_INDICADOR), f"{f}: indicador ou motivo, um dos dois"
    assert com_indicador <= set(atualizar.FONTES)


def test_catalogo_completo_e_sem_travessao():
    assert len({i.id for i in INDICADORES}) == len(INDICADORES)
    for i in INDICADORES:
        assert callable(getattr(calcular, i.id)), i.id
        assert i.dimensao in DIMENSOES and all((i.nome, i.pergunta, i.formula, i.limites, i.fonte, i.tema))
    ordem = [list(DIMENSOES).index(i.dimensao) for i in INDICADORES]
    assert ordem == sorted(ordem) and set(ordem) == set(range(len(DIMENSOES)))
    texto = " ".join([str(i) for i in INDICADORES] + [" ".join(l) for l in LACUNAS] + [t for _, t in SOBRE])
    assert not re.search("[\u2013\u2014]", texto)


def test_todos_os_anos_cortados_no_ultimo_mes_encerrado(tmp_path):
    focos = [{"mes_ref": f"{a}-{m:02d}", "uf": "AC", "bioma": "Amazônia", "focos": 10, "arquivo": "x"}
             for a in (2024, 2025, 2026) for m in range(1, 13)]
    linhas = [l for l in calcular.focos_calor(dados(tmp_path, atividade_fim__focos_calor=focos)) if l["nivel"] == "Total"]
    assert [(l["ano"], l["numerador"], l["numerador_ano"]) for l in linhas] == [
        (2024, 110, 120), (2025, 110, 120), (2026, 110, "")]   # coleta em 10/12: dezembro ainda corria
    assert linhas[-1]["periodo"] == "jan a nov/2026" and linhas[-1]["data_ref"] == "2026-11-30"


def test_em_janeiro_a_referencia_e_o_ano_que_fechou(tmp_path):
    d = dados(tmp_path, atividade_fim__focos_calor=[
        {"mes_ref": m, "uf": "AC", "bioma": "x", "focos": 5, "arquivo": "x"} for m in ("2025-12", "2026-12", "2027-01")])
    d.status = {"focos": {"ultima_coleta_ok": "2027-01-03T05:00:00-03:00"}}
    ultimo = [l for l in calcular.focos_calor(d) if l["nivel"] == "Total"][-1]
    assert (ultimo["ano"], ultimo["periodo"], ultimo["numerador_ano"]) == (2026, "2026", 5)


def test_prodes_so_com_os_seis_biomas_e_razao_por_uf_so_acima_de_100_km2(tmp_path):
    prodes = [{"ano_prodes": a, "bioma": f"b{b}", "uf": uf, "area_km2": km2} for a in (2024, 2025) for b in range(6)
              for uf, km2 in (("PA", 100), ("PR", 1))]
    prodes.append({"ano_prodes": 2026, "bioma": "b0", "uf": "PA", "area_km2": 1})
    autos = [{"mes_ref": m, "uf": uf, "tipo_infracao": "Flora", "cancelado": c, "com_embargo": "Sim", "autos": 6}
             for m, c in (("2024-08", "Não"), ("2025-07", "Não"), ("2025-08", "Não"), ("2025-01", "Sim"))
             for uf in ("PA", "PR")]
    d = dados(tmp_path, atividade_fim__prodes_desmatamento=prodes, atividade_fim__autos_infracao=autos)
    linhas = {(l["uf"], l["ano"]): l for l in calcular.autos_flora_area(d)}
    assert max(a for _, a in linhas) == 2025                # 2026 só tem um bioma
    assert linhas["PA", 2025]["numerador"] == 1200          # 08/2024 e 07/2025, sem o cancelado; vezes 100
    assert linhas["", 2025]["denominador"] == 606
    assert ("PR", 2025) not in linhas


def test_indicador_que_falha_mantem_a_versao_anterior(tmp_path):
    antes = [{"indicador": "focos_calor", "nivel": "Total", "ano": "2025"}]
    linhas, avisos = calcular.calcular(calcular.Dados(tmp_path, STATUS), antes)
    assert linhas == antes
    assert any("focos_calor" in a and "mantida" in a for a in avisos) and len(avisos) == len(INDICADORES)


@pytest.mark.parametrize("mes, texto", [(1, "jan/2026"), (11, "jan a nov/2026"), (12, "2026")])
def test_periodo(mes, texto):
    assert calcular.periodo(2026, mes) == texto
