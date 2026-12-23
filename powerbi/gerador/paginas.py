"""As nove páginas do painel: indicadores com variação e minigráfico, linhas do tempo e recortes."""

from __future__ import annotations

from .base import CINZA_ESCURO, NAVY, TERRA, coluna, medida
from .modelo import CALENDARIO as CAL
from .visuais import X0, X1, Pagina, colunas_grade

# faixas verticais da área de conteúdo
Y_IND, H_IND = 74, 104
Y_MEIO, H_MEIO = 190, 242
Y_BAIXO, H_BAIXO = 444, 242
MI, BI = 1e6, 1e9


def g(n, i, span=1):
    return colunas_grade(n, i, span)


def visao() -> Pagina:
    p = Pagina("visao", "Visão geral", "Subtítulo visão")
    p.indicadores([("Empenhado sobre a dotação", "% empenhado (texto)", "% empenhado", "Empenhado (12 meses)"),
                   ("Pago no ano", "Pago no ano (texto)", "Pago", "Pago (12 meses)"),
                   ("Pessoas em exercício", "Pessoas no Ibama (texto)", "Pessoas no Ibama",
                    "Pessoas no Ibama (12 meses)"),
                   ("Brigadistas", "Brigadistas (texto)", "Brigadistas", "Brigadistas (12 meses)")], Y_IND, 100)
    p.indicadores([("Contratos vigentes", "Contratos vigentes (texto)", "Contratos vigentes", None),
                   ("Contratos que vencem em 90 dias", "Vencem em 90 dias (texto)", None, None, True),
                   ("Contratações no ano", "Contratações no ano (texto)", "Contratações no ano",
                    "Contratações (12 meses)"),
                   ("Viagens no ano", "Viagens no ano (texto)", "Viagens", "Viagens (12 meses)")], 186, 100)
    x, w = g(2, 0)
    p.grafico("lineChart", x, 298, w, 214, "A execução deste ano está à frente da do ano passado?",
              (CAL, "mes_nome"), ["Empenhado acumulado (ano de referência)", "Empenhado acumulado (ano anterior)"],
              subtitulo="Empenhado acumulado de janeiro a cada mês", rotulos=False, unidades=MI,
              cores=[NAVY, CINZA_ESCURO])
    x, w = g(2, 1)
    p.grafico("lineChart", x, 298, w, 214, "Como evolui a força de trabalho?", (CAL, "mes_ref"),
              ["Pessoas no Ibama (mês)", "Brigadistas (mês)"], subtitulo="Pessoas em exercício e brigadistas, por mês",
              rotulos=False)
    p.tabela(X0, 524, X1 - X0, 162,
             [coluna("Fontes", "fonte", "Fonte"), coluna("Fontes", "situacao", "Situação"),
              coluna("Fontes", "ultima_coleta_ok", "Última coleta com sucesso"),
              coluna("Fontes", "referencia", "Dado de origem até"), coluna("Fontes", "mensagem", "Observação")],
             "As fontes estão em dia?", larguras=[80, 70, 120, 100, 620])
    p.nota("Dados públicos (Portal da Transparência, Compras.gov.br, PNCP, Siorg, Banco Central). Painel experimental "
           "da Assessoria da Presidência do Ibama; não substitui as fontes oficiais.")
    return p


