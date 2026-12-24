"""As catorze páginas do painel, em layout de fluxo: cada linha ocupa a largura toda ou a divide em colunas, e a
página cresce para baixo até caber tudo sem cortar texto (o relatório rola na vertical).

Regras de leitura: gráfico de barras com altura para todas as categorias (`altura_barras`), linha do tempo longa
em largura inteira, tabela com quebra de linha, contagem sem "Mil".
"""

from __future__ import annotations

from .base import AGUA, CINZA_ESCURO, NAVY, NAVY_CLARO, TERRA, VERDE, coluna, medida
from .modelo import CALENDARIO as CAL, INICIO_INTEGRADO
from .visuais import ORDEM_PAGINAS, VAO, X0, X1, Pagina, altura_barras, colunas_grade

MI, BI = 1e6, 1e9
W = X1 - X0          # largura útil
H_LINHA = 330        # linha do tempo de largura inteira
H_MEIA = 310         # gráficos lado a lado
H_BAIXA = 260        # página longa em blocos (desmatamento e fiscalização)
LEITURA = ("Sem filtro de ano ou mês, cada indicador usa o mês mais recente da fonte; \"no ano\" soma de janeiro "
           "até ele e a variação compara com o mesmo período do ano anterior.")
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


def visao() -> Pagina:
    p = Pagina("visao", "Visão geral", "Subtítulo visão")
    p.indicadores([("Empenhado sobre a dotação", "% empenhado (texto)", "% empenhado", "Empenhado (12 meses)"),
                   ("Pago no ano", "Pago no ano (texto)", "Pago", "Pago (12 meses)"),
                   ("Pessoas em exercício", "Pessoas no Ibama (texto)", "Pessoas no Ibama",
                    "Pessoas no Ibama (12 meses)"),
                   ("Brigadistas", "Brigadistas (texto)", "Brigadistas", "Brigadistas (12 meses)")])
    p.indicadores([("Arrecadado no ano", "Arrecadado no ano (texto)", "Arrecadado no ano", "Arrecadado (12 meses)"),
                   ("Multas arrecadadas no ano", "Multas arrecadado no ano (texto)", "Multas arrecadado no ano",
                    "Multas (12 meses)"),
                   ("TCFA arrecadada no ano", "TCFA arrecadado no ano (texto)", "TCFA arrecadado no ano",
                    "TCFA (12 meses)"),
                   ("Arrecadado sobre o previsto", "% da previsão (texto)", "% da previsão", None)])
    p.indicadores([("Contratos vigentes", "Contratos vigentes (texto)", "Contratos vigentes", None),
                   ("Contratos que vencem em 90 dias", "Vencem em 90 dias (texto)", None, None, True),
                   ("Contratações no ano", "Contratações no ano (texto)", "Contratações no ano",
                    "Contratações (12 meses)"),
                   ("Viagens no ano", "Viagens no ano (texto)", "Viagens", "Viagens (12 meses)")])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "A execução deste ano está à frente da do ano passado?", (CAL, "mes_nome"),
             [("Empenhado acumulado (ano de referência)", "Este ano"), ("Empenhado acumulado (ano anterior)",
                                                                       "Ano anterior")],
             subtitulo="Empenhado acumulado de janeiro a cada mês", rotulos=False, unidades=MI,
             cores=[NAVY, CINZA_ESCURO]),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "E a arrecadação?", (CAL, "mes_nome"),
             [("Arrecadado acumulado (ano de referência)", "Este ano"), ("Arrecadado acumulado (ano anterior)",
                                                                        "Ano anterior")],
             subtitulo="Receitas próprias acumuladas de janeiro a cada mês (só a Matriz)", rotulos=False,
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
             [coluna("Fontes", "fonte_nome", "Fonte"), coluna("Fontes", "situacao", "Situação"),
              coluna("Fontes", "ultima_coleta_ok", "Última coleta com sucesso"),
              coluna("Fontes", "referencia", "Dado de origem até"), coluna("Fontes", "mensagem", "Observação")],
             "As fontes estão em dia?", larguras=[190, 90, 140, 110, 420])
    return p.fechar("Dados públicos (Portal da Transparência, Compras.gov.br, PNCP, Siorg, Banco Central, CGU/Fala.BR, "
                    "PAMGIA/Ibama, INPE). Painel "
                    "experimental da Assessoria da Presidência do Ibama; não substitui as fontes oficiais. " + LEITURA)


