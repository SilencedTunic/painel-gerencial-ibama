# CLAUDE.md · Painel Gerencial do Ibama

Fonte de verdade deste projeto. Visão do ecossistema: `../CLAUDE.md`.
Repositório público: `SilencedTunic/painel-gerencial-ibama`.

## O que é

Painel gerencial aberto a todo o Ibama (link público), só com dados públicos: orçamento, pessoas,
licitações, contratos, PCA, Siorg e viagens; numa 2ª fase, a atividade-fim (autos de
infração, embargos, multas, licenças, LAI).

**Regra central: a atualização diária é 100% Python + GitHub Actions, sem IA.** Agentes e skills servem
só para construir e manter, acionados por Adriano.

## Arquitetura

```
Fontes públicas → GitHub Actions (cron 08:17 UTC = 05:17 BRT; minuto quebrado porque na hora cheia o GitHub descarta agendamentos, atualizar.py) → validação
   → CSVs no branch órfão `dados` (force-push, sem histórico)
   → Power BI Service lê por URL raw fixa (anônima, sem gateway) → "Publicar na Web" → card no hub
```

- `main`: só código. `dados`: só tabelas (nunca commitar CSV no `main`; `dados/` está no .gitignore).
- URL de leitura: `https://raw.githubusercontent.com/SilencedTunic/painel-gerencial-ibama/dados/<arquivo>`.
- No Power Query: uma consulta por arquivo, URL literal (URL dinâmica quebra a atualização agendada).

## Como rodar

```
pip install -r requirements.txt
python atualizar.py --dir-dados <pasta>                 # incremental, todas as fontes
python atualizar.py --fontes contratos pca              # só algumas
python atualizar.py --carga-inicial                     # histórico completo
python -m pytest -q tests                               # testes sem rede
```

No Actions: workflow "Atualizar dados" (diário ou manual, com opção de carga inicial e de fontes).
Teste local grava fora do OneDrive (ex.: scratchpad), nunca em `dados/` dentro da pasta sincronizada.

## Estrutura

| Caminho | Papel |
|---|---|
| `atualizar.py` | orquestrador; cada fonte isolada; grava `_status.csv` e `_meta.json`; sai 1 se alguma fonte não atualizou |
| `validacao.py` | mínimo de linhas, colunas, queda > 30% → recusa e mantém a versão anterior |
| `coletores/comum.py` | HTTP com retry, `buscar_compras` (contorno da paginação), CSV atômico, máscara de CPF, códigos do Ibama |
| `coletores/cadastro.py` | UASGs (ativas e inativas, com área) e CNPJs do Ibama |
| `coletores/areas.py` | área (unidade de 1º nível do Siorg) de UASGs e de unidades do SIAPE, por regras (brigada → Dipro, UF ou estado no nome → Supes, nome, prefixo de palavras só se a área for única); correções manuais em `config/uorg_area.csv` |
| `coletores/contratos.py` | contratos vigentes (todos os anos) + retrato mensal em `historico/` e série única `historico/contratos_serie.csv` (por mês e UG; começa em 12/2026) |
| `coletores/licitacoes.py` | contratações da Lei 14.133 desde 2023; `alerta_qualidade` para valor estimado acima de R$ 10 bi ou de 100x o homologado (o painel deixa esses fora das somas) |
| `coletores/pca.py` | PCA do ano corrente e dos dois seguintes |
| `coletores/orcamento.py` | Portal da Transparência (órgão SIAFI 20701, UO 44201): série anual desde 2014 deflacionada pelo IPCA (BCB, série 433), dotação e execução por ação/grupo/elemento, retrato diário em `historico/orcamento_acompanhamento.csv` |
| `coletores/orcamento_mensal.py` | execução mensal desde 2014 pelo download `despesas-execucao` do Portal (sem chave), órgão subordinado 20701: empenhado, liquidado, pago e restos a pagar por mês, UG, ação, PO, grupo, elemento, modalidade e emenda; soma anual conferida com a série anual (aviso acima de 1%; nos anos completos bate exatamente); mês antigo recusado pelo Portal (HTTP 405) fica de fora e a execução diária tenta de novo até 6 por vez, com aviso dos que faltam |
| `coletores/siorg.py` | estrutura vigente do Ibama no Siorg (unidade 1812 e subordinadas, com nível, caminho e unidade de 1º nível), alterações detectadas entre retratos e contagem mensal |
| `coletores/viagens.py` | viagens a serviço (SCDP) pelo zip anual do Portal, órgão solicitante 20701; só agregados (resumo por mês, unidade, urgência, âmbito, grupo de cargo e antecedência da passagem; destinos) |
| `coletores/pessoas.py` | força de trabalho e folha pelo zip mensal de servidores do Portal (órgão SIAPE **40701**); consolida por pessoa; só agregados; remuneração só nacional por categoria e grupo de cargo; `uf_unidade` (UF pelo nome da unidade: o SIAPE põe brigadas de RO e MS em DF) e área |
| `coletores/receitas.py` | arrecadação (receitas próprias) pelo download `receitas` do Portal (sem chave), órgão 20701, desde 2013: previsto, lançado e realizado por mês do lançamento e detalhamento, com `grupo` (TCFA, multas ambientais, multas de legislação específica, bens perdidos, CFEM, serviços administrativos, outras) e `parcela` (principal, multas e juros, dívida ativa); tudo lançado na UG Matriz (sem UF nem área); de 2013 a 2015 o Portal lança o ano em dezembro; total anual conferido com a API (só com a chave) |
| `powerbi/gerar_pbip.py` e `powerbi/gerador/` | geram o projeto Power BI (PBIP): modelo em estrela (`modelo.py`), tema (`tema.py`), blocos visuais (`visuais.py`), dez páginas (`paginas.py`). Não editar os arquivos gerados à mão |
| `powerbi/validar.py` e `powerbi/validar_tmdl.ps1` | validação do PBIP (esquemas oficiais, campos, medidas, relações, DAX; TMDL pela biblioteca do Desktop); `validar.py <pasta>` valida uma cópia de teste |
| `sonda/sonda.py` | teste de acesso a todas as fontes (workflow "Sonda das fontes") |
| `tests/` | testes dos contornos, sem rede |