def orcamento() -> Pagina:
    p = Pagina("orcamento", "Orçamento", "Subtítulo orçamento",
               [("Ação", "Execução", "acao"), ("Grupo de despesa", "Execução", "grupo_nome"),
                ("Emenda", "Execução", "emenda")])
    p.indicadores([("Dotação atualizada", "Dotação atualizada (texto)", "Dotação atualizada", None),
                   ("Empenhado no ano", "Empenhado no ano (texto)", "Empenhado", "Empenhado (12 meses)"),
                   ("Liquidado no ano", "Liquidado no ano (texto)", "Liquidado", "Liquidado (12 meses)"),
                   ("Pago no ano", "Pago no ano (texto)", "Pago", "Pago (12 meses)"),
                   ("Empenhado / dotação", "% empenhado (texto)", "% empenhado", None),
                   ("Restos a pagar pagos", "RAP pagos no ano (texto)", "RAP pagos", "RAP pagos (12 meses)")],
                  Y_IND, H_IND)
    x, w = g(12, 0, 7)
    p.grafico("lineChart", x, Y_MEIO, w, H_MEIO, "Quanto foi empenhado, liquidado e pago a cada mês?",
              (CAL, "mes_ref"), ["Empenhado (mês)", "Liquidado (mês)", "Pago (mês)"],
              subtitulo="Lançamentos do mês, desde 2014 (anulações entram com sinal negativo)", rotulos=False,
              unidades=MI)
    x, w = g(12, 7, 5)
    p.grafico("lineChart", x, Y_MEIO, w, H_MEIO, "O ano está à frente do anterior?", (CAL, "mes_nome"),
              ["Empenhado acumulado (ano de referência)", "Empenhado acumulado (ano anterior)"],
              subtitulo="Empenhado acumulado de janeiro a cada mês", rotulos=False, unidades=MI,
              cores=[NAVY, CINZA_ESCURO])
    x, w = g(3, 0)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Onde se empenha?", ("Área", "area_sigla"),
              ["Empenhado no ano"], subtitulo="Empenhado no ano por Sede e Superintendência", ordem="valor",
              unidades=MI)
    x, w = g(3, 1)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Quais ações concentram o empenho?", ("Execução", "acao"),
              ["Empenhado no ano"], subtitulo="Empenhado no ano por ação orçamentária", ordem="valor", unidades=MI)
    x, w = g(3, 2)
    p.grafico("clusteredColumnChart", x, Y_BAIXO, w, H_BAIXO, "Quanto se pagou por ano, a preços de hoje?",
              ("Orçamento anual", "ano"), ["Pago (a preços de hoje)"],
              subtitulo="Valores de cada ano corrigidos pelo IPCA", unidades=BI)
    p.nota("Fonte: Portal da Transparência (execução da despesa por mês e orçamento da despesa) e IPCA do Banco Central. "
           "Dotação e percentuais são do Ibama inteiro; os valores executados respondem aos filtros de UF e área.")
    return p


def pessoas() -> Pagina:
    p = Pagina("pessoas", "Pessoas", "Subtítulo pessoas",
               [("Categoria", "Pessoas", "categoria"), ("Cargo", "Pessoas", "grupo_cargo"),
                ("Função", "Pessoas", "tipo_funcao")])
    p.indicadores([(rot, f"{nome} (texto)", nome, f"{nome} (12 meses)") for rot, nome in (
        ("Em exercício no Ibama", "Pessoas no Ibama"), ("Efetivos", "Efetivos"), ("Brigadistas", "Brigadistas"),
        ("Requisitados", "Requisitados"), ("Cedidos a outros órgãos", "Cedidos"), ("Com função", "Com função"))],
        Y_IND, H_IND)
    x, w = g(12, 0, 7)
    p.grafico("columnChart", x, Y_MEIO, w, H_MEIO, "Como se compõe a força de trabalho, mês a mês?", (CAL, "mes_ref"),
              ["Pessoas no Ibama (mês)"], serie=("Pessoas", "categoria"), subtitulo="Pessoas em exercício por categoria",
              rotulos=False)
    x, w = g(12, 7, 5)
    p.grafico("lineChart", x, Y_MEIO, w, H_MEIO, "Quando a brigada cresce?", (CAL, "mes_ref"), ["Brigadistas (mês)"],
              subtitulo="Brigadistas temporários por mês (sazonalidade do fogo)", rotulos=False, cores=[TERRA])
    x, w = g(4, 0)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Onde estão?", ("UF", "uf"), ["Pessoas no Ibama"],
              subtitulo="Em exercício por UF da unidade", ordem="valor")
    x, w = g(4, 1)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Em que área?", ("Área", "area_sigla"), ["Pessoas no Ibama"],
              subtitulo="Por unidade de 1º nível (aproximada)", ordem="valor")
    x, w = g(4, 2)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Há quanto tempo no serviço?",
              ("Pessoas", "faixa_tempo_servico_publico"), ["Efetivos"], subtitulo="Efetivos por faixa de tempo")
    x, w = g(4, 3)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Quanto custa a folha do mês?", ("Folha", "categoria"),
              ["Folha do mês"], subtitulo="Remuneração básica bruta por categoria, Ibama inteiro", ordem="valor",
              unidades=MI)
    p.nota("Fonte: Portal da Transparência, servidores do Executivo Federal (SIAPE). Só dados agregados; sem nome, CPF "
           "ou remuneração individual. A folha não responde a UF e área.")
    return p


