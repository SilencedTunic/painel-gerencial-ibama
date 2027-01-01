"""Confere o modelo aberto no Power BI Desktop contra os CSVs: calcula cada número em Python, por outro caminho, e compara com
o DAX em vários cenários de filtro. Ferramenta de manutenção (precisa de pandas; não roda no GitHub Actions).

Uso: abrir o projeto de teste no Desktop, atualizar (powerbi/dax.ps1 -Atualizar) e
     python powerbi/conferir.py <pasta com os CSVs> [--ate AAAA-MM-DD]
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
T_ANO, T_MES, T_REG, T_UF, T_TIPO, T_AREA = ("'Calendário'[ano]", "'Calendário'[mes]", "UF[regiao]", "UF[uf]",
                                             "'Área'[tipo_area]", "'Área'[area_sigla]")
T_REC, SO, TUDO = "'Recorte do orçamento'[recorte]", "Ações discricionárias", "Todas as despesas"
with (AQUI.parent / "config/acoes_discricionarias.csv").open(encoding="utf-8") as arq:
    DISCRICIONARIAS = {l["acao_codigo"] for l in csv.DictReader(arq) if l["recorte"] != "Demais"}
# nome -> filtros globais {coluna do modelo: valor}
CENARIOS = {
    "sem filtro": {}, "ano 2025": {T_ANO: 2025}, "2025, março": {T_ANO: 2025, T_MES: 3}, "ano 2024": {T_ANO: 2024},
    "UF PA": {T_UF: "PA"}, "região Norte": {T_REG: "Norte"}, "Superintendências": {T_TIPO: "Superintendência"},
    "área Supes-MT": {T_AREA: "Supes-MT"}, "2025 em MT": {T_ANO: 2025, T_UF: "MT"},
    "só discricionárias": {T_REC: SO}, "todas as despesas": {T_REC: TUDO}, "discricionárias, 2020": {T_REC: SO, T_ANO: 2020},
    "ano 2026": {T_ANO: 2026}, "2026 no AM": {T_ANO: 2026, T_UF: "AM"}, "2026 em MT": {T_ANO: 2026, T_UF: "MT"},
    "discricionárias no PA": {T_REC: SO, T_UF: "PA"}, "discricionárias no DF, 2025": {T_REC: SO, T_UF: "DF", T_ANO: 2025},
}


# dias que os registros de cada mês levam para chegar à base (decisão de 01/01/2027; escrito de novo aqui, de propósito)
ESPERA = {"viagens": 20, "lai": 30, "sinaflor": 25, "deter": 0}
EM_PONTOS = {"embargo_flora"}   # indicador por UF medido em %: a variação sai em pontos percentuais
FONTES_COMPLETO = ["orcamento_mensal", "receitas", "licitacoes", "viagens", "lai", "sinaflor", "focos", "deter", "autos", "embargos"]


class Base:
    def __init__(self, pasta: Path):
        self.pasta = pasta
        self.cache: dict[str, pd.DataFrame] = {}
        sys.path.insert(0, str(AQUI))
        from gerador.modelo import UFS
        self.regiao = {u: r for u, _, r in UFS}
        u = self.ler("cadastro/uasgs.csv")
        self.ug = {c: (uf, a) for c, uf, a in zip(u.codigo_uasg, u.uf, u.area_sigla)}

    def ler(self, arq: str) -> pd.DataFrame:
        if arq not in self.cache:
            self.cache[arq] = pd.read_csv(self.pasta / arq, dtype=str, keep_default_na=False)
        return self.cache[arq]

    def fato(self, arq, data, valores=(), local=None, uf=None, area=None) -> pd.DataFrame:
        """CSV com _data (1º dia do mês ou dia), _uf, _area e valores numéricos."""
        chave = f"{arq}|{data}|{local}|{uf}|{area}"
        if chave in self.cache:
            return self.cache[chave]
        d = self.ler(arq).copy()
        for v in valores:
            d[v] = pd.to_numeric(d[v]).fillna(0)
        if data:
            t = d[data].str.replace("-", "")
            d["_data"] = pd.to_datetime(t.where(t.str.len() == 8, t + "01"), format="%Y%m%d", errors="coerce")
        if local:
            d["_uf"] = d[local].map(lambda c: self.ug.get(c, ("", ""))[0])
            d["_area"] = d[local].map(lambda c: self.ug.get(c, ("", ""))[1])
        if uf:
            d["_uf"] = d[uf]
        if area:
            d["_area"] = d[area]
        self.cache[chave] = d
        return d

    def recortar(self, d: pd.DataFrame, cen: dict) -> pd.DataFrame:
        """Filtros de local e o recorte do orçamento; tabela sem a coluna ignora o filtro que não chega a ela."""
        if cen.get(T_REC) == SO and "acao_codigo" in d:
            d = d[d.acao_codigo.isin(DISCRICIONARIAS)]
        if "_uf" in d:
            if T_UF in cen:
                d = d[d._uf == cen[T_UF]]
            if T_REG in cen:
                d = d[d._uf.map(self.regiao) == cen[T_REG]]
        if "_area" in d:
            if T_AREA in cen:
                d = d[d._area == cen[T_AREA]]
            if T_TIPO in cen:
                d = d[d._area.str.startswith("Supes-") == (cen[T_TIPO] == "Superintendência")]
        return d


def no_periodo(d, cen):
    if T_ANO in cen:
        d = d[d._data.dt.year == cen[T_ANO]]
    if T_MES in cen:
        d = d[d._data.dt.month == cen[T_MES]]
    return d


def referencia(d, cen):
    return no_periodo(d, cen)._data.max()


def fim_do_mes(t):
    return t + pd.offsets.MonthEnd(0)


def janela(d, ref, modo):
    if pd.isna(ref):
        return d.iloc[0:0]
    if modo == "ano":
        return d[(d._data >= pd.Timestamp(ref.year, 1, 1)) & (d._data <= fim_do_mes(ref))]
    if modo == "mes":
        return d[(d._data.dt.year == ref.year) & (d._data.dt.month == ref.month)]
    raise ValueError(modo)


def esperado(b: Base, cen: dict) -> dict[str, float | None]:
    e: dict[str, float | None] = {}

    def soma(nome, d, col, modo, filtro=None, fator=1.0, ref=None):
        r = b.recortar(d, cen)
        ref = referencia(r, cen) if ref is None else ref
        x = janela(r, ref, modo)
        if filtro is not None:
            x = x[filtro(x)]
        e[nome] = float(x[col].sum() * fator) if len(x) else None
        return e[nome]

    def razao(nome, a, c):
        e[nome] = a / c if a is not None and c else None

    # orçamento
    x = b.fato("orcamento/execucao_mensal.csv", "mes", ("empenhado", "liquidado", "pago", "rap_pagos"), local="codigo_ug")
    for col, rot in (("empenhado", "Empenhado"), ("liquidado", "Liquidado"), ("pago", "Pago"), ("rap_pagos", "RAP pagos")):
        soma(f"{rot} no ano", x, col, "ano")
    ref = referencia(b.recortar(x, cen), cen)
    o = b.fato("orcamento/orcamento_despesa.csv", None, ("dotacao_atualizada",))
    o = b.recortar(o[(o.ano == str(ref.year)) & (o.grupo_despesa_codigo != "9")], cen) if not pd.isna(ref) else o.iloc[0:0]
    e["Dotação atualizada"] = float(o.dotacao_atualizada.sum()) if len(o) else None
    for col, rot in (("empenhado", "% empenhado"), ("pago", "% pago")):
        n = janela(b.recortar(x, {k: v for k, v in cen.items() if k == T_REC}), ref, "ano")
        razao(rot, float(n[n.codigo_uo == "44201"][col].sum()), e["Dotação atualizada"])
    # arrecadação
    a = b.fato("receitas/arrecadacao_mensal.csv", "mes", ("realizado", "previsto"))
    multas = lambda t: t.grupo.isin(["Multas ambientais", "Multas (legislação específica)"])
    soma("Arrecadado no ano", a, "realizado", "ano")
    soma("Multas arrecadado no ano", a, "realizado", "ano", multas)
    soma("TCFA arrecadado no ano", a, "realizado", "ano", lambda t: t.grupo == "TCFA")
    ra = referencia(a, cen)
    razao("% da previsão", e["Arrecadado no ano"], float(a[a.ano == str(ra.year)].previsto.sum()))
    f = b.fato("receitas/arrecadacao_outros_orgaos.csv", "mes", ("realizado",))
    soma("Multas no FNMA no ano", f, "realizado", "ano", lambda t: t.orgao.str.startswith("Fundo"), ref=ra)
    soma("TCFA na União no ano", f, "realizado", "ano", lambda t: t.orgao.str.startswith("União"), ref=ra)
    # pessoas
    p = b.fato("pessoas/forca_trabalho.csv", "mes", ("pessoas",), uf="uf_unidade", area="area_sigla")
    soma("Pessoas no Ibama", p, "pessoas", "mes", lambda t: t.em_exercicio_no_ibama == "Sim")
    soma("Efetivos", p, "pessoas", "mes", lambda t: t.categoria == "Efetivo")
    soma("Brigadistas", p, "pessoas", "mes", lambda t: t.categoria == "Temporário: brigadista")
    soma("Cedidos", p, "pessoas", "mes", lambda t: t.categoria == "Cedido a outro órgão")
    fo = b.fato("pessoas/folha.csv", "mes", ("remuneracao_basica_bruta",))
    soma("Folha do mês", fo, "remuneracao_basica_bruta", "mes")
    # contratos
    c = b.fato("contratos/contratos_vigentes.csv", None, ("valor_global", "dias_para_vencer"), local="codigo_ug")
    c = b.recortar(c[c.eh_empenho == "False"], cen)
    e["Contratos vigentes"] = len(c) or None
    e["Valor global vigente"] = float(c.valor_global.sum()) if len(c) else None
    e["Vencem em 90 dias"] = int((c.dias_para_vencer <= 90).sum()) or None
    # PCA: o ano escolhido ou, sem filtro de ano, o corrente
    pc = b.recortar(b.fato("pca/pca_itens.csv", None, ("valor_total",), local="codigo_uasg"), cen)
    pc = pc[pc.ano_pca == str(cen.get(T_ANO, pd.Timestamp.today().year))]
    e["Itens do PCA"] = len(pc) or None
    e["Valor planejado"] = float(pc.valor_total.sum()) if len(pc) else None
    # licitações
    li = b.fato("licitacoes/contratacoes_14133.csv", "data_publicacao", ("valor_homologado", "valor_estimado"),
                local="codigo_uasg")
    li["_1"] = 1
    n = soma("Contratações no ano", li, "_1", "ano")
    soma("Valor homologado no ano", li, "valor_homologado", "ano")
    razao("% contratação direta", soma("Contratações diretas no ano", li, "_1", "ano",
                                       lambda t: t.contratacao_direta == "True"), n)
    # viagens
    v = b.fato("viagens/viagens_resumo.csv", "_ref", ("viagens", "valor_total"), local="codigo_ug") if "_ref" in b.ler(
        "viagens/viagens_resumo.csv") else None
    if v is None:
        bruto = b.ler("viagens/viagens_resumo.csv")
        bruto["_ref"] = bruto.ano + "-" + bruto.mes.str.zfill(2)
        v = b.fato("viagens/viagens_resumo.csv", "_ref", ("viagens", "valor_total"), local="codigo_ug")
    soma("Viagens no ano", v, "viagens", "ano")
    soma("Gasto com viagens no ano", v, "valor_total", "ano")
    urg = soma("_urg", v, "viagens", "ano", lambda t: t.urgente == "Sim")
    com = soma("_com", v, "viagens", "ano", lambda t: t.urgente.isin(["Sim", "Não"]))
    razao("% urgentes", urg, com)
    ate10 = soma("_10", v, "viagens", "ano", lambda t: t.antecedencia_passagem.str[:2].isin(["1.", "2."]))
    todas = soma("_t", v, "viagens", "ano", lambda t: t.antecedencia_passagem.str[:2].isin(["1.", "2.", "3.", "4.", "5."]))
    razao("% passagem até 10 dias", ate10, todas)
    # quem viaja
    arq = "viagens/viajantes_mes.csv"
    if "_ref" not in b.ler(arq):
        bruto = b.ler(arq)
        bruto["_ref"] = bruto.ano + "-" + bruto.mes.str.zfill(2)
        lista = b.ler("viagens/viajantes.csv")
        bruto["_lista"] = bruto.chave.isin(set(lista[lista.na_lista == "Sim"].chave))
    v = b.fato(arq, "_ref", ("viagens", "realizadas", "urgentes", "com_urgencia", "dias_fora", "valor_total", "valor_diarias",
                             "valor_passagens"), local="codigo_ug")
    v = b.recortar(v, cen)
    x = janela(v, referencia(v, cen), "ano")
    na_lista = x[x._lista]
    foi = na_lista[na_lista.realizadas > 0]
    n = foi.chave.nunique() or None
    e["Viajantes no ano"] = n
    for col, rot in (("realizadas", "Viagens realizadas"), ("dias_fora", "Dias fora"), ("valor_total", "Gasto dos viajantes"),
                     ("valor_diarias", "Diárias dos viajantes"), ("valor_passagens", "Passagens dos viajantes")):
        e[f"{rot} no ano"] = float(x[col].sum()) if len(x) else None
    for col, rot in (("realizadas", "Viagens por pessoa"), ("dias_fora", "Dias fora por pessoa"),
                     ("valor_total", "Gasto por pessoa")):
        razao(rot, float(na_lista[col].sum()), n)
    razao("Custo por dia fora", e["Gasto dos viajantes no ano"], e["Dias fora no ano"])
    razao("% urgentes do viajante", float(x.urgentes.sum()), float(x.com_urgencia.sum()))
    e["Viajantes por faixa de dias"] = n   # sem faixa escolhida, todas
    s = no_periodo(v, cen)
    s = s[s._lista].groupby("chave").valor_total.sum().sort_values(ascending=False)
    k = -(-len(s) // 10)
    e["% do gasto nos 10% que mais gastam"] = float(s.iloc[:k].sum() / s.sum()) if len(s) >= 20 else None
    d = b.fato("viagens/viajantes_destinos.csv", "ano_ref", ("viagens",), local="codigo_ug") if "ano_ref" in b.ler(
        "viagens/viajantes_destinos.csv") else None
    if d is None:
        b.ler("viagens/viajantes_destinos.csv")["ano_ref"] = b.ler("viagens/viajantes_destinos.csv").ano + "-01"
        d = b.fato("viagens/viajantes_destinos.csv", "ano_ref", ("viagens",), local="codigo_ug")
    d = b.recortar(d, cen)
    e["Viagens da pessoa ao destino"] = float(d[d._data.dt.year == x._data.max().year].viagens.sum()) if len(x) else None
    # estrutura
    e["Unidades"] = len(b.recortar(b.fato("siorg/unidades.csv", None, uf="uf", area="sigla_nivel1"), cen)) or None
    # LAI
    q = b.fato("atividade_fim/lai_pedidos.csv", "mes", ("pedidos", "dias_resposta"))
    soma("Pedidos LAI no ano", q, "pedidos", "ano")
    sim, nao = (soma(f"_{x}", q, "pedidos", "ano", lambda t, x=x: t.no_prazo == x) for x in ("Sim", "Não"))
    razao("% no prazo", sim, (sim or 0) + (nao or 0))
    razao("Tempo médio de resposta", soma("_d", q, "dias_resposta", "ano"),
          soma("_r", q, "pedidos", "ano", lambda t: t.faixa_resposta != "5. Sem resposta"))
    # atividade-fim
    s = b.fato("atividade_fim/sinaflor.csv", "mes_ref", ("autorizacoes", "area_ha"), uf="uf", area="area_sigla")
    soma("Autorizações no ano", s, "autorizacoes", "ano")
    soma("Área autorizada no ano", s, "area_ha", "ano", lambda t: (t.tipo_atividade != "PMFS/POA") & (t.alerta_qualidade == ""))
    soma("Autorizações do Ibama no ano", s, "autorizacoes", "ano", lambda t: t.emissor_ibama == "Sim")
    fc = b.fato("atividade_fim/focos_calor.csv", "mes_ref", ("focos",), uf="uf")
    soma("Focos no ano", fc, "focos", "ano")
    br = b.fato("atividade_fim/brigadistas.csv", "mes_ref", ("brigadistas",), uf="uf")
    soma("Brigadistas em campo", br, "brigadistas", "mes")
    rb = referencia(b.recortar(br, cen), cen)
    ano = janela(b.recortar(br, cen), rb, "ano")
    e["Pico de brigadistas no ano"] = float(ano.groupby("_data").brigadistas.sum().max()) if len(ano) else None
    cb = b.fato("atividade_fim/brigadistas_contratos.csv", "mes_ingresso", ("contratos",), uf="uf")
    soma("Brigadistas contratados no ano", cb, "contratos", "ano", ref=rb)
    dt = b.fato("atividade_fim/deter_alertas.csv", "mes_ref", ("alertas", "area_km2"), uf="uf")
    soma("Alertas DETER no ano", dt, "alertas", "ano")
    soma("Área desmatada DETER no ano", dt, "area_km2", "ano", lambda t: t.grupo == "Desmatamento")
    # último ano que todos os biomas já têm até o fim do período escolhido; a UF não conta
    fim = fim_do_mes(pd.Timestamp(cen.get(T_ANO, 2030), cen.get(T_MES, 12), 1))
    pr = b.fato("atividade_fim/prodes_desmatamento.csv", "data_ref", ("area_km2",), uf="uf")
    pr = pr[pr._data <= fim]
    ap = pr.groupby("bioma")._data.max().min().year if len(pr) else None
    pr = b.recortar(b.fato("atividade_fim/prodes_desmatamento.csv", "data_ref", ("area_km2",), uf="uf"), cen)
    e["Desmatamento PRODES no ano anterior"] = float(pr[pr._data.dt.year == ap - 1].area_km2.sum()) if ap else None
    e["Desmatamento PRODES no ano"] = float(pr[pr._data.dt.year == ap].area_km2.sum()) if ap else None
    au = b.fato("atividade_fim/autos_infracao.csv", "mes_ref", ("autos", "valor_multas"), uf="uf")
    val, flora = (lambda t: t.cancelado == "Não"), (lambda t: (t.cancelado == "Não") & (t.tipo_infracao == "Flora"))
    soma("Autos no ano", au, "autos", "ano", val)
    soma("Multas aplicadas no ano", au, "valor_multas", "ano", val)
    soma("Autos de Flora no ano", au, "autos", "ano", flora)
    soma("Multas em Flora no ano", au, "valor_multas", "ano", flora)
    em = b.fato("atividade_fim/embargos.csv", "mes_ref", ("termos", "area_ha"), uf="uf")
    soma("Embargos no ano", em, "termos", "ano")
    soma("Área embargada no ano", em, "area_ha", "ano", fator=0.01)
    if ap:
        px = lambda d: b.recortar(d, cen)[lambda t: (t._data > pd.Timestamp(ap - 1, 7, 31)) & (t._data <= pd.Timestamp(ap, 7, 31))]
        k = px(au)
        e["Autos de Flora no último ano PRODES"] = float(k[flora(k)].autos.sum()) or None
        km2 = e["Desmatamento PRODES no ano"]   # abaixo de 100 km² o painel não mostra a razão
        razao("Autos de Flora por 100 km²", e["Autos de Flora no último ano PRODES"], km2 / 100 if km2 >= 100 else None)
    # multas (nacional): 12 meses encerrados e razão de cinco anos corrigida
    if T_ANO not in cen and T_MES not in cen:
        st = b.ler("_status.csv").set_index("fonte")
        fechado = []
        for d, fonte in ((b.recortar(au, cen), "autos"), (a, "receitas")):
            r, col = d._data.max(), pd.Timestamp(st.loc[fonte, "ultima_coleta_ok"][:10])
            fechado.append(fim_do_mes(r) if fim_do_mes(r) < col else r - pd.offsets.MonthEnd(1))
        fim = min(fechado)
        ini = fim - pd.offsets.MonthEnd(12)
        doze = lambda d: d[(d._data > ini) & (d._data <= fim)]
        lav, pag, fn = au[val(au)], a[multas(a)], f[f.orgao.str.startswith("Fundo")]
        e["Multas lavradas em 12 meses"] = float(doze(lav).valor_multas.sum())
        e["Multas arrecadadas em 12 meses"] = float(doze(pag).realizado.sum() + doze(fn).realizado.sum())
        ip = {int(y): float(i) for y, i in zip(a.ano, a.ipca_fator)}
        cinco = lambda d, col: sum(d[d._data.dt.year == y][col].sum() * ip[y] for y in range(fim.year - 4, fim.year + 1))
        razao("Arrecadado a cada R$ 100 lavrados", 100 * (cinco(pag, "realizado") + cinco(fn, "realizado")),
              cinco(lav, "valor_multas"))
    superintendencias(b, cen, e)
    return {k: v for k, v in e.items() if not k.startswith("_")}


def superintendencias(b: Base, cen: dict, e: dict) -> None:
    """Medidas "Supes: ...": só unidades das Superintendências; o mês de referência é o da seleção inteira, com a Sede."""
    def supes(rot, d, col, modo="ano", filtro=None):
        r = b.recortar(d, cen)
        ref = referencia(r, cen)
        r = r[r._area.str.startswith("Supes-")]
        r = r if filtro is None else r[filtro(r)]
        for atras, nome in ((0, rot), (1, f"{rot} anterior" if modo == "ano" else f"{rot} há 12 meses")):
            x = janela(r, ref if pd.isna(ref) else ref - pd.DateOffset(years=atras), modo)
            e[f"Supes: {nome}"] = float(x[col].sum()) if len(x) else None
    x = b.fato("orcamento/execucao_mensal.csv", "mes", ("empenhado", "liquidado", "pago", "rap_pagos"), local="codigo_ug")
    v = b.fato("viagens/viagens_resumo.csv", "_ref", ("viagens", "valor_total"), local="codigo_ug")
    li = b.fato("licitacoes/contratacoes_14133.csv", "data_publicacao", ("valor_homologado", "valor_estimado"), local="codigo_uasg")
    p = b.fato("pessoas/forca_trabalho.csv", "mes", ("pessoas",), uf="uf_unidade", area="area_sigla")
    supes("Empenhado no ano", x, "empenhado")
    supes("Pago no ano", x, "pago")
    supes("Viagens no ano", v, "viagens")
    supes("Gasto com viagens no ano", v, "valor_total")
    supes("Contratações no ano", li, "_1")
    supes("Pessoas no Ibama", p, "pessoas", "mes", lambda t: t.em_exercicio_no_ibama == "Sim")
    supes("Efetivos", p, "pessoas", "mes", lambda t: t.categoria == "Efetivo")
    c = b.fato("contratos/contratos_vigentes.csv", None, ("valor_global", "dias_para_vencer"), local="codigo_ug")
    c = b.recortar(c[(c.eh_empenho == "False") & c._area.str.startswith("Supes-")], cen)
    e["Supes: Contratos vigentes"] = len(c) or None
    e["Supes: Vencem em 90 dias"] = int((c.dias_para_vencer <= 90).sum()) or None
    e["Supes: Valor global vigente"] = float(c.valor_global.sum()) if len(c) else None
    pc = b.recortar(b.fato("pca/pca_itens.csv", None, ("valor_total",), local="codigo_uasg"), cen)
    pc = pc[(pc.ano_pca == str(referencia(b.recortar(x, cen), cen).year)) & pc._area.str.startswith("Supes-")]
    e["Supes: Valor planejado"] = float(pc.valor_total.sum()) if len(pc) else None


def conferir_superintendencias(b: Base) -> tuple[int, int]:
    """Os indicadores de cada UF contra a média dela e o último mês completo de cada fonte."""
    v = b.ler("indicadores/valores.csv").copy()
    v["x"], v["ano"] = pd.to_numeric(v.numerador) / pd.to_numeric(v.denominador), v.ano.astype(int)
    r = dax({"uf": "EVALUATE SUMMARIZECOLUMNS(Indicadores[indicador], UF[uf], \"v\", [Ind da UF], \"m\", [Ind média da UF], "
                   "\"t\", [Ind variação da UF], \"s\", [Ind sufixo])",
             "f": "EVALUATE ROW(" + ", ".join(f'"{f}", [Completo {f}]' for f in FONTES_COMPLETO) + ")"})
    painel = {(l[0], l[1]): l[2:] for l in r["uf"]}
    st = b.ler("_status.csv").set_index("fonte")
    difere = total = 0
    for i, d in v.groupby("indicador"):
        ref = d[d.nivel == "Total"].ano.max()
        for uf, k in d[(d.nivel == "UF") & d.uf.isin(list(b.regiao))].groupby("uf"):
            t = k.set_index("ano").x
            antes = [t[a] for a in range(ref - 5, ref) if a in t.index]
            for x, y in zip([t.get(ref), sum(antes) / len(antes) if len(antes) >= 3 else None], painel.get((i, uf), [None] * 4)):
                total += 1
                if abs((x or 0) - (y or 0)) > max(1e-6 * abs(x or 0), 1e-4):
                    difere += 1
                    print(f"    {i}, {uf}: CSV {x} x painel {y}")
            if t.get(ref) is not None and len(antes) >= 3:
                media = sum(antes) / len(antes)
                x = t[ref] - media if i in EM_PONTOS else 100 * (t[ref] - media) / media
                texto = str(painel.get((i, uf), [None] * 4)[2])
                y = float("".join(c for c in texto if c.isdigit() or c == ",").replace(",", ".") or 0) * (-1 if "▼" in texto else 1)
                total += 1
                if abs(x - y) > 0.0501 or texto.endswith("p.p.") != (i in EM_PONTOS):
                    difere += 1
                    print(f"    {i}, {uf}: variação {x} x painel {texto}")
    for f, y in zip(FONTES_COMPLETO, r["f"][0]):
        x = completo(st, f).strftime("%Y-%m-%d")
        total += 1
        if x != y:
            difere += 1
            print(f"    último mês completo de {f}: {x} x painel {y}")
    print(f"superintendências e meses completos: {total - difere}/{total} iguais")
    return difere, total


def completo(st: pd.DataFrame, fonte: str) -> pd.Timestamp:
    """Último dia do último mês completo: com espera, pela data da base; sem ela, o mês antes da coleta."""
    espera, l = ESPERA.get(fonte), st.loc[fonte]
    base = l.referencia if espera is not None and len(l.referencia) == 10 else l.ultima_coleta_ok[:10]
    limite = pd.Timestamp(base) - pd.Timedelta(days=espera or 0) + pd.Timedelta(days=0 if espera is not None else -1)
    meses = pd.date_range("2000-01-31", limite, freq="ME")
    return meses[-1]


def dax(consultas: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        q, r = Path(tmp) / "q.json", Path(tmp) / "r.json"
        q.write_text(json.dumps(consultas, ensure_ascii=False), encoding="utf-8")
        p = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / "dax.ps1"),
                            "-Consultas", str(q), "-Saida", str(r)], capture_output=True, text=True, errors="replace")
        if not r.exists():
            raise SystemExit("dax.ps1 falhou: " + (p.stderr or p.stdout)[-800:])
        return json.loads(r.read_text(encoding="utf-8"))


def consulta(medidas: list[str], cen: dict) -> str:
    """SUMMARIZECOLUMNS, como o próprio Power BI consulta: ALLSELECTED e ISFILTERED enxergam os filtros."""
    aspas = lambda v: f'"{v}"' if isinstance(v, str) else v
    filtros = "".join(f"TREATAS({{{aspas(v)}}}, {c}), " for c, v in cen.items())
    return "EVALUATE SUMMARIZECOLUMNS(" + filtros + ", ".join(f'"m{i}", [{m}]' for i, m in enumerate(medidas)) + ")"


def conferir_indicadores(b: Base) -> tuple[int, int]:
    """Valor, média anterior e valor por UF de cada indicador, sem filtro e com ano escolhido. Devolve (diferenças, total)."""
    v = b.ler("indicadores/valores.csv").copy()
    v["x"] = pd.to_numeric(v.numerador) / pd.to_numeric(v.denominador)
    v["ano"], v["calendario"] = v.ano.astype(int), v.data_ref.str[:4].astype(int)
    difere = total = 0
    for rotulo, ano in (("sem filtro", None), ("ano 2025", 2025), ("ano 2022", 2022)):
        filtro = f"TREATAS({{{ano}}}, {T_ANO}), " if ano else ""
        r = dax({"t": f"EVALUATE SUMMARIZECOLUMNS(Indicadores[indicador], {filtro}\"v\", [Ind valor], \"m\", "
                      "[Ind média anterior])",
                 "uf": f"EVALUATE SUMMARIZECOLUMNS(Indicadores[indicador], UF[uf], {filtro}\"v\", [Ind por UF])"})
        painel = {(l[0], ""): l[1:] for l in r["t"]} | {(l[0], l[1]): l[2:] for l in r["uf"] if l[2] is not None}
        for i, d in v.groupby("indicador"):
            t = d[d.nivel == "Total"].set_index("ano").x
            validos = d[(d.nivel == "Total") & ((d.calendario == ano) if ano else True)].ano
            ref = validos.max() if len(validos) else None
            antes = [t[a] for a in range(ref - 5, ref) if a in t.index] if ref else []
            esperados = {(i, ""): [t[ref] if ref else None, sum(antes) / len(antes) if len(antes) >= 3 else None]}
            esperados |= {(i, l.uf): [l.x] for l in d[(d.nivel == "UF") & (d.ano == ref)].itertuples() if l.uf in b.regiao}
            for k, xs in esperados.items():
                for x, y in zip(xs, painel.get(k, [None] * len(xs))):
                    total += 1
                    if abs((x or 0) - (y or 0)) > max(1e-6 * abs(x or 0), 1e-4):
                        difere += 1
                        print(f"    {rotulo}, {k}: CSV {x} x painel {y}")
    print(f"indicadores: {total - difere}/{total} iguais")
    return difere, total


def recalcular(b: Base) -> dict[str, dict[int, float]]:
    """Os indicadores de 25/12/2026 em pandas, direto das tabelas, sem usar indicadores/calcular.py: {id: {ano: valor}}."""
    status = b.ler("_status.csv").set_index("fonte").ultima_coleta_ok.str[:7]
    ipca = b.ler("orcamento/serie_anual.csv")
    ipca = pd.to_numeric(ipca[ipca.ipca_fator != ""].set_index("ano").ipca_fator)
    ipca.index = ipca.index.astype(int)

    def fato(arq, mes, valores):
        d = b.ler(arq).copy()
        for v in valores:
            d[v] = pd.to_numeric(d[v]).fillna(0)
        d["m"] = mes(d)
        d = d[d.m != ""]
        return d.assign(ano=d.m.str[:4].astype(int), n=d.m.str[5:7].astype(int))

    def fim(d, *fontes):
        return min(d[d.m < status[f]].m.max() for f in fontes)

    def fim_da_base(d, fonte, dias):
        """Último mês que acabou pelo menos `dias` antes da data da base."""
        st = b.ler("_status.csv").set_index("fonte").loc[fonte]
        limite = pd.Timestamp(st.referencia or st.ultima_coleta_ok[:10]) - pd.Timedelta(days=dias)
        return d.m[pd.to_datetime(d.m + "-01") + pd.offsets.MonthEnd(0) <= limite].max()

    def ate(d, col, corte, se=None):
        """ano -> soma de janeiro ao mês do corte."""
        d = d if se is None else d[se]
        d = d[(d.n <= int(corte[5:7])) & (d.ano <= int(corte[:4]))]
        return d.groupby("ano")[col].sum()

    x = fato("orcamento/execucao_mensal.csv", lambda d: d.mes, ("empenhado", "liquidado", "pago", "rap_pagos"))
    x["gasto"] = x.pago + x.rap_pagos
    c, livre = fim(x, "orcamento_mensal"), x.grupo_codigo != "1"
    gasto = ate(x, "gasto", c, livre)
    supes = set(b.ler("cadastro/uasgs.csv").query("area_sigla.str.startswith('Supes-')", engine="python").codigo_uasg)
    beneficios = x.acao_codigo.isin(["0536", "00M1", "2004", "2010", "2011", "2012", "212B", "216H"])
    interna = x.acao_codigo.isin(["2000", "20U9", "4572", "2674", "20W9"])
    ano_todo = x.groupby("ano")[["empenhado", "pago"]].sum()
    sobra = (ano_todo.empenhado - ano_todo.pago).rename(lambda a: a + 1)
    j = b.ler("historico/efetivos_junho.csv").set_index("ano").apply(pd.to_numeric)
    j.index = j.index.astype(int)
    d = b.ler("orcamento/orcamento_despesa.csv")
    d = d[d.acao_codigo.isin(DISCRICIONARIAS) & (d.grupo_despesa_codigo != "9")]
    dot = pd.to_numeric(d.dotacao_atualizada).groupby(d.ano.astype(int)).sum()
    r = {"dotacao_empenhada": 100 * ate(x, "empenhado", c, x.acao_codigo.isin(DISCRICIONARIAS) & (x.codigo_uo == "44201")) / dot,
         "liquidado_empenhado": 100 * ate(x, "liquidado", c, livre) / ate(x, "empenhado", c, livre),
         "restos_pagos": 100 * ate(x, "rap_pagos", c) / sobra,
         "acoes_finalisticas": 100 * ate(x, "gasto", c, livre & ~beneficios & ~interna) / ate(x, "gasto", c, livre & ~beneficios),
         "investimento": 100 * ate(x, "empenhado", c, x.grupo_codigo == "4") / ate(x, "empenhado", c, livre),
         "gasto_ti": 100 * ate(x, "gasto", c, livre & (x.elemento_codigo == "40")) / gasto,
         "execucao_supes": 100 * ate(x, "gasto", c, livre & x.codigo_ug.isin(supes)) / gasto,
         "custo_administrativo": ate(x, "gasto", c, livre & (x.acao_codigo == "2000")) * ipca / j.efetivos / 1e3,
         "efetivos": j.efetivos, "efetivos_supes": (100 * j.nas_supes / j.com_local)[j.com_local / j.efetivos >= 0.9],
         "efetivos_30_anos": 100 * j.mais_30_anos / j.com_tempo, "cedidos": 100 * j.cedidos / (j.cedidos + j.efetivos)}
    dt = fato("atividade_fim/deter_alertas.csv", lambda d: d.mes_ref, ("area_km2",))
    fd, desmate = fim_da_base(dt, "deter", 0), dt.grupo == "Desmatamento"
    cd = min(c, fd)
    r["alertas_deter"] = ate(dt, "area_km2", fd, desmate)[lambda s: s.index >= 2019]
    r["gasto_fiscalizacao_alerta"] = ate(x, "gasto", cd, x.acao_codigo.isin(["214N", "21EK", "168N"])) * ipca / 1e3 / ate(
        dt, "area_km2", cd, desmate)
    a = fato("receitas/arrecadacao_mensal.csv", lambda d: d.mes, ("realizado", "previsto"))
    o = fato("receitas/arrecadacao_outros_orgaos.csv", lambda d: d.mes, ("realizado",))
    ca = fim(a, "receitas")
    r["receita_prevista"] = 100 * ate(a, "realizado", ca) / a.groupby("ano").previsto.sum()
    r["tcfa"] = ate(a, "realizado", ca, a.grupo == "TCFA").add(ate(o, "realizado", ca, o.grupo == "TCFA"), fill_value=0) * ipca / 1e6
    r["arrecadacao_gasto"] = 100 * ate(a, "realizado", min(ca, c)) / ate(x, "gasto", min(ca, c), livre)
    li = fato("licitacoes/contratacoes_14133.csv", lambda d: d.data_publicacao.str[:7], ("valor_homologado",))
    li = li[li.alerta_qualidade == ""]
    cl = fim(li, "licitacoes")
    r["direta_valor"] = 100 * ate(li, "valor_homologado", cl, li.contratacao_direta == "True") / ate(li, "valor_homologado", cl)
    pc = b.ler("pca/pca_itens.csv")
    pc = pc[(pc.data_prevista_formalizacao != "") & (pc.ano_pca < status["pca"][:4])]
    r["pca_fim_de_ano"] = 100 * (pc.data_prevista_formalizacao.str[5:7] >= "10").groupby(pc.ano_pca.astype(int)).mean()
    v = fato("viagens/viagens_resumo.csv", lambda d: d.ano + "-" + d.mes.str.zfill(2), ("viagens",))
    v = v[v.urgente.isin(["Sim", "Não"])]
    cv = fim_da_base(v, "viagens", 20)
    r["viagens_urgentes"] = 100 * ate(v, "viagens", cv, v.urgente == "Sim") / ate(v, "viagens", cv)
    q = fato("atividade_fim/lai_pedidos.csv", lambda d: d.mes, ("pedidos", "dias_resposta"))
    cq = fim_da_base(q, "lai", 30)
    com_resposta = q.faixa_resposta != "5. Sem resposta"
    r["lai_dias"] = ate(q, "dias_resposta", cq, com_resposta) / ate(q, "pedidos", cq, com_resposta)
    com = q.decisao == "Acesso Concedido"
    decididos = com | q.decisao.isin(["Acesso Parcialmente Concedido", "Acesso Negado", "Informação Inexistente"])
    r["lai_concedido"] = 100 * ate(q, "pedidos", cq, com) / ate(q, "pedidos", cq, decididos)
    r["lai_prorrogado"] = 100 * ate(q, "pedidos", cq, q.prorrogado == "Sim") / ate(q, "pedidos", cq)
    return {i: s.dropna().to_dict() for i, s in r.items()}


def conferir_calculo(b: Base) -> tuple[int, int]:
    """Cada ano publicado dos indicadores novos contra o recálculo em pandas."""
    v = b.ler("indicadores/valores.csv")
    v = v[v.nivel == "Total"]
    difere = total = 0
    for i, anos in recalcular(b).items():
        d = v[v.indicador == i]
        if d.empty:
            difere, total = difere + 1, total + 1
            print(f"    {i}: não está nos valores publicados")
        for ano, x in zip(d.ano.astype(int), pd.to_numeric(d.numerador) / pd.to_numeric(d.denominador)):
            total += 1
            y = anos.get(ano)
            if y is None or abs(x - y) > max(1e-5 * abs(x), 1e-4):
                difere += 1
                print(f"    {i} {ano}: publicado {x} x recálculo {y}")
    print(f"cálculo dos indicadores: {total - difere}/{total} iguais")
    return difere, total


def conferir_series(b: Base) -> tuple[int, int]:
    """As linhas novas, ponto a ponto: % liquidado por mês e por ano, e gasto em fiscalização ao lado do DETER em 12 meses."""
    st = b.ler("_status.csv").set_index("fonte")
    ipca = b.ler("orcamento/serie_anual.csv")
    ipca = pd.to_numeric(ipca[ipca.ipca_fator != ""].set_index("ano").ipca_fator)
    x = b.fato("orcamento/execucao_mensal.csv", "mes", ("empenhado", "liquidado", "pago", "rap_pagos"), local="codigo_ug")
    dt = b.fato("atividade_fim/deter_alertas.csv", "mes_ref", ("alertas", "area_km2"), uf="uf")
    fisc = x[x.acao_codigo.isin(["214N", "21EK", "168N"])]
    fisc = fisc.assign(v=(fisc.pago + fisc.rap_pagos) * fisc.mes.str[:4].map(ipca))
    cen_grupo = "'Execução'[grupo_nome]"
    consultas, esperados = {}, {}
    nomes = dict(b.ler("orcamento/execucao_mensal.csv")[["grupo_codigo", "grupo_nome"]].drop_duplicates().values)
    pessoal = dax({"g": "EVALUATE SUMMARIZECOLUMNS('Execução'[grupo_codigo], 'Execução'[grupo_nome])"})["g"]
    pessoal = next(n for c, n in pessoal if c == "1") if pessoal else nomes["1"]
    for rot, cen in {**CENARIOS, "só pessoal": {cen_grupo: pessoal}}.items():
        r = b.recortar(x, cen)
        s = r[r.grupo_codigo == "1"] if cen_grupo in cen else r[r.grupo_codigo != "1"]
        ref = referencia(s if cen_grupo in cen else r, cen)
        fechado = lambda ref, f: min(ref, completo(st, f).replace(day=1))
        u = fechado(ref, "orcamento_mensal")

        def pct(ano, mes, s=s):
            k = s[(s._data.dt.year == ano) & (s._data.dt.month <= mes)]
            return k.liquidado.sum() / k.empenhado.sum() if k.empenhado.sum() else None
        for mes in ([cen[T_MES]] if T_MES in cen else range(1, 13)):
            esperados[rot, "mes", mes] = [pct(u.year, mes) if mes <= u.month else None, pct(u.year - 1, mes)]
            antes = [p for p in (pct(a, mes) for a in range(u.year - 5, u.year)) if p is not None]
            esperados[rot, "mes", mes].append(sum(antes) / len(antes) if len(antes) >= 3 else None)
        for ano in ([cen[T_ANO]] if T_ANO in cen else range(2014, u.year + 1)):
            esperados[rot, "ano", ano] = [pct(ano, u.month)]
        d = b.recortar(dt[dt.grupo == "Desmatamento"], {k: v for k, v in cen.items() if k in (T_UF, T_REG)})
        # os totais de 12 meses param no último mês encerrado dentro da seleção; o gasto não segue o local
        fim_g = fechado(referencia(r, cen), "orcamento_mensal")
        fim_d = fechado(referencia(b.recortar(dt, cen), cen), "deter")
        for m in pd.date_range("2018-01-01", "2026-12-01", freq="MS"):
            if cen_grupo in cen or T_REC in cen:   # filtros que não existem na página destas séries
                break
            if (T_ANO in cen and m.year != cen[T_ANO]) or (T_MES in cen and m.month != cen[T_MES]):
                continue
            pontos = []
            for base, col, ate in ((fisc, "v", fim_g), (d, "area_km2", fim_d)):
                k = base[(base._data > m - pd.DateOffset(months=12)) & (base._data <= m)]
                pontos.append(k[col].sum() if pd.Timestamp("2019-04-01") <= m <= ate else None)
            esperados[rot, "movel", m.strftime("%Y-%m")] = pontos
        aspas = lambda v: f'"{v}"' if isinstance(v, str) else v
        filtros = "".join(f"TREATAS({{{aspas(v)}}}, {c}), " for c, v in cen.items())
        for eixo, coluna, medidas in (
                ("mes", "'Calendário'[mes]", ["% liquidado até o mês (ano de referência)", "% liquidado até o mês (ano anterior)",
                                              "% liquidado até o mês (média de 5 anos)"]),
                ("ano", T_ANO, ["% liquidado no próprio ano"]),
                ("movel", "'Calendário'[mes_ref]", ["Gasto em fiscalização (12 meses móveis)",
                                                    "Área desmatada DETER (12 meses móveis)"])):
            consultas[f"{rot}|{eixo}"] = (f"EVALUATE SUMMARIZECOLUMNS({coluna}, {filtros}" + ", ".join(
                f'"m{i}", [{m}]' for i, m in enumerate(medidas)) + ")")
    painel = {}
    for chave, linhas in dax(consultas).items():
        rot, eixo = chave.split("|")
        if isinstance(linhas, dict):
            raise SystemExit(f"{chave}: {linhas['erro'][:300]}")
        painel |= {(rot, eixo, str(l[0])[:7] if eixo == "movel" else int(l[0])): l[1:] for l in linhas}
    difere = total = 0
    for k, xs in esperados.items():
        for i, (e, y) in enumerate(zip(xs, painel.get(k, [None] * len(xs)))):
            total += 1
            if abs((e or 0) - (y or 0)) > max(1e-6 * abs(e or 0), 1e-6 if k[1] != "movel" else 0.006):
                difere += 1
                print(f"    {k} coluna {i}: CSV {e} x painel {y}")
    print(f"séries novas: {total - difere}/{total} iguais")
    return difere, total


def conferir_cenarios(b: Base, nomes: list[str]) -> tuple[int, int]:
    """Todas as medidas em cada cenário de filtro."""
    esp = {nome: esperado(b, CENARIOS[nome]) for nome in nomes}
    res = dax({n: consulta(list(esp[n]), CENARIOS[n]) for n in nomes})
    difere = total = 0
    for n, e in esp.items():
        linhas = res[n]
        if isinstance(linhas, dict):
            print(f"{n}: ERRO {linhas['erro'][:300]}")
            difere, total = difere + 1, total + 1
            continue
        obtido = (linhas[0] if linhas else [None] * len(e))
        ruins = []
        for (nome, x), y in zip(e.items(), obtido):
            total += 1
            x, y = x or 0, y or 0
            if abs(x - y) > max(1e-6 * abs(x), 0.006):
                ruins.append(f"    {nome}: CSV {x:,.4f} x painel {y:,.4f}")
        difere += len(ruins)
        print(f"{n}: {len(e) - len(ruins)}/{len(e)} iguais")
        print("\n".join(ruins)) if ruins else None
    return difere, total


def parte(pasta: Path, nome: str, args: tuple = ()) -> tuple[int, int, str]:
    """Uma parte da conferência, num processo só dela; devolve também o que ela escreveu, para a saída não se misturar."""
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        d, t = globals()[nome](Base(pasta), *args)
    return d, t, saida.getvalue()


def main(pasta: Path) -> int:
    nomes = list(CENARIOS)
    partes = [("conferir_series", ()), ("conferir_cenarios", (nomes[::2],)), ("conferir_cenarios", (nomes[1::2],)),
              ("conferir_calculo", ()), ("conferir_superintendencias", ()), ("conferir_indicadores", ())]
    difere = total = 0
    with ProcessPoolExecutor(3) as ex:   # três por vez: cada parte carrega os CSVs, e o Desktop já ocupa a memória
        for f in [ex.submit(parte, pasta, *p) for p in partes]:
            d, t, texto = f.result()
            difere, total = difere + d, total + t
            print(texto, end="")
    print(f"{total - difere}/{total} iguais")
    return bool(difere)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