## Power BI

`python powerbi/gerar_pbip.py --logo <assets/logo_ibama.png da skill ibama-visual-identity>` recria
`powerbi/PainelGerencialIbama.*`. Antes de abrir ou entregar: `python powerbi/validar.py` (esquemas oficiais em cache
em `powerbi/.esquemas/`, campos, medidas, relações e referências DAX) e `powerbi/validar_tmdl.ps1`.

- Modelo em estrela: dimensões Calendário (2013 a 2030), UF (com região), Área (1º nível do Siorg + Sede, Não
  identificada e Unidade antiga) e Unidade (UASG/UG), todas no Power Query. Cada fato liga no Calendário pela sua data
  e na Unidade ou direto em UF e Área. Contratos: fim da vigência ativa, início inativa (`USERELATIONSHIP`).
- Medidas: data de referência por fato = mês mais recente dentro da seleção (`ALLSELECTED`); "no ano" vai de janeiro
  até ela; "ano anterior" é o mesmo período um ano antes. Variação em texto com seta e cor por medida (navy
  favorável, terra desfavorável, cinza neutro; verde nunca em texto pequeno, regra da skill).
- Relatório: coluna lateral fixa (logo, navegação, filtros sincronizados por `syncGroup`, "Limpar filtros"),
  filtros da página no cabeçalho, indicadores com variação e minigráfico de 12 meses.
- Layout em fluxo (`Pagina.linha`/`fechar`): largura fixa de 1280, altura que cresce com o conteúdo e
  `displayOption` "FitToWidth" (o relatório rola na vertical). Regras contra texto cortado: barras com altura para todas
  as categorias (`altura_barras`), categoria longa em gráfico de largura inteira, contagem sem "Mil", faixas sem o
  prefixo de ordenação, objeto de contrato/licitação/PCA resumido em cerca de 240 caracteres (`resumo`), rótulo de
  barra com fundo branco. Filtro booleano de medida que um gráfico pode fatiar vai em `KEEPFILTERS` (`kf`).
- O Desktop salva sozinho por cima do PBIP quando atualiza; depois de abrir para conferir, restaurar com
  `git checkout -- powerbi/` (o gerador é a fonte). Ele grava compatibilidade 1600, arquivos de tabela com o nome da
  tabela e visualContainer 2.7.0: o gerador já usa esse padrão.
- Para conferir no Desktop sem mexer no repositório: `gerar_pbip.py --destino <scratchpad>`; se uma coluna ou arquivo
  novo ainda não está no branch `dados`, servir uma cópia local e gerar com `PAINEL_URL_DADOS=http://localhost:<porta>/`
  (a atualização do Desktop é tudo ou nada: um CSV ou coluna ausente bloqueia todas as consultas).