def contratos() -> Pagina:
    p = Pagina("contratos", "Contratos", "Subtítulo contratos",
               [("Categoria", "Contratos", "categoria"), ("Prazo de vencimento", "Contratos", "faixa_vencimento"),
                ("Modalidade", "Contratos", "modalidade_compra")])
    p.indicadores([("Contratos vigentes", "Contratos vigentes (texto)", "Contratos vigentes", None),
                   ("Valor global vigente", "Valor global vigente (texto)", None, None),
                   ("Vencem em 30 dias", "Vencem em 30 dias (texto)", None, None, True),
                   ("Vencem em 90 dias", "Vencem em 90 dias (texto)", None, None),
                   ("Valor nos 10 maiores", "% do valor nos 10 maiores (texto)", None, None)],
                  Y_IND, H_IND)
    x, w = g(12, 0, 7)
    p.grafico("clusteredColumnChart", x, Y_MEIO, w, H_MEIO, "Quantos contratos vencem em cada mês?", (CAL, "mes_ano"),
              ["Contratos a vencer"], subtitulo="Próximos 24 meses, pela data de fim da vigência")
    x, w = g(12, 7, 5)
    p.grafico("clusteredColumnChart", x, Y_MEIO, w, H_MEIO, "Desde quando estão em vigor?", (CAL, "ano"),
              ["Contratos por ano de início"], subtitulo="Contratos vigentes hoje, pelo ano de início da vigência")
    x, w = g(12, 0, 3)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Em que se gasta?", ("Contratos", "categoria"),
              ["Valor global vigente"], subtitulo="Valor global por categoria", ordem="valor", unidades=MI)
    x, w = g(12, 3, 4)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Quem são os maiores fornecedores?",
              ("Contratos", "fornecedor_nome"), ["Valor dos 10 maiores fornecedores"],
              subtitulo="10 maiores por valor global vigente", ordem="valor", unidades=MI)
    x, w = g(12, 7, 5)
    p.tabela(x, Y_BAIXO, w, H_BAIXO,
             [coluna("Contratos", "vigencia_fim", "Fim"), coluna("Contratos", "uf", "UF"),
              coluna("Contratos", "fornecedor_nome", "Fornecedor"), coluna("Contratos", "objeto", "Objeto"),
              coluna("Contratos", "valor_global", "Valor global")],
             "O que vence primeiro?", ordenar=(coluna("Contratos", "vigencia_fim"), "Ascending"),
             larguras=[72, 24, 100, 100, 90])
    p.nota("Fonte: Compras.gov.br (módulo contratos), sem empenhos com força de contrato. Fornecedor pessoa física com "
           "nome e CPF ocultos. A série mensal de vigentes começa em dezembro de 2026.")
    return p


