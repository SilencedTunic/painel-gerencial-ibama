"""Registro único dos indicadores institucionais.

Para criar um indicador: uma entrada em INDICADORES e uma função de mesmo nome em calcular.py. As páginas do painel leem
as tabelas geradas daqui, então o indicador novo aparece sem republicar o relatório.

Fonte nova em atualizar.FONTES tem de estar em algum indicador (campo `fontes`) ou em FONTES_SEM_INDICADOR, com o motivo:
um teste cobra (tests/test_indicadores.py).

Decisões de Adriano (25/12/2026): só tendência histórica, sem meta, nota ou semáforo; UF como contexto, sem ranking; duas
páginas: a atividade-fim, por dimensão (as do Guia Referencial para Medição de Desempenho da administração pública, 2009), e a
gestão, por assunto; os desfavoráveis também aparecem, com cor. O que ainda não se mede está na ficha do tema, na Central.
"""

from __future__ import annotations

from dataclasses import dataclass

FIM, GESTAO = "Atividade-fim", "Gestão"
GRUPOS = {   # área -> grupos, na ordem de leitura; cada área é uma página do painel
    FIM: ("Efetividade", "Eficácia", "Eficiência"),
    GESTAO: ("Orçamento", "Arrecadação", "Pessoas", "Compras", "Viagens", "Transparência"),
}
AREA = {grupo: area for area, grupos in GRUPOS.items() for grupo in grupos}
ORDEM_GRUPOS = list(AREA)
MENOR, MAIOR, NEUTRO = "Quanto menor, melhor", "Quanto maior, melhor", "Sem sentido único"
MINIMO_ANOS, JANELA = 3, 5   # comparação com a média dos até 5 anos anteriores, com pelo menos 3


@dataclass(frozen=True)
class Indicador:
    id: str
    nome: str
    pergunta: str
    grupo: str
    formula: str
    limites: str
    fonte: str                 # como o leitor vê
    fontes: tuple[str, ...]    # chaves de atualizar.FONTES
    sentido: str
    sufixo: str = ""           # "%" faz a variação sair em pontos percentuais
    prefixo: str = ""          # sem espaço no fim: o modelo do Power BI corta
    casas: int = 0
    por_uf: bool = False

    @property
    def area(self) -> str:
        return AREA[self.grupo]