def orcamento() -> Pagina:
    p = Pagina("orcamento", "Orçamento", "Subtítulo orçamento",
               [("Ação", "Execução", "acao_rotulo"), ("Grupo de despesa", "Execução", "grupo_nome"),
                ("Emenda", "Execução", "emenda")])
    p.indicadores([("Dotação atualizada", "Dotação atualizada (texto)", "Dotação atualizada", None),
                   ("Empenhado no ano", "Empenhado no ano (texto)", "Empenhado", "Empenhado (12 meses)"),
                   ("Liquidado no ano", "Liquidado no ano (texto)", "Liquidado", "Liquidado (12 meses)"),
                   ("Pago no ano", "Pago no ano (texto)", "Pago", "Pago (12 meses)"),
                   ("Empenhado / dotação", "% empenhado (texto)", "% empenhado", None),
                   ("Restos a pagar pagos", "RAP pagos no ano (texto)", "RAP pagos", "RAP pagos (12 meses)")])
    y = p.linha(H_LINHA)
    # sem o empenho: ele se concentra no 1º ou 2º mês do exercício e, quando muda de mês de um ano para o outro, a
    # janela de 12 meses pega dois empenhos grandes ou nenhum (salto falso); o empenho fica no acumulado e no anual
    p.grafico("lineChart", X0, y, W, H_LINHA, "Quanto se liquida e paga em 12 meses?", (CAL, "mes_ref"),
              [("Liquidado (12 meses móveis)", "Liquidado"), ("Pago (12 meses móveis)", "Pago")],
              subtitulo="Cada ponto soma os 12 meses até aquele mês, desde dez/2014. O empenho, concentrado no início "
                        "do exercício, está nos gráficos por ano e no acumulado", rotulos=False, unidades=MI,
              cores=[NAVY, AGUA])
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se executou em cada ano?", (CAL, "ano"),
             [("Empenhado (mês)", "Empenhado"), ("Liquidado (mês)", "Liquidado"), ("Pago (mês)", "Pago")],
             subtitulo="Soma dos lançamentos do ano, em valores correntes", rotulos=False, unidades=BI),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O ano está à frente do anterior?", (CAL, "mes_nome"),
             [("Empenhado acumulado (ano de referência)", "Este ano"), ("Empenhado acumulado (ano anterior)",
                                                                       "Ano anterior")],
             subtitulo="Empenhado acumulado de janeiro a cada mês", rotulos=False, unidades=MI,
             cores=[NAVY, CINZA_ESCURO]))
    y = p.linha(H_LINHA)
    p.grafico("clusteredColumnChart", X0, y, W, H_LINHA, "Quanto se pagou por ano, a preços de hoje?",
              ("Orçamento anual", "ano"), [("Pago (a preços de hoje)", "Pago a preços de hoje")],
              subtitulo="Pago de cada ano corrigido pelo IPCA até hoje", unidades=BI)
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
              [("RAP pagos (mês)", "Restos a pagar pagos")], subtitulo="Restos a pagar pagos em cada ano",
              rotulos=False, unidades=MI, cores=[TERRA])
    p.grafico("clusteredBarChart", x, y + 2 * (h3 + VAO), w, h3, "Quanto vem de emenda parlamentar?",
              ("Execução", "emenda"), ["Empenhado no ano"], subtitulo="Empenhado no ano, com e sem emenda",
              ordem="valor", unidades=MI, margem=45)
    h_acoes = 620   # as ações do ano corrente (26 com as zeradas) sem rolagem; anos antigos têm até 34
    y = p.linha(h_acoes)
    p.tabela(X0, y, W, h_acoes,
             [coluna("Execução", "acao_rotulo", "Ação orçamentária"), medida("Empenhado no ano", "Empenhado no ano"),
              medida("Liquidado no ano", "Liquidado no ano"), medida("Pago no ano", "Pago no ano")],
             "Quais ações concentram o empenho?", ordenar=(medida("Empenhado no ano"), "Descending"),
             subtitulo="Execução no ano por ação, da maior para a menor", larguras=[560, 140, 140, 140])
    return p.fechar("Fonte: Portal da Transparência (execução da despesa por mês e orçamento da despesa) e IPCA do Banco "
                    "Central. Dotação e percentuais são do Ibama inteiro; os valores executados respondem aos filtros "
                    "de UF e área pela unidade gestora (a Sede paga despesas de todo o país). " + LEITURA + POR_UG)


