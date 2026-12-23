# Auditoria do Painel Gerencial do Ibama (3ª rodada, 23/12/2026)

Conferência de todas as páginas, gráficos, filtros e dados da versão publicada em 23/12/2026, feita antes de
republicar a 3ª versão.

## Como foi feita

1. Por script: os valores esperados de cada indicador foram recalculados em Python, direto dos CSVs do branch `dados`.
   Foram quatro cenários:
   - sem filtro;
   - UF = PA e ano = 2025;
   - tipo de unidade = Superintendência;
   - área = Dipro e mês = junho.
2. No Power BI Desktop, com os dados reais e as 10 fontes atualizadas, cada página foi aberta inteira, com rolagem e
   captura de tela. Os números foram comparados com os do script, e cada visual foi conferido quanto a:
   - texto cortado;
   - barra de rolagem;
   - "(Em branco)";
   - unidade de exibição.

## Números conferidos (painel igual ao script)

| Indicador | Sem filtro | UF = PA, 2025 |
|---|---|---|
| Empenhado no ano | R$ 2,45 bi | R$ 7,2 mi |
| Pago no ano | R$ 1,99 bi | R$ 5,5 mi |
| Pessoas em exercício | 5.743 | 355 |
| Brigadistas | 2.494 | 182 |
| Contratos vigentes | 608 | 19 |
| Vencem em 90 dias | 70 | 2 |
| Contratações no ano | 397 | 7 |
| Viagens no ano | 21.891 | 1.158 |
| Arrecadado no ano | R$ 627,7 mi (2026 até dez.) | R$ 905,2 mi (não depende de UF) |

## Defeitos encontrados e corrigidos

| Página | Defeito | Correção |
|---|---|---|
| Pessoas | "Quem tem função?" repetia 460 em todos os tipos de função: o filtro da medida sobrescrevia a categoria do gráfico | filtros das medidas em `KEEPFILTERS`, também em contratação direta, urgência, antecedência e grupos de receita |
| Pessoas | tipo de função "-11" | aparece como "Sem informação" |
| Todas | valores e nomes cortados ("R$ 627,7 ...", "Prazo de venc...", nomes de fornecedores e grupos de cargo) | área do número maior nos cartões, filtros do cabeçalho mais largos, gráficos de categoria longa em largura inteira |
| Todas | barras de rolagem internas (UF, área, cargos, unidades do Siorg) | página cresce na vertical; cada gráfico tem altura para todas as categorias |
| Todas | contagens em "Mil" ("5 Mil") | contagens sem unidade de exibição |
| Orçamento | subtítulo dizia que dezembro concentra o empenho | corrigido: o empenho se concentra no início de cada exercício |
| Orçamento | rótulos sobrepostos no pago por ano | uma série só, a preços de hoje |
| Contratos | ano "(Em branco)" em "Desde quando estão em vigor?" | ano vazio escondido |
| Contratos, Licitações, PCA | objeto com dezenas de linhas na tabela; colunas de valor cortadas | objeto resumido em cerca de 240 caracteres (texto inteiro segue no dado); larguras ajustadas |
| Visão geral | códigos internos das fontes ("orcamento_mensal") | nomes por extenso |
| Estrutura | mapa de árvore com siglas cortadas e cores fora da paleta | barras com as 48 unidades de 1º nível |
| Licitações (dado) | a coleta de 23/12 falhou: linhas mantidas de anos anteriores vinham sem a coluna nova `alerta_qualidade` | alerta recalculado nas linhas mantidas; a validação confere colunas em todas as linhas |
| Rótulos de barra | cinza sobre a barra navy, ilegível | rótulo com fundo branco |

## Limites que continuam (avisados nas notas das páginas)

- Área: diretorias (Dipro, Dilic etc.) não têm unidade gestora. Ao escolher uma delas, ficam vazias as páginas de
  orçamento, contratos, licitações, PCA e viagens.
- Arrecadação: tudo é lançado na unidade Matriz. A página não responde a UF e área. A série mensal começa em 2016,
  porque de 2013 a 2015 o Portal lança o ano inteiro em dezembro.
- Folha e ingressos por mês: não respondem a UF e área.
- Viagens: 3.739 viagens de unidades protegidas por sigilo aparecem como UF "(Em branco)".
- Pessoas: 9 pessoas sem UF no último mês (cedidas ou requisitadas).
- O filtro de ano mostra "(Em branco)" para registros com data fora do calendário (2013 a 2030), como vigências que
  terminam depois de 2030.

## Dados reais que podem parecer erro, mas não são

- O empenho de 2026 teve pico em fevereiro, não em janeiro.
- As emendas parlamentares de 2026 somam cerca de R$ 2 mi.
- A arrecadação de 2026 está 30,7% abaixo do mesmo período de 2025 (R$ 627,7 mi contra R$ 905,2 mi no ano inteiro de
  2025).
- 7 licitações e 91 contratos têm `alerta_qualidade`. Esses valores de licitações ficam fora das somas.
