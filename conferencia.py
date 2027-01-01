"""Conferência permanente das tabelas publicadas, ao fim de cada coleta e sem rede.

A validação (validacao.py) olha uma tabela de cada vez; aqui se procura o que só aparece ao comparar:
- somas que têm de bater entre tabelas (erro);
- mês faltando no meio de uma série (erro);
- último mês encerrado muito fora do que a mesma época do ano já registrou (aviso: pode ser real, alguém precisa olhar).

O resultado vai para a mensagem da fonte em _status.csv e para o resumo da execução; erro faz a execução terminar em falha,
sem tirar do ar o que já foi publicado.

Uso: python conferencia.py <pasta de dados>
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

from coletores.comum import ler_csv
from coletores.orcamento_mensal import ARQ_RETIDOS, excesso_retido
from indicadores.calcular import RECORTE_DA_ACAO

FOLGA = 3          # quantas vezes acima do maior (ou abaixo do menor) valor já visto na mesma época do ano
MINIMO_ANOS = 4    # anos de história para falar em salto
# fonte -> (arquivo, coluna do mês, coluna de valor, desde): séries mensais sem buraco
SERIES = {
    "orcamento_mensal": ("orcamento/execucao_mensal.csv", "mes", "pago", "2014-01"),
    "lai": ("atividade_fim/lai_pedidos.csv", "mes", "pedidos", "2012-06"),
    "sinaflor": ("atividade_fim/sinaflor.csv", "mes_ref", "autorizacoes", "2019-01"),
    "focos": ("atividade_fim/focos_calor.csv", "mes_ref", "focos", "2003-01"),
    "deter": ("atividade_fim/deter_alertas.csv", "mes_ref", "alertas", "2016-08"),
    "autos": ("atividade_fim/autos_infracao.csv", "mes_ref", "autos", "2008-01"),
    "embargos": ("atividade_fim/embargos.csv", "mes_ref", "termos", "2008-01"),
    "receitas": ("receitas/arrecadacao_mensal.csv", "mes", "realizado", "2016-01"),
    "viagens": ("viagens/viagens_resumo.csv", None, "viagens", "2019-01"),
}


def numero(v) -> float:
    return float(v) if v not in ("", None) else 0.0


def soma_por(linhas: list[dict], chave, valor: str) -> dict[str, float]:
    s: dict[str, float] = defaultdict(float)
    for l in linhas:
        s[chave(l)] += numero(l[valor])
    return s


def meses_entre(inicio: str, fim: str) -> list[str]:
    a, m, saida = int(inicio[:4]), int(inicio[5:7]), []
    while f"{a}-{m:02d}" <= fim:
        saida.append(f"{a}-{m:02d}")
        a, m = a + m // 12, m % 12 + 1
    return saida


def conferir_serie(serie: dict[str, float], desde: str, coleta: str) -> list[tuple[str, str]]:
    """coleta: AAAA-MM da coleta; o mês dela ainda corre e não é julgado."""
    encerrados = {m: v for m, v in serie.items() if desde <= m < coleta}
    if not encerrados:
        return [("erro", f"nenhum mês encerrado desde {desde}")]
    ultimo = max(encerrados)
    achados = []
    faltam = [m for m in meses_entre(desde, ultimo) if m not in encerrados]
    if faltam:
        achados.append(("erro", f"{len(faltam)} mês(es) sem dado no meio da série: {', '.join(faltam[:6])}"))
    mes = int(ultimo[5:7])
    epoca = {(mes - 2) % 12 + 1, mes, mes % 12 + 1}   # o mesmo mês e os vizinhos, nos outros anos
    antes = [v for m, v in encerrados.items() if int(m[5:7]) in epoca and m[:4] < ultimo[:4]]
    if len({m[:4] for m in encerrados}) > MINIMO_ANOS and antes:
        v, menor, maior = encerrados[ultimo], min(antes), max(antes)
        if v > FOLGA * maior or v < menor / FOLGA:
            achados.append(("aviso", f"{ultimo} fora do histórico: {v:,.0f}, e nesta época do ano foi de {menor:,.0f} a "
                                     f"{maior:,.0f}"))
    return achados


def comparar(rotulo: str, a: dict[str, float], b: dict[str, float], tolerancia: float) -> list[tuple[str, str]]:
    ruins = [k for k in sorted(set(a) & set(b)) if abs(a[k] - b[k]) > tolerancia * max(abs(a[k]), abs(b[k]), 1)]
    return [("erro", f"{rotulo}: não bate em {', '.join(ruins[:6])}")] if ruins else []


def conferir(pasta: Path, status: dict[str, dict]) -> list[tuple[str, str, str]]:
    """[(fonte, "erro" ou "aviso", texto)]. Tabela que ainda não existe é assunto da coleta, não daqui."""
    def ler(arquivo):
        return ler_csv(pasta / arquivo)

    def coleta(fonte):
        return (status.get(fonte, {}).get("ultima_coleta_ok") or "9999-12")[:7]
    achados = []

    def anotar(fonte, itens):
        achados.extend((fonte, nivel, t) for nivel, t in itens)

    for fonte, (arquivo, col, valor, desde) in SERIES.items():
        linhas = ler(arquivo)
        if linhas:
            def chave(l, col=col):
                return l[col] if col else f"{l['ano']}-{int(l['mes'] or 0):02d}"
            anotar(fonte, conferir_serie(soma_por(linhas, chave, valor), desde, coleta(fonte)))

    execucao, anual, dotacao = (ler(f"orcamento/{a}.csv") for a in ("execucao_mensal", "serie_anual", "orcamento_despesa"))
    if execucao and anual:   # o ano corrente pode ter um dia de diferença entre os dois
        fechados = {l["ano"]: l for l in anual if l["ano_parcial"] == "não"}
        excesso = excesso_retido(ler(ARQ_RETIDOS))   # a série anual traz o defeito dos meses retidos na mensal
        for col in ("empenhado", "pago"):
            por_ano = soma_por(execucao, lambda l: l["mes"][:4], col)
            por_ano = {a: v + excesso[a, col] for a, v in por_ano.items()}
            anotar("orcamento_mensal", comparar(f"{col} por ano x série anual", por_ano,
                                                {a: numero(l[col]) for a, l in fechados.items()}, 0.01))
    if execucao and dotacao:
        emp = soma_por([l for l in execucao if l["codigo_uo"] == "44201"], lambda l: l["mes"][:4], "empenhado")
        dot = soma_por(dotacao, lambda l: l["ano"], "dotacao_atualizada")
        acima = [a for a in sorted(dot) if dot[a] and emp.get(a, 0) > 1.01 * dot[a]]   # em janeiro a LOA pode não ter entrado
        if acima:
            anotar("orcamento", [("erro", f"empenhado maior que a dotação em {', '.join(acima)}")])
    if execucao or dotacao:   # código novo (LOA nova): o painel o trata como "Demais" até alguém classificar
        novas = {l["acao_codigo"] for l in execucao + dotacao if l.get("acao_codigo")} - set(RECORTE_DA_ACAO)
        if novas:
            anotar("orcamento", [("aviso", f"ação sem classificação em config/acoes_discricionarias.csv: {', '.join(sorted(novas))}")])
    forca, serie, brigada = ler("pessoas/forca_trabalho.csv"), ler("historico/pessoas_serie.csv"), ler(
        "atividade_fim/brigadistas.csv")
    if forca and serie:
        anotar("pessoas", comparar("força de trabalho x série mensal", soma_por(forca, lambda l: l["mes"], "pessoas"),
                                   soma_por(serie, lambda l: l["mes"], "pessoas"), 0))
    if forca and brigada:
        anotar("pessoas", comparar(
            "brigadistas x força de trabalho", soma_por(brigada, lambda l: l["mes_ref"].replace("-", ""), "brigadistas"),
            soma_por([l for l in forca if l["categoria"] == "Temporário: brigadista"], lambda l: l["mes"], "pessoas"), 0))
    resumo, viajantes = ler("viagens/viagens_resumo.csv"), ler("viagens/viajantes_mes.csv")
    if resumo and viajantes:   # as duas saem do mesmo arquivo: qualquer diferença é erro de conta
        for col, folga in (("viagens", 0), ("valor_total", 0.0001)):
            a, b = (soma_por(t, lambda l: f"{l['ano']}-{int(l['mes'] or 0):02d}", col) for t in (viajantes, resumo))
            itens = comparar(f"{col} por pessoa x resumo", a, b, folga)
            if set(a) != set(b):
                itens.append(("erro", f"{col} por pessoa x resumo: meses diferentes"))
            anotar("viagens", itens)
    return achados


def main() -> int:
    pasta = Path(sys.argv[1])
    achados = conferir(pasta, {l["fonte"]: l for l in ler_csv(pasta / "_status.csv")})
    for fonte, nivel, texto in achados:
        print(f"{nivel.upper()} [{fonte}] {texto}")
    print(f"conferência: {sum(n == 'erro' for _, n, _ in achados)} erro(s), {sum(n == 'aviso' for _, n, _ in achados)} aviso(s)")
    return int(any(n == "erro" for _, n, _ in achados))


if __name__ == "__main__":
    sys.exit(main())
