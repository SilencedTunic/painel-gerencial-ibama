"""As páginas do painel, em layout de fluxo: cada linha ocupa a largura toda ou a divide em colunas, e a
página cresce para baixo até caber tudo sem cortar texto (o relatório rola na vertical).

Regras de leitura: gráfico de barras com altura para todas as categorias (`altura_barras`), linha do tempo longa
em largura inteira, tabela com quebra de linha, contagem sem "Mil".
"""

from __future__ import annotations

import json

from indicadores.calcular import RECORTE_DA_ACAO
from indicadores.catalogo import FIM, GESTAO, GRUPOS, INDICADORES

from .base import AGUA, CINZA_ESCURO, NAVY, NAVY_CLARO, TERRA, VERDE, coluna, medida
from .modelo import CALENDARIO as CAL, DESTAQUES, INICIO_INTEGRADO, NA_LISTA
from .visuais import ORDEM_PAGINAS, RESUMO, VAO, X0, X1, Pagina, altura_barras, colunas_grade, espelhar_filtros, so_com

MI, BI = 1e6, 1e9
W = X1 - X0          # largura útil
H_LINHA = 330        # linha do tempo de largura inteira
H_MEIA = 310         # gráficos lado a lado
H_BAIXA = 260        # páginas longas em blocos
LEITURA = ("Sem filtro de ano ou mês, cada indicador usa o mês mais recente da fonte; \"no ano\" soma de janeiro "
           "até ele, mesmo que o mês ainda esteja parcial, e a variação compara só os meses que a fonte já completou com os "
           "mesmos meses do ano anterior.")
POR_UG = (" O filtro de área aqui só separa Sede e Superintendências: diretorias (Dipro, Dilic etc.) não têm unidade "
          "gestora própria e deixam a página vazia.")


def g(n, i, span=1):
    return colunas_grade(n, i, span)


def duas(p: Pagina, h, esquerda, direita):
    """Dois blocos lado a lado na mesma altura: cada função recebe (x, y, w, h)."""
    y = p.linha(h)
    for i, f in enumerate((esquerda, direita)):
        x, w = g(2, i)
        f(x, y, w, h)


H_MAPA = altura_barras(27, 22)   # mapa ao lado das 27 UFs em barras, sem rolagem


def mapa_e_barras(p: Pagina, texto_mapa, texto_barras, valor, rotulo, sub_mapa, sub_barras, dicas=(), unidades=None):
    """O mapa mostra onde; as barras ao lado, quanto (o mapa não escreve valores sobre as UFs)."""
    duas(p, H_MAPA,
         lambda x, y, w, h: p.mapa(x, y, w, h, texto_mapa, (valor, rotulo), subtitulo=sub_mapa, dicas=dicas),
         lambda x, y, w, h: p.grafico("clusteredBarChart", x, y, w, h, texto_barras, ("UF", "uf"), [(valor, rotulo)],
                                      subtitulo=sub_barras, ordem="valor", unidades=unidades, legenda=False))


def lista_de_acoes(*recortes) -> str:
    return ", ".join(a for a, r in RECORTE_DA_ACAO.items() if r in recortes)


ACOES_DE_HOJE, ACOES_ANTIGAS = lista_de_acoes("Discricionária"), lista_de_acoes("Antecessora")
SO_SUPES = "Só as Superintendências: a Sede, no DF, apagaria as outras UFs"


def visao() -> Pagina:
    p = Pagina("visao", "Visão geral", "Subtítulo visão")
    p.indicadores([("[Rótulo empenhado sobre dotação]", "% empenhado (texto)", "% empenhado", "Empenhado (12 meses)"),
                   ("[Rótulo pago no ano]", "Pago no ano (texto)", "Pago", "Pago (12 meses)"),
                   ("Pessoas em exercício", "Pessoas no Ibama (texto)", "Pessoas no Ibama",
                    "Pessoas no Ibama (12 meses)"),
                   ("Brigadistas", "Brigadistas (texto)", "Brigadistas", "Brigadistas (12 meses)")])
    p.indicadores([("Arrecadado no ano", "Arrecadado no ano (texto)", "Arrecadado no ano", "Arrecadado (12 meses)"),
                   ("Multas no ano, parte do Ibama", "Multas arrecadado no ano (texto)", "Multas arrecadado no ano",
                    "Multas (12 meses)"),
                   ("TCFA no ano, parte do Ibama", "TCFA arrecadado no ano (texto)", "TCFA arrecadado no ano",
                    "TCFA (12 meses)"),
                   ("Arrecadado sobre o previsto", "% da previsão (texto)", "% da previsão", None)])
    p.indicadores([("Contratos vigentes", "Contratos vigentes (texto)", "Contratos vigentes", None),
                   ("Contratos que vencem em 90 dias", "Vencem em 90 dias (texto)", "Aviso periodo", None, True),
                   ("Contratações no ano", "Contratações no ano (texto)", "Contratações no ano",
                    "Contratações (12 meses)"),
                   ("Viagens no ano", "Viagens no ano (texto)", "Viagens", "Viagens (12 meses)")])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "A execução deste ano está à frente da do ano passado?", (CAL, "mes_nome"),
             [("Empenhado acumulado (ano de referência)", "Este ano"), ("Empenhado acumulado (ano anterior)",
                                                                       "Ano anterior")],
             subtitulo="[Subtítulo empenhado acumulado]", rotulos=False, unidades=MI,
             cores=[NAVY, CINZA_ESCURO]),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "E a arrecadação?", (CAL, "mes_nome"),
             [("Arrecadado acumulado (ano de referência)", "Este ano"), ("Arrecadado acumulado (ano anterior)",
                                                                        "Ano anterior")],
             subtitulo="Receitas do Ibama acumuladas de janeiro a cada mês; não muda com UF ou área", rotulos=False,
             unidades=MI, cores=[NAVY, CINZA_ESCURO]))
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "Como evolui a força de trabalho?", (CAL, "mes_ref"),
             [("Pessoas no Ibama (mês)", "Em exercício"), ("Brigadistas (mês)", "Brigadistas")],
             subtitulo="Pessoas em exercício e brigadistas, por mês", rotulos=False),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "Quanto se viaja?", (CAL, "mes_ref"),
             [("Viagens (mês)", "No mês"), ("Viagens (média 12 meses)", "Média de 12 meses")],
             subtitulo="Viagens a serviço por mês de início; a linha tracejada é a média dos 12 meses até cada mês",
             rotulos=False, cores=[NAVY, CINZA_ESCURO], tracejadas=["Viagens (média 12 meses)"]))
    y = p.linha(470)   # as 15 fontes sem rolagem
    p.tabela(X0, y, W, 470,
             [coluna("Fontes", "fonte_nome", "Fonte"), medida("Situação da fonte", "Situação"),
              coluna("Fontes", "ultima_coleta_ok", "Última coleta com sucesso"),
              coluna("Fontes", "referencia_br", "Dado de origem até")],
             "As fontes estão em dia?", larguras=[320, 160, 240, 220], totais=False,
             subtitulo="Em dia: coletada hoje ou ontem. A data do dado de origem é a que a própria fonte publica. Não muda "
                       "com os filtros")
    return p.fechar("Dados públicos (Portal da Transparência, Compras.gov.br, PNCP, Siorg, Banco Central, CGU/Fala.BR, "
                    "PAMGIA/Ibama, INPE). Painel gerencial da Assessoria da Presidência do Ibama; não substitui as fontes "
                    "oficiais. " + LEITURA)


def orcamento() -> Pagina:
    p = Pagina("orcamento", "Orçamento", "Subtítulo orçamento",
               [("Ação", "Execução", "acao_rotulo"), ("Grupo de despesa", "Execução", "grupo_nome"),
                ("Emenda", "Execução", "emenda")])
    p.indicadores([("Dotação sem reserva*", "Dotação atualizada (texto)", "Dotação atualizada", None),
                   ("Empenhado no ano", "Empenhado no ano (texto)", "Empenhado", "Empenhado (12 meses)"),
                   ("Liquidado no ano", "Liquidado no ano (texto)", "Liquidado", "Liquidado (12 meses)"),
                   ("Pago no ano", "Pago no ano (texto)", "Pago", "Pago (12 meses)"),
                   ("Empenhado / dotação", "% empenhado (texto)", "% empenhado", None),
                   ("Restos a pagar pagos", "RAP pagos no ano (texto)", "RAP pagos", "RAP pagos (12 meses)")])
    # sem pessoal: a folha se liquida quase inteira e esconde o resto
    duas(p, H_LINHA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "Quanto do empenhado já foi liquidado?", (CAL, "mes_nome"),
             [("% liquidado até o mês (ano de referência)", "Este ano"), ("% liquidado até o mês (ano anterior)", "Ano anterior"),
              ("% liquidado até o mês (média de 5 anos)", "Média dos 5 anteriores")],
             subtitulo="Liquidado sobre empenhado, de janeiro a cada mês. Nunca conta pessoal, salvo se filtrado", rotulos=False,
             cores=[NAVY, AGUA, CINZA_ESCURO], tracejadas=["% liquidado até o mês (média de 5 anos)"], eixo_max=1),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "E em cada ano?", (CAL, "ano"), [("% liquidado no próprio ano", "Liquidado")],
             subtitulo="Todos os anos até o último mês encerrado. Nunca conta pessoal, salvo se filtrado", eixo_max=1))
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se executou em cada ano?", (CAL, "ano"),
             [("Empenhado (mês)", "Empenhado"), ("Liquidado (mês)", "Liquidado"), ("Pago (mês)", "Pago")],
             subtitulo="Soma dos lançamentos do ano, em valores correntes", rotulos=False, unidades=MI),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O ano está à frente do anterior?", (CAL, "mes_nome"),
             [("Empenhado acumulado (ano de referência)", "Este ano"), ("Empenhado acumulado (ano anterior)",
                                                                       "Ano anterior")],
             subtitulo="Empenhado acumulado de janeiro a cada mês", rotulos=False, unidades=MI,
             cores=[NAVY, CINZA_ESCURO]))
    y = p.linha(H_LINHA)
    p.grafico("clusteredColumnChart", X0, y, W, H_LINHA, "Quanto se pagou por ano, a preços de hoje?",
              (CAL, "ano"), [("Pago (a preços de hoje)", "Pago a preços de hoje")],
              subtitulo="Pago de cada ano corrigido pelo IPCA até hoje", unidades=MI)
    # Área (28 itens) à esquerda; à direita, grupo de despesa, restos a pagar e emendas empilhados
    h_area = altura_barras(28)
    y = p.linha(h_area)
    x, w = g(2, 0)
    p.grafico("clusteredBarChart", x, y, w, h_area, "Onde se empenha?", ("Área", "area_sigla"), ["Empenhado no ano"],
              subtitulo="Empenhado no ano por Sede e Superintendência (pela unidade gestora)", ordem="valor",
              unidades=MI)
    x, w = g(2, 1)
    h3 = (h_area - 2 * VAO) / 3
    p.grafico("clusteredBarChart", x, y, w, h3, "Em que grupo de despesa?", ("Execução", "grupo_nome"),
              ["Empenhado no ano"], subtitulo="Empenhado no ano por grupo de despesa", ordem="valor", unidades=MI,
              margem=50)
    p.grafico("clusteredColumnChart", x, y + h3 + VAO, w, h3, "Quanto de restos a pagar se pagou?", (CAL, "ano"),
              [("RAP pagos (mês, R$ mi)", "Restos a pagar pagos")], subtitulo="R$ milhões de restos a pagar pagos em cada ano",
              cores=[TERRA])
    p.grafico("clusteredBarChart", x, y + 2 * (h3 + VAO), w, h3, "Quanto vem de emenda parlamentar?",
              ("Execução", "emenda"), ["Empenhado no ano"], subtitulo="Empenhado no ano, com e sem emenda",
              ordem="valor", unidades=MI, margem=45)
    mapa_e_barras(p, "Onde as Superintendências empenham?", "Quanto em cada uma?", "Empenhado nas Superintendências",
                  "Empenhado no ano", SO_SUPES, "Empenhado no ano, em R$ milhões, por UF da Superintendência",
                  dicas=[("Pago no ano", "Pago no ano")], unidades=MI)
    h_acoes = 420   # as discricionárias cabem sem rolagem; "Todas as despesas" tem 26 ações e rola
    y = p.linha(h_acoes)
    p.tabela(X0, y, W, h_acoes,
             [coluna("Execução", "acao_rotulo", "Ação orçamentária"), medida("Empenhado no ano", "Empenhado no ano"),
              medida("Liquidado no ano", "Liquidado no ano"), medida("Pago no ano", "Pago no ano")],
             "Quais ações concentram o empenho?", ordenar=(medida("Empenhado no ano"), "Descending"),
             subtitulo="Execução no ano por ação, da maior para a menor", larguras=[560, 140, 140, 140])
    return p.fechar("Fonte: Portal da Transparência (execução da despesa por mês e orçamento da despesa) e IPCA do Banco "
                    "Central. * Dotação atualizada sem a reserva de contingência, que não se executa. Dotação e percentual "
                    "são do Ibama inteiro (unidade orçamentária 44201) e seguem os filtros de despesas do orçamento, de ação e de "
                    "grupo; a fonte não separa a dotação por emenda. A página abre só com as ações discricionárias; \"Todas as "
                    "despesas\" inclui pessoal, benefícios, sentenças e repasses. Ações discricionárias: " + ACOES_DE_HOJE + ". Em anos "
                    "anteriores, também " + ACOES_ANTIGAS + ". O indicador de empenho liquidado, na página Desempenho da gestão, conta todas "
                    "as ações, sem pessoal, e por isso difere do gráfico desta página. Os valores executados respondem aos filtros "
                    "de UF e área pela unidade gestora (a Sede paga despesas de todo o país). " + LEITURA + POR_UG)


