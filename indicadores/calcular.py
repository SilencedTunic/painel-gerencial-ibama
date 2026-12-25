"""Calcula os indicadores do catálogo a partir das tabelas já publicadas em dados/. Roda ao fim de cada coleta, sem rede.

Saídas (formato longo, lidas por visuais genéricos do painel):
- indicadores/valores.csv: indicador, nível (Total ou UF), ano, numerador e denominador. O valor é a razão entre os dois,
  por isso continua certo quando se somam UFs;
- indicadores/catalogo.csv e indicadores/cobertura.csv: textos do catálogo.

Regra de comparação: o ano corrente só vai até o último mês encerrado e todos os anos são cortados no mesmo mês
(`numerador`, `denominador`); o ano inteiro fica em `numerador_ano`, `denominador_ano`, vazio no ano em curso.
Indicador que não puder ser calculado mantém as linhas da versão anterior, com aviso no status.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

from coletores.comum import ErroFonte, Saida, agora_iso, ler_csv

from .catalogo import DIMENSOES, INDICADORES, LACUNAS, MAIOR, MENOR

ARQ_VALORES, ARQ_CATALOGO, ARQ_COBERTURA = ("indicadores/valores.csv", "indicadores/catalogo.csv",
                                            "indicadores/cobertura.csv")
COLUNAS_VALORES = ["indicador", "nivel", "uf", "ano", "data_ref", "periodo", "numerador", "denominador",
                   "numerador_ano", "denominador_ano"]
COLUNAS_CATALOGO = ["indicador", "ordem", "nome", "pergunta", "dimensao", "ordem_dimensao", "pergunta_dimensao", "tema",
                    "formula", "limites", "fonte", "sentido", "sinal", "prefixo", "sufixo", "casas", "por_uf", "maturidade"]
COLUNAS_COBERTURA = ["ordem", "tema", "assunto", "situacao", "motivo"]
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
FISCALIZACAO = {"214N", "21EK", "168N"}   # a 21BS fica fora: em 2020 repassou R$ 230 mi a estados
UO_IBAMA, RESERVA = "44201", "9"
MULTAS = {"Multas ambientais", "Multas (legislação específica)"}   # os mesmos grupos da página Multas
PRODES_MINIMO_KM2 = 100   # abaixo disso, a razão de autos por área dispara e não diz nada
BIOMAS = 6


def fim_do_mes(ano: int, mes: int) -> str:
    proximo = date(ano + mes // 12, mes % 12 + 1, 1)
    return date.fromordinal(proximo.toordinal() - 1).isoformat()


def periodo(ano: int, mes: int) -> str:
    return f"{ano}" if mes == 12 else f"jan/{ano}" if mes == 1 else f"jan a {MESES[mes - 1]}/{ano}"


class Dados:
    """Tabelas publicadas, lidas uma vez, e o último mês encerrado de cada fonte na data da coleta dela."""

    def __init__(self, dir_dados: Path, status: dict[str, dict]):
        self.dir, self.status, self._tabelas = dir_dados, status, {}

    def ler(self, arquivo: str) -> list[dict]:
        if arquivo not in self._tabelas:
            linhas = ler_csv(self.dir / arquivo)
            if not linhas:
                raise ErroFonte(f"{arquivo} ausente ou vazio")
            self._tabelas[arquivo] = linhas
        return self._tabelas[arquivo]

    def fechado(self, fonte: str, meses) -> tuple[int, int]:
        """(ano, mês) do último mês com dado que já tinha acabado quando a fonte foi coletada."""
        coleta = (self.status.get(fonte, {}).get("ultima_coleta_ok") or agora_iso())[:7]
        validos = [m for m in meses if m < coleta]
        if not validos:
            raise ErroFonte(f"{fonte}: nenhum mês encerrado")
        ultimo = max(validos)
        return int(ultimo[:4]), int(ultimo[5:7])

    def ipca(self) -> dict[int, float]:
        return {int(l["ano"]): float(l["ipca_fator"]) for l in self.ler("orcamento/serie_anual.csv") if l["ipca_fator"]}


def somar(linhas, valor, se=lambda l: True, mes="mes_ref", uf=None) -> dict[tuple[str, str], float]:
    """(uf ou "", AAAA-MM) -> soma. Com uf, inclui também o total ("")."""
    s: dict = defaultdict(float)
    for l in linhas:
        if l[mes] and se(l):
            v = float(l[valor] or 0)
            s["", l[mes]] += v
            if uf and l[uf]:
                s[l[uf], l[mes]] += v
    return s


def no_ano(serie: dict, uf: str, ano: int, ate: int = 12) -> float:
    return sum(serie.get((uf, f"{ano}-{m:02d}"), 0.0) for m in range(1, ate + 1))


def linha(uf: str, ano: int, data_ref: str, texto: str, num, den, num_ano="", den_ano="") -> dict:
    def r(v):
        return round(v, 4) if v != "" else ""
    return {"nivel": "UF" if uf else "Total", "uf": uf, "ano": ano, "data_ref": data_ref, "periodo": texto,
            "numerador": r(num), "denominador": r(den), "numerador_ano": r(num_ano), "denominador_ano": r(den_ano)}


def anual(fechado: tuple[int, int], desde: int, num: dict, den: dict | None = None, escala: float = 1.0,
          fator: dict[int, float] | None = None, fator_no_den: bool = False) -> list[dict]:
    """Uma linha por ano e UF, com todos os anos cortados no mês encerrado do ano de referência. den None = contagem (1)."""
    ref, mes = fechado
    saida = []
    for uf in sorted({u for u, _ in num} | {u for u, _ in den or {}}):
        for ano in range(desde, ref + 1):
            f = fator[ano] if fator else 1.0
            fn, fd = (escala, f) if fator_no_den else (escala * f, 1.0)
            n, d = no_ano(num, uf, ano, mes), no_ano(den, uf, ano, mes) if den is not None else 1.0
            if not d or (not uf and not no_ano(num, uf, ano)):   # sem denominador ou ano sem dado nenhum no país
                continue
            inteiro = ano < ref or mes == 12
            na = no_ano(num, uf, ano) * fn if inteiro else ""
            da = (no_ano(den, uf, ano) * fd if den is not None else 1.0) if inteiro else ""
            saida.append(linha(uf, ano, fim_do_mes(ano, mes), periodo(ano, mes), n * fn, d * fd, na, da))
    return saida


def meses(serie: dict) -> set[str]:
    return {m for _, m in serie}


# ------------------------------------------------------------------------------------------------ autos e desmatamento
def autos(d: Dados, se=lambda l: True) -> dict:
    return somar(d.ler("atividade_fim/autos_infracao.csv"), "autos", lambda l: l["cancelado"] == "Não" and se(l), uf="uf")


def flora(l: dict) -> bool:
    return l["tipo_infracao"] == "Flora"


def area_prodes(d: Dados) -> dict[int, dict[str, float]]:
    """ano PRODES -> {uf ou "": km²}, só nos anos com os seis biomas."""
    area, biomas = defaultdict(lambda: defaultdict(float)), defaultdict(set)
    for l in d.ler("atividade_fim/prodes_desmatamento.csv"):
        ano = int(l["ano_prodes"])
        biomas[ano].add(l["bioma"])
        area[ano][""] += float(l["area_km2"])
        area[ano][l["uf"]] += float(l["area_km2"])
    completos = {a for a, b in biomas.items() if len(b) == BIOMAS}
    ultimo = max(completos, default=0)
    inicio = ultimo
    while inicio - 1 in completos:   # sequência sem buraco até o último ano completo
        inicio -= 1
    return {a: dict(area[a]) for a in range(inicio, ultimo + 1) if a in completos}


def periodo_prodes(ano: int) -> str:
    return f"ago/{ano - 1} a jul/{ano}"


def desmatamento_prodes(d: Dados) -> list[dict]:
    return [linha(uf, ano, f"{ano}-07-31", periodo_prodes(ano), km2, 1, km2, 1)
            for ano, ufs in area_prodes(d).items() for uf, km2 in sorted(ufs.items())]


def autos_flora_area(d: Dados) -> list[dict]:
    serie, saida = autos(d, flora), []
    for ano, ufs in area_prodes(d).items():
        for uf, km2 in sorted(ufs.items()):
            if uf and km2 < PRODES_MINIMO_KM2:
                continue
            n = 100 * sum(serie.get((uf, f"{a}-{m:02d}"), 0.0) for a, m in
                          [(ano - 1, m) for m in range(8, 13)] + [(ano, m) for m in range(1, 8)])
            saida.append(linha(uf, ano, f"{ano}-07-31", periodo_prodes(ano), n, km2, n, km2))
    return saida


def alertas_deter(d: Dados) -> list[dict]:
    todos = d.ler("atividade_fim/deter_alertas.csv")
    s = somar(todos, "area_km2", lambda l: l["grupo"] == "Desmatamento", uf="uf")
    return anual(d.fechado("deter", meses(s)), 2019, s)   # o Cerrado só entra em 05/2018


def focos_calor(d: Dados) -> list[dict]:
    s = somar(d.ler("atividade_fim/focos_calor.csv"), "focos", uf="uf")
    return anual(d.fechado("focos", meses(s)), 2003, s)


def embargo_flora(d: Dados) -> list[dict]:
    todos = autos(d, flora)
    com = autos(d, lambda l: flora(l) and l["com_embargo"] == "Sim")
    return anual(d.fechado("autos", meses(todos)), 2009, com, todos, escala=100)


# ------------------------------------------------------------------------------------------------ pessoas e multas
def brigada_julho(d: Dados) -> list[dict]:
    s = somar(d.ler("atividade_fim/brigadistas.csv"), "brigadistas")
    ref, mes = d.fechado("pessoas", meses(s))
    if mes < 10:   # antes de outubro o pico do ano ainda não aconteceu: fica o último ano inteiro
        ref, mes = ref - 1, 12
    saida = []
    for ano in range(2013, ref + 1):
        julho = 100 * s.get(("", f"{ano}-07"), 0.0)
        pico, pico_ano = (max((s.get(("", f"{ano}-{m:02d}"), 0.0) for m in range(1, ate + 1))) for ate in (mes, 12))
        if julho and pico:
            inteiro = ano < ref or mes == 12
            saida.append(linha("", ano, fim_do_mes(ano, mes), periodo(ano, mes), julho, pico, julho if inteiro else "",
                               pico_ano if inteiro else ""))
    return saida


def autos_servidor(d: Dados) -> list[dict]:
    s = autos(d)
    efetivos = {int(l["ano"]): float(l["efetivos"]) for l in d.ler("historico/efetivos_junho.csv")}
    linhas = [l for l in anual(d.fechado("autos", meses(s)), min(efetivos), s) if l["nivel"] == "Total"]
    ultimo = max(efetivos)
    for l in linhas:   # antes de sair o arquivo de junho, vale o do ano anterior
        q = efetivos.get(l["ano"]) or (efetivos[ultimo] if l["ano"] == ultimo + 1 else None)
        l["denominador"] = q
        l["denominador_ano"] = q if l["numerador_ano"] != "" else ""
    return [l for l in linhas if l["denominador"]]


def multas_arrecadadas(d: Dados) -> list[dict]:
    """Mesma conta da página Multas (powerbi/gerador/modelo.py): anos-calendário inteiros e o ano em curso até hoje."""
    pago, lavrado, fatores = defaultdict(float), defaultdict(float), defaultdict(list)
    for l in d.ler("receitas/arrecadacao_mensal.csv"):
        ano = int(l["mes"][:4])
        if l["ipca_fator"]:
            fatores[ano].append(float(l["ipca_fator"]))
        if l["grupo"] in MULTAS:
            pago[ano] += float(l["realizado"] or 0)
    for l in d.ler("receitas/arrecadacao_outros_orgaos.csv"):
        if l["grupo"] in MULTAS:
            pago[int(l["mes"][:4])] += float(l["realizado"] or 0)
    serie = somar(d.ler("atividade_fim/autos_infracao.csv"), "valor_multas", lambda l: l["cancelado"] == "Não")
    for (_, mes), v in serie.items():
        lavrado[int(mes[:4])] += v
    f = {a: sum(x) / len(x) for a, x in fatores.items()}
    ref, mes = min(d.fechado("autos", meses(serie)),
                   d.fechado("receitas", {l["mes"] for l in d.ler("receitas/arrecadacao_mensal.csv")}))
    saida = []
    for ano in range(min(f) + 4, ref + 1):
        janela = range(ano - 4, ano + 1)
        n, q = (sum(x[a] * f[a] for a in janela) for x in (pago, lavrado))
        saida.append(linha("", ano, fim_do_mes(ano, mes if ano == ref else 12), f"{ano - 4} a {ano}", 100 * n, q))
    return saida


# ------------------------------------------------------------------------------------------------ orçamento
def execucao(d: Dados, valor: str, se=lambda l: True) -> dict:
    return somar(d.ler("orcamento/execucao_mensal.csv"), valor, se, mes="mes")


def autos_gasto(d: Dados) -> list[dict]:
    def fiscalizacao(l):
        return l["acao_codigo"] in FISCALIZACAO
    gasto = execucao(d, "pago", fiscalizacao)
    for k, v in execucao(d, "rap_pagos", fiscalizacao).items():
        gasto[k] += v
    s = {k: v for k, v in autos(d).items() if not k[0]}
    fechado = min(d.fechado("autos", meses(s)), d.fechado("orcamento_mensal", meses(gasto)))
    return anual(fechado, 2016, s, {k: v / 1e6 for k, v in gasto.items()}, fator=d.ipca(), fator_no_den=True)


def dotacao_empenhada(d: Dados) -> list[dict]:
    dotacao: dict = defaultdict(float)
    for l in d.ler("orcamento/orcamento_despesa.csv"):
        if l["grupo_despesa_codigo"] != RESERVA:
            dotacao[int(l["ano"])] += float(l["dotacao_atualizada"] or 0)
    emp = execucao(d, "empenhado", lambda l: l["codigo_uo"] == UO_IBAMA)
    linhas = anual(d.fechado("orcamento_mensal", meses(emp)), min(dotacao), emp, escala=100)
    for l in linhas:
        l["denominador"] = round(dotacao[l["ano"]], 2)
        l["denominador_ano"] = l["denominador"] if l["numerador_ano"] != "" else ""
    return [l for l in linhas if l["denominador"]]


def pago_empenhado(d: Dados) -> list[dict]:
    emp = execucao(d, "empenhado")
    return anual(d.fechado("orcamento_mensal", meses(emp)), 2014, execucao(d, "pago"), emp, escala=100)


# ------------------------------------------------------------------------------------------------ viagens, compras e LAI
def viagens(d: Dados) -> list[dict]:
    return [{**l, "mes_ref": f"{int(l['ano'])}-{int(l['mes']):02d}"} for l in d.ler("viagens/viagens_resumo.csv")
            if l["ano"] and l["mes"]]


def passagem_antecedencia(d: Dados) -> list[dict]:
    v = [l for l in viagens(d) if l["antecedencia_passagem"][:2] in {f"{i}." for i in range(1, 6)}]
    com = somar(v, "viagens")
    curta = somar(v, "viagens", lambda l: l["antecedencia_passagem"][0] in "12")
    return anual(d.fechado("viagens", meses(com)), 2020, curta, com, escala=100)


def custo_viagem(d: Dados) -> list[dict]:
    v = viagens(d)
    n = somar(v, "viagens")
    return anual(d.fechado("viagens", meses(n)), 2019, somar(v, "valor_total"), n, fator=d.ipca())


def compras(d: Dados) -> list[dict]:
    return [{**l, "mes_ref": l["data_publicacao"][:7], "um": 1} for l in d.ler("licitacoes/contratacoes_14133.csv")]


def contratacao_direta(d: Dados) -> list[dict]:
    c = compras(d)
    todas = somar(c, "um")
    return anual(d.fechado("licitacoes", meses(todas)), 2023,
                 somar(c, "um", lambda l: l["contratacao_direta"].lower() == "true"), todas, escala=100)


def desconto_pregao(d: Dados) -> list[dict]:
    """Mediana: não se soma, por isso o denominador é 1."""
    c = compras(d)
    ref, mes = d.fechado("licitacoes", {l["mes_ref"] for l in c if l["mes_ref"]})
    descontos = defaultdict(list)
    for l in c:
        est, hom = float(l["valor_estimado"] or 0), float(l["valor_homologado"] or 0)
        if l["modalidade"].startswith("Pregão") and est > 0 and hom > 0 and not l["alerta_qualidade"]:
            descontos[l["mes_ref"]].append(100 * (1 - hom / est))

    def mediana(ano, ate):
        x = [v for m in range(1, ate + 1) for v in descontos.get(f"{ano}-{m:02d}", [])]
        return statistics.median(x) if x else None
    saida = []
    for ano in range(2023, ref + 1):
        v, inteiro = mediana(ano, mes), ano < ref or mes == 12
        if v is not None:
            saida.append(linha("", ano, fim_do_mes(ano, mes), periodo(ano, mes), v, 1, mediana(ano, 12) if inteiro else "",
                               1 if inteiro else ""))
    return saida


def lai_prazo(d: Dados) -> list[dict]:
    v = [l for l in d.ler("atividade_fim/lai_pedidos.csv") if l["no_prazo"] in ("Sim", "Não")]
    todos = somar(v, "pedidos", mes="mes")
    return anual(d.fechado("lai", meses(todos)), 2013, somar(v, "pedidos", lambda l: l["no_prazo"] == "Sim", mes="mes"),
                 todos, escala=100)


def lai_dias(d: Dados) -> list[dict]:
    v = [l for l in d.ler("atividade_fim/lai_pedidos.csv") if l["dias_resposta"] != ""]
    todos = somar(v, "pedidos", mes="mes")
    return anual(d.fechado("lai", meses(todos)), 2013, somar(v, "dias_resposta", mes="mes"), todos)


# ------------------------------------------------------------------------------------------------ saídas
def linhas_catalogo() -> list[dict]:
    dims = list(DIMENSOES)
    return [{"indicador": i.id, "ordem": n, "nome": i.nome, "pergunta": i.pergunta, "dimensao": i.dimensao,
             "ordem_dimensao": dims.index(i.dimensao) + 1, "pergunta_dimensao": DIMENSOES[i.dimensao], "tema": i.tema,
             "formula": i.formula, "limites": i.limites, "fonte": i.fonte, "sentido": i.sentido,
             "sinal": {MAIOR: 1, MENOR: -1}.get(i.sentido, 0), "prefixo": i.prefixo, "sufixo": i.sufixo, "casas": i.casas,
             "por_uf": "Sim" if i.por_uf else "Não", "maturidade": i.maturidade}
            for n, i in enumerate(INDICADORES, 1)]


def calcular(d: Dados, anteriores: list[dict]) -> tuple[list[dict], list[str]]:
    linhas, avisos = [], []
    for i in INDICADORES:
        try:
            novas = [{"indicador": i.id, **l} for l in globals()[i.id](d) if i.por_uf or l["nivel"] == "Total"]
            if not novas:
                raise ErroFonte("sem nenhum ano calculado")
        except (ErroFonte, KeyError, ValueError) as e:
            novas = [l for l in anteriores if l["indicador"] == i.id]
            avisos.append(f"aviso: {i.id} não calculado ({type(e).__name__}: {e})"
                          + ("; mantida a versão anterior" if novas else ""))
        linhas += novas
    return linhas, avisos


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    status = contexto.get("status") or {l["fonte"]: l for l in ler_csv(dir_dados / "_status.csv")}
    valores, avisos = calcular(Dados(dir_dados, status), ler_csv(dir_dados / ARQ_VALORES))
    for a in avisos:
        print(f"  {a}", flush=True)
    ref = max((l["data_ref"] for l in valores), default="")
    cobertura = [dict(zip(COLUNAS_COBERTURA, (n, *l))) for n, l in enumerate(LACUNAS, 1)]
    return [
        Saida(ARQ_VALORES, valores, COLUNAS_VALORES, minimo_linhas=50, referencia=ref, observacao="; ".join(avisos)),
        Saida(ARQ_CATALOGO, linhas_catalogo(), COLUNAS_CATALOGO, minimo_linhas=5, tolerancia_queda=None, referencia=ref),
        Saida(ARQ_COBERTURA, cobertura, COLUNAS_COBERTURA, minimo_linhas=1, tolerancia_queda=None, referencia=ref),
    ]