def arrecadacao() -> Pagina:
    p = Pagina("arrecadacao", "Arrecadação", "Subtítulo arrecadação",
               [("Grupo de receita", "Arrecadação", "grupo"), ("Parcela", "Arrecadação", "parcela")])
    p.indicadores([("Arrecadado no ano", "Arrecadado no ano (texto)", "Arrecadado no ano", "Arrecadado (12 meses)"),
                   ("Multas arrecadadas no ano", "Multas arrecadado no ano (texto)", "Multas arrecadado no ano",
                    "Multas (12 meses)"),
                   ("TCFA arrecadada no ano", "TCFA arrecadado no ano (texto)", "TCFA arrecadado no ano",
                    "TCFA (12 meses)"),
                   ("Arrecadado sobre o previsto", "% da previsão (texto)", "% da previsão", None)])
    y = p.linha(H_LINHA)
    # por ano (decisão de Adriano, 23/12/2026): sem os picos mensais e sem o degrau da soma de 12 meses
    p.grafico("columnChart", X0, y, W, H_LINHA, "Quanto se arrecada por ano, e de quê?", (CAL, "ano"),
              ["Arrecadado (período)"], serie=("Arrecadação", "grupo"),
              subtitulo="Total de cada ano por grupo de receita; o ano corrente vai até o último mês publicado",
              rotulos=False, unidades=MI)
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
    h_tab = 1000
    y = p.linha(h_tab)
    p.tabela(X0, y, W, h_tab,
             [coluna("Arrecadação", "grupo", "Grupo"), coluna("Arrecadação", "detalhamento_legivel", "Receita"),
              coluna("Arrecadação", "parcela", "Parcela"), medida("Arrecadado no ano", "Arrecadado no ano"),
              medida("Arrecadado no ano (ano anterior)", "Mesmo período do ano anterior"),
              medida("Previsto no ano", "Previsto no ano")],
             "De onde vem cada real?", ordenar=(medida("Arrecadado no ano"), "Descending"),
             subtitulo="Receitas do ano por detalhamento, como o Portal as publica",
             larguras=[150, 330, 100, 120, 120, 120])
    return p.fechar("Fonte: Portal da Transparência (receitas). Toda a arrecadação é lançada na unidade Matriz: esta "
                    "página não responde aos filtros de UF e área. De 2013 a 2015 o Portal lança o ano inteiro em "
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
             subtitulo="Ingressos no Ibama por mês, todas as categorias", rotulos=False))
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Onde estão?", ("UF", "uf"), ["Pessoas por UF"],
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
              ["Folha do mês"], subtitulo="Remuneração básica bruta por categoria, Ibama inteiro", ordem="valor",
              unidades=MI, margem=35)
    return p.fechar("Fonte: Portal da Transparência, servidores do Executivo Federal (SIAPE). Só dados agregados; sem "
                    "nome, CPF ou remuneração individual. A folha e os ingressos por mês não respondem a UF e área. " + LEITURA)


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
             "clusteredColumnChart", x, y, w, h, "Desde quando estão em vigor?", (CAL, "ano"),
             ["Contratos por ano de início"], subtitulo="Contratos vigentes hoje, pelo ano de início da vigência"),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto falta para vencer?", ("Contratos", "prazo_vencimento"),
             ["Contratos vigentes"], subtitulo="Contratos vigentes por prazo até o fim da vigência"))
    h = altura_barras(10, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Quem são os maiores fornecedores?", ("Contratos", "fornecedor_nome"),
              ["Valor dos 10 maiores fornecedores"], subtitulo="10 maiores por valor global vigente", ordem="valor",
              unidades=MI, margem=60)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Em que se gasta?", ("Contratos", "categoria"), ["Valor global vigente"],
              subtitulo="Valor global vigente por categoria", ordem="valor", unidades=MI, margem=30)
    y = p.linha(520)
    p.tabela(X0, y, W, 520,
             [coluna("Contratos", "vigencia_fim", "Fim da vigência"), coluna("Contratos", "uf", "UF"),
              coluna("Contratos", "fornecedor_nome", "Fornecedor"), coluna("Contratos", "objeto_resumo", "Objeto"),
              coluna("Contratos", "valor_global", "Valor global")],
             "O que vence primeiro?", ordenar=(coluna("Contratos", "vigencia_fim"), "Ascending"),
             larguras=[90, 40, 230, 460, 130])
    return p.fechar("Fonte: Compras.gov.br (módulo contratos), sem empenhos com força de contrato. Fornecedor pessoa "
                    "física com nome e CPF ocultos. Os contratos vigentes são um retrato de hoje: o filtro de período "
                    "não os altera. A série mensal de vigentes começa em dezembro de 2026." + POR_UG)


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
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Onde se contrata?", ("UF", "uf"), ["Contratações (período)"],
              subtitulo="Contratações publicadas no período, pela UF da unidade compradora", ordem="valor")
    y = p.linha(560)
    p.tabela(X0, y, W, 560,
             [coluna("Licitações", "data_publicacao", "Publicação"), coluna("Licitações", "uf", "UF"),
              coluna("Licitações", "modalidade", "Modalidade"), coluna("Licitações", "objeto_resumo", "Objeto"),
              coluna("Licitações", "situacao", "Situação"), coluna("Licitações", "valor_estimado", "Estimado"),
              coluna("Licitações", "valor_homologado", "Homologado")],
             "O que foi publicado por último?", ordenar=(coluna("Licitações", "data_publicacao"), "Descending"),
             larguras=[85, 35, 140, 380, 120, 95, 95])
    return p.fechar("Fonte: Compras.gov.br (Lei 14.133). Homologado e situação mudam meses depois da publicação; valor "
                    "estimado incoerente na origem (acima de R$ 10 bi ou de 100 vezes o homologado) fica fora das "
                    "somas. " + LEITURA + POR_UG)


