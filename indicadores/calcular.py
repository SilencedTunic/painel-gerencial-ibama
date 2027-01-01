"""Calcula os indicadores do catálogo a partir das tabelas já publicadas em dados/. Roda ao fim de cada coleta, sem rede.

Saídas (formato longo, lidas por visuais genéricos do painel):
- indicadores/valores.csv: indicador, nível (Total ou UF), ano, numerador e denominador. O valor é a razão entre os dois,
  por isso continua certo quando se somam UFs;
- indicadores/catalogo.csv: textos do catálogo.

Regra de comparação: o ano corrente só vai até o último mês encerrado (viagens, LAI e DETER seguem a `CARENCIA`) e todos os
anos são cortados no mesmo mês (`numerador`, `denominador`); o ano inteiro fica em `numerador_ano`,
`denominador_ano`, vazio no ano em curso.
Indicador que não puder ser calculado mantém as linhas da versão anterior, com aviso no status.
"""

from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

from coletores.comum import ErroFonte, Saida, agora_iso, ler_csv

from .catalogo import INDICADORES, MAIOR, MENOR, ORDEM_GRUPOS

ARQ_VALORES, ARQ_CATALOGO = "indicadores/valores.csv", "indicadores/catalogo.csv"
COLUNAS_VALORES = ["indicador", "nivel", "uf", "ano", "data_ref", "periodo", "numerador", "denominador",
                   "numerador_ano", "denominador_ano"]
COLUNAS_CATALOGO = ["indicador", "ordem", "nome", "pergunta", "area", "grupo", "ordem_grupo", "formula", "limites", "fonte",
                    "sentido", "sinal", "prefixo", "sufixo", "casas", "por_uf"]
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
FISCALIZACAO = {"214N", "21EK", "168N"}   # a 21BS fica fora: em 2020 repassou R$ 230 mi a estados
UO_IBAMA, RESERVA, PESSOAL, INVESTIMENTOS = "44201", "9", "1", "4"   # unidade orçamentária e grupos de despesa
SERVICOS_TI = "40"        # elemento de despesa, usado desde 2018
ADMINISTRACAO = "2000"
GESTAO_INTERNA = {ADMINISTRACAO, "20U9", "4572", "2674", "20W9"}   # administração, capacitação, defesa judicial, modernização
BENEFICIOS = {"0536", "00M1", "2004", "2010", "2011", "2012", "212B", "216H"}   # aos servidores, fora do grupo de pessoal
LOCAL_MINIMO = 0.9        # abaixo disso, o nome das unidades do ano não diz quantos efetivos estão nas Superintendências
MULTAS = {"Multas ambientais", "Multas (legislação específica)"}   # os mesmos grupos da página Multas
PRODES_MINIMO_KM2 = 100   # abaixo disso, a razão de autos por área dispara e não diz nada
BIOMAS = 6
# dias entre o fim do mês e a data da base (`referencia`) para o mês contar: fontes em que o registro chega depois do fato
CARENCIA = {"viagens": 20,   # base de 20/12/2026: novembro com volume normal, 1 a 20/12 com 246 viagens (1.675 em 12/2025)
            "lai": 30,       # prazo da lei: 20 dias, mais 10 de prorrogação
            "sinaflor": 25,  # base de 25/12/2026: novembro já estável; dezembro ainda recebe autorizações
            "deter": 0}      # basta a base (data do último alerta, no bioma mais atrasado) alcançar o fim do mês
ARQ_ACOES = Path(__file__).resolve().parent.parent / "config" / "acoes_discricionarias.csv"
with ARQ_ACOES.open(encoding="utf-8", newline="") as _f:
    RECORTE_DA_ACAO = {l["acao_codigo"]: l["recorte"] for l in csv.DictReader(_f)}
# as nove ações de Adriano e as que elas sucederam (01/01/2027): sem pessoal, benefícios, sentenças e repasses a estados
DISCRICIONARIAS = {a for a, r in RECORTE_DA_ACAO.items() if r != "Demais"}
LAI_DECIDIDOS = ("Acesso Concedido", "Acesso Parcialmente Concedido", "Acesso Negado", "Informação Inexistente")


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
        """(ano, mês) do último mês com dado que já tinha acabado quando a fonte foi coletada. Nas fontes com carência, conta a
        data da base, e não a da coleta: o Portal entrega em janeiro viagens só até 20/12."""
        status = self.status.get(fonte, {})
        coleta = status.get("ultima_coleta_ok") or agora_iso()
        if fonte in CARENCIA:
            ref = status.get("referencia") or ""
            base = date.fromisoformat((ref if len(ref) == 10 else coleta)[:10])   # só o mês ("2026-12"): vale a coleta
            limite = date.fromordinal(base.toordinal() - CARENCIA[fonte]).isoformat()
            validos = [m for m in meses if fim_do_mes(int(m[:4]), int(m[5:7])) <= limite]
        else:
            validos = [m for m in meses if m < coleta[:7]]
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