def superintendencias() -> Pagina:
    """O estado inteiro numa página: a gestão da Superintendência e o que acontece no território dela. Sem UF escolhida, a soma
    das 26; os dois quadros do fim mostram sempre todas, em ordem alfabética (sem ranking)."""
    p = Pagina("superintendencias", "Superintendências", "Subtítulo superintendências")
    uf = next(v for v in p.visuais if v["visual"].get("syncGroup", {}).get("groupName") == "global_uf")

    p.secao("A Superintendência", "Gente, dinheiro e contratos das unidades da Superintendência. No DF não há: as unidades são da Sede")
    p.indicadores([("Pessoas em exercício", "Supes: Pessoas no Ibama (texto)", "Supes: Pessoas no Ibama",
                    "Supes: Pessoas no Ibama (12 meses)"),
                   ("Efetivos", "Supes: Efetivos (texto)", "Supes: Efetivos", "Supes: Efetivos (12 meses)"),
                   ("[Rótulo empenhado no ano]", "Supes: Empenhado no ano (texto)", "Supes: Empenhado", "Supes: Empenhado (12 meses)"),
                   ("[Rótulo pago no ano]", "Supes: Pago no ano (texto)", "Supes: Pago", "Supes: Pago (12 meses)")])
    p.indicadores([("Contratos vigentes", "Supes: Contratos vigentes (texto)", "Aviso periodo", None),
                   ("Contratos que vencem em 90 dias", "Supes: Vencem em 90 dias (texto)", "Aviso periodo", None, True),
                   ("Contratações no ano", "Supes: Contratações no ano (texto)", "Supes: Contratações",
                    "Supes: Contratações (12 meses)"),
                   ("Viagens no ano", "Supes: Viagens no ano (texto)", "Supes: Viagens", "Supes: Viagens (12 meses)")])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O quadro cresce ou encolhe?", (CAL, "mes_ref"),
             [("Supes: Pessoas no Ibama (mês)", "Em exercício"), ("Supes: Efetivos (mês)", "Efetivos")],
             subtitulo="Sem brigadistas. Parte dos degraus é unidade que o SIAPE não informou naquele mês",
             rotulos=False, cores=[NAVY, AGUA], do_zero=True),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se gasta por ano?", (CAL, "ano"),
             [("Supes: Pago (mês, R$ mi)", "Pago no ano")], subtitulo="[Subtítulo pago por ano]", legenda=False))
    y = p.linha(330)
    p.tabela(X0, y, W, 330,
             [coluna("Contratos", "vigencia_fim", "Fim da vigência"), coluna("Contratos", "uf", "UF"),
              coluna("Contratos", "fornecedor_nome", "Fornecedor"), coluna("Contratos", "objeto_resumo", "Objeto"),
              medida("Supes: Valor do contrato", "Valor global")],
             "Que contratos vencem primeiro?", ordenar=(coluna("Contratos", "vigencia_fim"), "Ascending"),
             subtitulo="Retrato de hoje: não muda com ano ou mês", larguras=[90, 40, 230, 460, 130])

    p.secao("O território", "O que acontece no estado e a resposta do Ibama ali, de qualquer unidade: a UF é a do fato, não a de quem agiu (a dos brigadistas é a da unidade)")
    p.indicadores([("[Rótulo PRODES]", "Desmatamento PRODES no ano (texto)", "Desmatamento PRODES", None),
                   ("Área em alertas DETER no ano (km²)", "Área desmatada DETER no ano (texto)", "Área desmatada DETER",
                    "Área desmatada DETER (12 meses)"),
                   ("Focos de calor no ano", "Focos no ano (texto)", "Focos", "Focos (12 meses)"),
                   ("Brigadistas em campo", "Brigadistas em campo (texto)", "Brigadistas em campo", "Brigadistas em campo (12 meses)")])
    p.indicadores([("Autos de infração no ano", "Autos no ano (texto)", "Autos", "Autos (12 meses)"),
                   ("Multas aplicadas no ano", "Multas aplicadas no ano (texto)", "Multas aplicadas", "Multas aplicadas (12 meses)"),
                   ("Embargos no ano", "Embargos no ano (texto)", "Embargos", "Embargos (12 meses)"),
                   ("Autorizações do Sinaflor no ano", "Autorizações no ano (texto)", "Autorizações", "Autorizações (12 meses)")])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se desmata e quanto se embarga?", (CAL, "ano_prodes"),
             [("Desmatamento PRODES (ano PRODES)", "Desmatamento (PRODES)"), ("Área embargada (ano PRODES)", "Área embargada")],
             subtitulo=f"Km² por ano PRODES (ago a jul), desde {INICIO_INTEGRADO}", rotulos=False, cores=[VERDE, NAVY]),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos autos e embargos por ano?", (CAL, "ano"),
             [("Autos (mês)", "Autos"), ("Embargos (mês)", "Embargos")],
             subtitulo="Autos não cancelados, de todos os tipos, e termos de embargo", rotulos=False, cores=[NAVY, AGUA]))
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos focos por ano?", (CAL, "ano"), [("Focos (mês, desde 2013, mil)", "Focos")],
             subtitulo="Milhares de focos de calor pelo satélite de referência do INPE, desde 2013", cores=[VERDE], legenda=False),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "E quantos brigadistas?", (CAL, "ano"),
             [("Pico de brigadistas (por ano)", "Pico em campo")],
             subtitulo="Maior número de brigadistas do Ibama em campo num mesmo mês de cada ano", legenda=False))
    y = p.linha(altura_barras(6, 24))
    so_com(p.tabela(X0, y, W, altura_barras(6, 24),
                    [coluna("Indicadores", "nome", "Indicador"), medida("Ind período", "Período"),
                     medida("Ind da UF (texto)", "No estado"), medida("Ind média da UF (texto)", "Média dos anos anteriores"),
                     medida("Ind variação da UF", "Variação")],
                    "Como está o estado, frente à própria história?", ordenar=(coluna("Indicadores", "nome"), "Ascending"),
                    totais=False, subtitulo="Contra a média dos até 5 anos anteriores do mesmo estado. Contexto, não nota: muitos "
                                            "atores pesam. O período não muda com UF nem com mês",
                    larguras=[330, 180, 150, 190, 120]), "Indicadores", "por_uf", ("Sim",))

    p.secao("Todas lado a lado", "Os 26 estados com Superintendência e o DF, sempre todos e em ordem alfabética: estes quadros não "
                                 "mudam com o estado escolhido")
    quadros = []
    for titulo_q, sub, campos, larguras in (
            ("Gestão das Superintendências", "No ano, até o último mês de cada fonte; plano de compras do ano do orçamento. A coluna de contratos é a de hoje: não muda com ano ou mês. Não muda com UF",
             [medida("Supes: Pessoas no Ibama", "Pessoas"), medida("Supes: Efetivos", "Efetivos"),
              medida("Supes: Empenhado no ano", "Empenhado"), medida("Supes: Pago no ano", "Pago"),
              medida("Supes: Contratos vigentes", "Contratos vigentes"), medida("Supes: Contratações no ano", "Contratações"),
              medida("Supes: Valor planejado", "Plano de compras"), medida("Supes: Viagens no ano", "Viagens"),
              medida("Supes: Gasto com viagens no ano", "Gasto com viagens")], [50, 75, 75, 125, 125, 90, 100, 130, 75, 125]),
            ("O território de cada uma", "No ano, até o último mês de cada fonte; PRODES no período do cartão acima. Não muda com UF",
             [medida("Desmatamento PRODES por UF", "PRODES (km²)"), medida("Área desmatada DETER por UF", "DETER (km²)"),
              medida("Focos por UF", "Focos"), medida("Brigadistas em campo", "Brigadistas"), medida("Autos no ano", "Autos"),
              medida("Multas aplicadas no ano", "Multas aplicadas"), medida("Embargos no ano", "Embargos"),
              medida("Área embargada no ano", "Embargada (km²)"), medida("Autorizações no ano", "Sinaflor")],
             [50, 100, 95, 85, 95, 75, 160, 85, 110, 85])):
        h = 110 + 28 * 20
        y = p.linha(h)
        quadros.append(p.tabela(X0, y, W, h, [coluna("UF", "uf", "UF"), *campos], titulo_q, totais=False,
                                ordenar=(coluna("UF", "uf"), "Ascending"), subtitulo=sub, larguras=larguras))
    p.interacoes = [{"source": uf["name"], "target": v["name"], "type": "NoFilter"} for v in quadros]
    return p.fechar("Fontes: as mesmas das outras páginas (Portal da Transparência, Compras.gov.br, PNCP, INPE e PAMGIA/Ibama). Não se "
                    "dividem por estado, e por isso não estão aqui: dotação do orçamento, arrecadação, folha de pagamento, ingressos e "
                    "pedidos de informação. A despesa é a da unidade gestora da Superintendência: a Sede paga a folha de pessoal e também "
                    "outras despesas dos estados. As contratações são as da Lei 14.133. Os autos e embargos são os feitos no estado por qualquer unidade do Ibama. PRODES, DETER, focos e Sinaflor são "
                    "contexto do estado inteiro, não ação do Ibama; o DETER só cobre a Amazônia Legal e o Cerrado. " + LEITURA)


def arrecadacao() -> Pagina:
    p = Pagina("arrecadacao", "Arrecadação", "Subtítulo arrecadação",
               [("Grupo de receita", "Arrecadação", "grupo"), ("Parcela", "Arrecadação", "parcela")])
    p.indicadores([("Arrecadado no ano", "Arrecadado no ano (texto)", "Arrecadado no ano", "Arrecadado (12 meses)"),
                   ("Multas no ano, parte do Ibama", "Multas arrecadado no ano (texto)", "Multas arrecadado no ano",
                    "Multas (12 meses)"),
                   ("TCFA no ano, parte do Ibama", "TCFA arrecadado no ano (texto)", "TCFA arrecadado no ano",
                    "TCFA (12 meses)"),
                   ("Arrecadado sobre o previsto", "% da previsão (texto)", "% da previsão", None)])
    y = p.linha(H_LINHA)
    # por ano (decisão de Adriano, 23/12/2026): sem os picos mensais e sem o degrau da soma de 12 meses
    p.grafico("columnChart", X0, y, W, H_LINHA, "Quanto se arrecada por ano, e de quê?", (CAL, "ano"),
              ["Arrecadado (período)"], serie=("Arrecadação", "grupo"),
              subtitulo="Total de cada ano por grupo de receita; o ano corrente vai até o último mês publicado",
              rotulos="total", unidades=MI)
    duas(p, altura_barras(7, 44),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O ano está à frente do anterior?", (CAL, "mes_nome"),
             [("Arrecadado acumulado (ano de referência)", "Este ano"), ("Arrecadado acumulado (ano anterior)",
                                                                        "Ano anterior")],
             subtitulo="Arrecadado acumulado de janeiro a cada mês", rotulos=False, unidades=MI,
             cores=[NAVY, CINZA_ESCURO]),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quanto se previu e quanto entrou?", ("Arrecadação", "grupo"),
             [("Arrecadado no ano", "Arrecadado no ano"), ("Previsto no ano", "Previsto no ano")],
             subtitulo="Por grupo de receita, no ano de referência", ordem="valor", unidades=MI, margem=45,
             cores=[NAVY, "#8EA0C8"]))
    y = p.linha(H_LINHA)
    p.grafico("clusteredColumnChart", X0, y, W, H_LINHA, "Quanto se arrecadou por ano, a preços de hoje?",
              (CAL, "ano"), [("Arrecadado (a preços de hoje)", "Arrecadado a preços de hoje")],
              subtitulo="Receitas realizadas em cada ano, corrigidas pelo IPCA", unidades=MI)
    p.secao("O que não fica no Ibama", "Parte das multas vai para o Fundo Nacional do Meio Ambiente e 30% da TCFA, para a União. "
                                      "Esses valores não entram nos totais desta página")
    p.indicadores([("Multas para o FNMA no ano", "Multas no FNMA no ano (texto)", "Multas no FNMA", "Multas no FNMA (12 meses)"),
                   ("TCFA para a União no ano", "TCFA na União no ano (texto)", "TCFA na União", "TCFA na União (12 meses)")])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "columnChart", x, y, w, h, "Para onde vai o dinheiro das multas?", (CAL, "ano"),
             [("Multas (mês, R$ mi)", "Fica no Ibama"), ("Multas no FNMA (mês, R$ mi)", "Vai para o FNMA")],
             subtitulo="R$ milhões por ano; a parte do FNMA inclui a das multas do ICMBio", rotulos="total", casas=0,
             cores=[NAVY, AGUA]),
         lambda x, y, w, h: p.grafico(
             "columnChart", x, y, w, h, "E o da TCFA?", (CAL, "ano"),
             [("TCFA (mês, R$ mi)", "Fica no Ibama"), ("TCFA na União (mês, R$ mi)", "Vai para a União")],
             subtitulo="R$ milhões por ano; o Portal só separa a parte da União a partir de 2018", rotulos="total", casas=0,
             cores=[NAVY, AGUA]))
    p.secao("Receita por receita", "O detalhe do que fica no Ibama")
    h_tab = 1000
    y = p.linha(h_tab)
    p.tabela(X0, y, W, h_tab,
             [coluna("Arrecadação", "grupo", "Grupo"), coluna("Arrecadação", "receita", "Receita"),
              coluna("Arrecadação", "parcela", "Parcela"), medida("Arrecadado no ano", "Arrecadado no ano"),
              medida("Arrecadado no ano (ano anterior)", "Mesmos meses do ano anterior"),
              medida("Previsto no ano", "Previsto no ano")],
             "De onde vem cada real?", ordenar=(medida("Arrecadado no ano"), "Descending"),
             subtitulo="Receitas do ano por detalhamento do Portal, com o nome por extenso",
             larguras=[150, 330, 100, 120, 120, 120])
    return p.fechar("Fonte: Portal da Transparência (receitas). Toda a arrecadação é lançada na unidade Matriz, por isso a "
                    "página não tem filtro de UF nem de área. De 2013 a 2015 o Portal lança o ano inteiro em "
                    "dezembro, por isso a série mensal começa em 2016. Multas = multas por danos ambientais e de "
                    "legislação específica, inclusive dívida ativa. TCFA = Taxa de Controle e Fiscalização Ambiental. "
                    + LEITURA)


