"""Indicadores institucionais: cálculo, comparação no mesmo período e a regra que obriga fonte nova a entrar no painel."""

import re

import pytest

import atualizar
from coletores.comum import gravar_csv
from gerador.modelo import FONTES_DA_PAGINA, NOMES
from gerador.paginas import SOBRE
from indicadores import calcular
from indicadores.catalogo import FONTES_SEM_INDICADOR, GRUPOS, INDICADORES, ORDEM_GRUPOS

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
        assert i.area in GRUPOS and all((i.nome, i.pergunta, i.formula, i.limites, i.fonte))
    ordem = [ORDEM_GRUPOS.index(i.grupo) for i in INDICADORES]
    assert ordem == sorted(ordem) and set(ordem) == set(range(len(ORDEM_GRUPOS)))
    texto = " ".join([str(i) for i in INDICADORES] + [t for _, t in SOBRE])
    assert not re.search("[\u2013\u2014]", texto)
    assert "experimental" not in texto.lower() and "a confirmar" not in texto.lower()   # decisão de Adriano, 25/12/2026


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


def execucao(mes, empenhado=0, liquidado=0, pago=0, rap_pagos=0, grupo="3"):
    return {"mes": mes, "codigo_uo": "44201", "codigo_ug": "193099", "acao_codigo": "214N", "grupo_codigo": grupo,
            "elemento_codigo": "39", "empenhado": empenhado, "liquidado": liquidado, "pago": pago, "rap_pagos": rap_pagos}


def test_liquidado_sem_pessoal_e_restos_sobre_o_que_ficou_do_ano_anterior(tmp_path):
    d = dados(tmp_path, orcamento__execucao_mensal=[
        execucao("2025-03", 100, 80, 60), execucao("2026-03", 200, 50, 40, 30), execucao("2026-03", 900, 900, 900, grupo="1"),
        execucao("2026-12", 0, 100, 100, 5)])   # coleta em 10/12: dezembro ainda corria
    liquidado = {l["ano"]: (l["numerador"], l["denominador"]) for l in calcular.liquidado_empenhado(d)}
    assert liquidado == {2025: (8000, 100), 2026: (5000, 200)}
    restos = {l["ano"]: (l["numerador"], l["denominador"]) for l in calcular.restos_pagos(d)}
    assert restos[2026] == (3000, 40)   # empenhado 100 menos pago 60 em 2025


def test_dotacao_empenhada_so_com_as_discricionarias_e_as_antecessoras(tmp_path):
    d = dados(tmp_path, orcamento__execucao_mensal=[
        {**execucao("2026-03", e, 0, 0), "codigo_uo": "44201", "acao_codigo": a} for a, e in (("214N", 50), ("21EK", 10), ("20TP", 900))],
        orcamento__orcamento_despesa=[{"ano": 2026, "grupo_despesa_codigo": g, "acao_codigo": a, "dotacao_atualizada": v}
                                      for a, g, v in (("214N", "3", 80), ("214N", "9", 500), ("21EK", "3", 20), ("20TP", "1", 1000))])
    assert [(l["numerador"], l["denominador"]) for l in calcular.dotacao_empenhada(d)] == [(6000, 100)]


def test_superintendencias_so_com_local_de_90_por_cento_dos_efetivos(tmp_path):
    base = {"cedidos": 10, "nas_supes": 60, "mais_30_anos": 20, "com_tempo": 100}
    d = dados(tmp_path, historico__efetivos_junho=[
        {"ano": 2023, "efetivos": 100, **base, "com_local": 66}, {"ano": 2024, "efetivos": 100, **base, "com_local": 90}])
    assert [(l["ano"], l["numerador"], l["denominador"]) for l in calcular.efetivos_supes(d)] == [(2024, 6000, 90)]
    assert [l["ano"] for l in calcular.cedidos(d)] == [2023, 2024]
    assert calcular.cedidos(d)[0]["denominador"] == 110


def test_pca_fim_de_ano_so_com_planos_de_anos_encerrados(tmp_path):
    d = dados(tmp_path, pca__pca_itens=[{"ano_pca": a, "data_prevista_formalizacao": x} for a, x in (
        (2025, "2025-03-01"), (2025, "2025-11-01"), (2025, ""), (2026, "2026-12-01"), (2027, "2027-12-01"))])
    assert [(l["ano"], l["numerador"], l["denominador"]) for l in calcular.pca_fim_de_ano(d)] == [(2025, 100, 2)]


@pytest.mark.parametrize("base, periodo", [("2026-12-20", "jan a nov/2026"), ("2026-12-31", "jan a nov/2026"),
                                           ("2027-01-19", "jan a nov/2026"), ("2027-01-20", "2026")])
def test_viagens_seguem_a_data_da_base_do_portal_e_nao_a_da_coleta(tmp_path, base, periodo):
    d = dados(tmp_path, viagens__viagens_resumo=[
        {"ano": a, "mes": m, "viagens": 10, "urgente": "Sim"} for a in (2025, 2026) for m in range(1, 13)])
    d.status = {"viagens": {"ultima_coleta_ok": "2027-01-21T05:00:00-03:00", "referencia": base}}
    assert calcular.viagens_urgentes(d)[-1]["periodo"] == periodo


@pytest.mark.parametrize("base, periodo", [("2026-12-25", "jan a nov/2026"), ("2026-12-31", "2026"), ("2027-01-04", "2026")])
def test_deter_so_conta_o_mes_quando_a_base_chega_ao_fim_dele(tmp_path, base, periodo):
    d = dados(tmp_path, atividade_fim__deter_alertas=[
        {"mes_ref": f"{a}-{m:02d}", "uf": "PA", "grupo": "Desmatamento", "area_km2": 1} for a in (2025, 2026) for m in range(1, 13)])
    d.status = {"deter": {"ultima_coleta_ok": "2027-01-06T05:00:00-03:00", "referencia": base}}
    assert calcular.alertas_deter(d)[-1]["periodo"] == periodo


def test_lai_espera_o_prazo_de_resposta_e_nao_conta_dias_de_pedido_sem_resposta(tmp_path):
    d = dados(tmp_path, atividade_fim__lai_pedidos=[
        {"mes": m, "pedidos": n, "dias_resposta": dias, "no_prazo": p} for m, n, dias, p in (
            ("2026-11", 2, 30, "Sim"), ("2026-11", 3, 0, "Sem resposta"), ("2026-12", 1, 1, "Sim"))])
    d.status = {"lai": {"ultima_coleta_ok": "2027-01-01T05:00:00-03:00", "referencia": "2026-12-30"}}
    assert [(l["periodo"], l["numerador"], l["denominador"]) for l in calcular.lai_dias(d)] == [("jan a nov/2026", 30, 2)]
    d.status["lai"]["referencia"] = "2027-01-30"
    assert [(l["periodo"], l["numerador"], l["denominador"]) for l in calcular.lai_dias(d)] == [("2026", 31, 3)]