def licitacoes() -> Pagina:
    p = Pagina("licitacoes", "Licitações", "Subtítulo licitações",
               [("Modalidade", "Licitações", "modalidade"), ("Situação", "Licitações", "situacao")])
    p.indicadores([("Contratações no ano", "Contratações no ano (texto)", "Contratações no ano",
                    "Contratações (12 meses)"),
                   ("Valor estimado no ano", "Valor estimado no ano (texto)", "Valor estimado no ano", None),
                   ("Valor homologado no ano", "Valor homologado no ano (texto)", None, None),
                   ("Contratação direta", "% contratação direta (texto)", "% contratação direta", None)],
                  Y_IND, H_IND)
    x, w = g(12, 0, 7)
    p.grafico("columnChart", x, Y_MEIO, w, H_MEIO, "Quanto se publica a cada mês, e por qual modalidade?",
              (CAL, "mes_ref"), ["Contratações (período)"], serie=("Licitações", "modalidade"),
              subtitulo="Contratações publicadas por mês desde 2023", rotulos=False)
    x, w = g(12, 7, 5)
    p.grafico("clusteredColumnChart", x, Y_MEIO, w, H_MEIO, "A contratação direta está caindo?",
              (CAL, "trimestre_ano"), ["% contratação direta (período)"],
              subtitulo="Dispensa e inexigibilidade sobre o total, por trimestre", rotulos=False)
    x, w = g(12, 0, 4)
    p.grafico("lineChart", x, Y_BAIXO, w, H_BAIXO, "Quanto se estima e quanto se homologa?", (CAL, "mes_ref"),
              ["Valor estimado (período)", "Valor homologado (período)"], subtitulo="Por mês de publicação",
              rotulos=False, unidades=MI)
    x, w = g(12, 4, 8)
    p.tabela(x, Y_BAIXO, w, H_BAIXO,
             [coluna("Licitações", "data_publicacao", "Publicação"), coluna("Licitações", "uf", "UF"),
              coluna("Licitações", "modalidade", "Modalidade"), coluna("Licitações", "objeto", "Objeto"),
              coluna("Licitações", "situacao", "Situação"), coluna("Licitações", "valor_estimado", "Estimado"),
              coluna("Licitações", "valor_homologado", "Homologado")],
             "O que foi publicado por último?", ordenar=(coluna("Licitações", "data_publicacao"), "Descending"),
             larguras=[72, 24, 100, 210, 78, 76, 76])
    p.nota("Fonte: Compras.gov.br (Lei 14.133). Homologado e situação mudam meses depois da publicação; valor estimado "
           "incoerente na origem (acima de R$ 10 bi ou de 100x o homologado) fica fora das somas.")
    return p


def pca() -> Pagina:
    p = Pagina("pca", "PCA", "Subtítulo pca", [("Tipo de item", "PCA", "tipo_item"), ("Unidade", "PCA", "nome_uasg")])
    x, w = g(3, 0)
    p.indicador(x, Y_IND, w, H_IND, "Itens planejados", "Itens do PCA (texto)", None, None)
    x, w = g(3, 1)
    p.indicador(x, Y_IND, w, H_IND, "Valor planejado", "Valor planejado (texto)", "Valor planejado", None)
    x, w = g(3, 2)
    p.caixa_texto(x, Y_IND, w, H_IND, [
        ("Como ler", {"tamanho": 9, "cor": NAVY, "negrito": True}),
        ("Sem filtro de ano, mostra o PCA do ano corrente. Escolha o ano no filtro ao lado para ver o PCA "
         "seguinte (o painel coleta o ano corrente e os dois próximos).", {"tamanho": 9, "cor": CINZA_ESCURO})],
        fundo=True)
    x, w = g(12, 0, 7)
    p.grafico("clusteredColumnChart", x, Y_MEIO, w, H_MEIO, "Quando as contratações devem sair?", (CAL, "mes_ano"),
              ["Valor planejado (período)"], subtitulo="Valor planejado por mês previsto de formalização",
              unidades=MI)
    x, w = g(12, 7, 5)
    p.grafico("clusteredColumnChart", x, Y_MEIO, w, H_MEIO, "Quanto se planeja por ano?", ("PCA", "ano_pca"),
              ["Valor planejado (todos os anos)"], subtitulo="Valor total de cada PCA", unidades=MI)
    x, w = g(12, 0, 4)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Bens ou serviços?", ("PCA", "tipo_item"),
              ["Valor planejado (período)"], subtitulo="Valor planejado por tipo de item", ordem="valor", unidades=MI)
    x, w = g(12, 4, 8)
    p.tabela(x, Y_BAIXO, w, H_BAIXO,
             [coluna("PCA", "data_prevista_formalizacao", "Previsão"), coluna("PCA", "nome_uasg", "Unidade"),
              coluna("PCA", "tipo_item", "Tipo"), coluna("PCA", "descricao_objeto_dfd", "Objeto"),
              medida("Valor planejado (período)", "Valor")],
             "Quais são os maiores itens?", ordenar=(medida("Valor planejado (período)"), "Descending"),
             larguras=[72, 130, 55, 300, 90])
    p.nota("Fonte: Compras.gov.br (Plano de Contratações Anual, PGC). Códigos de categoria, prioridade e status "
           "sem tabela oficial de rótulos.")
    return p