- Formas e botões: cor, texto e contorno vão no estado `"selector": {"id": "default"}`, mas o `show` fica numa entrada
  sem seletor (senão o Desktop desliga o texto do botão). Texto de medida alinhado à esquerda = título dinâmico de uma
  forma invisível (o cartão clássico só centraliza).

Publicação (Adriano): abrir o .pbip, Atualizar, credencial Anônima e privacidade Pública para
raw.githubusercontent.com, Publicar; no Service, atualização agendada às 08:00 e Arquivo > Inserir > Publicar na Web.

## Recorte: só o Ibama (Sede e Superintendências)

Regra de Adriano: todos os dados são cortados para o Ibama, e só ele. A âncora é a **raiz do CNPJ
03659166**, que identifica a pessoa jurídica do Ibama. Órgãos SIASG, UASGs e CNPJs de filial são
descobertos a partir dela a cada execução, porque as Superintendências têm UASGs próprias e algumas
estão migrando para órgão SIASG próprio. Unidades antigas que hoje são do ICMBio aparecem só como
UASGs inativas (tipo "Unidade de conservação (antiga, hoje no ICMBio)").

## Códigos do Ibama (confirmados nas fontes em 22/12/2026)

Siorg **1812** · órgão SIASG e SIAFI **20701** · órgão SIAPE **40701** · UO **44201** · CNPJ raiz **03659166** (dezenas de filiais) ·
CNPJ "órgão" no SIASG **03659166002156** · sede UASG **193099**.

## Defeitos conhecidos da API do Compras.gov.br e contornos

Achados ao testar com dados reais. Toda mudança nos coletores deve preservar estes contornos.

| # | Defeito | Evidência | Contorno |
|---|---|---|---|
| 1 | Paginação sem ordenação estável | contratos: página 2 repetiu 62 registros da página 1 e omitiu outros 62 (~8%) | `buscar_compras` nunca pagina se puder dividir: parte a consulta por faixa de datas (`dividir_por_data`) ou por UASG (`dividir_por_valores`) até caber em 500; sem divisor, pagina e exige únicos = total, senão falha |
| 2 | Registros 100% idênticos repetidos na base | 809 retornos, 802 únicos | remoção de duplicatas exatas (assinatura do JSON) |
| 3 | Identidade do órgão fragmentada | filtro por código de órgão ou pelo CNPJ da sede volta vazio nas contratações; o CNPJ 0021-56 publica PCA e licitações, mas não está no cadastro de órgãos do PNCP | descoberta de CNPJs juntando cadastro do PNCP + CNPJ do órgão no SIASG + CNPJs das UASGs; consulta todos, sem filtrar por unidade |
| 4 | Códigos de modalidade diferentes do PNCP | no módulo contratações, 06 = Dispensa (no PNCP, 6 = Pregão eletrônico) | usar a tabela do manual do Compras.gov.br v2.0, seção 10.1 |
| 5 | Contratos vigentes ligados a UASG inativa | 39 contratos ficavam sem UF | cadastro de UASGs inclui inativas |
| 6 | Nome da unidade trocado no contrato | `nomeOrgao` "SUPERINT RS" em contrato de SC | nome e UF da UG vêm do cadastro de UASGs |
| 7 | Dado muda depois da publicação | situação e valor homologado são atualizados meses depois | licitações recoletam sempre o ano corrente e o anterior |
| 8 | Resposta vazia indevida (200 sem itens, 204) em instabilidade | possível; não distinguível de "não há" numa chamada isolada | validação de queda total (> 30%) e trava por CNPJ: quem tinha 20+ contratações no ano e zera faz a fonte falhar |
| 9 | Valores e datas incoerentes | valor acumulado 13x o global; categoria "A definir" | coluna `alerta_qualidade`; o dado de origem não é alterado |
| 10 | Chave de negócio do PCA não é única | 344 itens, 285 combinações órgão/ano/UASG/artefato/item | chave = hash do registro bruto |
| 11 | Superintendências migrando para órgão SIASG próprio | MT virou órgão 91343 (CNPJ 0013-46) em 19/12/2025; RJ virou 59457 (CNPJ 0017-70) em 21/12/2026; nenhuma das duas aparecia no cadastro pelo órgão 20701 | cadastro descobre a cada execução todos os órgãos cujo CNPJ tem a raiz 03659166 e as UASGs de cada um; contratos consultam todos esses órgãos; aviso de "unidade fora do cadastro" no status |
| 12 | Limite de taxa sem aviso | HTTP 429 em rajadas, sem cabeçalho Retry-After | pausa de 0,5 s entre chamadas; no 429, espera de 15 s a 4 min, sem acionar o disjuntor |
| 14 | Falha interna devolvida como "400 Requisição Inválida" | "Erro ao efetuar a consulta" em consultas válidas de licitações e PCA no Actions; a mesma chamada passou em seguida | esse 400 específico é repetido com espera (5 s a 1 min); 400 de parâmetro de verdade falha na hora |
| 15 | Divisão por UASG pode não cobrir tudo | PCA 2025 do CNPJ 0019-31: 802 itens informados (624 distintos; 178 idênticos repetidos) | toda divisão confere se a soma das partes alcança o total da consulta original (`DivisaoIncompleta`); no PCA, tenta UASGs ativas e, se não fechar, todas |
| 13 | PNCP instável | cadastro de órgãos respondeu 503 ao Actions e ficou fora do ar em 22/12/2026 | disjuntor por servidor (após esgotar tentativas, não chama mais nesta execução); cadastro segue com SIASG, UASGs e a lista de CNPJs da versão anterior |