def pca() -> Pagina:
    p = Pagina("pca", "PCA", "Subtítulo pca", [("Tipo de item", "PCA", "tipo_item"), ("Unidade", "PCA", "nome_uasg")])
    y = p.linha(104)
    x, w = g(3, 0)
    p.indicador(x, y, w, 104, "Itens planejados", "Itens do PCA (texto)", None, None)
    x, w = g(3, 1)
    p.indicador(x, y, w, 104, "Valor planejado", "Valor planejado (texto)", "Valor planejado", None)
    x, w = g(3, 2)
    p.caixa_texto(x, y, w, 104, [
        ("Como ler", {"tamanho": 9, "cor": NAVY, "negrito": True}),
        ("Sem filtro de ano, mostra o PCA do ano corrente. Escolha o ano no filtro ao lado para ver o PCA "
         "seguinte (o painel coleta o ano corrente e os dois próximos).", {"tamanho": 9, "cor": CINZA_ESCURO})],
        fundo=True)
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quando as contratações devem sair?", (CAL, "mes_ano"),
              ["Valor planejado (período)"], subtitulo="Valor planejado por mês previsto de formalização",
              unidades=MI)
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se planeja por ano?", ("PCA", "ano_pca"),
             ["Valor planejado (todos os anos)"], subtitulo="Valor total de cada PCA", unidades=MI),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Bens ou serviços?", ("PCA", "tipo_item"),
             ["Valor planejado (período)"], subtitulo="Valor planejado por tipo de item", ordem="valor", unidades=MI))
    y = p.linha(560)
    p.tabela(X0, y, W, 560,
             [coluna("PCA", "data_prevista_formalizacao", "Previsão"), coluna("PCA", "nome_uasg", "Unidade"),
              coluna("PCA", "tipo_item", "Tipo"), coluna("PCA", "objeto_resumo", "Objeto"),
              medida("Valor planejado (período)", "Valor")],
             "Quais são os maiores itens?", ordenar=(medida("Valor planejado (período)"), "Descending"),
             larguras=[85, 240, 70, 430, 120])
    return p.fechar("Fonte: Compras.gov.br (Plano de Contratações Anual, PGC). Códigos de categoria, prioridade e "
                    "status sem tabela oficial de rótulos." + POR_UG)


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
             [("Diárias (mês)", "Diárias"), ("Passagens (mês)", "Passagens")], subtitulo="Diárias e passagens por ano",
             rotulos=False, unidades=MI))
    y = p.linha(H_MEIA)
    p.grafico("hundredPercentStackedColumnChart", X0, y, W, H_MEIA, "Com quanta antecedência se compra?",
              (CAL, "ano"), ["Viagens com passagem (mês)"], serie=("Viagens", "antecedencia"),
              subtitulo="Só viagens com passagem emitida (a maioria viaja sem passagem), pela antecedência da 1ª "
                        "emissão; em 2019 o Portal não traz a data de emissão", rotulos=False)
    duas(p, altura_barras(10, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "A urgência está caindo?", (CAL, "ano"), ["% urgentes (período)"],
             subtitulo="Viagens urgentes sobre o total (2019 sem informação)", cores=[TERRA], eixo_max=1),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Para onde se vai?", ("Destinos", "cidade"),
             ["Viagens ao destino (10 maiores)"], subtitulo="10 destinos mais frequentes no ano", ordem="valor",
             margem=40))
    h = altura_barras(8, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Quem viaja?", ("Viagens", "grupo_cargo"), ["Viagens no ano"],
              subtitulo="Viagens no ano por grupo de cargo", ordem="valor", margem=40)
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "De onde se viaja?", ("UF", "uf"), ["Viagens por UF"],
              subtitulo="Viagens no ano pela UF da unidade solicitante; as de unidades protegidas por sigilo, sem UF, "
                        "ficam fora", ordem="valor")
    return p.fechar("Fonte: Portal da Transparência, viagens a serviço (SCDP), órgão solicitante Ibama. Antecedência "
                    "pela 1ª emissão de passagem. Destinos não respondem a UF e área. O mês corrente fica incompleto até o "
                    "fechamento do mês no Portal. " + LEITURA + POR_UG)


