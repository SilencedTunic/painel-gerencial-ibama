"""Registro único dos indicadores institucionais.

Para criar um indicador: uma entrada em INDICADORES e uma função de mesmo nome em calcular.py. As páginas do painel leem
as tabelas geradas daqui, então o indicador novo aparece sem republicar o relatório.

Fonte nova em atualizar.FONTES tem de estar em algum indicador (campo `fontes`) ou em FONTES_SEM_INDICADOR, com o motivo:
um teste cobra (tests/test_indicadores.py).

Decisões de Adriano (25/12/2026): só tendência histórica, sem meta, nota ou semáforo; UF como contexto, sem ranking.
Dimensões: as seis do Guia Referencial para Medição de Desempenho da administração pública (2009).
"""

from __future__ import annotations

from dataclasses import dataclass

DIMENSOES = {   # dimensão -> pergunta que ela responde, na ordem de leitura
    "Efetividade": "A situação ambiental melhorou?",
    "Eficácia": "O Ibama entregou o que cabe a ele?",
    "Eficiência": "Quanto se entrega com os recursos que há?",
    "Economicidade": "O que se compra sai por um bom preço?",
    "Excelência": "O serviço segue prazos e boas práticas?",
    "Execução": "O orçamento foi usado?",
}
MENOR, MAIOR, NEUTRO = "Quanto menor, melhor", "Quanto maior, melhor", "Sem sentido único"
CONSOLIDADO, EXPERIMENTAL = "Consolidado", "Experimental"
MINIMO_ANOS, JANELA = 3, 5   # comparação com a média dos até 5 anos anteriores, com pelo menos 3


@dataclass(frozen=True)
class Indicador:
    id: str
    nome: str
    pergunta: str
    dimensao: str
    tema: str
    formula: str
    limites: str
    fonte: str                 # como o leitor vê
    fontes: tuple[str, ...]    # chaves de atualizar.FONTES
    sentido: str
    sufixo: str = ""           # "%" faz a variação sair em pontos percentuais
    prefixo: str = ""          # sem espaço no fim: o modelo do Power BI corta
    casas: int = 0
    por_uf: bool = False
    maturidade: str = CONSOLIDADO