def pessoas() -> Pagina:
    p = Pagina("pessoas", "Pessoas", "Subtítulo pessoas",
               [("Categoria", "Pessoas", "categoria"), ("Cargo", "Pessoas", "grupo_cargo"),
                ("Função", "Pessoas", "funcao")])
    p.indicadores([(rot, f"{nome} (texto)", nome, f"{nome} (12 meses)") for rot, nome in (
        ("Em exercício no Ibama", "Pessoas no Ibama"), ("Efetivos", "Efetivos"), ("Brigadistas", "Brigadistas"),
        ("Requisitados", "Requisitados"), ("Cedidos a outros órgãos", "Cedidos"), ("Com função", "Com função"))])
    y = p.linha(H_LINHA)
    p.grafico("columnChart", X0, y, W, H_LINHA, "Como se compõe a força de trabalho, mês a mês?", (CAL, "mes_ref"),
              ["Pessoas no Ibama (mês)"], serie=("Pessoas", "categoria"), subtitulo="Pessoas em exercício por categoria",
              rotulos=False)
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "Quando a brigada cresce?", (CAL, "mes_ref"),
             [("Brigadistas (mês)", "No mês"), ("Brigadistas (média 12 meses)", "Média de 12 meses")],
             subtitulo="Brigadistas temporários por mês (sazonalidade do fogo); tracejado: média de 12 meses",
             rotulos=False, cores=[TERRA, CINZA_ESCURO], tracejadas=["Brigadistas (média 12 meses)"]),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos entram a cada mês?", (CAL, "mes_ref"), ["Ingressos no mês"],
             subtitulo="Todas as categorias, Ibama inteiro: não muda com UF, área, categoria, cargo ou função", rotulos=False))
    duas(p, 440,
         lambda x, y, w, h: p.mapa(
             x, y, w, h, "Onde estão os efetivos?", ("Efetivos nas Superintendências", "Efetivos"),
             subtitulo=SO_SUPES),
         lambda x, y, w, h: p.mapa(
             x, y, w, h, "Onde estão os brigadistas?", ("Brigadistas por UF", "Brigadistas"),
             subtitulo="Brigadistas no mês de referência, pela UF da unidade"))
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quantos em cada UF, com a Sede?", ("UF", "uf"), ["Pessoas por UF"],
              subtitulo="Em exercício por UF da unidade (sem as poucas pessoas sem UF no SIAPE)", ordem="valor")
    h = altura_barras(48, 22)   # cerca de 46 áreas: em colunas, os nomes ficavam inclinados e o maior rótulo sumia
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Em que área?", ("Área", "area_sigla"), ["Pessoas no Ibama"],
              subtitulo="Em exercício por unidade de 1º nível (aproximada, pelo nome da unidade no SIAPE)",
              ordem="valor", margem=15)
    duas(p, altura_barras(8, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Há quanto tempo no serviço público?", ("Pessoas", "tempo_servico"),
             ["Efetivos"], subtitulo="Efetivos por tempo de serviço público"),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Há quanto tempo no Ibama?", ("Pessoas", "tempo_ibama"), ["Efetivos"],
             subtitulo="Efetivos por tempo no Ibama"))
    duas(p, altura_barras(10, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Que cargos?", ("Pessoas", "grupo_cargo"), ["Pessoas no Ibama"],
             subtitulo="Em exercício por grupo de cargo", ordem="valor", margem=45),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quem tem função?", ("Pessoas", "funcao"), ["Com função"],
             subtitulo="Em exercício com função, por tipo de função (sigla do SIAPE)", ordem="valor"))
    y = p.linha(altura_barras(6, 30))
    p.grafico("clusteredBarChart", X0, y, W, altura_barras(6, 30), "Quanto custa a folha do mês?", ("Folha", "categoria"),
              ["Folha do mês"], subtitulo="Remuneração básica bruta por categoria, Ibama inteiro: não muda com UF, área, categoria, cargo ou função", ordem="valor",
              unidades=MI, margem=35)
    return p.fechar("Fonte: Portal da Transparência, servidores do Executivo Federal (SIAPE). Só dados agregados; sem "
                    "nome, CPF ou remuneração individual; categoria com menos de 5 pessoas pagas no mês fica fora da folha. "
                    "A folha e os ingressos por mês são do Ibama inteiro. " + LEITURA)


def contratos() -> Pagina:
    p = Pagina("contratos", "Contratos", "Subtítulo contratos",
               [("Categoria", "Contratos", "categoria"), ("Vencimento", "Contratos", "prazo_vencimento"),
                ("Modalidade", "Contratos", "modalidade_compra")])
    p.indicadores([("Contratos vigentes", "Contratos vigentes (texto)", "Contratos vigentes", None),
                   ("Valor global vigente", "Valor global vigente (texto)", None, None),
                   ("Vencem em 30 dias", "Vencem em 30 dias (texto)", None, None, True),
                   ("Vencem em 90 dias", "Vencem em 90 dias (texto)", None, None),
                   ("Valor nos 10 maiores", "% do valor nos 10 maiores (texto)", None, None)])
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quantos contratos vencem em cada mês?", (CAL, "mes_ano"),
              ["Contratos a vencer"], subtitulo="Próximos 24 meses, pela data de fim da vigência")
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quando começaram?", (CAL, "ano"),
             ["Contratos por ano de início"], subtitulo="Pelo ano de início; inclui os já assinados que ainda vão começar"),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto falta para vencer?", ("Contratos", "prazo_vencimento"),
             ["Contratos vigentes"], subtitulo="Contratos vigentes por prazo até o fim da vigência"))
    h = altura_barras(10, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Quem são os maiores fornecedores?", ("Contratos", "fornecedor_nome"),
              ["Valor dos 10 maiores fornecedores"], subtitulo="Os maiores por valor global vigente", ordem="valor",
              unidades=MI, margem=60)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Em que se gasta?", ("Contratos", "categoria"), ["Valor global vigente"],
              subtitulo="Valor global vigente por categoria", ordem="valor", unidades=MI, margem=30)
    mapa_e_barras(p, "Onde estão os contratos das Superintendências?", "Quanto em cada uma?",
                  "Contratos das Superintendências", "Valor global vigente", SO_SUPES,
                  "Valor global vigente, em R$ milhões, por UF da Superintendência",
                  dicas=[("Contratos vigentes", "Contratos vigentes")], unidades=MI)
    y = p.linha(520)
    p.tabela(X0, y, W, 520,
             [coluna("Contratos", "vigencia_fim", "Fim da vigência"), coluna("Contratos", "uf", "UF"),
              coluna("Contratos", "fornecedor_nome", "Fornecedor"), coluna("Contratos", "objeto_resumo", "Objeto"),
              medida("Valor do contrato", "Valor global")],
             "O que vence primeiro?", ordenar=(coluna("Contratos", "vigencia_fim"), "Ascending"),
             larguras=[90, 40, 230, 460, 130])
    return p.fechar("Fonte: Compras.gov.br (módulo contratos), sem empenhos com força de contrato. Fornecedor pessoa "
                    "física com nome e CPF ocultos. Os contratos vigentes são um retrato de hoje, por isso a página não tem "
                    "filtro de período. Os de prazo indeterminado, como água e energia, trazem fim em 2070 ou 2099. "
                    "A série mensal de vigentes começa em dezembro de 2026." + POR_UG)


def licitacoes() -> Pagina:
    p = Pagina("licitacoes", "Licitações", "Subtítulo licitações",
               [("Modalidade", "Licitações", "modalidade"), ("Situação", "Licitações", "situacao")])
    p.indicadores([("Contratações no ano", "Contratações no ano (texto)", "Contratações no ano",
                    "Contratações (12 meses)"),
                   ("Valor estimado no ano", "Valor estimado no ano (texto)", "Valor estimado no ano", None),
                   ("Valor homologado no ano", "Valor homologado no ano (texto)", None, None),
                   ("Contratação direta", "% contratação direta (texto)", "% contratação direta", None)])
    y = p.linha(H_LINHA)
    p.grafico("columnChart", X0, y, W, H_LINHA, "Quanto se publica a cada mês, e por qual modalidade?",
              (CAL, "mes_ref"), ["Contratações (período)"], serie=("Licitações", "modalidade"),
              subtitulo="Contratações publicadas por mês desde 2023", rotulos=False)
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "A contratação direta está caindo?", (CAL, "trimestre_ano"),
             ["% contratação direta (período)"], subtitulo="Dispensa e inexigibilidade sobre o total, por trimestre",
             rotulos=False),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "Quanto se estima e quanto se homologa?", (CAL, "mes_ref"),
             [("Valor estimado (12 meses móveis)", "Estimado"), ("Valor homologado (12 meses móveis)", "Homologado")],
             subtitulo="Soma dos 12 meses até cada mês de publicação", rotulos=False, unidades=MI))
    h = altura_barras(4, 34)
    duas(p, h,
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Por qual modalidade?", ("Licitações", "modalidade"),
             ["Contratações (período)"], subtitulo="Contratações publicadas no período", ordem="valor", margem=45),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Em que situação estão?", ("Licitações", "situacao"),
             ["Contratações (período)"], subtitulo="Contratações publicadas no período", ordem="valor", margem=45))
    mapa_e_barras(p, "Que Superintendências contratam mais?", "Quantas contratações em cada uma?",
                  "Contratações das Superintendências", "Contratações", SO_SUPES,
                  "Contratações publicadas no período, por UF da Superintendência",
                  dicas=[("Valor homologado (período)", "Valor homologado")])
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Onde se contrata, com a Sede?", ("UF", "uf"), ["Contratações (período)"],
              subtitulo="Contratações publicadas no período, pela UF da unidade compradora", ordem="valor")
    y = p.linha(560)
    p.tabela(X0, y, W, 560,
             [coluna("Licitações", "data_publicacao", "Publicação"), coluna("Licitações", "uf", "UF"),
              coluna("Licitações", "modalidade", "Modalidade"), coluna("Licitações", "objeto_resumo", "Objeto"),
              coluna("Licitações", "situacao", "Situação"), medida("Estimado da contratação", "Estimado"),
              coluna("Licitações", "valor_homologado", "Homologado")],
             "O que foi publicado por último?", ordenar=(coluna("Licitações", "data_publicacao"), "Descending"),
             larguras=[85, 35, 140, 380, 120, 95, 95])
    return p.fechar("Fonte: Compras.gov.br e PNCP (Lei 14.133), com as compras pequenas do Contrata+Brasil, que começam em 2025. Homologado e situação mudam meses depois da publicação; valor "
                    "estimado incoerente na origem (acima de R$ 10 bi ou de 20 vezes o homologado) fica fora das "
                    "somas e em branco na tabela, como os que a origem informa como zero. " + LEITURA + POR_UG)


def pca() -> Pagina:
    p = Pagina("pca", "PCA", "Subtítulo pca", [("Tipo de item", "PCA", "tipo_item"), ("Unidade", "PCA", "nome_uasg")])
    y = p.linha(104)
    x, w = g(3, 0)
    p.indicador(x, y, w, 104, "Itens planejados", "Itens do PCA (texto)", None, None)
    x, w = g(3, 1)
    p.indicador(x, y, w, 104, "Valor planejado", "Valor planejado (texto)", None, None)
    x, w = g(3, 2)
    p.caixa_texto(x, y, w, 104, [
        ("Como ler", {"tamanho": 9, "cor": NAVY, "negrito": True}),
        ("Sem filtro de ano, mostra o PCA do ano corrente. Escolha o ano no filtro ao lado para ver o PCA "
         "seguinte ou os anteriores, desde 2023.", {"tamanho": 9, "cor": CINZA_ESCURO})],
        fundo=True)
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quando as contratações devem sair?", (CAL, "mes_ano"),
              ["Valor planejado (período)"], subtitulo="Valor planejado pelo mês em que a unidade deseja a contratação",
              unidades=MI)
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se planeja por ano?", ("PCA", "ano_pca"),
             ["Valor planejado (todos os anos)"], subtitulo="Cada plano recebe itens até dezembro do seu ano; não muda com o ano", unidades=MI),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "O que se planeja contratar?", ("PCA", "tipo_item"),
             ["Valor planejado (período)"], subtitulo="Valor planejado por tipo de item", ordem="valor", unidades=MI))
    y = p.linha(560)
    p.tabela(X0, y, W, 560,
             [coluna("PCA", "data_prevista_formalizacao", "Previsão"), coluna("PCA", "nome_uasg", "Unidade"),
              coluna("PCA", "tipo_item", "Tipo"), coluna("PCA", "objeto_resumo", "Objeto"),
              medida("Valor planejado (período)", "Valor")],
             "Quais são os maiores itens?", ordenar=(medida("Valor planejado (período)"), "Descending"),
             larguras=[85, 240, 70, 430, 120])
    return p.fechar("Fonte: Plano de Contratações Anual publicado no PNCP. O plano é intenção de compra e muda ao longo do "
                    "ano: não é gasto nem contratação feita." + POR_UG)