def estrutura() -> Pagina:
    p = Pagina("estrutura", "Estrutura", "Subtítulo estrutura")
    p.indicadores([("Unidades", "Unidades (texto)", None, None),
                   ("Unidades de 1º nível", "Unidades de 1º nível (texto)", None, None),
                   ("Superintendências", "Superintendências (texto)", None, None),
                   ("Alterações detectadas", "Alterações detectadas (texto)", None, None)])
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
             "O que mudou na estrutura?",
             ordenar=(coluna("Alterações na estrutura", "data_deteccao"), "Descending"),
             larguras=[100, 110, 140, 320, 320])
    p.aviso_vazio(X0 + 16, y + 80, W - 32, 60, "Sem alterações")
    return p.fechar("Fonte: Siorg (estruturaorganizacional.dados.gov.br). Alterações detectadas pela comparação diária "
                    "dos retratos, desde 22/12/2026.")


def lai() -> Pagina:
    p = Pagina("lai", "Acesso à informação", "Subtítulo lai",
               [("Decisão", "LAI", "decisao"), ("Assunto", "LAI", "assunto")])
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
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "hundredPercentStackedColumnChart", x, y, w, h, "O que se decide?", (CAL, "ano"),
             ["Pedidos LAI (mês)"], serie=("LAI", "decisao"), subtitulo="Pedidos por decisão, em cada ano",
             rotulos=False),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Em quantos dias?", (CAL, "ano"),
             ["Tempo médio de resposta (período)"], subtitulo="Dias, em média, do registro à resposta",
             cores=[NAVY_CLARO]))
    duas(p, altura_barras(8, 30),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Como os pedidos foram decididos?", ("LAI", "decisao"),
             ["Pedidos LAI no ano"], subtitulo="Pedidos do ano por decisão", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quanto tempo levou?", ("LAI", "tempo_resposta"),
             ["Pedidos LAI no ano"], subtitulo="Pedidos do ano por tempo até a resposta"))
    h = altura_barras(10, 26)
    y = p.linha(h)
    p.grafico("clusteredBarChart", X0, y, W, h, "Sobre o que se pergunta?", ("LAI", "assunto"),
              ["Assuntos LAI (10 maiores)"], subtitulo="10 assuntos mais frequentes no ano, como o Fala.BR os classifica",
              ordem="valor", margem=40)
    return p.fechar("Fonte: CGU, dados abertos do Fala.BR (pedidos de acesso à informação), órgão destinatário Ibama. "
                    "Os pedidos vão ao órgão: esta página não responde aos filtros de UF e área. \"No prazo\" compara "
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
    duas(p, H_MEIA,
         lambda x, y, w, h: p.grafico(
             "columnChart", x, y, w, h, "De que tipo?", (CAL, "ano"), ["Autorizações (mês)"],
             serie=("Sinaflor", "tipo_atividade"), subtitulo="Autorizações por ano e tipo de atividade",
             rotulos=False),
         lambda x, y, w, h: p.grafico(
             "clusteredColumnChart", x, y, w, h, "Quanto se autoriza suprimir?", (CAL, "ano"),
             [("Área autorizada (mês)", "Supressão e uso alternativo"), ("Área de manejo (mês)", "Manejo (PMFS/POA)")],
             subtitulo="Hectares por ano; manejo é área explorada sob plano, não desmatada", rotulos=False,
             unidades=1e3))
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Onde?", ("UF", "uf"), ["Autorizações no ano"],
              subtitulo="Autorizações do ano pela UF do empreendimento", ordem="valor")
    duas(p, altura_barras(15, 26),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Quem emite?", ("Sinaflor", "orgao_emissor"),
             ["Órgãos emissores (15 maiores)"], subtitulo="15 órgãos que mais emitiram no ano", ordem="valor",
             margem=55),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Em que bioma?", ("Sinaflor", "bioma"),
             [("Área autorizada no ano", "Supressão e uso alternativo"), ("Área de manejo no ano", "Manejo")],
             subtitulo="Hectares no ano por bioma", ordem="valor", unidades=1e3))
    p.indicadores([("Em terra indígena (no ano)", "Em terra indígena no ano (texto)", "Em terra indígena", None),
                   ("Em UC federal (no ano)", "Em UC federal no ano (texto)", "Em UC federal", None),
                   ("Em UC estadual (no ano)", "Em UC estadual no ano (texto)", "Em UC estadual", None),
                   ("Área das autorizações do Ibama no ano", "Área autorizada pelo Ibama no ano (texto)",
                    "Área autorizada pelo Ibama", None)])
    # em largura inteira: em meia largura, o cabeçalho "Autorizações" se partia e os hectares saíam truncados
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Quanto o Ibama emite?", (CAL, "ano"),
              ["Autorizações do Ibama (mês)"], subtitulo="Autorizações emitidas por Superintendências do Ibama")
    h = 120 + 26 * 24   # 26 combinações de Superintendência e tipo (dez/2026) sem rolagem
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
                    "que o Ibama emitiu. O filtro de UF segue o empreendimento; o de área só alcança as autorizações "
                    "do Ibama. Data: início da validade (a camada não traz a data de emissão). Área calculada pelo "
                    "PAMGIA sobre o polígono; autorizações com área implausível na origem (acima de 100 mil ha, ou de 1 milhão "
                    "de ha em manejo) contam nas autorizações, mas ficam fora das somas de área. " + LEITURA)