def viagens() -> Pagina:
    p = Pagina("viagens", "Viagens", "Subtítulo viagens",
               [("Urgência", "Viagens", "urgente"), ("Âmbito", "Viagens", "ambito"),
                ("Cargo", "Viagens", "grupo_cargo")])
    p.indicadores([("Viagens no ano", "Viagens no ano (texto)", "Viagens", "Viagens (12 meses)"),
                   ("Gasto no ano", "Gasto com viagens no ano (texto)", "Gasto com viagens",
                    "Gasto com viagens (12 meses)"),
                   ("Viagens urgentes", "% urgentes (texto)", "% urgentes", "% urgentes (12 meses)", True),
                   ("Passagem comprada até 10 dias antes", "% passagem até 10 dias (texto)", "% passagem até 10 dias",
                    "% passagem até 10 dias (12 meses)")], Y_IND, H_IND)
    x, w = g(2, 0)
    p.grafico("lineChart", x, Y_MEIO, w, H_MEIO, "Como evoluem as viagens?", (CAL, "mes_ref"), ["Viagens (mês)"],
              subtitulo="Viagens por mês de início, desde 2019", rotulos=False)
    x, w = g(2, 1)
    p.grafico("lineChart", x, Y_MEIO, w, H_MEIO, "Em que meses se viaja mais?", (CAL, "mes_nome"), ["Viagens (mês)"],
              serie=(CAL, "ano"), subtitulo="Uma linha por ano", rotulos=False)
    x, w = g(4, 0)
    p.grafico("columnChart", x, Y_BAIXO, w, H_BAIXO, "Com o que se gasta?", (CAL, "ano"),
              [("Diárias (mês)", "Diárias"), ("Passagens (mês)", "Passagens")], subtitulo="Diárias e passagens por ano", rotulos=False,
              unidades=MI)
    x, w = g(4, 1)
    p.grafico("hundredPercentStackedColumnChart", x, Y_BAIXO, w, H_BAIXO, "Com quanta antecedência se compra?",
              (CAL, "ano"), ["Viagens (mês)"], serie=("Viagens", "antecedencia_passagem"),
              subtitulo="Viagens por antecedência da 1ª passagem", rotulos=False)
    x, w = g(4, 2)
    p.grafico("clusteredColumnChart", x, Y_BAIXO, w, H_BAIXO, "A urgência está caindo?", (CAL, "ano"),
              ["% urgentes (período)"], subtitulo="Viagens urgentes sobre o total (2019 sem informação)",
              cores=[TERRA])
    x, w = g(4, 3)
    p.grafico("clusteredBarChart", x, Y_BAIXO, w, H_BAIXO, "Para onde se vai?", ("Destinos", "cidade"),
              ["Viagens ao destino"], subtitulo="Destinos mais frequentes no ano", ordem="valor")
    p.nota("Fonte: Portal da Transparência, viagens a serviço (SCDP), órgão solicitante Ibama. Antecedência pela 1ª "
           "emissão de passagem. Destinos não respondem a UF e área.")
    return p


def estrutura() -> Pagina:
    p = Pagina("estrutura", "Estrutura", "Subtítulo estrutura")
    p.indicadores([("Unidades", "Unidades (texto)", None, None),
                   ("Unidades de 1º nível", "Unidades de 1º nível (texto)", None, None),
                   ("Superintendências", "Superintendências (texto)", None, None),
                   ("Alterações detectadas", "Alterações detectadas (texto)", None, None)], Y_IND, H_IND)
    x, w = g(2, 0)
    p.treemap(x, Y_MEIO, w, H_MEIO + H_BAIXO + 12, "Como as unidades se distribuem?", ("Estrutura", "sigla_nivel1"),
              "Unidades", subtitulo="Unidades por unidade de 1º nível")
    x, w = g(2, 1)
    p.grafico("clusteredBarChart", x, Y_MEIO, w, H_MEIO, "De que tipo são?", ("Estrutura", "categoria"), ["Unidades"],
              subtitulo="Unidades por categoria no Siorg", ordem="valor")
    p.tabela(x, Y_BAIXO, w, H_BAIXO,
             [coluna("Alterações na estrutura", "data_deteccao", "Detectada em"),
              coluna("Alterações na estrutura", "sigla", "Sigla"),
              coluna("Alterações na estrutura", "alteracao", "Alteração"),
              coluna("Alterações na estrutura", "antes", "Antes"), coluna("Alterações na estrutura", "depois", "Depois")],
             "O que mudou na estrutura?",
             ordenar=(coluna("Alterações na estrutura", "data_deteccao"), "Descending"))
    p.aviso_vazio(x + 16, Y_BAIXO + 70, w - 32, 60, "Sem alterações")
    p.nota("Fonte: Siorg (estruturaorganizacional.dados.gov.br). Alterações detectadas pela comparação diária dos "
           "retratos, desde 22/12/2026.")
    return p