def viagens() -> Pagina:
    p = Pagina("viagens", "Viagens", "Subtítulo viagens",
               [("Urgência", "Viagens", "urgente"), ("Âmbito", "Viagens", "ambito"),
                ("Cargo", "Viagens", "grupo_cargo")])
    p.indicadores([("Viagens no ano", "Viagens no ano (texto)", "Viagens", "Viagens (12 meses)"),
                   ("Gasto no ano", "Gasto com viagens no ano (texto)", "Gasto com viagens",
                    "Gasto com viagens (12 meses)"),
                   ("Viagens urgentes", "% urgentes (texto)", "% urgentes", "% urgentes (12 meses)", True),
                   ("Passagem comprada até 10 dias antes", "% passagem até 10 dias (texto)", "% passagem até 10 dias",
                    "% passagem até 10 dias (12 meses)")])
    y = p.linha(H_LINHA)
    p.grafico("lineChart", X0, y, W, H_LINHA, "Como evoluem as viagens?", (CAL, "mes_ref"),
              [("Viagens (mês)", "No mês"), ("Viagens (média 12 meses)", "Média de 12 meses")],
              subtitulo="Viagens por mês de início, desde 2019; a linha tracejada é a média dos 12 meses até cada mês",
              rotulos=False, cores=[NAVY, CINZA_ESCURO], tracejadas=["Viagens (média 12 meses)"])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "Em que meses se viaja mais?", (CAL, "mes_nome"), ["Viagens (mês)"],
             serie=(CAL, "ano"), subtitulo="Uma linha por ano", rotulos=False),
         lambda x, y, w, h: p.grafico(
             "columnChart", x, y, w, h, "Com o que se gasta?", (CAL, "ano"),
             [("Diárias (mês, R$ mi)", "Diárias"), ("Passagens (mês, R$ mi)", "Passagens")],
             subtitulo="R$ milhões por ano, antes de descontar as devoluções", rotulos="total"))
    y = p.linha(H_MEIA)
    p.grafico("hundredPercentStackedColumnChart", X0, y, W, H_MEIA, "Com quanta antecedência se compra?",
              (CAL, "ano"), ["Viagens com passagem (mês)"], serie=("Viagens", "antecedencia"),
              subtitulo="Só viagens com passagem emitida (a maioria viaja sem passagem), pela antecedência da 1ª "
                        "emissão; em 2019 o Portal não traz a data de emissão", casas=0)
    duas(p, altura_barras(10, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "A urgência está caindo?", (CAL, "ano"), ["% urgentes (período)"],
             subtitulo="Viagens urgentes sobre o total (2019 sem informação)", cores=[TERRA], eixo_max=1),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Para onde se vai?", ("Destinos", "cidade"),
             ["Viagens ao destino (10 maiores)"], subtitulo="Os mais frequentes no ano; não muda com UF, área, urgência, âmbito ou cargo", ordem="valor",
             margem=40))
    h = altura_barras(8, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Quem viaja?", ("Viagens", "grupo_cargo"), ["Viagens no ano"],
              subtitulo="Viagens no ano por grupo de cargo", ordem="valor", margem=40)
    mapa_e_barras(p, "Que Superintendências viajam mais?", "Quantas viagens em cada uma?", "Viagens das Superintendências",
                  "Viagens", SO_SUPES, "Viagens no ano por UF da Superintendência",
                  dicas=[("Gasto com viagens no ano", "Gasto no ano")])
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "De onde se viaja, com a Sede?", ("UF", "uf"), ["Viagens por UF"],
              subtitulo="Viagens no ano pela UF da unidade solicitante; as de unidades protegidas por sigilo, sem UF, "
                        "ficam fora", ordem="valor")
    return p.fechar("Fonte: Portal da Transparência, viagens a serviço (SCDP), órgão solicitante Ibama. Antecedência "
                    "pela 1ª emissão de passagem. Destinos não respondem a UF e área. O mês corrente fica incompleto até o "
                    "fechamento do mês no Portal. " + LEITURA + POR_UG)


def viajantes() -> Pagina:
    p = Pagina("viajantes", "Quem viaja", "Subtítulo viajantes",
               [("Pessoa", "Viajantes", "nome"), ("Cargo", "Viajantes", "grupo_cargo"), ("Função", "Viajantes", "funcao")])
    for v in p.visuais:   # no filtro de pessoa, só quem está na lista
        if v["visual"]["visualType"] == "slicer" and '"Property": "nome"' in json.dumps(v["visual"]["query"]):
            so_com(v, "Viajantes", "na_lista", ("Sim",))
    p.indicadores([("Pessoas que viajaram no ano", "Viajantes no ano (texto)", "Viajantes", "Viajantes (12 meses)"),
                   ("Viagens por pessoa", "Viagens por pessoa (texto)", "Viagens por pessoa", "Viagens por pessoa (12 meses)"),
                   ("Dias fora por pessoa", "Dias fora por pessoa (texto)", "Dias fora por pessoa",
                    "Dias fora por pessoa (12 meses)"),
                   ("Gasto por pessoa", "Gasto por pessoa (texto)", "Gasto por pessoa", "Gasto por pessoa (12 meses)")])
    y = p.linha(560)
    so_com(p.tabela(X0, y, W, 560,
                    [coluna("Viajantes", "nome", "Nome"), coluna("Viajantes", "cargo", "Cargo"),
                     coluna("Viajantes", "funcao", "Função"), medida("Unidade do viajante", "Unidade"),
                     medida("Viagens realizadas no ano", "Viagens"), medida("Dias fora no ano", "Dias fora"),
                     medida("Diárias dos viajantes no ano", "Diárias"), medida("Passagens dos viajantes no ano", "Passagens"),
                     medida("Gasto dos viajantes no ano", "Gasto total"), medida("Custo por dia fora", "Por dia fora"),
                     medida("% urgentes do viajante", "Urgentes")],
                    "Quem viajou e quanto?", ordenar=(coluna("Viajantes", "nome"), "Ascending"),
                    subtitulo="No ano, por pessoa. Clique num nome para ver só ele no resto da página, ou no título de uma "
                              "coluna para mudar a ordem",
                    larguras=[195, 120, 75, 75, 55, 55, 92, 92, 96, 70, 65]), "Viajantes", "na_lista", ("Sim",))
    y = p.linha(420)
    so_com(p.tabela(X0, y, W, 420,
                    [coluna("Viajantes", "nome", "Nome"), coluna("Viajantes", "cargo", "Cargo"),
                     coluna("Destinos do viajante", "destino", "Destino"),
                     medida("Viagens da pessoa ao destino", "Viagens")],
                    "Para onde foi cada pessoa?", ordenar=(medida("Viagens da pessoa ao destino"), "Descending"),
                    subtitulo="Cidades de destino das viagens do ano inteiro, sem datas: não muda com o mês. Uma viagem com "
                              "duas cidades aparece nas duas",
                    larguras=[310, 240, 310, 100], totais=False), "Viajantes", "na_lista", ("Sim",))
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantas viagens por ano?", (CAL, "ano"), ["Viagens realizadas (mês)"],
             subtitulo="Viagens realizadas; com uma pessoa escolhida, é o histórico dela"),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se gastou por ano?", (CAL, "ano"), ["Gasto dos viajantes (mês, R$ mi)"],
             subtitulo="R$ milhões: diárias, passagens e outros gastos, menos devoluções, em valores da época"))
    y = p.linha(H_LINHA)
    p.grafico("lineChart", X0, y, W, H_LINHA, "Quantas pessoas viajam por mês?", (CAL, "mes_ref"),
              [("Viajantes (mês)", "No mês"), ("Viajantes (média 12 meses)", "Média de 12 meses")],
              subtitulo="Pessoas diferentes com viagem iniciada no mês; a linha tracejada é a média dos 12 meses até cada mês",
              rotulos=False, cores=[NAVY, CINZA_ESCURO], tracejadas=["Viajantes (média 12 meses)"])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos dias cada um passa fora?", ("Faixa de dias", "faixa"),
             ["Viajantes por faixa de dias"], subtitulo="Pessoas por total de dias corridos em viagem no ano"),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "O gasto é concentrado?", (CAL, "ano"),
             ["% do gasto nos 10% que mais gastam"],
             subtitulo="Parte do gasto que cabe aos 10% de viajantes com maior gasto", eixo_max=1))
    duas(p, altura_barras(8, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Que cargos viajam?", ("Viajantes", "grupo_cargo"), ["Viajantes no ano"],
             subtitulo="Pessoas no ano; sem cargo efetivo: colaborador, militar ou comissionado", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quem passa mais dias fora?", ("Viajantes", "grupo_cargo"),
             ["Dias fora por pessoa"], subtitulo="Média de dias em viagem por pessoa no ano", ordem="valor", margem=50))
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "De que unidades são as viagens?", ("UF", "uf"), ["Viajantes por UF"],
              subtitulo="Pessoas que viajaram no ano, pela UF da unidade que pagou (a Sede está no DF); quem viajou por duas "
                        "UFs conta nas duas", ordem="valor")
    return p.fechar("Fonte: Portal da Transparência, viagens a serviço (SCDP), órgão solicitante Ibama; nome, cargo e função "
                    "como o Portal publica, os da viagem mais recente. Inclui colaboradores e servidores de outros órgãos que "
                    "viajaram pelo Ibama. Unidade é a que mais pagou as viagens, não a de lotação. Dias corridos, com ida e "
                    "volta, no mês de início da viagem. Viagem não realizada não conta em pessoas, viagens e dias, mas o que "
                    "custou entra no gasto. Quem a origem protege por sigilo fica fora da lista e das médias e entra nos "
                    "totais por ano. Gasto alto não indica irregularidade: depende da função, da distância e da duração. "
                    + LEITURA + POR_UG)


def estrutura() -> Pagina:
    p = Pagina("estrutura", "Estrutura", "Subtítulo estrutura")
    p.indicadores([("Unidades", "Unidades (texto)", None, None),
                   ("Unidades de 1º nível", "Unidades de 1º nível (texto)", None, None),
                   ("Superintendências", "Superintendências (texto)", None, None),
                   ("Alterações desde 22/12/2026", "Alterações detectadas (texto)", "Aviso uf", None)])
    h = altura_barras(48, 22)   # 48 unidades de 1º nível: em colunas não cabem sem rolagem
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Como as unidades se distribuem?", ("Estrutura", "sigla_nivel1"),
              ["Unidades"], subtitulo="Unidades por unidade de 1º nível", ordem="valor", margem=15)
    duas(p, altura_barras(6, 30),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "De que tipo são?", ("Estrutura", "categoria"), ["Unidades"],
             subtitulo="Unidades por categoria no Siorg", ordem="valor", margem=45),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Em que nível?", ("Estrutura", "nivel"), ["Unidades"],
             subtitulo="Unidades por nível hierárquico (0 = Ibama, 1 = abaixo da Presidência)"))
    y = p.linha(240)
    p.tabela(X0, y, W, 240,
             [coluna("Alterações na estrutura", "data_deteccao", "Detectada em"),
              coluna("Alterações na estrutura", "sigla", "Sigla"),
              coluna("Alterações na estrutura", "alteracao", "Alteração"),
              coluna("Alterações na estrutura", "antes", "Antes"), coluna("Alterações na estrutura", "depois", "Depois")],
             "O que mudou na estrutura?", subtitulo="Pela unidade de 1º nível; não muda com UF",
             ordenar=(coluna("Alterações na estrutura", "data_deteccao"), "Descending"),
             larguras=[100, 110, 140, 320, 320])
    p.aviso_vazio(X0 + 16, y + 80, W - 32, 60, "Sem alterações")
    return p.fechar("Fonte: Siorg (estruturaorganizacional.dados.gov.br). Alterações detectadas pela comparação diária "
                    "dos retratos, desde 22/12/2026.")


def lai() -> Pagina:
    p = Pagina("lai", "Acesso à informação", "Subtítulo lai",
               [("Decisão", "LAI", "decisao_curta"), ("Assunto", "LAI", "assunto")])
    p.indicadores([("Pedidos no ano", "Pedidos LAI no ano (texto)", "Pedidos LAI", "Pedidos LAI (12 meses)"),
                   ("Respondidos no prazo", "% no prazo (texto)", "% no prazo", "% no prazo (12 meses)"),
                   ("Tempo médio de resposta", "Tempo médio de resposta (texto)", "Tempo médio de resposta",
                    "Tempo médio de resposta (12 meses)"),
                   ("Acesso negado", "% acesso negado (texto)", "% acesso negado", "% acesso negado (12 meses)")])
    y = p.linha(H_LINHA)
    p.grafico("lineChart", X0, y, W, H_LINHA, "Quantos pedidos chegam?", (CAL, "mes_ref"),
              [("Pedidos LAI (mês)", "No mês"), ("Pedidos LAI (média 12 meses)", "Média de 12 meses")],
              subtitulo="Pedidos de acesso à informação por mês de registro, desde 2012; a linha tracejada é a média "
                        "dos 12 meses até cada mês", rotulos=False, cores=[NAVY, CINZA_ESCURO],
              tracejadas=["Pedidos LAI (média 12 meses)"])
    # séries anuais com rótulo em largura inteira: 15 anos em meia largura escondiam os rótulos sobrepostos
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quantos por ano?", (CAL, "ano"), ["Pedidos LAI (mês)"],
              subtitulo="Pedidos registrados em cada ano (2012 a partir de maio, quando a LAI entrou em vigor)")
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Responde-se a tempo?", (CAL, "ano"), ["% no prazo (período)"],
              subtitulo="Pedidos respondidos até o prazo de atendimento, sobre os respondidos", eixo_max=1)
    y = p.linha(H_LINHA)   # largura inteira: em meia, a legenda cortava "Acesso concedido" e "Acesso negado" em "Acesso..."
    p.grafico("hundredPercentStackedColumnChart", X0, y, W, H_LINHA, "O que se decide?", (CAL, "ano"),
              ["Pedidos LAI (mês)"], serie=("LAI", "decisao_curta"), subtitulo="Pedidos por decisão, em cada ano",
              casas=0)
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Em quantos dias?", (CAL, "ano"),
             ["Tempo médio de resposta (período)"], subtitulo="Dias, em média, do registro à resposta",
             cores=[NAVY_CLARO]),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quanto tempo levou?", ("LAI", "tempo_resposta"),
             ["Pedidos LAI no ano"], subtitulo="Pedidos do ano por tempo até a resposta"))
    h = altura_barras(8, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Como os pedidos foram decididos?", ("LAI", "decisao_curta"),
              ["Pedidos LAI no ano"], subtitulo="Pedidos do ano por decisão", ordem="valor", margem=40)
    h = altura_barras(10, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Sobre o que se pergunta?", ("LAI", "assunto"),
              ["Assuntos LAI (10 maiores)"], subtitulo="Os mais frequentes no ano, como o Fala.BR os classifica",
              ordem="valor", margem=40)
    return p.fechar("Fonte: CGU, dados abertos do Fala.BR (pedidos de acesso à informação), órgão destinatário Ibama. "
                    "Os pedidos vão ao órgão, por isso a página não tem filtro de UF nem de área. \"No prazo\" compara "
                    "a data de resposta com o prazo de atendimento do pedido (com prorrogação, quando houve). Motivos "
                    "e textos das respostas não são publicados. " + LEITURA)