def focos() -> Pagina:
    p = Pagina("focos", "Focos de calor", "Subtítulo focos", [("Bioma", "Bioma", "bioma")])
    p.indicadores([("Focos no ano", "Focos no ano (texto)", "Focos", "Focos (12 meses)"),
                   ("Mês com mais focos no ano", "Focos no mês de pico (texto)", None, None)])
    y = p.linha(H_LINHA)
    p.grafico("lineChart", X0, y, W, H_LINHA, "Quando há mais fogo?", (CAL, "mes_ref"),
              [("Focos (mês)", "No mês"), ("Focos (média 12 meses)", "Média de 12 meses")],
              subtitulo="Focos por mês, desde 2003; a linha tracejada é a média dos 12 meses até cada mês",
              rotulos=False, cores=[VERDE, CINZA_ESCURO], tracejadas=["Focos (média 12 meses)"])
    y = p.linha(H_MEIA)
    p.grafico("columnChart", X0, y, W, H_MEIA, "Quantos por ano, e em que bioma?", (CAL, "ano"), ["Focos (mês)"],
              serie=("Bioma", "bioma"), subtitulo="Focos em cada ano por bioma; o ano corrente vai até o último mês "
                                                  "publicado", rotulos=False)
    duas(p, altura_barras(7, 34),
         lambda x, y, w, h: p.grafico(
             "clusteredBarChart", x, y, w, h, "Em que bioma, neste ano?", ("Bioma", "bioma"), ["Focos no ano"],
             subtitulo="Focos do ano por bioma", ordem="valor", margem=50),
         lambda x, y, w, h: p.grafico(
             "lineChart", x, y, w, h, "O ano está acima do anterior?", (CAL, "mes_nome"),
             [("Focos acumulados (ano de referência)", "Este ano"), ("Focos acumulados (ano anterior)",
                                                                    "Ano anterior")],
             subtitulo="Focos acumulados de janeiro a cada mês", rotulos=False, cores=[VERDE, CINZA_ESCURO]))
    y = p.linha(H_MEIA)
    p.grafico("clusteredColumnChart", X0, y, W, H_MEIA, "Em que UF?", ("UF", "uf"), ["Focos por UF"],
              subtitulo="Focos do ano por UF", ordem="valor")
    return p.fechar("Fonte: INPE, Programa Queimadas (dados abertos). Contexto da atividade-fim, não ação do Ibama: "
                    "Brasil inteiro. Conta só o satélite de referência (AQUA, passagem da tarde), que o INPE usa para "
                    "comparar anos; os outros satélites detectam muito mais focos, mas mudam ao longo do tempo. Um "
                    "foco é um pixel quente na imagem, não um incêndio: um incêndio grande gera vários focos. Datas "
                    "em horário de Greenwich. A página não responde ao filtro de área. " + LEITURA)