SOBRE = [
    ("O que é", "Painel experimental da Assessoria da Presidência do Ibama, feito só com dados públicos. Não substitui "
                "as fontes oficiais."),
    ("Atualização", "Todo dia às 5h (horário de Brasília), por scripts em Python no GitHub Actions, sem interpretação "
                    "humana ou de inteligência artificial. Cada página mostra até quando vai o dado de origem."),
    ("Filtros", "Ano, mês, região, UF, Sede ou Superintendência e área valem para todas as páginas. Sem filtro de "
                "período, cada indicador usa o dado mais recente; \"no ano\" soma de janeiro até o último mês "
                "disponível e a variação compara com o mesmo período do ano anterior."),
    ("Recorte", "Só o Ibama, com Sede e Superintendências (CNPJ raiz 03659166; órgão SIAFI e SIASG 20701; órgão SIAPE "
                "40701; Siorg 1812)."),
    ("Área", "É aproximada. Compras, contratos, execução e viagens só distinguem Sede e Superintendências (as diretorias "
             "não têm unidade gestora própria). Em pessoas, a área sai do nome da unidade no SIAPE (cerca de 3% "
             "\"Não identificada\"); brigadas contam na Dipro, por causa do Prevfogo."),
    ("Orçamento", "Execução mensal desde 2014 (empenhado, liquidado, pago e restos a pagar) pelo Portal da "
                  "Transparência. Dotação e percentuais são do Ibama inteiro. Valores a preços de hoje pelo IPCA."),
    ("Pessoas", "Arquivo mensal de servidores (SIAPE). Cada pessoa conta uma vez. A UF é a da unidade (o SIAPE põe "
                "brigadas de outros estados no DF). Remuneração só somada por categoria, sem UF nem unidade."),
    ("Contratos, licitações e PCA", "Contratos com vigência até hoje ou depois, sem empenhos com força de contrato; "
                                    "contratações publicadas no PNCP pela Lei 14.133 desde 2023; itens do PCA do ano "
                                    "corrente e dos dois seguintes."),
    ("Viagens", "Viagens a serviço (SCDP) com o Ibama como órgão solicitante. Em 2019 a origem não informa urgência."),
    ("Dados pessoais", "Nenhum nome ou CPF de servidor é publicado. Fornecedor pessoa física aparece como \"Pessoa "
                       "física\", com CPF mascarado."),
    ("Código e dados", "github.com/SilencedTunic/painel-gerencial-ibama (dados no branch \"dados\")."),
]


def sobre() -> Pagina:
    p = Pagina("sobre", "Sobre os dados", "Subtítulo sobre")
    metade = (len(SOBRE) + 1) // 2
    for i, bloco in enumerate((SOBRE[:metade], SOBRE[metade:])):
        x, w = g(2, i)
        linhas = []
        for tit, txt in bloco:
            linhas += [(tit, {"tamanho": 10, "cor": NAVY, "negrito": True}), (txt, {"tamanho": 9.5, "cor": CINZA_ESCURO}),
                       (" ", {"tamanho": 5})]
        p.caixa_texto(x, Y_IND, w, 610, linhas, fundo=True)
    return p


def paginas() -> list[Pagina]:
    return [visao(), orcamento(), pessoas(), contratos(), licitacoes(), pca(), viagens(), estrutura(), sobre()]