Outros: a API do PNCP responde 204 para "sem conteúdo" e 404 para "órgão sem unidades" (tratados como
vazio). Acentos chegam em UTF-8; "�" no terminal do Windows é só exibição.

## Dados pessoais (LGPD)

Painel público: fornecedor pessoa física sai com CPF mascarado (`***.456.789-**`) e nome substituído por
"Pessoa física". Pessoas e viagens só agregadas, sem nome nem CPF de servidor; motivo e justificativa de urgência (texto livre) não são publicados.

## Pendências

- Chave do Portal da Transparência: segredo `PORTAL_API_KEY`, aceita desde 22/12/2026. Só existe no Actions: o coletor de orçamento não roda localmente sem ela.
- Orçamento: `valExecutado` do endpoint orcamento-despesa sem definição oficial confirmada; o acompanhamento diário só ganha "mesma data do ano anterior" depois de um ano de retratos.
- DOU: fora do escopo por decisão de Adriano (22/12/2026). Se voltar: a Leitura do Jornal não entrega mais `<script id="params">`; caminho provável é o INLABS.
- Siorg: a API não expõe histórico nem cargos por unidade; as alterações só são detectadas a partir do 1º retrato publicado (22/12/2026). O endpoint `orgao-entidade/completa` ignora o filtro (devolve todos os órgãos).
- Viagens: as contagens incluem as de situação "Não realizada" (cerca de 6%), por decisão de Adriano (22/12/2026).
- Viagens: antecedência medida pela 1ª emissão de passagem ("Sem passagem" ou "Sem data de emissão"); em 2019 o Portal não marca urgência (todas "NÃO") nem data de emissão: publicado como "Sem informação"; o ano anterior só é recoletado até março (carga inicial: desde 2019).
- Área: aproximada (UASG pelo tipo e UF, sem separar diretorias da Sede; SIAPE por nome abreviado, cerca de 3% "Não identificada" em 11/2026). Cobertura no status de pessoas.
- Pessoas: abono de permanência e aposentados não estão no arquivo de servidores ativos (há downloads próprios de aposentados e pensionistas); "saídas" só por saldo entre meses (não se guarda id de servidor).
- Power BI: 2ª versão (modelo em estrela, nove páginas) aberta no Desktop com dados reais em 22/12/2026; números conferidos contra os CSVs (orçamento, pessoas, contratos, licitações, viagens). Publicada no "Meu workspace" de Adriano em 23/12/2026 e compartilhada por link com o Ibama; 3ª versão (dez páginas, com Arrecadação, layout em fluxo e auditoria) republicada por cima em 23/12/2026. "Publicar na Web" aguarda autorização da TI.
- Execução mensal: os 6 meses recusados na carga inicial foram recuperados pela execução diária; série completa de 01/2014 a 12/2026 (23/12/2026).
- Filtro de área: orçamento, contratos, licitações, PCA e viagens só distinguem Sede e Superintendências (diretorias não têm unidade gestora); escolher uma diretoria deixa essas páginas vazias, como as notas das páginas avisam. Arrecadação, folha e ingressos não respondem a UF e área.
- Auditoria da 3ª rodada (23/12/2026): `docs/20261223_auditoria_painel.md`.
- Códigos do PCA sem tabela oficial confirmada (categoria, prioridade, status): publicados sem rótulo.

## Convenções

pt-BR, sem travessão, sem dado inventado. Documentos levam prefixo `AAAAMMDD_`; código não (módulo Python
não pode começar com número). Commits com o e-mail noreply do GitHub (repositório público).