def sinaflor() -> Pagina:
    p = Pagina("sinaflor", "Sinaflor", "Subtítulo sinaflor",
               [("Tipo de atividade", "Sinaflor", "tipo_atividade"), ("Emitida pelo Ibama", "Sinaflor",
                                                                      "emissor_ibama")])
    p.indicadores([("Autorizações no ano", "Autorizações no ano (texto)", "Autorizações", "Autorizações (12 meses)"),
                   ("Área autorizada no ano", "Área autorizada no ano (texto)", "Área autorizada",
                    "Área autorizada (12 meses)"),
                   ("Área de manejo florestal no ano", "Área de manejo no ano (texto)", "Área de manejo",
                    "Área de manejo (12 meses)"),
                   ("Emitidas pelo Ibama no ano", "Autorizações do Ibama no ano (texto)", "Autorizações do Ibama",
                    "Autorizações do Ibama (12 meses)")])
    y = p.linha(H_LINHA)
    p.grafico("lineChart", X0, y, W, H_LINHA, "Quantas autorizações se emitem?", (CAL, "mes_ref"),
              [("Autorizações (mês)", "No mês"), ("Autorizações (média 12 meses)", "Média de 12 meses")],
              subtitulo="Autorizações por mês de início da validade, no Brasil inteiro; a linha tracejada é a média "
                        "dos 12 meses até cada mês", rotulos=False, cores=[VERDE, CINZA_ESCURO],
              tracejadas=["Autorizações (média 12 meses)"])
    y = p.linha(H_MEIA)   # largura inteira: em meia, a legenda cortava os tipos
    p.grafico("columnChart", X0, y, W, H_MEIA, "De que tipo?", (CAL, "ano"), ["Autorizações (mês)"],
              serie=("Sinaflor", "tipo_atividade"), subtitulo="Autorizações por ano e tipo de atividade", rotulos="total")
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quanto se autoriza suprimir?", (CAL, "ano"),
              [("Área autorizada (mês)", "Supressão e uso alternativo"), ("Área de manejo (mês)", "Manejo (PMFS/POA)")],
              subtitulo="Milhões de hectares por ano; manejo é área explorada sob plano, não desmatada", unidades=MI, rotulos=False)
    mapa_e_barras(p, "Onde se autoriza?", "Quantas em cada UF?", "Autorizações no ano", "Autorizações",
                  "Autorizações do ano pela UF do empreendimento", "Autorizações do ano, da maior para a menor",
                  dicas=[("Área autorizada no ano", "Área autorizada (ha)"), ("Área de manejo no ano", "Área de manejo (ha)")])
    h = altura_barras(15, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Quem emite?", ("Sinaflor", "orgao_emissor"),
              ["Órgãos emissores (15 maiores)"], subtitulo="Os que mais emitiram no ano", ordem="valor", margem=60)
    h = altura_barras(7, 44)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Em que bioma?", ("Sinaflor", "bioma"),
              [("Área autorizada no ano", "Supressão e uso alternativo"), ("Área de manejo no ano", "Manejo")],
              subtitulo="Hectares no ano por bioma", ordem="valor")
    p.indicadores([("Em terra indígena (no ano)", "Em terra indígena no ano (texto)", "Em terra indígena", None),
                   ("Em UC federal (no ano)", "Em UC federal no ano (texto)", "Em UC federal", None),
                   ("Em UC estadual (no ano)", "Em UC estadual no ano (texto)", "Em UC estadual", None),
                   ("Área das autorizações do Ibama no ano", "Área autorizada pelo Ibama no ano (texto)",
                    "Área autorizada pelo Ibama", None)])
    # em largura inteira: em meia largura, o cabeçalho "Autorizações" se partia e os hectares saíam truncados
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quanto o Ibama emite?", (CAL, "ano"),
              ["Autorizações do Ibama (mês)"], subtitulo="Autorizações emitidas por Superintendências do Ibama")
    h = 120 + 28 * 20   # 26 combinações de Superintendência e tipo (dez/2026) sem rolagem
    y = p.linha(h)
    p.tabela(X0, y, W, h, [coluna("Sinaflor", "orgao_emissor", "Superintendência"),
                             coluna("Sinaflor", "tipo_atividade", "Tipo de atividade"),
                             medida("Autorizações do Ibama (mês)", "Autorizações"),
                             medida("Área autorizada pelo Ibama (mês)", "Hectares")],
             "Emitido pelo Ibama", ordenar=(medida("Autorizações do Ibama (mês)"), "Descending"),
             subtitulo="No período filtrado (sem filtro, desde 2013)", larguras=[420, 300, 120, 140])
    return p.fechar("Fonte: PAMGIA (Ibama), camada pública das autorizações do Sinaflor, agregada no servidor, sem dado "
                    "do detentor. Exceção ao recorte do painel: o Sinaflor é coordenado pelo Ibama, mas quase todas as "
                    "autorizações são de órgãos estaduais e municipais; a página mostra o Brasil inteiro e separa o "
                    "que o Ibama emitiu. O filtro de UF segue o empreendimento. Data: início da validade (a camada não traz a data de emissão). Área calculada pelo "
                    "PAMGIA sobre o polígono; autorizações com área implausível na origem (acima de 100 mil ha, ou de 1 milhão "
                    "de ha em manejo) contam nas autorizações, mas ficam fora das somas de área. " + LEITURA)


def focos() -> Pagina:
    """Focos de calor (INPE) e as brigadas do Prevfogo: bloco integrado, focos e brigadas."""
    p = Pagina("focos", "Focos de calor e combate a incêndios", "Subtítulo focos", [("Bioma", "Bioma", "bioma")])
    p.indicadores([("Focos no ano", "Focos no ano (texto)", "Focos", "Focos (12 meses)"),
                   ("Mês com mais focos no ano", "Focos no mês de pico (texto)", None, None),
                   ("Brigadistas em campo", "Brigadistas em campo (texto)", "Brigadistas em campo",
                    "Brigadistas em campo (12 meses)")])
    p.indicadores([("Brigadistas contratados no ano", "Brigadistas contratados no ano (texto)", "Brigadistas contratados",
                    None),
                   ("Pico de brigadistas no ano", "Pico de brigadistas no ano (texto)", "Aviso bioma", None),
                   ("Onde há brigada do Ibama", "UFs e brigadas (texto)", "Aviso bioma", None)])

    p.secao("O fogo e a resposta", "Focos de calor do INPE ao lado dos brigadistas do Ibama, no mesmo período e na mesma UF")
    # dois gráficos com o mesmo eixo de tempo, e não eixo duplo: ele sugeriria uma relação que o dado não prova
    y = p.linha(H_BAIXA)
    p.grafico("columnChart", X0, y, W, H_BAIXA, "Quando o fogo chega?", (CAL, "mes_ref"),
              [("Focos (mês, desde 2013)", "Focos no mês")], subtitulo="Focos de calor por mês, Brasil, desde 2013",
              rotulos=False)
    y = p.linha(H_BAIXA)
    p.grafico("columnChart", X0, y, W, H_BAIXA, "E a brigada, está em campo nos mesmos meses?", (CAL, "mes_ref"),
              [("Brigadistas em campo (mês)", "Brigadistas em campo")],
              subtitulo="Brigadistas do Ibama com contrato ativo em cada mês, desde 2013; não muda com o bioma", rotulos=False, cores=[NAVY])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O fogo deste ano segue o padrão?", (CAL, "mes_nome"),
             [("Focos: ano de referência", "Este ano"), ("Focos: média dos 5 anos anteriores", "Média dos 5 anteriores")],
             subtitulo="Focos em cada mês, contra a média do mesmo mês nos cinco anos anteriores", rotulos=False,
             cores=[VERDE, CINZA_ESCURO], tracejadas=["Focos: média dos 5 anos anteriores"]),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "E a brigada?", (CAL, "mes_nome"),
             [("Brigadistas: ano de referência", "Este ano"), ("Brigadistas: média dos 5 anos anteriores",
                                                              "Média dos 5 anteriores")],
             subtitulo="Brigadistas em campo em cada mês, contra a mesma média; não muda com o bioma", rotulos=False,
             cores=[NAVY, CINZA_ESCURO], tracejadas=["Brigadistas: média dos 5 anos anteriores"]))
    duas(p, 470,
         lambda x, y, w, h: p.mapa(
             x, y, w, h, "Onde há fogo?", ("Focos por UF", "Focos no ano"),
             subtitulo="Focos do ano por UF; passe o mouse para ver os valores",
             dicas=[("Focos no ano anterior", "Mesmos meses do ano anterior"), ("Focos: variação no ano", "Variação (meses encerrados)")]),
         lambda x, y, w, h: p.mapa(
             x, y, w, h, "Onde há brigada?", ("Pico de brigadistas por UF", "Pico de brigadistas no ano"),
             subtitulo="Pico de brigadistas no ano, por UF da unidade; não muda com o bioma", escura=NAVY, clara="#DDE4F3",
             dicas=[("Brigadistas contratados no ano", "Contratados no ano"), ("Focos por brigadista", "Focos por brigadista")]))
    y = p.linha(400)
    p.dispersao(X0, y, W, 400, "Que UFs têm muito fogo e pouca brigada?", ("UF", "uf"),
                ("Focos por UF", "Focos no ano"), ("Pico de brigadistas por UF", "Pico de brigadistas no ano"),
                ("Contratados por UF (ano de referência)", "Contratados no ano"),
                subtitulo="Cada bolha é uma UF com brigada do Ibama; à direita e embaixo, muito fogo para pouca brigada. O "
                          "tamanho é o número de contratados no ano. A brigada não muda com o bioma",
                limites=("Limite do eixo X (fogo)", "Limite do eixo Y (fogo)"),
                inicios=("Início do eixo X (fogo)", "Início do eixo Y (fogo)"))
    h = 110 + 28 * 20   # 27 UFs e o total, sem rolagem
    y = p.linha(h)
    p.tabela(X0, y, W, h, [coluna("UF", "uf", "UF"), medida("Focos no ano", "Focos no ano"),
                           medida("Focos no ano anterior", "Focos no ano anterior"),
                           medida("Focos: variação no ano", "Variação"),
                           medida("Brigadistas em campo", "Brigadistas em campo"),
                           medida("Pico de brigadistas no ano", "Pico no ano"),
                           medida("Brigadistas contratados no ano", "Contratados no ano"),
                           medida("Brigadas em campo", "Brigadas"),
                           medida("Focos por brigadista", "Focos por brigadista")],
             "Quadro por UF", ordenar=(medida("Focos no ano"), "Descending"),
             subtitulo="Ano anterior: mesmos meses; a variação só conta meses já encerrados. O pico do total é o do país num mesmo mês, não a soma dos picos das UFs. A brigada "
                       "não muda com o bioma",
             larguras=[50, 110, 120, 90, 120, 100, 120, 90, 130])

    p.secao("Focos de calor", "Contexto do INPE: não é ação do Ibama")
    y = p.linha(H_LINHA)
    p.grafico("lineChart", X0, y, W, H_LINHA, "Quando há mais fogo?", (CAL, "mes_ref"),
              [("Focos (mês)", "No mês"), ("Focos (média 12 meses)", "Média de 12 meses")],
              subtitulo="Focos por mês, desde 2003; a linha tracejada é a média dos 12 meses até cada mês",
              rotulos=False, cores=[VERDE, CINZA_ESCURO], tracejadas=["Focos (média 12 meses)"])
    # a matriz não estica até a largura da página: ao lado dela vão as 27 UFs, na mesma altura
    y = p.linha(H_MAPA)
    p.matriz_calor(X0, y, 620, H_MAPA, "Em que meses o fogo se concentra?", (CAL, "ano"), (CAL, "mes_nome"),
                   "Focos (mês)", subtitulo="Focos por ano e mês; quanto mais escura a célula, mais focos")
    p.grafico("clusteredBarChart", X0 + 632, y, W - 632, H_MAPA, "Em que UF, neste ano?", ("UF", "uf"), ["Focos por UF"],
              subtitulo="Focos do ano por UF", ordem="valor")
    y = p.linha(H_MEIA)
    p.grafico("columnChart", X0, y, W, H_MEIA, "Quantos por ano, e em que bioma?", (CAL, "ano"), ["Focos (mês)"],
              serie=("Bioma", "bioma"), subtitulo="Focos em cada ano por bioma; o ano corrente vai até o último mês "
                                                  "publicado", rotulos="total")
    duas(p, altura_barras(7, 34),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Em que bioma, neste ano?", ("Bioma", "bioma"), ["Focos no ano"],
             subtitulo="Focos do ano por bioma", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O ano está acima do anterior?", (CAL, "mes_nome"),
             [("Focos acumulados (ano de referência)", "Este ano"), ("Focos acumulados (ano anterior)",
                                                                    "Ano anterior")],
             subtitulo="Focos acumulados de janeiro a cada mês", rotulos=False, cores=[VERDE, CINZA_ESCURO]))

    p.secao("Brigadas do Prevfogo", "Brigadistas temporários do Ibama. Contratado conta uma vez, no ano em que o contrato "
                                    "começou; em campo são todos os contratos ativos no mês")
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quantos são contratados por ano?", (CAL, "ano"),
              [("Contratos de brigada (mês)", "Contratados no ano"), ("Pico de brigadistas (por ano)", "Pico em campo")],
              subtitulo="Contratos iniciados em cada ano e o maior número de brigadistas em campo num mesmo mês; não muda com o bioma",
              cores=[NAVY, AGUA])
    y = p.linha(H_LINHA)
    p.grafico("columnChart", X0, y, W, H_LINHA, "Quem está em campo é deste ano ou do anterior?", (CAL, "mes_ref"),
              ["Brigadistas em campo (mês)"], serie=("Brigadistas", "inicio_contrato"),
              subtitulo="Brigadistas por mês, pelo ano em que o contrato começou: parte dos contratos atravessa a virada "
                        "do ano; não muda com o bioma", rotulos=False)
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Em que mês se contrata?", (CAL, "mes_nome"),
              [("Contratos de brigada: ano de referência", "Este ano"), ("Contratos de brigada: ano anterior",
                                                                        "Ano anterior")],
              subtitulo="Contratos por mês de início; o último mês é parcial, porque o ingresso costuma aparecer no Portal um "
                        "mês depois. Não muda com o bioma", cores=[NAVY, NAVY_CLARO])
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Em que UF se contrata?", ("UF", "uf"),
              [("Contratados por UF (ano de referência)", "Este ano"), ("Contratados por UF (ano anterior)",
                                                                       "Ano anterior")],
              subtitulo="Contratos iniciados no ano e no mesmo período do ano anterior, por UF da unidade; não muda com o bioma", ordem="valor",
              cores=[NAVY, NAVY_CLARO])
    y = p.linha(altura_barras(15, 24))
    p.grafico("clusteredBarChart", X0, y, W, altura_barras(15, 24), "Quais são as maiores brigadas?",
              ("Brigadistas", "brigada"), ["Brigadas (15 maiores)"],
              subtitulo="As unidades com mais brigadistas em campo no mês de referência; não muda com o bioma", ordem="valor", margem=40,
              cores=[NAVY])
    return p.fechar("Fontes: INPE, Programa Queimadas (dados abertos), e Portal da Transparência (servidores, SIAPE), só com "
                    "contagens, sem nome nem CPF. Focos: contexto do Brasil inteiro, só do satélite de referência (AQUA, passagem "
                    "da tarde), que o INPE usa para comparar anos. Um foco é um pixel quente na imagem, não um incêndio: um "
                    "incêndio grande gera vários focos. Datas em horário de Greenwich. Brigadistas: temporários lotados em "
                    "unidades de brigada ou do Prevfogo; a UF é a da unidade, não a de onde a brigada atuou. As brigadas do Ibama não "
                    "são as únicas: ICMBio, estados e bombeiros ficam fora. Contratados: contratos, não pessoas (quem foi "
                    "contratado duas vezes no ano conta duas), pelo maior número visto num mesmo mês, o que pode ficar um pouco "
                    "abaixo do total exato. \"Focos por brigadista\" compara UFs, não mede desempenho. Brigadistas não têm bioma. " + LEITURA)


