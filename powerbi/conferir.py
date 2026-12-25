"""Confere o modelo aberto no Power BI Desktop contra os CSVs: calcula cada número em Python, por outro caminho, e compara com
o DAX em vários cenários de filtro. Ferramenta de manutenção (precisa de pandas; não roda no GitHub Actions).

Uso: abrir o projeto de teste no Desktop, atualizar (powerbi/dax.ps1 -Atualizar) e
     python powerbi/conferir.py <pasta com os CSVs> [--ate AAAA-MM-DD]
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
T_ANO, T_MES, T_REG, T_UF, T_TIPO, T_AREA = ("'Calendário'[ano]", "'Calendário'[mes]", "UF[regiao]", "UF[uf]",
                                             "'Área'[tipo_area]", "'Área'[area_sigla]")
# nome -> filtros globais {coluna do modelo: valor}
CENARIOS = {
    "sem filtro": {}, "ano 2025": {T_ANO: 2025}, "2025, março": {T_ANO: 2025, T_MES: 3}, "ano 2024": {T_ANO: 2024},
    "UF PA": {T_UF: "PA"}, "região Norte": {T_REG: "Norte"}, "Superintendências": {T_TIPO: "Superintendência"},
    "área Supes-MT": {T_AREA: "Supes-MT"}, "2025 em MT": {T_ANO: 2025, T_UF: "MT"},
}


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
        """Filtros de local; tabela sem UF ou área ignora o filtro que não chega a ela."""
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
    o = o[(o.ano == str(ref.year)) & (o.grupo_despesa_codigo != "9")] if not pd.isna(ref) else o.iloc[0:0]
    e["Dotação atualizada"] = float(o.dotacao_atualizada.sum()) if len(o) else None
    for col, rot in (("empenhado", "% empenhado"), ("pago", "% pago")):
        n = janela(x, ref, "ano")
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
    pr = no_periodo(b.recortar(b.fato("atividade_fim/prodes_desmatamento.csv", "data_ref", ("area_km2",), uf="uf"), cen), cen)
    ap = pr.groupby("bioma")._data.max().min().year if len(pr) else None
    pr = b.recortar(b.fato("atividade_fim/prodes_desmatamento.csv", "data_ref", ("area_km2",), uf="uf"), cen)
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
        razao("Autos de Flora por 100 km²", e["Autos de Flora no último ano PRODES"], e["Desmatamento PRODES no ano"] / 100)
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
    return {k: v for k, v in e.items() if not k.startswith("_")}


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


def main(pasta: Path) -> int:
    b = Base(pasta)
    esp = {nome: esperado(b, cen) for nome, cen in CENARIOS.items()}
    res = dax({n: consulta(list(esp[n]), c) for n, c in CENARIOS.items()})
    difere = total = 0
    for n, e in esp.items():
        linhas = res[n]
        if isinstance(linhas, dict):
            print(f"{n}: ERRO {linhas['erro'][:300]}")
            difere += 1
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
    d, t = conferir_indicadores(b)
    difere, total = difere + d, total + t
    print(f"{total - difere}/{total} iguais")
    return bool(difere)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