def desmatamento() -> Pagina:
    """Desmatamento (INPE) e a resposta do Ibama (autos e embargos): blocos integrado, INPE, autos e embargos."""
    p = Pagina("desmatamento", "Desmatamento e fiscalização", "Subtítulo desmatamento",
               [("Bioma", "Bioma", "bioma_grupo")])
    p.indicadores([("Área em alertas DETER no ano (km²)", "Área desmatada DETER no ano (texto)",
                    "Área desmatada DETER", "Área desmatada DETER (12 meses)"),
                   ("Alertas DETER no ano", "Alertas DETER no ano (texto)", "Alertas DETER", "Alertas DETER (12 meses)"),
                   ("PRODES no último ano (km²)", "Desmatamento PRODES no ano (texto)",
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
    y = p.linha(380)
    p.dispersao(X0, y, W, 380, "Onde se desmata e onde se autua?", ("UF", "uf"),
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
             subtitulo="Tudo no último ano PRODES (agosto a julho); o DETER só cobre a Amazônia Legal e o Cerrado",
             larguras=[60, 120, 130, 110, 170, 110, 140, 150])

    p.secao("Desmatamento", "Contexto do INPE: não é ação do Ibama")
    y = p.linha(H_LINHA)
    p.grafico("columnChart", X0, y, W, H_LINHA, "Quanto o PRODES mapeou por ano?", (CAL, "ano"),
              ["Desmatamento PRODES (km²)"], serie=("Bioma", "bioma"),
              subtitulo="Km² de desmatamento mapeado em cada ano PRODES (agosto a julho), por bioma; nos primeiros "
                        "anos, alguns biomas têm dado só a cada dois anos", rotulos=False)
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
                                 "multa paga")
    y = p.linha(H_BAIXA)
    p.grafico("columnChart", X0, y, W, H_BAIXA, "Quantos autos, e de que tipo?", (CAL, "ano"), ["Autos (mês)"],
              serie=("Autos", "tipo_grupo"), subtitulo="Autos por ano e tipo de infração; em 2008, quase metade dos autos não "
                                                      "informa o tipo e cai em \"Demais tipos\"", rotulos=False)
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
             "clusteredColumnChart", x, y, w, h, "Quanto se multa em Flora?", (CAL, "ano"), ["Multas em Flora (mês)"],
             subtitulo="Multas aplicadas por ano, em R$ bilhões, em valores da época", rotulos=False, unidades=1e9),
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
    return p.fechar("Fontes: INPE, TerraBrasilis (PRODES e DETER), e PAMGIA (Ibama), camadas públicas de autos de infração "
                    "e de embargos, agregadas no servidor, sem dado do autuado. O PRODES mapeia o desmatamento anual (ano "
                    "de agosto a julho); a página soma os polígonos mapeados, que diferem da taxa oficial estimada pelo "
                    "INPE. O DETER é alerta para a fiscalização, não medição de área: cobre a Amazônia Legal e o Cerrado "
                    "e conta como desmatamento o corte raso e a mineração. PRODES e DETER incluem desmatamento "
                    "autorizado e áreas de competência dos estados. Autos: só os não cancelados; \"Flora\" vai além do "
                    "desmatamento (inclui, por exemplo, madeira e transporte). Embargos: a base parece não trazer os já "
                    "encerrados, por isso anos antigos ficam subestimados; parte dos termos não informa área ou bioma. "
                    "Área embargada e desmatamento mapeado não são os mesmos polígonos: a razão entre eles não é o "
                    "percentual do desmatamento embargado. No filtro de bioma, \"Amazônia\" junta a Amazônia Legal do "
                    "INPE e o bioma Amazônia dos autos e embargos, que não coincidem por inteiro. A página não responde "
                    "ao filtro de área. " + LEITURA)


SOBRE = [
    ("O que é", "Painel experimental da Assessoria da Presidência do Ibama, feito só com dados públicos. Não substitui "
                "as fontes oficiais."),
    ("Atualização", "Todo dia às 5h (horário de Brasília), por scripts automáticos em Python, sem interpretação "
                    "humana ou de inteligência artificial. Cada página mostra até quando vai o dado de origem."),
    ("Filtros", "Ano, mês, região, UF, tipo de unidade e área valem para todas as páginas. Sem filtro de período, cada "
                "indicador usa o dado mais recente; \"no ano\" soma de janeiro até o último mês disponível e a "
                "variação compara com o mesmo período do ano anterior."),
    ("Séries no tempo", "Onde há lançamentos pontuais (liquidação e pagamento, valor de licitações), a linha mostra a "
                        "soma dos 12 meses até cada mês. Onde só há sazonalidade (viagens, pedidos de LAI, Sinaflor, "
                        "brigada, focos de calor, alertas DETER), a linha tracejada é a média dos 12 meses até cada "
                        "mês. As duas começam quando a fonte já tem 12 meses de dado. A arrecadação aparece por ano."),
    ("Recorte", "Só o Ibama, com Sede e Superintendências (CNPJ raiz 03659166; órgão SIAFI e SIASG 20701; órgão SIAPE "
                "40701; Siorg 1812). Exceções: o Sinaflor mostra o Brasil inteiro, com o que o Ibama emitiu à parte; "
                "focos de calor e desmatamento são contexto do país inteiro, não ação do Ibama. Autos e "
                "embargos são só os do Ibama."),
    ("Famílias de páginas", "Gestão (faixa azul) e Atividade-fim (faixa verde), como na navegação."),
    ("Área", "É aproximada. Compras, contratos, execução e viagens só distinguem Sede e Superintendências (as diretorias "
             "não têm unidade gestora própria). Em pessoas, a área sai do nome da unidade no SIAPE (cerca de 3% "
             "\"Não identificada\"); brigadas contam na Dipro, por causa do Prevfogo."),
    ("Orçamento", "Execução mensal desde 2014 (empenhado, liquidado, pago e restos a pagar) pelo Portal da "
                  "Transparência. Dotação e percentuais são do Ibama inteiro. Valores a preços de hoje pelo IPCA."),
    ("Arrecadação", "Receitas próprias do Ibama desde 2013 pelo Portal da Transparência: TCFA, multas, serviços, "
                    "compensação mineral e outras, por mês do lançamento. Tudo é lançado na unidade Matriz, por isso "
                    "não há recorte por UF ou área."),
    ("Pessoas", "Arquivo mensal de servidores (SIAPE). Cada pessoa conta uma vez. A UF é a da unidade (o SIAPE põe "
                "brigadas de outros estados no DF). Remuneração só somada por categoria, sem UF nem unidade."),
    ("Contratos, licitações e PCA", "Contratos com vigência até hoje ou depois, sem empenhos com força de contrato; "
                                    "contratações publicadas no PNCP pela Lei 14.133 desde 2023; itens do PCA do ano "
                                    "corrente e dos dois seguintes."),
    ("Viagens", "Viagens a serviço (SCDP) com o Ibama como órgão solicitante, inclusive as não realizadas. Em 2019 a "
                "origem não informa urgência."),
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
    ("Dados pessoais", "Nenhum nome ou CPF de servidor ou de autuado é publicado. Fornecedor pessoa física aparece como \"Pessoa "
                       "física\", com CPF mascarado."),
]


def sobre() -> Pagina:
    p = Pagina("sobre", "Sobre os dados", "Subtítulo sobre")
    metade = (len(SOBRE) + 1) // 2
    h = 840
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
    todas = {p.nome: p for p in (visao(), orcamento(), arrecadacao(), pessoas(), contratos(), licitacoes(), pca(),
                                 viagens(), estrutura(), lai(), sinaflor(), focos(), desmatamento(), sobre())}
    return [todas[n] for n in ORDEM_PAGINAS]   # a ordem do relatório é a da navegação