def multas() -> Pagina:
    """Multas lavradas x arrecadadas: só totais nacionais, porque a arrecadação é toda lançada na Matriz."""
    p = Pagina("multas", "Multas: da lavratura ao pagamento", "Subtítulo multas")
    p.indicadores([("Multas lavradas em 12 meses", "Multas lavradas em 12 meses (texto)", "Multas lavradas em 12 meses", None),
                   ("Arrecadadas em 12 meses", "Multas arrecadadas em 12 meses (texto)",
                    "Multas arrecadadas em 12 meses", None),
                   ("Parte que veio da dívida ativa", "% das multas pela dívida ativa (texto)", None, None),
                   ("Arrecadado por R$ 100 lavrados*", "Arrecadado a cada R$ 100 lavrados (texto)", None, None)])

    p.secao("Quanto se lavra e quanto entra", "O que se paga num ano vem quase todo de autos de anos anteriores: por isso a "
                                             "razão usa cinco anos, e não um")
    # escalas separadas: o arrecadado é dezenas de vezes menor e sumiria ao lado do lavrado
    y = p.linha(H_BAIXA)
    p.grafico("clusteredColumnChart", X0, y, W, H_BAIXA, "Quanto se lavra em multas?", (CAL, "ano"),
              [("Multas lavradas (por ano)", "Multas lavradas")],
              subtitulo="R$ bilhões por ano, autos não cancelados de todos os tipos, em valores da época", unidades=BI,
              cores=[NAVY])
    y = p.linha(H_BAIXA)
    p.grafico("columnChart", X0, y, W, H_BAIXA, "Quanto se arrecada em multas, e para onde vai?", (CAL, "ano"),
              [("Multas no Ibama (por ano)", "Fica no Ibama"), ("Multas no FNMA (por ano)", "Vai para o FNMA")],
              subtitulo="R$ milhões por ano, de autos de qualquer ano, em valores da época, pelo destino do dinheiro. Atenção: a "
                        "escala não é a do gráfico de cima", rotulos="total", casas=0, unidades=MI, cores=[VERDE, NAVY])
    y = p.linha(H_LINHA)
    p.grafico("clusteredColumnChart", X0, y, W, H_LINHA, "A cada R$ 100 lavrados, quanto foi arrecadado?", (CAL, "ano"),
              [("Arrecadado a cada R$ 100 lavrados (5 anos)", "Arrecadado a cada R$ 100 lavrados")],
              subtitulo="Soma dos cinco anos até cada ano, corrigida pelo IPCA: arrecadado (Ibama e FNMA) dividido pelo lavrado")

    p.secao("De onde vem e quando entra", "Multas arrecadadas (Ibama e FNMA) pela cobrança administrativa e pela dívida "
                                               "ativa")
    y = p.linha(H_MEIA)
    p.grafico("columnChart", X0, y, W, H_MEIA, "De onde vem o dinheiro?", (CAL, "ano"),
              [("Cobrança administrativa (por ano)", "Cobrança administrativa"), ("Dívida ativa (por ano)", "Dívida ativa")],
              subtitulo="R$ milhões por ano", rotulos="total", unidades=MI, casas=0, cores=[VERDE, NAVY])
    y = p.linha(H_MEIA)
    p.grafico("columnChart", X0, y, W, H_MEIA, "Quando entra?", (CAL, "mes_ref"),
              [("Cobrança administrativa (mês, desde 2016)", "Cobrança administrativa"),
               ("Dívida ativa (mês, desde 2016)", "Dívida ativa")],
              subtitulo="R$ milhões por mês do lançamento, desde 2016 (antes, o Portal lança o ano inteiro em dezembro)",
              rotulos=False, unidades=MI, cores=[VERDE, NAVY])

    p.secao("E as multas do próprio ano?", "Números oficiais que o Ibama informa ao TCU nos Relatórios de Gestão (Acórdão "
                                          "1.970/2017)")
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos autos são pagos no próprio ano?", ("Relatório de Gestão", "ano"),
             [("RG % dos autos pagos no próprio ano", "Autos pagos no próprio ano")],
             subtitulo="% dos autos lavrados no ano; o critério mudou entre 2019 e 2023. Não muda com o ano"),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "E quanto isso é em valor?", ("Relatório de Gestão", "ano"),
             [("RG % do valor pago no próprio ano", "Valor pago no próprio ano")],
             subtitulo="% do valor lavrado no ano: as pagas logo são as pequenas. Não muda com o ano", cores=[NAVY]))
    h = 110 + 8 * 20
    y = p.linha(h)
    p.tabela(X0, y, W, h, [coluna("Relatório de Gestão", "ano", "Ano"), medida("RG autos lavrados", "Autos lavrados"),
                           medida("RG valor lavrado", "Valor lavrado"),
                           medida("RG pagos no próprio ano", "Pagos no próprio ano"),
                           medida("RG valor pago no próprio ano", "Valor pago no próprio ano"),
                           medida("RG valor recolhido", "Recolhido no ano, de autos de qualquer ano"),
                           coluna("Relatório de Gestão", "fonte", "Fonte")],
             "O que os Relatórios de Gestão informam", ordenar=(coluna("Relatório de Gestão", "ano"), "Descending"),
             subtitulo="Em branco: não informado (o de 2025 só traz os lavrados). Não muda com o ano", totais=False,
             larguras=[50, 90, 140, 100, 140, 180, 270])
    return p.fechar("* Soma dos últimos cinco anos, corrigida pelo IPCA. Arrecadado soma Ibama e FNMA. Fontes: PAMGIA (autos de infração do Ibama), Portal da Transparência (receitas do Ibama e do "
                    "Fundo Nacional do Meio Ambiente, FNMA) e Relatórios de Gestão do Ibama. Parte de cada multa paga vai por lei para o "
                    "FNMA; a parte do fundo inclui a das multas do ICMBio, que o Portal não separa. A razão compara valores: não é o percentual de multas pagas, porque não há dado público que "
                    "ligue cada pagamento ao seu auto. Multa lavrada pode ser cancelada, reduzida, convertida em serviço ambiental ou "
                    "estar em recurso. Somados Ibama e FNMA, o Portal chega perto do Relatório de Gestão em 2023 (R$ 212 milhões contra "
                    "R$ 216 milhões), mas fica abaixo em 2024 (R$ 778 milhões contra R$ 860 milhões); a "
                    "fonte pública não explica a diferença. A rubrica "
                    "\"multas previstas em legislação específica\" em dívida ativa entra como multa do Ibama, porque é na receita dele que está lançada. Os "
                    "relatórios não formam série: de cada um entra só o número do seu próprio exercício, e o sistema de extração mudou "
                    "(os de 2018 e 2019 contam o que estava pago na data da extração, no início do ano seguinte ou no fim do ano). O "
                    "número de autos não é o mesmo da base pública: a base tem 17% mais autos em 2019 e 15% menos em 2023; nos outros anos até 2024, a "
                    "diferença não passa de 3%. No valor lavrado, a diferença é maior: em 2020, o relatório informa R$ 1,39 bilhão contra R$ 2,19 bilhões na base, diferença que a fonte pública não explica; em 2025, a base já tem 6% mais autos do que o relatório, publicado em abril de 2026. A arrecadação é toda lançada na Matriz, por isso a página não tem filtro de UF nem de área.")