INDICADORES = [
    Indicador(
        "desmatamento_prodes", "Desmatamento mapeado (PRODES)", "O desmatamento do ano ficou abaixo do histórico?",
        "Efetividade",
        "Soma da área desmatada mapeada nos seis biomas em cada ano PRODES (agosto a julho).",
        "O desmatamento depende de muitos atores: o indicador mostra a situação, não o efeito isolado do Ibama. É a soma dos "
        "polígonos mapeados, não a taxa oficial do INPE. Só entram anos com os seis biomas.",
        "INPE, PRODES", ("prodes",), MENOR, sufixo=" km²", por_uf=True),
    Indicador(
        "alertas_deter", "Alertas de desmatamento (DETER)", "Os alertas do ano estão abaixo do histórico?",
        "Efetividade",
        "Soma da área dos alertas de corte raso e mineração, de janeiro até o último mês com alertas publicados até o fim.",
        "Alerta não é medição: serve para orientar a fiscalização. Só a Amazônia Legal e o Cerrado. Nuvens escondem parte do "
        "desmatamento, que aparece meses depois.",
        "INPE, DETER", ("deter",), MENOR, sufixo=" km²", por_uf=True),
    Indicador(
        "focos_calor", "Focos de calor", "O fogo do ano ficou abaixo do histórico?",
        "Efetividade",
        "Focos detectados pelo satélite de referência do INPE, de janeiro até o último mês encerrado.",
        "O fogo depende muito do clima (secas e El Niño). Foco não é área queimada, e um incêndio grande gera muitos focos.",
        "INPE, Programa Queimadas", ("focos",), MENOR, sufixo=" focos", por_uf=True),
    Indicador(
        "autos_flora_area", "Autos de Flora por 100 km² desmatados", "A autuação acompanha o desmatamento?",
        "Eficácia",
        "Autos de infração de Flora não cancelados ÷ área desmatada mapeada pelo PRODES × 100, no ano PRODES (agosto a julho).",
        "Autos de Flora não são só de desmatamento (há madeira e transporte), e o auto pode sair depois da derrubada. Mais autos "
        "por área não quer dizer, sozinho, fiscalização melhor. Por UF, só onde houve 100 km² ou mais de desmatamento.",
        "PAMGIA/Ibama e INPE", ("autos", "prodes"), NEUTRO, sufixo=" autos", casas=1, por_uf=True),
    Indicador(
        "embargo_flora", "Autos de Flora com embargo", "A multa vem junto com o embargo da área?",
        "Eficácia",
        "Autos de Flora não cancelados que citam um termo de embargo ÷ total de autos de Flora não cancelados.",
        "Nem todo auto de Flora admite embargo (transporte de madeira, por exemplo). Mede os autos que citam o termo, não a área "
        "embargada.",
        "PAMGIA/Ibama", ("autos",), NEUTRO, sufixo="%", casas=1, por_uf=True),
    Indicador(
        "brigada_julho", "Brigada em campo antes do pico da seca", "Em julho, a brigada já estava montada?",
        "Eficácia",
        "Brigadistas ativos em julho ÷ maior número de brigadistas ativos num mês do ano.",
        "O mês certo varia com a região: a seca começa antes em parte do país. Conta brigadistas, não a cobertura do território.",
        "Portal da Transparência (SIAPE)", ("pessoas",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "multas_arrecadadas", "Arrecadado a cada R$ 100 em multas lavradas", "Quanto das multas vira arrecadação?",
        "Eficácia",
        "Multas arrecadadas nos últimos 5 anos ÷ multas lavradas nos mesmos 5 anos × 100, com cada ano corrigido pelo IPCA.",
        "O que se paga num ano vem quase todo de autos antigos, por isso a janela de 5 anos. Não é o percentual de multas pagas. "
        "Inclui a parte que vai para o Fundo Nacional do Meio Ambiente, onde também entram multas do ICMBio.",
        "Portal da Transparência e PAMGIA/Ibama", ("receitas", "autos"), MAIOR, prefixo="R$", casas=2),
    Indicador(
        "autos_servidor", "Autos de infração por servidor efetivo", "Quantos autos por servidor do quadro?",
        "Eficiência",
        "Autos não cancelados, de janeiro até o último mês encerrado ÷ servidores efetivos em junho do mesmo ano.",
        "Conta todos os efetivos do Ibama, não só os fiscais, e a fiscalização é só parte do trabalho deles.",
        "PAMGIA/Ibama e Portal da Transparência (SIAPE)", ("autos", "pessoas"), NEUTRO, sufixo=" autos", casas=2),
    Indicador(
        "gasto_fiscalizacao_alerta", "Gasto em fiscalização por km² de alerta", "Quanto se gasta em fiscalização para cada área sob alerta?",
        "Eficiência",
        "Valor pago nas ações de fiscalização (214N, 21EK e 168N), com restos a pagar e corrigido pelo IPCA ÷ área dos alertas de "
        "desmatamento do DETER, de janeiro até o último mês com alertas publicados até o fim.",
        "Sobe quando o gasto cresce e também quando o desmatamento cai: não é custo de fiscalizar um km². O gasto é de todo o país e de "
        "todo tipo de fiscalização; o DETER só cobre a Amazônia Legal e o Cerrado. Gasto e alerta andarem juntos não prova causa.",
        "Portal da Transparência (SIAFI) e INPE, DETER", ("orcamento_mensal", "orcamento", "deter"), NEUTRO, prefixo="R$",
        sufixo=" mil", casas=1),
    Indicador(
        "dotacao_empenhada", "Dotação empenhada (discricionárias)", "O orçamento disponível foi comprometido?",
        "Orçamento",
        "Valor empenhado de janeiro até o último mês encerrado ÷ dotação atualizada do ano, só nas ações discricionárias (sem pessoal, "
        "benefícios e sentenças judiciais) e sem a reserva de contingência.",
        "A dotação dos anos anteriores é a do fim do ano, e a deste ano é a de hoje. Nos anos antigos, entram as ações que deram "
        "origem às atuais. Empenhar não é entregar.",
        "Portal da Transparência (SIAFI)", ("orcamento", "orcamento_mensal"), MAIOR, sufixo="%", casas=1),
    Indicador(
        "liquidado_empenhado", "Empenho liquidado no próprio ano", "Do que se empenhou, quanto já foi entregue?",
        "Orçamento",
        "Valor liquidado ÷ valor empenhado, os dois de janeiro até o último mês encerrado, sem as despesas de pessoal.",
        "Inclui benefícios, sentenças e repasses; a página Orçamento abre só com as ações discricionárias, e por isso difere. "
        "Liquidar é reconhecer que o serviço ou o bem foi entregue. A folha de pessoal fica fora porque se liquida quase inteira e "
        "esconderia o resto. Empenho grande feito no fim do ano baixa o percentual sem ser atraso.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "pago_empenhado", "Empenho pago no próprio ano", "O que foi empenhado virou pagamento?",
        "Orçamento",
        "Valor pago ÷ valor empenhado, os dois de janeiro até o último mês encerrado, sem restos a pagar.",
        "Empenho feito no fim do ano só é pago no seguinte, como restos a pagar, e não entra aqui.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "restos_pagos", "Restos a pagar quitados", "O que ficou do ano anterior foi pago?",
        "Orçamento",
        "Restos a pagar pagos de janeiro até o último mês encerrado ÷ valor empenhado e não pago até o fim do ano anterior.",
        "O pago inclui restos de anos mais antigos, que não estão no divisor. Parte do que falta não é atraso: são empenhos "
        "cancelados.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "acoes_finalisticas", "Gasto nas ações finalísticas", "Quanto do gasto vai direto para a atividade-fim?",
        "Orçamento",
        "Valor pago, com restos a pagar, nas ações finalísticas ÷ valor pago sem pessoal e sem benefícios aos servidores, de janeiro "
        "até o último mês encerrado.",
        "Ação finalística é toda a que não é de administração da unidade, capacitação ou modernização da gestão. A administração "
        "também sustenta a atividade-fim (prédios, sistemas, vigilância).",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "investimento", "Investimento no empenho", "Quanto se compromete com bens duradouros?",
        "Orçamento",
        "Valor empenhado no grupo Investimentos ÷ valor empenhado sem pessoal, de janeiro até o último mês encerrado.",
        "Em vários anos, a maior parte foi empenhada em dezembro, o que não aparece antes de o ano fechar. Aluguel de aeronaves e "
        "veículos é custeio, não investimento.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "gasto_ti", "Tecnologia da informação no gasto", "Quanto se gasta com tecnologia?",
        "Orçamento",
        "Valor pago, com restos a pagar, em serviços de tecnologia da informação e comunicação ÷ valor pago sem pessoal, de janeiro "
        "até o último mês encerrado.",
        "Só o elemento de despesa de serviços de TI: computadores e outros equipamentos ficam fora. Cair pode ser efeito do "
        "crescimento das outras despesas.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "execucao_supes", "Gasto executado pelas Superintendências", "Quanto do gasto passa pelos estados?",
        "Orçamento",
        "Valor pago, com restos a pagar, pelas unidades gestoras das Superintendências ÷ valor pago sem pessoal, de janeiro até o "
        "último mês encerrado.",
        "Mede quem paga, não onde se gasta: contratos nacionais pagos pela Sede atendem os estados.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal", "cadastro"), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "custo_administrativo", "Custo administrativo por servidor efetivo", "Quanto custa manter a estrutura?",
        "Orçamento",
        "Valor pago, com restos a pagar, na ação Administração da unidade, corrigido pelo IPCA ÷ servidores efetivos em junho, de "
        "janeiro até o último mês encerrado.",
        "A estrutura também atende brigadistas, terceirizados e estagiários, que não entram no divisor.",
        "Portal da Transparência (SIAFI e SIAPE)", ("orcamento_mensal", "orcamento", "pessoas"), NEUTRO, prefixo="R$", sufixo=" mil",
        casas=1),
    Indicador(
        "receita_prevista", "Receita realizada sobre a prevista", "A arrecadação chegou ao que se previa?",
        "Arrecadação",
        "Receita que fica no Ibama, de janeiro até o último mês encerrado ÷ receita prevista para o ano inteiro.",
        "O divisor é a previsão do ano todo: antes de dezembro, o percentual ainda vai subir. A previsão mudou muito de um ano para o "
        "outro (dobrou em 2020), e grandes multas pagas de uma vez elevam a receita.",
        "Portal da Transparência", ("receitas",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "tcfa", "TCFA arrecadada", "A taxa de controle ambiental arrecada mais?",
        "Arrecadação",
        "Taxa de Controle e Fiscalização Ambiental arrecadada, com a parte que vai para a União, corrigida pelo IPCA, de janeiro até o "
        "último mês encerrado.",
        "O mês é o do lançamento, que pode atrasar em relação ao pagamento. Em julho de 2021 foram "
        "lançados R$ 303 milhões de uma vez, o que eleva a média.",
        "Portal da Transparência", ("receitas",), MAIOR, prefixo="R$", sufixo=" mi"),
    Indicador(
        "arrecadacao_gasto", "Arrecadação própria sobre o gasto", "O que o Ibama arrecada cobriria o que ele gasta?",
        "Arrecadação",
        "Receita que fica no Ibama ÷ valor pago sem pessoal, com restos a pagar, de janeiro até o último mês encerrado.",
        "É uma comparação de tamanho: a receita não volta automaticamente para o Ibama gastar. Com pessoal na conta, a receita cobriria "
        "bem menos.",
        "Portal da Transparência", ("receitas", "orcamento_mensal"), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "efetivos", "Servidores efetivos", "O quadro está crescendo?",
        "Pessoas",
        "Servidores efetivos em exercício no Ibama em junho de cada ano.",
        "Junho serve para comparar os anos no mesmo mês. Não conta temporários, cedidos, requisitados nem comissionados sem vínculo.",
        "Portal da Transparência (SIAPE)", ("pessoas",), MAIOR, sufixo=" servidores"),
    Indicador(
        "efetivos_supes", "Efetivos nas Superintendências", "Quanto do quadro está nos estados?",
        "Pessoas",
        "Efetivos em unidades das Superintendências ÷ efetivos cuja unidade se consegue localizar, em junho de cada ano.",
        "A unidade sai do nome registrado no SIAPE; cerca de 5% dos servidores estão em unidades de nome ambíguo e ficam fora da conta.",
        "Portal da Transparência (SIAPE)", ("pessoas",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "efetivos_30_anos", "Efetivos com mais de 30 anos de serviço", "Quanto do quadro está perto de se aposentar?",
        "Pessoas",
        "Efetivos com mais de 30 anos desde o ingresso no serviço público ÷ efetivos, em junho de cada ano.",
        "Tempo de serviço não é direito à aposentadoria, que depende também da idade e da regra de cada um. Cai quando saem os mais "
        "antigos e quando entram concursados.",
        "Portal da Transparência (SIAPE)", ("pessoas",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "cedidos", "Efetivos cedidos a outros órgãos", "Quanto do quadro trabalha fora?",
        "Pessoas",
        "Servidores cedidos ou em exercício em outro órgão ÷ efetivos em exercício no Ibama mais os cedidos, em junho de cada ano.",
        "Não desconta os servidores de outros órgãos que trabalham no Ibama.",
        "Portal da Transparência (SIAPE)", ("pessoas",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "desconto_pregao", "Desconto nos pregões", "A disputa baixou o preço estimado?",
        "Compras",
        "Mediana do desconto (1 menos o valor homologado ÷ o estimado) dos pregões publicados de janeiro até o último mês "
        "encerrado.",
        "Série curta, desde 2023, e só com pregões já homologados. Item sem vencedor reduz o valor homologado e aumenta o "
        "desconto aparente.",
        "PNCP e Compras.gov.br", ("licitacoes",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "contratacao_direta", "Contratações diretas", "Quanto se compra sem licitação?",
        "Compras",
        "Dispensas e inexigibilidades ÷ contratações publicadas, em número, de janeiro até o último mês encerrado.",
        "Contratação direta é prevista em lei e comum em compras pequenas: conta contratações, não valor. Em 2026 entram dezenas de compras do Contrata+Brasil, "
        "todas diretas. Série curta, desde 2023.",
        "PNCP e Compras.gov.br", ("licitacoes",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "direta_valor", "Contratações diretas, em valor", "Quanto do dinheiro é contratado sem licitação?",
        "Compras",
        "Valor homologado em dispensas e inexigibilidades ÷ valor homologado em todas as contratações publicadas de janeiro até o "
        "último mês encerrado.",
        "Uma única licitação grande muda o percentual do ano. Só entra o que já tem valor homologado. Série desde 2023.",
        "PNCP e Compras.gov.br", ("licitacoes",), NEUTRO, sufixo="%", casas=1),
    Indicador(
        "pca_fim_de_ano", "Compras planejadas para o fim do ano", "O plano se concentra no último trimestre?",
        "Compras",
        "Itens do plano de contratações anual previstos para outubro a dezembro ÷ itens do plano com data prevista, "
        "só de planos de anos já encerrados.",
        "Conta itens, não valor. Mostra o que se planejou, não o que se contratou. Série desde 2023.",
        "PNCP (plano de contratações anual)", ("pca",), MENOR, sufixo="%", casas=1),
    Indicador(
        "passagem_antecedencia", "Passagens compradas até 10 dias antes", "As viagens são planejadas a tempo?",
        "Viagens",
        "Viagens com a 1ª passagem emitida até 10 dias antes da partida ÷ viagens com passagem, de janeiro até o último mês "
        "com dados completos no Portal.",
        "Fiscalização e emergência não têm como planejar toda viagem. Série desde 2020; a pandemia afeta 2020 e 2021.",
        "Portal da Transparência (SCDP)", ("viagens",), MENOR, sufixo="%", casas=1),
    Indicador(
        "viagens_urgentes", "Viagens marcadas como urgentes", "Quantas viagens saem fora do prazo normal?",
        "Viagens",
        "Viagens registradas como urgentes ÷ viagens com essa informação, de janeiro até o último mês com dados "
        "completos no Portal.",
        "Fiscalização, incêndio e emergência são urgentes por natureza. Série desde 2020; antes, a origem não informa.",
        "Portal da Transparência (SCDP)", ("viagens",), MENOR, sufixo="%", casas=1),
    Indicador(
        "custo_viagem", "Custo médio por viagem", "Viajar ficou mais caro?",
        "Viagens",
        "Valor total das viagens (diárias, passagens e outros) ÷ número de viagens, corrigido pelo IPCA, de janeiro até o último "
        "mês com dados completos no Portal.",
        "Depende da duração e do destino: viagem mais longa custa mais sem ser desperdício. Inclui as poucas viagens não "
        "realizadas (menos de 5% em todos os anos).",
        "Portal da Transparência (SCDP)", ("viagens", "orcamento"), NEUTRO, prefixo="R$"),
    Indicador(
        "lai_prazo", "Pedidos de informação respondidos no prazo", "O cidadão recebe a resposta no prazo da lei?",
        "Transparência",
        "Pedidos respondidos dentro do prazo, já com a prorrogação ÷ pedidos respondidos, pelos registrados de janeiro até o "
        "último mês com o prazo de resposta (30 dias) já vencido.",
        "Mede o prazo, não a qualidade da resposta. Pedido ainda sem resposta fica fora da conta.",
        "CGU, Fala.BR", ("lai",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "lai_dias", "Tempo de resposta aos pedidos de informação", "Quantos dias leva a resposta?",
        "Transparência",
        "Média de dias entre o registro e a resposta, pelos pedidos respondidos, registrados de janeiro até o último mês com o "
        "prazo de resposta (30 dias) já vencido.",
        "Pedido ainda sem resposta fica fora da conta, o que pode baixar um pouco a média do ano corrente.",
        "CGU, Fala.BR", ("lai",), MENOR, sufixo=" dias", casas=1),
    Indicador(
        "lai_concedido", "Pedidos com acesso concedido", "O cidadão recebe o que pediu?",
        "Transparência",
        "Pedidos com acesso concedido por inteiro ÷ pedidos com acesso concedido, parcial, negado ou de informação inexistente, pelos "
        "registrados de janeiro até o último mês com o prazo de resposta (30 dias) já vencido.",
        "Há negativas previstas em lei (sigilo, dado pessoal). Ficam fora pedidos repetidos, os que não são da LAI e os de outro "
        "órgão.",
        "CGU, Fala.BR", ("lai",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "lai_prorrogado", "Pedidos com prazo prorrogado", "Quantas respostas precisam de mais prazo?",
        "Transparência",
        "Pedidos com prazo prorrogado ÷ todos os pedidos, pelos registrados de janeiro até o último mês com o prazo de resposta "
        "(30 dias) já vencido.",
        "A lei permite prorrogar por 10 dias, com justificativa.",
        "CGU, Fala.BR", ("lai",), MENOR, sufixo="%", casas=1),
]

FONTES_SEM_INDICADOR = {
    "contratos": "Só o retrato dos contratos vigentes; a série mensal começou em 12/2026.",
    "siorg": "Descreve a estrutura; não mede desempenho.",
    "sinaflor": "Quase tudo é emitido por estados e municípios: não mede o Ibama.",
    "embargos": "A base pública parece perder os embargos encerrados (em análise).",
}