def retratos_de_junho(d: Dados) -> dict[int, dict[str, float]]:
    """ano -> contagens nacionais dos efetivos em junho (coletores/pessoas.py); coluna ainda não coletada fica de fora."""
    return {int(l["ano"]): {c: float(v) for c, v in l.items() if c != "ano" and v not in ("", None)}
            for l in d.ler("historico/efetivos_junho.csv")}


def por_efetivo(d: Dados, linhas: list[dict]) -> list[dict]:
    """Troca o denominador pelos efetivos de junho do ano."""
    efetivos = {a: r["efetivos"] for a, r in retratos_de_junho(d).items()}
    linhas, ultimo = [l for l in linhas if l["nivel"] == "Total"], max(efetivos)
    for l in linhas:   # antes de sair o arquivo de junho, vale o do ano anterior
        q = efetivos.get(l["ano"]) or (efetivos[ultimo] if l["ano"] == ultimo + 1 else None)
        l["denominador"] = q
        l["denominador_ano"] = q if l["numerador_ano"] != "" else ""
    return [l for l in linhas if l["denominador"]]


def autos_servidor(d: Dados) -> list[dict]:
    s = autos(d)
    return por_efetivo(d, anual(d.fechado("autos", meses(s)), min(retratos_de_junho(d)), s))


def de_junho(d: Dados, conta) -> list[dict]:
    """Uma linha por ano a partir do retrato de junho; `conta` devolve (numerador, denominador) ou None."""
    saida = []
    for ano, r in sorted(retratos_de_junho(d).items()):
        try:
            par = conta(r)
        except KeyError:   # ano publicado antes das colunas novas
            continue
        if par and par[1]:
            saida.append(linha("", ano, f"{ano}-06-30", f"jun/{ano}", *par, *par))
    return saida


def efetivos(d: Dados) -> list[dict]:
    return de_junho(d, lambda r: (r["efetivos"], 1))


def efetivos_supes(d: Dados) -> list[dict]:
    return de_junho(d, lambda r: (100 * r["nas_supes"], r["com_local"])
                    if r["com_local"] >= LOCAL_MINIMO * r["efetivos"] else None)


def efetivos_30_anos(d: Dados) -> list[dict]:
    return de_junho(d, lambda r: (100 * r["mais_30_anos"], r["com_tempo"]))


def cedidos(d: Dados) -> list[dict]:
    return de_junho(d, lambda r: (100 * r["cedidos"], r["cedidos"] + r["efetivos"]))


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


def sem_pessoal(l: dict) -> bool:
    return l["grupo_codigo"] != PESSOAL


def pago_com_restos(d: Dados, se=lambda l: True) -> dict:
    s = execucao(d, "pago", se)
    for k, v in execucao(d, "rap_pagos", se).items():
        s[k] += v
    return s


def fechado_execucao(d: Dados) -> tuple[int, int]:
    return d.fechado("orcamento_mensal", {l["mes"] for l in d.ler("orcamento/execucao_mensal.csv")})


def parte_do_gasto(d: Dados, desde: int, se, base=sem_pessoal) -> list[dict]:
    """Percentual do pago (com restos a pagar) que atende a `se`, sobre o pago que atende a `base`."""
    return anual(fechado_execucao(d), desde, pago_com_restos(d, lambda l: base(l) and se(l)), pago_com_restos(d, base), escala=100)


def gasto_fiscalizacao_alerta(d: Dados) -> list[dict]:
    gasto = pago_com_restos(d, lambda l: l["acao_codigo"] in FISCALIZACAO)
    area = somar(d.ler("atividade_fim/deter_alertas.csv"), "area_km2", lambda l: l["grupo"] == "Desmatamento")
    return anual(min(fechado_execucao(d), d.fechado("deter", meses(area))), 2019, gasto, area, escala=1e-3, fator=d.ipca())


def dotacao_empenhada(d: Dados) -> list[dict]:
    dotacao: dict = defaultdict(float)
    for l in d.ler("orcamento/orcamento_despesa.csv"):
        if l["grupo_despesa_codigo"] != RESERVA and l["acao_codigo"] in DISCRICIONARIAS:
            dotacao[int(l["ano"])] += float(l["dotacao_atualizada"] or 0)
    emp = execucao(d, "empenhado", lambda l: l["codigo_uo"] == UO_IBAMA and l["acao_codigo"] in DISCRICIONARIAS)
    linhas = anual(d.fechado("orcamento_mensal", meses(emp)), min(dotacao), emp, escala=100)
    for l in linhas:
        l["denominador"] = round(dotacao[l["ano"]], 2)
        l["denominador_ano"] = l["denominador"] if l["numerador_ano"] != "" else ""
    return [l for l in linhas if l["denominador"]]