def desmatamento() -> Pagina:
    """Desmatamento (INPE) e a resposta do Ibama (autos e embargos): blocos integrado, INPE, autos e embargos."""
    p = Pagina("desmatamento", "Desmatamento e fiscalização", "Subtítulo desmatamento",
               [("Bioma", "Bioma", "bioma_grupo")])
    p.indicadores([("Área em alertas DETER no ano (km²)", "Área desmatada DETER no ano (texto)",
                    "Área desmatada DETER", "Área desmatada DETER (12 meses)"),
                   ("Alertas DETER no ano", "Alertas DETER no ano (texto)", "Alertas DETER", "Alertas DETER (12 meses)"),
                   ("[Rótulo PRODES]", "Desmatamento PRODES no ano (texto)",
                    "Desmatamento PRODES", None),
                   ("Ano PRODES", "Ano PRODES (texto)", None, None)])
    p.indicadores([("Autos de infração de Flora no ano", "Autos de Flora no ano (texto)", "Autos de Flora",
                    "Autos de Flora (12 meses)"),
                   ("Multas aplicadas em Flora no ano", "Multas em Flora no ano (texto)", "Multas em Flora",
                    "Multas em Flora (12 meses)"),
                   ("Embargos no ano", "Embargos no ano (texto)", "Embargos", "Embargos (12 meses)"),
                   ("Área embargada no ano (km²)", "Área embargada no ano (texto)", "Área embargada",
                    "Área embargada (12 meses)")])

    p.secao("Desmatamento e resposta do Ibama", "O que o INPE mapeou ao lado do que o Ibama autuou e embargou, no mesmo "
                                                "período e na mesma UF")
    # dois gráficos com o mesmo eixo de tempo, e não eixo duplo: ele sugeriria uma relação que o dado não prova
    duas(p, H_BAIXA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se desmata e quanto se embarga?", (CAL, "ano_prodes"),
             [("Desmatamento PRODES (ano PRODES)", "Desmatamento (PRODES)"),
              ("Área embargada (ano PRODES)", "Área embargada")],
             subtitulo=f"Km² por ano PRODES (ago a jul), desde {INICIO_INTEGRADO}", rotulos=False),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos autos e embargos no mesmo período?", (CAL, "ano_prodes"),
             [("Autos de Flora (ano PRODES)", "Autos de Flora"), ("Embargos (ano PRODES)", "Embargos")],
             subtitulo="Autos de Flora não cancelados e termos de embargo, também de ago a jul", rotulos=False,
             cores=[NAVY, AGUA]))
    y = p.linha(H_BAIXA)
    p.grafico("lineChart", X0, y, W, H_BAIXA, "O que os alertas mostram a cada mês?", (CAL, "mes_ref"),
              [("Área desmatada DETER (mês)", "No mês"), ("Área desmatada DETER (média 12 meses)",
                                                          "Média de 12 meses")],
              subtitulo="Km² em alertas de desmatamento (corte raso e mineração) do DETER: Amazônia Legal desde 08/2016 e "
                        "Cerrado desde 05/2018", rotulos=False, cores=[VERDE, CINZA_ESCURO],
              tracejadas=["Área desmatada DETER (média 12 meses)"])
    y = p.linha(H_BAIXA)
    p.grafico("lineChart", X0, y, W, H_BAIXA, "E os autos de Flora, nos mesmos meses?", (CAL, "mes_ref"),
              [("Autos de Flora (mês, período do DETER)", "No mês"), ("Autos de Flora (média 12 meses)",
                                                                       "Média de 12 meses")],
              subtitulo="Autos de Flora por mês, em todo o país; a linha tracejada é a média dos 12 meses até cada mês",
              rotulos=False, cores=[NAVY, CINZA_ESCURO], tracejadas=["Autos de Flora (média 12 meses)"])
    p.secao("Gasto em fiscalização e alertas", "As duas séries nos mesmos meses. Andarem juntas ou em sentido contrário não prova que uma "
                                               "causa a outra: clima, preços e outras políticas também pesam")
    y = p.linha(H_BAIXA)
    p.grafico("lineChart", X0, y, W, H_BAIXA, "Quanto se gasta em fiscalização?", (CAL, "mes_ref"),
              [("Gasto em fiscalização (12 meses móveis)", "Gasto em 12 meses")],
              subtitulo="R$ milhões pagos nos 12 meses até cada mês, a preços de hoje, nas ações 214N, 21EK e 168N. É do Ibama "
                        "inteiro: não muda com UF ou bioma", rotulos=False, unidades=MI, cores=[NAVY], legenda=False, do_zero=True)
    y = p.linha(H_BAIXA)
    p.grafico("lineChart", X0, y, W, H_BAIXA, "E quanto o DETER alerta?", (CAL, "mes_ref"),
              [("Área desmatada DETER (12 meses móveis)", "Alertas em 12 meses")],
              subtitulo="Km² em alertas de desmatamento nos 12 meses até cada mês, na Amazônia Legal e no Cerrado, desde que o "
                        "DETER cobre os dois", rotulos=False, cores=[VERDE], legenda=False, do_zero=True)
    p.secao("Por UF", "Tudo no último ano PRODES (agosto a julho)")
    mapas = (("Onde se desmata?", "Desmatamento PRODES por UF", "Km² do PRODES", VERDE),
             ("Onde se autua?", "Autos de Flora no último ano PRODES", "Autos de Flora", NAVY),
             ("Onde se embarga?", "Embargos no último ano PRODES", "Termos de embargo", NAVY),
             ("Que área se embarga?", "Área embargada no último ano PRODES", "Km² embargados", NAVY))
    for par in (mapas[:2], mapas[2:]):
        y = p.linha(420)
        for i, (tit, valor, rotulo, c) in enumerate(par):
            x, w = g(2, i)
            p.mapa(x, y, w, 420, tit, (valor, rotulo), subtitulo=f"{rotulo} por UF, no último ano PRODES",
                   **({} if c == VERDE else {"escura": NAVY, "clara": "#DDE4F3"}))
    y = p.linha(380)
    p.dispersao(X0, y, W, 380, "Em que UFs se desmata e se autua mais?", ("UF", "uf"),
                ("Desmatamento PRODES por UF", "Desmatamento PRODES (km²)"),
                ("Autos de Flora no último ano PRODES", "Autos de Flora"),
                ("Área embargada no último ano PRODES", "Área embargada (km²)"),
                subtitulo="Cada bolha é uma UF, no último ano PRODES; o tamanho é a área embargada pelo Ibama",
                limites=("Limite do eixo X (UF)", "Limite do eixo Y (UF)"))
    h = 110 + 28 * 20   # 27 UFs e o total, sem rolagem
    y = p.linha(h)
    p.tabela(X0, y, W, h, [coluna("UF", "uf", "UF"), medida("Desmatamento PRODES no ano", "PRODES (km²)"),
                           medida("Área desmatada DETER no último ano PRODES", "Alertas DETER (km²)"),
                           medida("Autos de Flora no último ano PRODES", "Autos de Flora"),
                           medida("Multas em Flora no último ano PRODES", "Multas em Flora"),
                           medida("Embargos no último ano PRODES", "Embargos"),
                           medida("Área embargada no último ano PRODES", "Área embargada (km²)"),
                           medida("Autos de Flora por 100 km²", "Autos por 100 km² desmatados")],
             "Quadro por UF", ordenar=(medida("Desmatamento PRODES no ano"), "Descending"),
             subtitulo="Tudo no último ano PRODES (agosto a julho); o DETER só cobre a Amazônia Legal e o Cerrado. A "
                       "razão sai em branco abaixo de 100 km² desmatados",
             larguras=[60, 120, 130, 110, 170, 110, 140, 150])

    p.secao("Desmatamento", "Contexto do INPE: não é ação do Ibama")
    y = p.linha(H_LINHA)
    p.grafico("columnChart", X0, y, W, H_LINHA, "Quanto o PRODES mapeou por ano?", (CAL, "ano"),
              ["Desmatamento PRODES (série)"], serie=("Bioma", "bioma"),
              subtitulo="Km² por ano PRODES (agosto a julho), nos anos com os seis biomas; com um bioma escolhido, a série dele "
                        "inteira (nos primeiros anos, a barra junta mais de um ano)", rotulos="total")
    duas(p, altura_barras(8, 30),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "De que tipo?", ("DETER", "classe"), ["Área em alertas no ano"],
             subtitulo="Km² em alertas do ano por classe", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Em que bioma?", ("Bioma", "bioma"),
             [("Área desmatada DETER no ano", "Alertas DETER no ano"),
              ("Desmatamento PRODES no ano", "PRODES no último ano")],
             subtitulo="Km² no ano por bioma (o DETER só cobre a Amazônia Legal e o Cerrado)", ordem="valor"))
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Em que UF?", ("UF", "uf"),
              [("Desmatamento PRODES por UF", "PRODES no último ano"),
               ("Área desmatada DETER por UF", "Alertas DETER no ano")],
              subtitulo="Km² por UF", ordem="valor", rotulos=False, cores=[VERDE, CINZA_ESCURO])

    p.secao("Autos de infração", "Autos lavrados pelo Ibama e não cancelados, de todos os tipos; multa aplicada não é "
                                 "multa paga (ver a página Multas)")
    y = p.linha(H_BAIXA)
    p.grafico("columnChart", X0, y, W, H_BAIXA, "Quantos autos, e de que tipo?", (CAL, "ano"), ["Autos (mês)"],
              serie=("Autos", "tipo_grupo"), subtitulo="Autos por ano e tipo de infração; em 2008, um terço dos autos não "
                                                      "informa o tipo e cai em \"Demais tipos\"", rotulos="total")
    duas(p, altura_barras(13, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "De que tipo, neste ano?", ("Autos", "tipo_infracao"), ["Autos no ano"],
             subtitulo="Autos do ano por tipo de infração", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quanto se multa em cada tipo?", ("Autos", "tipo_infracao"),
             ["Multas aplicadas no ano"], subtitulo="Multas aplicadas no ano, em R$ milhões", ordem="valor", margem=50,
             unidades=1e6))
    duas(p, H_BAIXA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se multa em Flora?", (CAL, "ano"), ["Multas em Flora (mês, R$ bi)"],
             subtitulo="Multas aplicadas por ano, em R$ bilhões, em valores da época"),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos autos de Flora vêm com embargo?", (CAL, "ano"),
             ["% dos autos de Flora com embargo"], subtitulo="Parte dos autos de Flora de cada ano que cita termo de "
                                                              "embargo", rotulos=False, eixo_max=1))
    y = p.linha(H_BAIXA)
    p.grafico("clusteredColumnChart", X0, y, W, H_BAIXA, "Em que UF se autua em Flora?", ("UF", "uf"),
              ["Autos de Flora por UF"], subtitulo="Autos de Flora do ano por UF", ordem="valor")

    p.secao("Embargos", "Termos de embargo que estão na base pública do Ibama")
    duas(p, H_BAIXA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quantos embargos por ano?", (CAL, "ano"), ["Embargos (mês)"],
             subtitulo="Termos por ano; anos antigos podem estar subestimados", rotulos=False),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Que área se embarga?", (CAL, "ano"), ["Área embargada (mês)"],
             subtitulo="Km² por ano, só dos termos que informam a área", rotulos=False))
    duas(p, altura_barras(9, 24),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Em que bioma?", ("Bioma", "bioma_grupo"), ["Embargos no ano"],
             subtitulo="Embargos do ano por bioma", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Em quantos termos a área é conhecida?", (CAL, "ano"),
             ["% dos embargos com área"], subtitulo="Abaixo de 100%, a área embargada real é maior que a mostrada",
             rotulos=False, eixo_max=1))
    y = p.linha(H_BAIXA)
    p.grafico("clusteredColumnChart", X0, y, W, H_BAIXA, "Em que UF se embarga?", ("UF", "uf"), ["Embargos por UF"],
              subtitulo="Embargos do ano por UF", ordem="valor")
    return p.fechar("Fontes: INPE, TerraBrasilis (PRODES e DETER); PAMGIA (Ibama), camadas públicas de autos de infração "
                    "e de embargos, agregadas no servidor, sem dado do autuado; Portal da Transparência (gasto em fiscalização: pago e "
                    "restos a pagar pagos, corrigidos pelo IPCA). O PRODES mapeia o desmatamento anual (ano "
                    "de agosto a julho); a página soma os polígonos mapeados, que diferem da taxa oficial estimada pelo "
                    "INPE. O DETER é alerta para a fiscalização, não medição de área: cobre a Amazônia Legal e o Cerrado "
                    "e conta como desmatamento o corte raso e a mineração. PRODES e DETER incluem desmatamento "
                    "autorizado e áreas de competência dos estados. Autos: só os não cancelados; \"Flora\" vai além do "
                    "desmatamento (inclui, por exemplo, madeira e transporte). Embargos: a base parece não trazer os já "
                    "encerrados, por isso anos antigos ficam subestimados; parte dos termos não informa área ou bioma. "
                    "Área embargada e desmatamento mapeado não são os mesmos polígonos: a razão entre eles não é o "
                    "percentual do desmatamento embargado. No filtro de bioma, \"Amazônia\" junta a Amazônia Legal do "
                    "INPE e o bioma Amazônia dos autos e embargos, que não coincidem por inteiro. " + LEITURA)


def como_ler(cores: str, extra: str = "") -> list:
    return [("Como ler", {"tamanho": 11, "cor": NAVY, "negrito": True}),
            ("Cada número é comparado com a própria história: a média dos até 5 anos anteriores, no mesmo período do ano. Não há "
             f"meta, nota nem ranking. {extra}Azul: melhor que a média; marrom: pior; cinza: {cores}, ou não há com que comparar.",
             {"tamanho": 9.5, "cor": CINZA_ESCURO})]


def do_grupo(*grupos) -> int:
    return sum(i.grupo in grupos for i in INDICADORES)   # só para reservar altura: os visuais leem o catálogo publicado


def cartoes(p: Pagina, area: str) -> None:
    """Os destaques da área, três por linha, com o nome que está no catálogo."""
    nomes = {i.id: i.nome for i in INDICADORES if i.area == area}
    specs = [(nomes[i], f"Ind {rot} (texto)", f"Ind {rot}", None) for i, rot in DESTAQUES.items() if i in nomes]
    for k in range(0, len(specs), 3):
        p.indicadores(specs[k:k + 3])


def quadro_indicadores(p: Pagina, area: str, subtitulo: str) -> None:
    h = 112 + 20 * (do_grupo(*GRUPOS[area]) + 1)   # folga de uma linha para o próximo indicador
    y = p.linha(h)
    so_com(p.tabela(X0, y, W, h,
                    [coluna("Indicadores", "grupo", "Assunto" if area == GESTAO else "Dimensão"),
                     coluna("Indicadores", "nome", "Indicador"),
                     medida("Ind período", "Período"), medida("Ind valor (texto)", "Valor"),
                     medida("Ind média (texto)", "Média dos anos anteriores"), medida("Ind variação", "Variação"),
                     medida("Ind posição", "Frente aos anos anteriores")],
                    "Como está cada indicador?", ordenar=(coluna("Indicadores", "nome"), "Ascending"), totais=False,
                    subtitulo=subtitulo, larguras=[98, 298, 130, 100, 108, 84, 178], cores={"Ind variação": "Ind cor"}),
           "Indicadores", "area", (area,))