INDICADORES = [
    Indicador(
        "desmatamento_prodes", "Desmatamento mapeado (PRODES)", "O desmatamento do ano ficou abaixo do histórico?",
        "Efetividade", "Monitoramento ambiental",
        "Soma da área desmatada mapeada nos seis biomas em cada ano PRODES (agosto a julho).",
        "O desmatamento depende de muitos atores: o indicador mostra a situação, não o efeito isolado do Ibama. É a soma dos "
        "polígonos mapeados, não a taxa oficial do INPE. Só entram anos com os seis biomas.",
        "INPE, PRODES", ("prodes",), MENOR, sufixo=" km²", por_uf=True),
    Indicador(
        "alertas_deter", "Alertas de desmatamento (DETER)", "Os alertas do ano estão abaixo do histórico?",
        "Efetividade", "Monitoramento ambiental",
        "Soma da área dos alertas de corte raso e mineração, de janeiro até o último mês encerrado.",
        "Alerta não é medição: serve para orientar a fiscalização. Só a Amazônia Legal e o Cerrado. Nuvens escondem parte do "
        "desmatamento, que aparece meses depois.",
        "INPE, DETER", ("deter",), MENOR, sufixo=" km²", por_uf=True),
    Indicador(
        "focos_calor", "Focos de calor", "O fogo do ano ficou abaixo do histórico?",
        "Efetividade", "Prevenção e combate a incêndios",
        "Focos detectados pelo satélite de referência do INPE, de janeiro até o último mês encerrado.",
        "O fogo depende muito do clima (secas e El Niño). Foco não é área queimada, e um incêndio grande gera muitos focos.",
        "INPE, Programa Queimadas", ("focos",), MENOR, sufixo=" focos", por_uf=True),
    Indicador(
        "autos_flora_area", "Autos de Flora por 100 km² desmatados", "A autuação acompanha o desmatamento?",
        "Eficácia", "Fiscalização ambiental",
        "Autos de infração de Flora não cancelados ÷ área desmatada mapeada pelo PRODES × 100, no ano PRODES (agosto a julho).",
        "Autos de Flora não são só de desmatamento (há madeira e transporte), e o auto pode sair depois da derrubada. Mais autos "
        "por área não quer dizer, sozinho, fiscalização melhor. Por UF, só onde houve 100 km² ou mais de desmatamento.",
        "PAMGIA/Ibama e INPE", ("autos", "prodes"), NEUTRO, sufixo=" autos", casas=1, por_uf=True),
    Indicador(
        "embargo_flora", "Autos de Flora com embargo", "A multa vem junto com o embargo da área?",
        "Eficácia", "Fiscalização ambiental",
        "Autos de Flora não cancelados que citam um termo de embargo ÷ total de autos de Flora não cancelados.",
        "Nem todo auto de Flora admite embargo (transporte de madeira, por exemplo). Mede os autos que citam o termo, não a área "
        "embargada.",
        "PAMGIA/Ibama", ("autos",), NEUTRO, sufixo="%", casas=1, por_uf=True),
    Indicador(
        "brigada_julho", "Brigada em campo antes do pico da seca", "Em julho, a brigada já estava montada?",
        "Eficácia", "Prevenção e combate a incêndios",
        "Brigadistas ativos em julho ÷ maior número de brigadistas ativos num mês do ano.",
        "O mês certo varia com a região: a seca começa antes em parte do país. Conta brigadistas, não a cobertura do território.",
        "Portal da Transparência (SIAPE)", ("pessoas",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "multas_arrecadadas", "Arrecadado a cada R$ 100 em multas lavradas", "Quanto das multas vira arrecadação?",
        "Eficácia", "Cobrança de multas",
        "Multas arrecadadas nos últimos 5 anos ÷ multas lavradas nos mesmos 5 anos × 100, com cada ano corrigido pelo IPCA.",
        "O que se paga num ano vem quase todo de autos antigos, por isso a janela de 5 anos. Não é o percentual de multas pagas. "
        "Inclui a parte que vai para o Fundo Nacional do Meio Ambiente, onde também entram multas do ICMBio.",
        "Portal da Transparência e PAMGIA/Ibama", ("receitas", "autos"), MAIOR, prefixo="R$", casas=2),
    Indicador(
        "autos_servidor", "Autos de infração por servidor efetivo", "Quantos autos por servidor do quadro?",
        "Eficiência", "Fiscalização ambiental",
        "Autos não cancelados, de janeiro até o último mês encerrado ÷ servidores efetivos em junho do mesmo ano.",
        "Conta todos os efetivos do Ibama, não só os fiscais, e a fiscalização é só parte do trabalho deles.",
        "PAMGIA/Ibama e Portal da Transparência (SIAPE)", ("autos", "pessoas"), NEUTRO, sufixo=" autos", casas=2),
    Indicador(
        "autos_gasto", "Autos por R$ 1 milhão gasto em fiscalização", "O que o gasto em fiscalização rende em autos?",
        "Eficiência", "Fiscalização ambiental",
        "Autos não cancelados ÷ valor pago nas ações de fiscalização (214N, 21EK e 168N), com restos a pagar e corrigido pelo "
        "IPCA, de janeiro até o último mês encerrado.",
        "Leitura cautelosa: cerca de 70% do gasto da ação 214N é com passagens e locomoção, e o auto é só um dos resultados (há "
        "embargos, apreensões e operações em terra indígena). Cair não prova perda de eficiência.",
        "PAMGIA/Ibama e Portal da Transparência", ("autos", "orcamento_mensal", "orcamento"), NEUTRO, sufixo=" autos", casas=1,
        maturidade=EXPERIMENTAL),
    Indicador(
        "passagem_antecedencia", "Passagens compradas até 10 dias antes", "As viagens são planejadas a tempo?",
        "Economicidade", "Logística",
        "Viagens com a 1ª passagem emitida até 10 dias antes da partida ÷ viagens com passagem, de janeiro até o último mês "
        "encerrado.",
        "Fiscalização e emergência não têm como planejar toda viagem. Série desde 2020; a pandemia afeta 2020 e 2021.",
        "Portal da Transparência (SCDP)", ("viagens",), MENOR, sufixo="%", casas=1),
    Indicador(
        "custo_viagem", "Custo médio por viagem", "Viajar ficou mais caro?",
        "Economicidade", "Logística",
        "Valor total das viagens (diárias, passagens e outros) ÷ número de viagens, corrigido pelo IPCA, de janeiro até o último "
        "mês encerrado.",
        "Depende da duração e do destino: viagem mais longa custa mais sem ser desperdício. Inclui cerca de 6% de viagens não "
        "realizadas.",
        "Portal da Transparência (SCDP)", ("viagens", "orcamento"), NEUTRO, prefixo="R$"),
    Indicador(
        "desconto_pregao", "Desconto nos pregões", "A disputa baixou o preço estimado?",
        "Economicidade", "Compras e contratos",
        "Mediana do desconto (1 menos o valor homologado ÷ o estimado) dos pregões publicados de janeiro até o último mês "
        "encerrado.",
        "Série curta, desde 2023, e só com pregões já homologados. Item sem vencedor reduz o valor homologado e aumenta o "
        "desconto aparente.",
        "PNCP e Compras.gov.br", ("licitacoes",), MAIOR, sufixo="%", casas=1, maturidade=EXPERIMENTAL),
    Indicador(
        "lai_prazo", "Pedidos de informação respondidos no prazo", "O cidadão recebe a resposta no prazo da lei?",
        "Excelência", "Transparência",
        "Pedidos respondidos dentro do prazo, já com a prorrogação ÷ pedidos respondidos, pelos registrados de janeiro até o "
        "último mês encerrado.",
        "Mede o prazo, não a qualidade da resposta. Pedido ainda sem resposta fica fora da conta.",
        "CGU, Fala.BR", ("lai",), MAIOR, sufixo="%", casas=1),
    Indicador(
        "lai_dias", "Tempo de resposta aos pedidos de informação", "Quantos dias leva a resposta?",
        "Excelência", "Transparência",
        "Média de dias entre o registro e a resposta, pelos pedidos registrados de janeiro até o último mês encerrado.",
        "Pedidos recentes ainda sem resposta ficam fora, o que pode baixar um pouco a média do ano corrente.",
        "CGU, Fala.BR", ("lai",), MENOR, sufixo=" dias", casas=1),
    Indicador(
        "contratacao_direta", "Contratações diretas", "Quanto se compra sem licitação?",
        "Excelência", "Compras e contratos",
        "Dispensas e inexigibilidades ÷ contratações publicadas, em número, de janeiro até o último mês encerrado.",
        "Contratação direta é prevista em lei e comum em compras pequenas: conta contratações, não valor. Em 2026 entram dezenas de compras do Contrata+Brasil, "
        "todas diretas. Série curta, desde 2023.",
        "PNCP e Compras.gov.br", ("licitacoes",), NEUTRO, sufixo="%", casas=1, maturidade=EXPERIMENTAL),
    Indicador(
        "dotacao_empenhada", "Dotação empenhada", "O orçamento disponível foi comprometido?",
        "Execução", "Orçamento",
        "Valor empenhado de janeiro até o último mês encerrado ÷ dotação atualizada do ano, sem a reserva de contingência.",
        "A dotação dos anos anteriores é a do fim do ano, e a deste ano é a de hoje. Empenhar não é entregar.",
        "Portal da Transparência (SIAFI)", ("orcamento", "orcamento_mensal"), MAIOR, sufixo="%", casas=1),
    Indicador(
        "pago_empenhado", "Empenho pago no próprio ano", "O que foi empenhado virou pagamento?",
        "Execução", "Orçamento",
        "Valor pago ÷ valor empenhado, os dois de janeiro até o último mês encerrado, sem restos a pagar.",
        "Empenho feito no fim do ano só é pago no seguinte, como restos a pagar, e não entra aqui.",
        "Portal da Transparência (SIAFI)", ("orcamento_mensal",), MAIOR, sufixo="%", casas=1),
]

# (tema, o que falta medir, situação, por quê): a página existe para ninguém ler o painel como avaliação do Ibama inteiro
SEM_FONTE, EM_ANALISE, DESCRITIVO = "Sem fonte pública integrada", "Dado em análise", "Só retrato, sem indicador"
LACUNAS = [
    ("Licenciamento ambiental", "Prazo e volume das licenças federais", SEM_FONTE,
     "Não há base pública atualizada: a do SISLIC, no antigo portal de dados abertos do Ibama, parou em 2021."),
    ("Emergências ambientais", "Acidentes atendidos e tempo de resposta", SEM_FONTE,
     "A camada pública do Siema não recebe registros desde outubro de 2025."),
    ("Qualidade ambiental", "Agrotóxicos, substâncias químicas, emissões e resíduos", SEM_FONTE,
     "Ainda não há fonte integrada ao painel."),
    ("Biodiversidade e fauna", "Animais recebidos e destinados, comércio exterior de espécies", SEM_FONTE,
     "Ainda não há fonte integrada ao painel."),
    ("Cadastro Técnico Federal", "Regularidade dos inscritos e dos relatórios", SEM_FONTE,
     "É a próxima fonte da fila."),
    ("Fiscalização ambiental", "Área embargada sobre área desmatada", EM_ANALISE,
     "A base pública parece perder os embargos já encerrados: anos antigos ficam subestimados e a melhora seria falsa."),
    ("Fiscalização ambiental", "Autos cancelados", EM_ANALISE,
     "O cancelamento vem anos depois: os anos recentes pareceriam melhores só por serem recentes."),
    ("Cobrança de multas", "Percentual de autos pagos", EM_ANALISE,
     "Nenhum dado público liga o pagamento ao auto. O Ibama publica só o pago no próprio ano, no Relatório de Gestão."),
    ("Reparação do dano", "Área recuperada e conversão de multas", SEM_FONTE,
     "Ainda não há fonte integrada ao painel."),
    ("Contratos", "Desempenho dos contratos", DESCRITIVO,
     "A fonte só traz os contratos vigentes hoje. A série mensal do painel começou em dezembro de 2026."),
    ("Planejamento das compras", "Quanto do plano anual virou contratação", DESCRITIVO,
     "A fonte não liga o item do plano à contratação."),
]

FONTES_SEM_INDICADOR = {
    "cadastro": "Apoio: lista as unidades do Ibama.",
    "contratos": "Só o retrato dos contratos vigentes; a série mensal começou em 12/2026.",
    "pca": "A fonte não liga o item do plano à contratação.",
    "siorg": "Descreve a estrutura; não mede desempenho.",
    "sinaflor": "Quase tudo é emitido por estados e municípios: não mede o Ibama.",
    "embargos": "A base pública parece perder os embargos encerrados (em análise).",
}