def pago_empenhado(d: Dados) -> list[dict]:
    return anual(fechado_execucao(d), 2014, execucao(d, "pago"), execucao(d, "empenhado"), escala=100)


def liquidado_empenhado(d: Dados) -> list[dict]:
    return anual(fechado_execucao(d), 2014, execucao(d, "liquidado", sem_pessoal), execucao(d, "empenhado", sem_pessoal),
                 escala=100)


def restos_pagos(d: Dados) -> list[dict]:
    emp, pago = execucao(d, "empenhado"), execucao(d, "pago")
    linhas = anual(fechado_execucao(d), 2015, execucao(d, "rap_pagos"), escala=100)
    for l in linhas:
        l["denominador"] = round(no_ano(emp, "", l["ano"] - 1) - no_ano(pago, "", l["ano"] - 1), 2)
        l["denominador_ano"] = l["denominador"] if l["numerador_ano"] != "" else ""
    return [l for l in linhas if l["denominador"] > 0]


def acoes_finalisticas(d: Dados) -> list[dict]:
    return parte_do_gasto(d, 2014, lambda l: l["acao_codigo"] not in GESTAO_INTERNA,
                          lambda l: sem_pessoal(l) and l["acao_codigo"] not in BENEFICIOS)


def investimento(d: Dados) -> list[dict]:
    return anual(fechado_execucao(d), 2014, execucao(d, "empenhado", lambda l: l["grupo_codigo"] == INVESTIMENTOS),
                 execucao(d, "empenhado", sem_pessoal), escala=100)


def gasto_ti(d: Dados) -> list[dict]:
    return parte_do_gasto(d, 2019, lambda l: l["elemento_codigo"] == SERVICOS_TI)


def execucao_supes(d: Dados) -> list[dict]:
    supes = {l["codigo_uasg"] for l in d.ler("cadastro/uasgs.csv") if l["area_sigla"].startswith("Supes-")}
    return parte_do_gasto(d, 2014, lambda l: l["codigo_ug"] in supes)


def custo_administrativo(d: Dados) -> list[dict]:
    gasto = pago_com_restos(d, lambda l: sem_pessoal(l) and l["acao_codigo"] == ADMINISTRACAO)
    return por_efetivo(d, anual(fechado_execucao(d), 2014, gasto, escala=1e-3, fator=d.ipca()))


# ------------------------------------------------------------------------------------------------ arrecadação
def receita(d: Dados, valor: str = "realizado", se=lambda l: True) -> dict:
    return somar(d.ler("receitas/arrecadacao_mensal.csv"), valor, se, mes="mes")


def fechado_receita(d: Dados) -> tuple[int, int]:
    return d.fechado("receitas", {l["mes"] for l in d.ler("receitas/arrecadacao_mensal.csv")})


def receita_prevista(d: Dados) -> list[dict]:
    """A previsão entra de uma vez, num mês só: o divisor é sempre a do ano inteiro. Até 2015 a receita vem toda em dezembro."""
    prevista = receita(d, "previsto")
    linhas = anual(fechado_receita(d), 2016, receita(d), escala=100)
    for l in linhas:
        l["denominador"] = round(no_ano(prevista, "", l["ano"]), 2)
        l["denominador_ano"] = l["denominador"] if l["numerador_ano"] != "" else ""
    return [l for l in linhas if l["denominador"] > 0]


def tcfa(d: Dados) -> list[dict]:
    def taxa(l):
        return l["grupo"] == "TCFA"
    s = receita(d, se=taxa)
    for k, v in somar(d.ler("receitas/arrecadacao_outros_orgaos.csv"), "realizado", taxa, mes="mes").items():
        s[k] += v
    return anual(fechado_receita(d), 2016, s, escala=1e-6, fator=d.ipca())


def arrecadacao_gasto(d: Dados) -> list[dict]:
    return anual(min(fechado_receita(d), fechado_execucao(d)), 2016, receita(d), pago_com_restos(d, sem_pessoal), escala=100)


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


def viagens_urgentes(d: Dados) -> list[dict]:
    v = [l for l in viagens(d) if l["urgente"] in ("Sim", "Não")]
    todas = somar(v, "viagens")
    return anual(d.fechado("viagens", meses(todas)), 2020, somar(v, "viagens", lambda l: l["urgente"] == "Sim"), todas, escala=100)