def evolucao(p: Pagina, texto: str, *grupos) -> None:
    """Pequenos quadros, um por indicador. O Power BI aceita até 6 linhas: a gestão vai em um bloco por assunto."""
    linhas_q = -(-do_grupo(*grupos) // 3)
    h = 110 + 130 * linhas_q
    y = p.linha(h)
    so_com(p.grafico("lineChart", X0, y, W, h, texto, ("Valores", "ano"),
                     [("Ind índice", "Indicador"), ("Ind índice da média", "Média dos anos anteriores = 100")],
                     subtitulo="Os anos comparados e o mais recente, com a média anterior = 100: 120 é 20% acima dela. A série "
                               "longa está na Ficha", rotulos=False,
                     tracejadas=["Ind índice da média"], quadros=("Indicadores", "nome", 3, linhas_q)),
           "Indicadores", "grupo", grupos)


NOTA_PERIODO = ("O período vai de janeiro até o último mês encerrado, e os anos anteriores são cortados no mesmo mês, por isso os "
                "valores podem diferir dos totais anuais das outras páginas. ")


def desempenho() -> Pagina:
    p = Pagina("desempenho", "Desempenho na atividade-fim", "Subtítulo desempenho")
    p.caixa_texto(X0, p.linha(92), W, 92, como_ler(
        "o sentido não é único", "A situação ambiental depende de muitos atores: os indicadores de efetividade mostram onde o "
                                 "Ibama contribui, não o que ele causa sozinho. "), fundo=True)
    p.secao("A situação ambiental melhorou?", "Os três retratos do país para os quais a ação do Ibama contribui")
    cartoes(p, FIM)
    quadro_indicadores(p, FIM, "Efetividade (a situação), eficácia (a resposta do Ibama) e eficiência (o custo dela). A conta, a "
                               "fonte e os limites de cada um estão na Ficha do indicador")
    evolucao(p, "Como cada um evoluiu?", *GRUPOS[FIM])
    return p.fechar(NOTA_PERIODO)


def desempenho_gestao() -> Pagina:
    p = Pagina("desempenho_gestao", "Desempenho da gestão", "Subtítulo desempenho gestão")
    p.caixa_texto(X0, p.linha(76), W, 76, como_ler("subir ou cair não é, por si, bom ou ruim"), fundo=True)
    cartoes(p, GESTAO)
    quadro_indicadores(p, GESTAO, "Do orçamento à transparência. A conta, a fonte e os limites de cada um estão na Ficha do "
                                  "indicador")
    evolucao(p, "Orçamento: como cada um evoluiu?", "Orçamento")
    evolucao(p, "Arrecadação e pessoas: como cada um evoluiu?", "Arrecadação", "Pessoas")
    evolucao(p, "Compras, viagens e transparência: como cada um evoluiu?", "Compras", "Viagens", "Transparência")
    return p.fechar(NOTA_PERIODO + "Os indicadores de servidores comparam o mês de junho de cada ano.")


def ficha() -> Pagina:
    p = Pagina("ficha", "Ficha do indicador", "Subtítulo ficha")
    y = p.linha(64)
    p.filtro(X0, y, 500, 60, "Indicadores", "nome_na_lista", "Indicador", fundo=True, unico=f"{INDICADORES[0].grupo}{NA_LISTA}{INDICADORES[0].nome}")
    p.filtros_pagina.append(("Indicador", "Indicadores", "nome_na_lista"))
    y = p.linha(160)
    p.cartao(X0, y, W, 160)
    p.texto_medida_esquerda(X0 + 18, y + 10, W - 36, 24, "Ficha pergunta", tamanho=10)
    p.texto_medida_esquerda(X0 + 18, y + 36, W - 36, 44, "Ind valor (texto)", tamanho=24, cor_texto=NAVY, negrito=True)
    p.texto_medida_esquerda(X0 + 18, y + 84, W - 36, 24, "Ficha comparação", tamanho=11, cor_texto="Ind cor", negrito=True)
    p.texto_medida_esquerda(X0 + 18, y + 108, W - 36, 22, "Ficha posição", tamanho=9.5)
    p.texto_medida_esquerda(X0 + 18, y + 130, W - 36, 22, "Ficha período", tamanho=9.5)
    y = p.linha(H_LINHA)
    p.grafico("clusteredColumnChart", X0, y, W, H_LINHA, "[Ficha nome]", ("Valores", "ano"),
              [("Ind valor (série)", "Indicador")], legenda=False,
              subtitulo="[Ficha recorte]")
    y = p.linha(170)
    p.cartao(X0, y, W, 170)
    for i, nome in enumerate(("Ficha formula", "Ficha limites", "Ficha fonte")):
        p.texto_medida_esquerda(X0 + 18, y + 10 + 56 * i, W - 36, 54, nome, tamanho=10, quebra=True)
    duas(p, H_MAPA,
         lambda x, y, w, h: p.mapa(x, y, w, h, "Como está em cada UF?", ("Ind por UF", "Valor"), subtitulo="[Ficha UF]"),
         lambda x, y, w, h: p.grafico("clusteredBarChart", x, y, w, h, "Valor por UF", ("UF", "uf"),
                                      [("Ind por UF", "Valor")], legenda=False,
                                      subtitulo="Em ordem alfabética"))
    y = p.linha(H_LINHA)
    p.tabela(X0, y, W, H_LINHA, [coluna("Valores", "ano", "Ano"), medida("Ind valor (série)", "No mesmo recorte"),
                                 medida("Ind ano inteiro (série)", "Ano inteiro")],
             "Os números", ordenar=(coluna("Valores", "ano"), "Descending"), totais=False, larguras=[120, 220, 220],
             subtitulo="O ano em curso não tem valor de ano inteiro")
    return p.fechar()


SOBRE = [
    ("O que é", "Painel gerencial da Assessoria da Presidência do Ibama, feito só com dados públicos. Não substitui "
                "as fontes oficiais."),
    ("Atualização", "Os dados são coletados todo dia, por programas automáticos, sem interpretação humana ou de inteligência "
                    "artificial, e o painel se atualiza às 11h e às 16h (horário de Brasília). O link público pode levar cerca de "
                    "uma hora para mostrar os números novos. Se uma fonte falha, há novas tentativas ao longo do dia e o "
                    "painel mantém o último dado bom. Se uma fonte passa mais de 2 dias sem coleta nova, o cabeçalho das "
                    "páginas dela avisa. Cada página mostra até quando vai o dado de origem."),
    ("Filtros", "Cada página traz só os filtros que mudam o que ela mostra, e a escolha vale para as outras páginas que "
                "têm o mesmo filtro. \"Limpar filtros desta página\" limpa os da página aberta (ano, mês, UF e área, que são comuns, "
                "saem também das outras; a Ficha volta ao primeiro indicador). \"Limpar todas as páginas\", na Visão geral, "
                "limpa os de todas, menos o indicador escolhido na Ficha. Nenhum dos dois muda as despesas do orçamento. Quando um número não muda com algum deles, o próprio cartão ou gráfico avisa. Sem filtro de período, cada "
                "indicador usa o dado mais recente; \"no ano\" soma de janeiro até o último mês disponível. O último mês "
                "pode ser parcial: a variação compara só os meses que a fonte já completou com os mesmos meses do ano anterior. Viagens, "
                "acesso à informação e Sinaflor levam de 20 a 30 dias para completar um mês."),
    ("Séries no tempo", "Onde há lançamentos pontuais (valor de licitações, gasto em fiscalização), a linha mostra a "
                        "soma dos 12 meses até cada mês. Onde só há sazonalidade (viagens, pedidos de LAI, Sinaflor, "
                        "brigada, focos de calor, alertas DETER), a linha tracejada é a média dos 12 meses até cada "
                        "mês. As duas começam quando a fonte já tem 12 meses de dado. A arrecadação aparece por ano."),
    ("Recorte", "Só o Ibama, com Sede e Superintendências (CNPJ raiz 03659166; órgão SIAFI e SIASG 20701; órgão SIAPE "
                "40701; Siorg 1812). Exceções: o Sinaflor mostra o Brasil inteiro, com o que o Ibama emitiu à parte; "
                "focos de calor e desmatamento são contexto do país inteiro, não ação do Ibama. Autos, "
                "embargos e brigadistas são só os do Ibama."),
    ("Mapas", "Contornos das UFs do IBGE. Passe o mouse para ver os valores e clique numa UF para filtrar os outros gráficos "
              "da página. Nas páginas de gestão, os mapas mostram só as Superintendências."),
    ("Superintendências", "Uma página reúne o que se divide por estado: a gestão da unidade e o que acontece no território. Arrecadação, "
                          "dotação, folha e pedidos de informação não têm essa divisão."),
    ("Famílias de páginas", "Gestão (faixa azul-escura), Atividade-fim (verde) e Indicadores (azul-clara), como na navegação."),
    ("Indicadores", "Calculados com as mesmas fontes das outras páginas e comparados com a média dos até 5 anos anteriores, no "
                    "mesmo período do ano. Sem meta, nota ou ranking. Uma página para a atividade-fim, por "
                    "dimensão (as do Guia Referencial para Medição de Desempenho da administração pública, 2009), e outra para a "
                    "gestão, por assunto. A ficha de cada um traz a conta, a fonte e os limites."),
    ("Área", "É aproximada. Compras, contratos, execução e viagens só distinguem Sede e Superintendências (as diretorias "
             "não têm unidade gestora própria). Em pessoas, a área sai do nome da unidade no SIAPE (cerca de 3% "
             "\"Não identificada\"); brigadas contam na Dipro, por causa do Prevfogo."),
    ("Orçamento", "Execução mensal desde 2014 (empenhado, liquidado, pago e restos a pagar) pelo Portal da "
                  "Transparência. As páginas abrem só com as ações discricionárias; no filtro de despesas do orçamento, \"Todas as despesas\" inclui pessoal, "
                  "benefícios e sentenças. Dotação e percentuais são do Ibama inteiro, sem a reserva de contingência. Valores a preços de hoje pelo IPCA."),
    ("Arrecadação", "Receitas que ficam no Ibama desde 2013 pelo Portal da Transparência: TCFA, multas, serviços, "
                    "compensação mineral e outras, por mês do lançamento. Tudo é lançado na unidade Matriz, por isso "
                    "não há recorte por UF ou área. À parte, o que vai por lei para outros órgãos: parte das multas para o "
                    "Fundo Nacional do Meio Ambiente (inclui a parte das multas do ICMBio) e 30% da TCFA para a União."),
    ("Pessoas", "Arquivo mensal de servidores (SIAPE). Cada pessoa conta uma vez. A UF é a da unidade (o SIAPE põe "
                "brigadas de outros estados no DF). Remuneração só somada por categoria, sem UF nem unidade, e nunca "
                "de menos de 5 pessoas."),
    ("Contratos, licitações e PCA", "Contratos com vigência até hoje ou depois, sem empenhos com força de contrato; "
                                    "contratações publicadas no PNCP pela Lei 14.133 desde 2023; planos anuais "
                                    "desde 2023, como publicados no PNCP."),
    ("Viagens", "Viagens a serviço (SCDP) com o Ibama como órgão solicitante, inclusive as não realizadas. Em 2019 a "
                "origem não informa urgência. A página Quem viaja traz os totais por pessoa, só das viagens realizadas, e os "
                "destinos do ano, sem datas nem motivo."),
    ("Acesso à informação", "Pedidos de LAI ao Ibama desde 2012 pelos dados abertos do Fala.BR (CGU), por mês de "
                            "registro, com decisão, assunto e prazo. Sem dados do solicitante nem texto das respostas."),
    ("Sinaflor", "Autorizações de supressão de vegetação, uso alternativo do solo, manejo (PMFS/POA) e floresta "
                 "plantada, pela camada pública do PAMGIA, agregada no servidor, sem nome nem CPF/CNPJ do detentor."),
    ("Focos e desmatamento", "INPE: focos de calor pelo satélite de referência (AQUA, tarde) desde 2003; alertas do "
                             "DETER na Amazônia Legal (desde 08/2016) e no Cerrado (desde 05/2018); desmatamento "
                             "anual mapeado pelo PRODES nos seis biomas. O PRODES soma os polígonos mapeados, que "
                             "diferem da taxa oficial estimada pelo INPE."),
    ("Autos e embargos", "PAMGIA (Ibama), desde 2008, agregados no servidor. Autos não cancelados, com o valor da multa "
                         "aplicada, não o da paga. Nos embargos, parte dos termos não informa área ou bioma, e os já "
                         "encerrados parecem sair da base. Na comparação com o PRODES, o ano vai de agosto a julho."),
    ("Brigadistas", "Temporários lotados em brigadas ou no Prevfogo (SIAPE), desde 2013. Contratados no ano: contratos "
                    "iniciados no ano, cada um uma vez; muitos duram de 6 a 7 meses e terminam no ano seguinte."),
    ("Multas pagas", "A arrecadação vem do Portal da Transparência, sem ligação com cada auto. Os percentuais de pagamento no "
                     "próprio ano são os que o Ibama publica nos Relatórios de Gestão."),
    ("Dados pessoais", "O nome só aparece em Quem viaja, com cargo e função, como o Portal da Transparência já publica; quem o "
                       "Portal protege por sigilo não é listado. Nenhum CPF de servidor e nenhum dado de autuado é "
                       "publicado. Fornecedor pessoa física aparece como \"Pessoa física\", com CPF mascarado."),
]


def sobre() -> Pagina:
    p = Pagina("sobre", "Sobre os dados", "Subtítulo sobre")
    # as duas colunas dividem o texto pelo tamanho, não pelo número de itens; 78 caracteres por linha de 17 px em 9,5 pt
    linhas_de = [2.4 + len(t) // 78 + 1 for _, t in SOBRE]
    metade = min(range(1, len(SOBRE)), key=lambda i: max(sum(linhas_de[:i]), sum(linhas_de[i:])))
    h = round(40 + 16.4 * max(sum(linhas_de[:metade]), sum(linhas_de[metade:])))
    y = p.linha(h)
    for i, bloco in enumerate((SOBRE[:metade], SOBRE[metade:])):
        x, w = g(2, i)
        linhas = []
        for tit, txt in bloco:
            linhas += [(tit, {"tamanho": 10, "cor": NAVY, "negrito": True}), (txt, {"tamanho": 9.5, "cor": CINZA_ESCURO}),
                       (" ", {"tamanho": 5})]
        p.caixa_texto(x, y, w, h, linhas, fundo=True)
    return p.fechar()


def paginas() -> list[Pagina]:
    todas = {p.nome: p for p in (visao(), superintendencias(), orcamento(), arrecadacao(), pessoas(), contratos(), licitacoes(), pca(),
                                 viagens(), viajantes(), estrutura(), lai(), sinaflor(), focos(), desmatamento(), multas(), desempenho(),
                                 desempenho_gestao(), ficha(), sobre())}
    espelhar_filtros(todas[RESUMO], list(todas.values()))
    return [todas[n] for n in ORDEM_PAGINAS]   # a ordem do relatório é a da navegação