def compras(d: Dados) -> list[dict]:
    return [{**l, "mes_ref": l["data_publicacao"][:7], "um": 1} for l in d.ler("licitacoes/contratacoes_14133.csv")]


def contratacao_direta(d: Dados) -> list[dict]:
    c = compras(d)
    todas = somar(c, "um")
    return anual(d.fechado("licitacoes", meses(todas)), 2023,
                 somar(c, "um", lambda l: l["contratacao_direta"].lower() == "true"), todas, escala=100)


def direta_valor(d: Dados) -> list[dict]:
    c = [l for l in compras(d) if not l["alerta_qualidade"]]
    return anual(d.fechado("licitacoes", {l["mes_ref"] for l in c if l["mes_ref"]}), 2023,
                 somar(c, "valor_homologado", lambda l: l["contratacao_direta"].lower() == "true"),
                 somar(c, "valor_homologado"), escala=100)


def pca_fim_de_ano(d: Dados) -> list[dict]:
    """Itens de cada plano, só de anos encerrados: o plano do ano corrente ainda recebe itens (em 01/01/2027, 908; 2026 fechou com
    2.438)."""
    itens, no_fim = defaultdict(int), defaultdict(int)
    for l in d.ler("pca/pca_itens.csv"):
        if l["data_prevista_formalizacao"]:
            itens[int(l["ano_pca"])] += 1
            no_fim[int(l["ano_pca"])] += l["data_prevista_formalizacao"][5:7] in ("10", "11", "12")
    coleta = int((d.status.get("pca", {}).get("ultima_coleta_ok") or agora_iso())[:4])
    return [linha("", a, f"{a}-12-31", f"plano de {a}", 100 * no_fim[a], n, 100 * no_fim[a], n)
            for a, n in sorted(itens.items()) if a < coleta]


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
    v = [l for l in d.ler("atividade_fim/lai_pedidos.csv") if l["no_prazo"] in ("Sim", "Não")]   # sem resposta vem com 0 dia
    todos = somar(v, "pedidos", mes="mes")
    return anual(d.fechado("lai", meses(todos)), 2013, somar(v, "dias_resposta", mes="mes"), todos)


def lai_concedido(d: Dados) -> list[dict]:
    v = [l for l in d.ler("atividade_fim/lai_pedidos.csv") if l["decisao"] in LAI_DECIDIDOS]
    todos = somar(v, "pedidos", mes="mes")
    return anual(d.fechado("lai", meses(todos)), 2013, somar(v, "pedidos", lambda l: l["decisao"] == LAI_DECIDIDOS[0], mes="mes"),
                 todos, escala=100)


def lai_prorrogado(d: Dados) -> list[dict]:
    v = d.ler("atividade_fim/lai_pedidos.csv")
    todos = somar(v, "pedidos", mes="mes")
    return anual(d.fechado("lai", meses(todos)), 2013, somar(v, "pedidos", lambda l: l["prorrogado"] == "Sim", mes="mes"), todos,
                 escala=100)


# ------------------------------------------------------------------------------------------------ saídas
def linhas_catalogo() -> list[dict]:
    return [{"indicador": i.id, "ordem": n, "nome": i.nome, "pergunta": i.pergunta, "area": i.area, "grupo": i.grupo,
             "ordem_grupo": ORDEM_GRUPOS.index(i.grupo) + 1, "formula": i.formula, "limites": i.limites, "fonte": i.fonte,
             "sentido": i.sentido, "sinal": {MAIOR: 1, MENOR: -1}.get(i.sentido, 0), "prefixo": i.prefixo, "sufixo": i.sufixo,
             "casas": i.casas, "por_uf": "Sim" if i.por_uf else "Não"}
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
    (dir_dados / "indicadores/cobertura.csv").unlink(missing_ok=True)   # tabela retirada em 25/12/2026
    status = contexto.get("status") or {l["fonte"]: l for l in ler_csv(dir_dados / "_status.csv")}
    valores, avisos = calcular(Dados(dir_dados, status), ler_csv(dir_dados / ARQ_VALORES))
    for a in avisos:
        print(f"  {a}", flush=True)
    hoje = agora_iso()[:10]   # o plano de compras vale até 31/12: data futura não é referência da fonte
    ref = max((l["data_ref"] for l in valores if l["data_ref"] <= hoje), default="")
    return [
        Saida(ARQ_VALORES, valores, COLUNAS_VALORES, minimo_linhas=50, referencia=ref, observacao="; ".join(avisos)),
        Saida(ARQ_CATALOGO, linhas_catalogo(), COLUNAS_CATALOGO, minimo_linhas=5, tolerancia_queda=None, referencia=ref),
    ]
