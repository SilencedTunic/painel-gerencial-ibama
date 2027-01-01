# CLAUDE.md · Painel Gerencial do Ibama

Fonte de verdade deste projeto. Visão do ecossistema: `../CLAUDE.md`.
Repositório público: `SilencedTunic/painel-gerencial-ibama`.

## O que é

Painel gerencial aberto a todo o Ibama (link público), só com dados públicos. Três famílias de páginas:
**Gestão** (orçamento, arrecadação, pessoas, licitações, contratos, PCA, viagens, quem viaja, Siorg e LAI), **Atividade-fim**
(Sinaflor, focos de calor e brigadas, desmatamento e fiscalização: PRODES, DETER, autos de infração e embargos, e multas
lavradas x arrecadadas; na fila: CTF) e **Indicadores** (desempenho institucional, calculado a partir de todas as fontes). Levantamento das bases da
atividade-fim: `docs/20261223_levantamento_atividade_fim.md`.

**Regra central: a atualização diária é 100% Python + GitHub Actions, sem IA.** Agentes e skills servem
só para construir e manter, acionados por Adriano.

## Arquitetura

```
Fontes públicas → GitHub Actions (dez tentativas por dia, atualizar.py --pendentes) → validação → contrato → conferência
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
python atualizar.py --pendentes                         # só as fontes sem coleta boa hoje
python -m pytest -q tests                               # testes sem rede
```

No Actions: workflow "Atualizar dados" (diário ou manual, com opção de carga inicial, de pendentes e de fontes).
Agendamento (25/12/2026): o GitHub atrasa ou descarta agendamentos sem log (em 25/12 o primeiro disparo foi às 12:41). Por
isso são dez tentativas (02:07 a 17:49 BRT, minuto quebrado; as duas da madrugada entraram em 28/12/2026, porque o atraso
foi de 7 a 10 horas de 26 a 28/12 e os dados só ficavam prontos entre 11:50 e 15:39), cada uma só com as fontes sem coleta boa no dia; o e-mail de
falha de fonte sai só a partir das 15h BRT e nas execuções manuais; erro da conferência (código 2) avisa na hora, uma vez por dia. Conferir: `gh run list --event schedule`. O workflow se religa sozinho
no último passo (o GitHub desliga agendamentos após 60 dias sem atividade). O segundo disparador, pelo hub, foi retirado em
25/12/2026: basta uma das dez tentativas.
Teste local grava fora do OneDrive (ex.: scratchpad), nunca em `dados/` dentro da pasta sincronizada.

## Estrutura

| Caminho | Papel |
|---|---|
| `atualizar.py` | orquestrador; cada fonte isolada; grava `_status.csv` e `_meta.json`; sai 1 se alguma fonte não atualizou |
| `validacao.py` | mínimo de linhas, colunas, queda > 30% → recusa e mantém a versão anterior |
| `contrato.py` | o que o Power BI lê (`TABELAS` e `RELACOES` de `modelo.py`): arquivo, colunas, tipos e chaves das dimensões. Fora do contrato, não publica. Coluna que o relatório **publicado** ainda lê não pode sair do CSV antes de ele ser republicado |
| `conferencia.py` | a cada coleta: somas entre tabelas, meses faltando (erro) e saltos fora do histórico (aviso), escritos no `_status.csv`; `python conferencia.py <pasta>` |
| `indicadores/` | `catalogo.py` (registro único dos 36 indicadores, 9 da atividade-fim e 27 da gestão, e das fontes sem indicador) e `calcular.py` (uma função por indicador, com o mesmo nome do id); gravam `indicadores/valores.csv` e `catalogo.csv` |
| `coletores/comum.py` | HTTP com retry, `buscar_compras` (contorno da paginação), CSV atômico, máscara de CPF, códigos do Ibama |
| `coletores/cadastro.py` | UASGs (ativas e inativas, com área) e CNPJs do Ibama |
| `coletores/areas.py` | área (unidade de 1º nível do Siorg) de UASGs e de unidades do SIAPE, por regras (brigada → Dipro, UF ou estado no nome → Supes, nome, prefixo de palavras só se a área for única); correções manuais em `config/uorg_area.csv`; `e_brigada` reconhece as brigadas (BRIGADA, PREVFOGO e abreviações) e `config/brigada_uf.csv` dá UF e município a cada nome do SIAPE |
| `coletores/contratos.py` | contratos vigentes (todos os anos, inclusive os de prazo indeterminado, com fim em 2070 ou 2099) + retrato mensal em `historico/` e série única `historico/contratos_serie.csv` (por mês e UG; começa em 12/2026) |
| `coletores/licitacoes.py` | contratações da Lei 14.133 desde 2023; `alerta_qualidade` para valor estimado acima de R$ 10 bi ou de 100x o homologado (o painel deixa esses fora das somas); `plataforma` diz de onde veio (Compras.gov.br ou Contrata+Brasil) |
| `coletores/pca.py` | PCA desde 2023 pela publicação oficial no PNCP (CSV por CNPJ e ano), aceito só se quantidade e valor fecharem com o `consolidado`; colunas sem origem no PNCP saem vazias até o relatório novo ser publicado |
| `coletores/orcamento.py` | Portal da Transparência (órgão SIAFI 20701, UO 44201): série anual desde 2014 deflacionada pelo IPCA (BCB, série 433), dotação e execução por ação/grupo/elemento, retrato diário em `historico/orcamento_acompanhamento.csv` |
| `coletores/orcamento_mensal.py` | execução mensal desde 2014 pelo download `despesas-execucao` do Portal (sem chave), órgão subordinado 20701: empenhado, liquidado, pago e restos a pagar por mês, UG, ação, PO, grupo, elemento, modalidade e emenda; soma anual conferida com a série anual (aviso acima de 1%; nos anos completos bate exatamente); mês antigo recusado pelo Portal (HTTP 405) fica de fora e a execução diária tenta de novo até 6 por vez, com aviso dos que faltam |
| `coletores/siorg.py` | estrutura vigente do Ibama no Siorg (unidade 1812 e subordinadas, com nível, caminho e unidade de 1º nível), alterações detectadas entre retratos e contagem mensal |
| `coletores/viagens.py` | viagens a serviço (SCDP) pelo zip anual do Portal, órgão solicitante 20701; resumo por mês, unidade, urgência, âmbito, grupo de cargo e antecedência da passagem, e destinos, só agregados; e as tabelas da página Quem viaja: `viajantes.csv` (nome, cargo e função da viagem mais recente), `viajantes_mes.csv` (por pessoa, mês e unidade) e `viajantes_destinos.csv` (por pessoa e ano). Chave = código do nome com um resto de 12 bits do CPF parcial, só para separar homônimos, que saem numerados; sigilo numa linha única (`na_lista` = "Não"). A soma por pessoa tem de bater com o resumo (`conferencia.py`) |
| `coletores/pessoas.py` | força de trabalho e folha pelo zip mensal de servidores do Portal (órgão SIAPE **40701**); consolida por pessoa; só agregados; remuneração só nacional por categoria e grupo de cargo; `uf_unidade` (UF pelo nome da unidade: o SIAPE põe brigadas de RO e MS em DF) e área; série de brigadistas desde 01/2013 (`atividade_fim/brigadistas.csv`, por mês, unidade e mês de ingresso) e contratos por mês de início (`brigadistas_contratos.csv`), só contagens; os meses que faltam na série são recuperados até 4 por execução; `historico/efetivos_junho.csv` (em junho, desde 2013: efetivos, cedidos, nas Superintendências, com mais de 30 anos de serviço, e quantos têm local e tempo identificados) para os indicadores; `folha.csv` nunca publica grupo com menos de 5 pessoas |
| `coletores/receitas.py` | arrecadação (receitas próprias) pelo download `receitas` do Portal (sem chave), órgão 20701, desde 2013: previsto, lançado e realizado por mês do lançamento e detalhamento, com `grupo` (TCFA, multas ambientais, multas de legislação específica, bens perdidos, CFEM, serviços administrativos, outras) e `parcela` (principal, multas e juros, dívida ativa); tudo lançado na UG Matriz (sem UF nem área); de 2013 a 2015 o Portal lança o ano em dezembro; total anual conferido com a API (só com a chave); à parte, `arrecadacao_outros_orgaos.csv`: multas lançadas no FNMA (44204, inclui as do ICMBio) e TCFA na União (25000), nunca somadas sem avisar |
| `coletores/pamgia.py` | consultas agregadas ao PAMGIA (ArcGIS Server público do Ibama): agrupamento no servidor, divisão por ano e mês acima de 2.000 grupos, conferência da soma com a contagem da camada; base das fontes da atividade-fim |
| `coletores/sinaflor.py` | autorizações do Sinaflor pelo PAMGIA (camada `SINAFLORGEO/sinaflor_proj_externo_merge_a`): **Brasil inteiro** (exceção ao recorte, abaixo), por mês de início da validade, UF, órgão emissor, tipo, situação, bioma, TI e UC; `emissor_ibama` e área da Superintendência emissora; sem dado do detentor |
| `coletores/focos.py` | focos de calor do INPE (Programa Queimadas, sem chave) pelo **satélite de referência AQUA_M-T**, desde 2003, **Brasil inteiro**: anos fechados pelo zip anual de referência, ano corrente pelos arquivos mensais (todos os satélites) filtrados; por mês (GMT), UF e bioma; `arquivo` diz se o mês veio do anual ou do mensal (o anual substitui os mensais quando sai) |
| `coletores/terrabrasilis.py` | leitura só de atributos das camadas WFS do TerraBrasilis (INPE), com os contornos 19 a 22 abaixo |
| `coletores/deter.py` | alertas do DETER (Amazônia Legal desde 08/2016, Cerrado desde 05/2018), **Brasil inteiro**: por mês da imagem, bioma, UF e classe (rótulo em português e grupo "Desmatamento" = corte raso e mineração, como o INPE soma); alertas e km²; recoleta tudo a cada execução (cerca de 1 min) |
| `coletores/prodes.py` | desmatamento anual mapeado pelo PRODES nos seis biomas (6,9 milhões de polígonos), **Brasil inteiro**: por ano PRODES (ago a jul, `data_ref` 31/07), bioma e UF, só a classe desmatamento; a execução diária só pede a contagem de cada bioma (`feicoes_camada` na própria tabela) e baixa de novo apenas o bioma que mudou |
| `coletores/autos.py` | autos de infração pelo PAMGIA (`app_dadosabertos/adm_auto_infracao_p`), desde 2008: por mês, UF da infração, tipo, objeto (desmatamento, queimada), bioma, cancelado e se cita termo de embargo; autos e valor das multas aplicadas; sem dado do autuado; cerca de 3 min (mês a mês, por causa do limite de 2.000 grupos) |
| `coletores/embargos.py` | termos de embargo pelo PAMGIA (`01_Publicacoes_Bases/adm_embargos_ibama_a`), desde 2008: por mês, UF, bioma e objeto; termos, termos com área e área embargada (ha); sem dado do embargado |
| `coletores/lai.py` | pedidos de acesso à informação ao Ibama pelo download do Fala.BR (CGU, sem chave), desde 2012: por mês de registro, situação, decisão, assunto, prazo e faixa de tempo de resposta; sem solicitante e sem texto livre (motivo, detalhamento); `ano` = ano do arquivo da CGU |
| `powerbi/gerar_pbip.py` e `powerbi/gerador/` | geram o projeto Power BI (PBIP): modelo em estrela (`modelo.py`), tema (`tema.py`), blocos visuais (`visuais.py`), dezenove páginas em três famílias (`paginas.py`); contornos das UFs em `powerbi/recursos/brasil_uf.json` (malha do IBGE, com a sigla). Não editar os arquivos gerados à mão |
| `powerbi/validar.py` e `powerbi/validar_tmdl.ps1` | validação do PBIP (esquemas oficiais, campos, medidas, relações, DAX; TMDL pela biblioteca do Desktop); `validar.py <pasta>` valida uma cópia de teste |
| `powerbi/conferir.py` e `powerbi/dax.ps1` | recalcula cada número em Python e compara com o DAX do Desktop aberto, em nove cenários de filtro, mais os indicadores (também recalculados em pandas, sem `calcular.py`) e as séries de % liquidado e de gasto x DETER, ponto a ponto (2.839 valores em 25/12/2026). Página nova entra aqui: o PCA ficou de fora e foi onde o erro passou |
| `sonda/sonda.py` | teste de acesso a todas as fontes (workflow "Sonda das fontes") |
| `tests/` | testes dos contornos, sem rede |

## Power BI

`python powerbi/gerar_pbip.py --logo <assets/logo_ibama.png da skill ibama-visual-identity>` recria
`powerbi/PainelGerencialIbama.*`. Antes de abrir ou entregar: `python powerbi/validar.py` (esquemas oficiais em cache
em `powerbi/.esquemas/`, campos, medidas, relações e referências DAX) e `powerbi/validar_tmdl.ps1`.

- Modelo em estrela: dimensões Calendário (2000 a 2030, por causa do PRODES e dos focos), UF (com região), Bioma (biomas
  do IBGE, "Amazônia Legal" do PRODES e do DETER e "Sem informação"), Área (1º nível do Siorg + Sede, Não
  identificada e Unidade antiga) e Unidade (UASG/UG), todas no Power Query. Cada fato liga no Calendário pela sua data
  e na Unidade ou direto em UF e Área. Contratos: fim da vigência ativa, início inativa (`USERELATIONSHIP`).
- Medidas: data de referência por fato = mês mais recente dentro da seleção (`ALLSELECTED`); "no ano" vai de janeiro
  até ela; "ano anterior" é o mesmo período um ano antes. Variação em texto com seta e cor por medida (navy
  favorável, terra desfavorável, cinza neutro; verde nunca em texto pequeno, regra da skill).
- Relatório: coluna lateral fixa (logo, navegação, filtros sincronizados por `syncGroup`, botão de limpar),
  filtros da página no cabeçalho, indicadores com variação e minigráfico de 12 meses.
- Painel "Filtros" nativo oculto para o leitor (`outspacePane` visível = falso em `report.json`); no Desktop o autor
  continua vendo o painel no modo de edição. Legenda sem o título do campo.
- Séries no tempo (decisão de Adriano, 23/12/2026): onde há lançamento pontual (valor de licitações, gasto em fiscalização), o
  gráfico mostra a **soma de 12 meses móveis**; onde só há sazonalidade (viagens, LAI, Sinaflor, brigadistas, focos,
  DETER), a série mensal ganha a **média de 12 meses tracejada** (`tracejadas` em `Pagina.grafico`). As duas
  (`movel_12` em `modelo.py`) ficam em branco depois do mês de referência e nos 11 primeiros meses da série (janela
  incompleta). A arrecadação por grupo aparece em colunas por ano (decisão de Adriano, 23/12/2026: a área de 12 meses
  não agradou). Orçamento (decisão de Adriano, 25/12/2026): em vez da soma móvel de liquidado e pago, o **percentual do
  empenhado que já foi liquidado**, mês a mês e por ano, sem pessoal (a folha esconde o resto), até o último mês encerrado. Gráficos de percentual com `eixo_max=1`; colunas `valor_*` com formato R$.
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
- Famílias (decisão de Adriano, 23/12/2026): `NAVEGACAO` em `visuais.py` agrupa as páginas em Gestão (Navy) e
  Atividade-fim (Verde `#1DA838`); página nova entra no grupo certo e herda a cor. Verde só em preenchimento (faixa do
  cabeçalho, marcador na navegação, faixa dos indicadores, minigráfico e série única dos gráficos), nunca em texto;
  o nome da família vem escrito no cabeçalho e na navegação (teste `test_verde_nunca_em_texto`).
- Desmatamento e fiscalização (decisões de Adriano, 24/12/2026): uma página só, em blocos (`Pagina.secao`), com Flora em
  foco nos cruzamentos e um bloco com todos os autos por tipo. Cruzamentos no **ano PRODES** (agosto a julho, coluna
  `ano_prodes` do Calendário), de 2016 em diante (antes, há biomas sem PRODES em alguns anos). Séries comparadas em
  gráficos alinhados, nunca em eixo duplo. O filtro de bioma usa `bioma_grupo`, que junta Amazônia e Amazônia Legal.
  Variação de autos, multas e embargos em cor neutra. Coluna por ano (19 anos) precisa de meia largura e por UF, de
  largura inteira: menos que isso, o Power BI põe barra de rolagem dentro do gráfico.
- Filtros (25/12/2026): a página só mostra filtro que muda algo nela (listas por página em `visuais.py`). Visual que ignora um
  filtro visível diz isso no subtítulo ("não muda com UF"); `tests/test_filtros.py` falha se faltar o aviso.
- Limpar filtros (decisão de Adriano, 30/12/2026): "Limpar filtros desta página" em cada página limpa tudo que ela mostra
  (os laterais são comuns e saem também das outras); "Limpar todas as páginas", só na Visão geral. A ação nativa
  (`ClearAllSlicers`) só alcança a página aberta: por isso `espelhar_filtros` põe na Visão geral uma cópia de cada filtro
  próprio, no mesmo `syncGroup`, atrás do fundo da coluna lateral (nunca `isHidden`: a ação ignora filtro oculto, segundo
  relatos de usuários) e com `NoFilter` para tudo (`visualInteractions` no `page.json`). Filtro novo ganha espelho sozinho.
  Na Ficha, o botão da página volta ao primeiro indicador; o da Visão geral não mexe nele. Clique em gráfico não é desfeito.
- Clicar no Desktop por programa: abrir com `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333` e dirigir a
  página `reportView` com Playwright (`connect_over_cdp`); botão com Ctrl+clique.
- Comparações (25/12/2026): a variação só conta meses já encerrados (medidas "Fechado X"). Contagem vazia sai "sem registro".
- Mapas (24/12/2026): "Mapa de formas" nativo (`Pagina.mapa`), com os contornos embutidos no relatório, sem serviço externo
  (o do Bing está sendo desativado e o Azure Maps depende da TI). Não escreve valores sobre as UFs: vai sempre com barras ou
  quadro por UF. Nas páginas de gestão, só Superintendências (a Sede, no DF, apagaria o resto). As 27 UFs em barras horizontais
  precisam de cerca de 680 px (`H_MAPA`). Funcionam no "Publicar na Web" (conferido no link público em 30/12/2026).
- Focos e brigadas (decisões de Adriano, 24/12/2026): os brigadistas ficam em Pessoas **e** na página de focos. "Contratados
  no ano" conta cada contrato uma vez, no ano de início; "em campo" são os ativos no mês, de qualquer ano (contratos de 6 a 7
  meses atravessam a virada). Focos e brigadistas em gráficos alinhados, nunca em eixo duplo. Páginas longas são bem-vindas.
- Multas (24/12/2026): página própria, só totais nacionais. A razão é a soma móvel de 5 anos, corrigida pelo IPCA; nunca chamar
  de "percentual de multas pagas" (não há dado público que ligue pagamento e auto). O quadro oficial vem de
  `config/multas_relatorio_gestao.csv` (manual, uma vez por ano): de cada Relatório de Gestão só entra o número do próprio
  exercício, porque os de anos anteriores são recontados a cada extração (2017: 1.786 pagos no RG 2018, 2.461 no RG 2019).
- Quem viaja (decisões de Adriano, 28/12/2026): nome, cargo e unidade de cada pessoa, porque o Portal já publica; totais por
  pessoa e destinos por ano, **sem lista viagem a viagem nem datas** (segurança de quem fiscaliza). A tabela por pessoa abre em ordem alfabética. Pessoas, viagens e dias só
  das realizadas; o gasto inclui o das não realizadas. Unidade = a que mais pagou, não a de lotação. Conta por pessoa dentro
  de laço DAX lê as datas do ano fora dele (`ALLSELECTED` muda de sentido lá dentro).
- Barra ou coluna de uma medida só: a cor precisa também de uma entrada de `dataPoint` sem seletor (com seletor, sai navy).
- Conferência no Desktop sem clique: abrir a cópia de teste, atualizar pela porta local do `msmdsrv` (AdomdClient, comando
  TMSL `refresh`) e testar as medidas em DAX pela mesma conexão.
- O painel não cita o GitHub nem o repositório em nenhuma página (decisão de Adriano, 24/12/2026; teste
  `test_paginas_nao_citam_o_repositorio`).
- Caixas de texto com folga sobre a altura da fonte (cabeçalho: 7 pt em 20 px, 18 pt em 44 px): quando o texto
  encosta na borda, o Power BI mostra uma barrinha de rolagem no canto (vista por Adriano em todos os títulos,
  23/12/2026).
- Formas e botões: cor, texto e contorno vão no estado `"selector": {"id": "default"}`, mas o `show` fica numa entrada
  sem seletor (senão o Desktop desliga o texto do botão). Texto de medida alinhado à esquerda = título dinâmico de uma
  forma invisível (o cartão clássico só centraliza).

### Publicação (regras da TI, 30/12/2026)

O painel está no workspace `PRESIDENCIA_GABIN` (Adriano é Contribuidor) e publicado na web pela TI; o link é aberto e está em
`../LINKS.md` e no card do hub. O "Meu workspace" de Adriano ficou com uma cópia antiga: não publicar mais lá.

Passo a passo: skill `publicar-painel` (`.claude/skills/`). Claude gera, valida, audita (agente `auditor-do-painel`), confere no Desktop
e no ar; Adriano salva o .pbix com o nome exato e publica. Sem a pergunta de substituir, parar.

- O .pbix publicado fica em `powerbi/` (escolha de Adriano, 30/12/2026): o .gitignore cobre `*.pbix` e o gerador não mexe nele.
- O nome da TI fica só no .pbix: no projeto, levaria o caminho mais longo a 246 caracteres (o limite do Windows é 260).
- Atualização no Service às 11h e às 16h (Brasília); mudar o horário é com a TI. O texto de "Sobre os dados" cita os dois.
- CSV novo lido pelo modelo = fonte nova: configurar a credencial dela no modelo semântico, no Service, senão a atualização falha.
- O repositório tem de continuar **público e com este nome**: o painel no ar lê dele.
- Tudo o que está no modelo é visível a qualquer pessoa na internet, mesmo que nenhuma página mostre.

## Indicadores institucionais (decisões de Adriano, 25/12/2026)

- Duas páginas: atividade-fim (por dimensão) e gestão (por assunto, `GRUPOS` em `catalogo.py`). Publicam-se todos, com cor também
  quando desfavoráveis. Nada se chama "experimental", nem o painel; os limites ficam na Ficha. O que ainda não se mede não tem
  página: a lista está na ficha do tema, na Central.
- Viagens e LAI só contam o mês com carência depois do fim dele (`CARENCIA`, 01/01/2027): 20 dias até a data da base do Portal nas
  viagens; 30 dias, o prazo da lei com a prorrogação, na LAI. Pedido sem resposta não entra no tempo médio. PCA: só planos de anos
  já encerrados.
- Gasto em fiscalização x DETER: gráficos alinhados, eixos do zero, **sem coeficiente de correlação** e com a nota de que uma
  coisa não prova a outra. A frase do bloco cita um fato da série (desde 2023): conferir se continua verdadeira.
- Só tendência histórica: cada indicador contra a média dos até 5 anos anteriores (mínimo de 3), no mesmo período do ano, até o
  último mês encerrado. Sem meta, sem semáforo, sem nota. UF só como contexto, em ordem alfabética, **sem ranking**.
- Contribuição, não atribuição: desmatamento e fogo dependem de muitos atores; o texto da página diz isso.
- Cor só quando o sentido é inequívoco.
- **Indicador novo**: entrada em `INDICADORES` (`catalogo.py`) e função de mesmo id em `calcular.py`, com numerador e
  denominador separados. Aparece no Power BI sem republicar. Um teste falha se uma fonte não tiver indicador nem justificativa
  em `FONTES_SEM_INDICADOR`. Pequenos quadros aceitam até 6 linhas de 3: por isso a gestão vai em três blocos (`evolucao`).
- Fiscalização = ações 214N, 21EK e 168N (a 21BS fica fora: repasses a estados).
- Recalcular no ar: disparar o workflow com uma fonte leve (`-f fontes=prodes`); `indicadores` não é fonte, roda ao fim de qualquer coleta.
- Tabela retirada de propósito entra em `RETIRADAS` (`contrato.py`): sem isso, o contrato bloqueia a publicação.
- Modelo com compatibilidade 1601, por causa do formato dinâmico (`formatStringDefinition`).

## Recorte: só o Ibama (Sede e Superintendências)

Regra de Adriano: todos os dados são cortados para o Ibama, e só ele. A âncora é a **raiz do CNPJ
03659166**, que identifica a pessoa jurídica do Ibama. Órgãos SIASG, UASGs e CNPJs de filial são
descobertos a partir dela a cada execução, porque as Superintendências têm UASGs próprias e algumas
estão migrando para órgão SIASG próprio. Unidades antigas que hoje são do ICMBio aparecem só como
UASGs inativas (tipo "Unidade de conservação (antiga, hoje no ICMBio)").

Autos e embargos são só os do Ibama; a UF é a da infração e eles não respondem ao filtro de área.

**Exceções: Sinaflor, focos de calor, DETER e PRODES** (decisões de Adriano, 23/12/2026). Focos e desmatamento são
contexto do país inteiro, não ação do Ibama, e não respondem ao filtro de área. Sinaflor: O sistema é coordenado pelo Ibama, mas das 88 mil
autorizações só cerca de 300 são de Superintendências do Ibama; a tabela traz o Brasil inteiro e marca
`emissor_ibama`. O filtro de UF segue o empreendimento; o de área só alcança as autorizações do Ibama.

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
| 16 | Portal de dados abertos do Ibama (CKAN) desativado | dadosabertos.ibama.gov.br redireciona para o dados.gov.br; links antigos de autos, embargos e SISLIC respondem 403 (23/12/2026) | bases da atividade-fim vêm do PAMGIA (`coletores/pamgia.py`) |
| 17 | PAMGIA (ArcGIS) recusa o User-Agent padrão do Python e devolve erro como HTTP 200 | 403 com `Python-urllib`; `{"error": ...}` com status 200 | sessão de `comum.py` com User-Agent próprio; `pamgia.consultar` transforma `error` em ErroFonte |
| 18 | PAMGIA corta toda resposta em 2.000 linhas | `maxRecordCount` 2000; `exceededTransferLimit` | agrupamento no servidor por ano (mês a mês se passar) e soma conferida com `returnCountOnly` (`DivisaoIncompleta`) |
| 19 | TerraBrasilis: WFS 2.0.0 com `propertyName` quebra no PRODES de Caatinga, Mata Atlântica e Pantanal | `ArrayIndexOutOfBoundsException: Can handle 5 attributes only` (23/12/2026) | PRODES pelo WFS 1.0.0; contagem (`resultType=hits`) pelo 2.0.0 |
| 20 | TerraBrasilis: PRODES devolve no máximo 50 mil linhas, corta sem aviso e o deslocamento fica lento no fim da camada | Amazônia: 50.074 feições com fid de 0 a 50 mil, resposta com 50.000; página no fim do Cerrado em 28 s | blocos por faixa de `fid` (CQL_FILTER, 3 s), cada um com a contagem conferida antes e dividido ao meio se passar do limite; soma conferida com o `numberMatched` |
| 21 | TerraBrasilis: DETER com FID repetido (histórico e atual com o mesmo gid) | 474.926 linhas, 171.147 FIDs distintos | camada inteira num pedido só (o DETER não tem o limite de 50 mil); número de linhas conferido com o `numberMatched` |
| 22 | TerraBrasilis: PRODES do Pampa ignora `propertyName` e manda a geometria; erro como XML ou "Falha interna" com HTTP 200 | 23/12/2026 | colunas separadas na leitura; resposta sem cabeçalho `FID` vira nova tentativa e depois ErroFonte |
| 23 | PAMGIA, autos e embargos: sequencial não identifica o registro | `seq_auto_infracao` nulo em 7.372 autos distintos e `seq_tad` zero em centenas de termos distintos (24/12/2026); 45 autos de 2025 e 373 de 2018 dividem número e série com outro registro | contar linhas, nunca o sequencial; nada é removido. A descrição da camada avisa de autos repetidos desde 10/2019, mas 2018 e 2025 não tinham registro repetido |
| 24 | PAMGIA, embargos: `qtd_area_desmatada` implausível | 58 termos somam 10,8 dos 13,3 milhões de ha | campo não usado; só `qtd_area_embargada`, sempre com a cobertura (`termos_com_area`: 58% em 2018, 93% em 2025) |
| 25 | Portal da Transparência passa a responder 405 a todo download depois de rajadas simultâneas | três downloads de servidores ao mesmo tempo, 24/12/2026; voltou depois de cerca de 5 minutos sem pedidos | um download por vez; três falhas seguidas encerram a série de brigadistas, que continua na execução seguinte |
| 26 | SIAPE muda o nome das unidades de brigada | "BRIGADA PORTO VELHO-RO", "PREVFOGO-HUMAITA/AM", "PREFO-BRIG ..."; só com "BRIGADA", 1.848 dos 2.376 brigadistas de 10/2025 ficavam de fora | `areas.e_brigada`; UF errada na origem (Buriticupu/AP, Uiramutã/PA) corrigida em `config/brigada_uf.csv` |
| 27 | Módulo PGC do Compras.gov.br traz só parte do PCA e repete itens em dois CNPJs | 2025: 624 itens (R$ 219 mi) contra 2.062 (R$ 1,20 bi) no plano publicado; 93/2026 e 170/2026 nos CNPJs 0019-31 e 0021-56 (25/12/2026) | PCA pelo PNCP (`coletores/pca.py`) |
| 28 | CSV do PCA no PNCP traz aspas soltas (polegadas) | tratar aspas como delimitador perdia 120 dos 3.363 itens de 2024 | leitura com `QUOTE_NONE` |
| 29 | Contrato por prazo indeterminado vem com fim em 2070 ou 2099 | o limite antigo (2060) deixava 36 contratos fora | `VIGENCIA_MAXIMA` 2199 |
| 30 | API orcamento-despesa não desconta estornos de pessoal no ano corrente | 2026: empenhado de R$ 2,99 bi contra dotação de R$ 2,66 bi (ações 20TP e 09HB) | dessa API só se usa a dotação; empenhado vem da execução mensal. (com a trava do nº 32) |
| 32 | Portal republica mês antigo da execução com lançamentos em dobro | em 31/12/2026, março, abril e novembro de 2026: o empenhado de março foi de R$ 292 mi para R$ 821 mi, e o do ano passou da dotação (118,9%); a série anual traz o mesmo erro | mês encerrado que volta com valores em dobro ou mudança acima de 10% fica retido (`reter`, em `orcamento_mensal.py`): vale a versão anterior, com aviso no status e registro em `orcamento/meses_retidos.csv`; a corrigida entra sozinha. Versões boas de 30/12 em `config/execucao_meses_retidos.csv`. Mudança grande e verdadeira: conferir e pôr o mês em `REVISOES_ACEITAS` |
| 31 | API do Compras.gov.br não traz as compras feitas pelo Contrata+Brasil; a consulta do PNCP por período leva 30 s ou não responde e limita a taxa | 47 inexigibilidades e 4 dispensas de 2026 ausentes (25/12/2026) | busca, um a um, dos números que faltam na sequência do PNCP por CNPJ e ano (`complemento_pncp`); 404 e 410 = não existe; falha vira aviso e não derruba a fonte |
| 13 | PNCP instável | cadastro de órgãos respondeu 503 ao Actions e ficou fora do ar em 22/12/2026 | disjuntor por servidor (após esgotar tentativas, não chama mais nesta execução); cadastro segue com SIASG, UASGs e a lista de CNPJs da versão anterior |

Outros: a API do PNCP responde 204 para "sem conteúdo" e 404 para "órgão sem unidades" (tratados como
vazio). Acentos chegam em UTF-8; "�" no terminal do Windows é só exibição.

## Dados pessoais (LGPD)

Painel público: fornecedor pessoa física sai com CPF mascarado (`***.456.789-**`) e nome substituído por
"Pessoa física". Força de trabalho e folha só agregadas, sem nome. O CPF que a origem põe no fim da razão social de MEI é retirado (`nome_sem_cpf`, 01/01/2027). Exceção (Adriano, 28/12/2026): a página Quem viaja traz nome,
cargo e função, como o Portal da Transparência já publica; mantida em 30/12/2026, já com o link aberto a qualquer pessoa. Nunca saem: CPF (nem o parcial), motivo e justificativa de urgência
(texto livre), número e datas da viagem, nem o nome de quem a origem protege por sigilo.

## Pendências

- **Backlog** (levantado em 01/01/2027; grupo A feito no mesmo dia). O grupo B entra junto com o próximo pedido de Adriano para o painel.

  **A. Corrigir primeiro**: feito em 01/01/2027. O empenhado de 2026 (defeito nº 32) voltou a 97,6% da dotação, e o erro da conferência
  passou a avisar na hora. Quando a mensagem de `orcamento_mensal` no `_status.csv` deixar de citar meses retidos, o Portal corrigiu:
  apagar `config/execucao_meses_retidos.csv`. Resíduo: o retrato de 31/12 em `historico/orcamento_acompanhamento.csv` ficou com o
  total inflado (o painel não o usa).

  **B. Próxima versão do painel (uma publicação só)**

  3. Botão "Só ações discricionárias", **ligado ao abrir** (Adriano, 01/01/2027), no Orçamento e na Visão geral, sincronizado. Motivo:
     o orçamento com salários diz pouco.
     - Ações: 214M, 218R, 6925, 20WH, 214N, 214O, 2000, 21I5 e 168N. Em 2026, só custeio e investimento, sem pessoal. Na UO 44201:
       dotação de R$ 954,2 mi, empenhado de R$ 895,6 mi (93,9%), liquidado de R$ 723,9 mi e pago de R$ 691,2 mi.
     - Anos antigos: as nove mais as antecessoras, estas só nos anos em que existiram (decisão dele). Candidatas: 21EK (2023 e 2024),
       6307, 6074, 6329, 6037, 20WE e 21AB. Levar a lista final para ele aprovar antes de construir.
     - Lista em `config/acoes_discricionarias.csv`, com aviso na conferência para ação sem classificação (a LOA 2027 pode trazer códigos novos).
     - Modelo: tabela de recorte ("Ações discricionárias" e "Todas as despesas") ligada a Execução e a Orçamento por ação. `dotacao()`,
       em `modelo.py`, só reconhece filtro de ação e de grupo: tem de reconhecer o recorte.
     - Visual: escolha única (`Pagina.filtro(..., unico=...)`), para "Limpar filtros" voltar ao botão ligado, como na Ficha. Testar no
       Desktop. A página diz sempre qual recorte está na tela; rever "Sem pessoal, salvo se filtrado".
     - Falta decidir: os indicadores são pré-calculados e não respondem ao botão. Ou `dotacao_empenhada` adota o recorte, ou a página
       explica a diferença.
     - Pronto quando `conferir.py` bater nos dois recortes e `tests/test_filtros.py` passar.
  4. O filtro de ano mostra a opção "(Em branco)". Causa provável: 71 contratos vigentes terminam depois de 2030, último ano do
     Calendário. Testar um filtro no próprio visual, sem esticar o Calendário até 2099, e conferir as outras listas de filtro.
  5. Superintendências: **página nova neste relatório** (decisão de Adriano, 31/12/2026), com a visão global de todas as Supes e um
     filtro em que cada Superintendente vê o seu estado. Entra tudo o que a estrutura dos dados permite filtrar por UF; o que não
     permite sai com aviso na página. Pelas `RELACOES` de `modelo.py`, têm UF: execução, contratos, licitações, PCA, viagens (e quem
     viaja), pessoas, estrutura, Sinaflor, focos, brigadistas, DETER, PRODES, autos, embargos e parte dos indicadores. Não têm:
     orçamento anual e por ação (dotação), arrecadação (inclusive a de outros órgãos), folha, `Pessoas mensal` (ingressos), LAI,
     `Destinos` e alterações na estrutura (só área). Cuidados: no DF, separar a Sede da Superintendência; na atividade-fim, a UF é a
     do fato (infração, foco, empreendimento), não a da unidade. Sem ranking de UF, salvo decisão nova dele.
  6. Rótulo de dados nos gráficos onde couber: hoje 53 chamadas em `paginas.py` usam `rotulos=False`, muitas em séries mensais ou com
     várias linhas. Ver uma a uma no Desktop, para o rótulo não se sobrepor.
  7. Depois de republicar: tirar do CSV as colunas vazias do PCA (`SEM_ORIGEM`) e conferir no ar.

  **Achados da auditoria de 01/01/2027, a decidir** (ensaio do `auditor-do-painel`; contas refeitas)

  8. Dezembro incompleto conta como mês encerrado nos **cartões e gráficos das páginas**: "Fechado X" (`modelo.py`) olha a data da coleta, e
     não até onde a fonte chegou. Viagens de 2026: -2,1% no ano, com dezembro parcial (246 contra 1.675), mas +4,6% até novembro. Afeta
     também Quem viaja, Sinaflor e LAI (exige publicar). Nos indicadores de viagens e LAI, feito em 01/01/2027 (`CARENCIA`). Falta
     decidir o DETER: a base de 01/01 ia só até 25/12, e `alertas_deter` e `gasto_fiscalizacao_alerta` comparam esse dezembro com
     dezembros inteiros.
  9. e 10. `lai_dias` e `pca_fim_de_ano`: feitos em 01/01/2027.
  11. Textos que os dados desmentem (exige publicar): em Desmatamento, "Desde 2023, o gasto está no patamar mais alto da série e os alertas
      caem" (o gasto subiu em 2022, e em 2026 a área caiu, mas o número de alertas subiu 25%); "em 2008, quase metade dos autos não tem tipo" (é
      um terço); em Multas, autos que "diferem um pouco" da base (em 2019 e 2023, cerca de 15%); no Orçamento, dotação por ação "antes de
      2025" (há desde 2014).

  **C. Acompanhar**: a atualização das 16h até 06/01/2027 (dados prontos às 10:20 em 30/12, 10:30 em 31/12 e 11:09 em 01/01: até aqui,
  basta). O que depende da TI, de Adriano ou das áreas está na ficha do tema, na Central.

  **D. Fontes futuras**: CTF é a próxima; a lista do que ainda não se mede está na ficha.

  - Diretriz de Adriano para tudo (31/12/2026): "o painel como um todo deve ter uma visão sistêmica". Página nova conversa com as
    outras (mesmos filtros, medidas e definições) e liga gestão e atividade-fim, em vez de virar um painel isolado.
- Agentes (avaliação de 01/01/2027): bastam o `auditor-do-painel` e a skill `publicar-painel`. Coleta, DAX, design e indicadores já têm
  testes, contrato e validadores, e a rotina diária é sem IA: quem vigia todo dia é o alarme em Python, não um agente.
- Chave do Portal da Transparência: segredo `PORTAL_API_KEY`, aceita desde 22/12/2026. Só existe no Actions: o coletor de orçamento não roda localmente sem ela.
- Orçamento: `valExecutado` do endpoint orcamento-despesa sem definição oficial confirmada; o acompanhamento diário só ganha "mesma data do ano anterior" depois de um ano de retratos.
- DOU: fora do escopo por decisão de Adriano (22/12/2026). Se voltar: a Leitura do Jornal não entrega mais `<script id="params">`; caminho provável é o INLABS.
- Siorg: a API não expõe histórico nem cargos por unidade; as alterações só são detectadas a partir do 1º retrato publicado (22/12/2026). O endpoint `orgao-entidade/completa` ignora o filtro (devolve todos os órgãos).
- Viagens: as contagens incluem as de situação "Não realizada" (de 0,5% a 4,2%, conforme o ano), por decisão de Adriano (22/12/2026).
- Viagens: antecedência medida pela 1ª emissão de passagem ("Sem passagem" ou "Sem data de emissão"); em 2019 o Portal não marca urgência (todas "NÃO") nem data de emissão: publicado como "Sem informação"; o ano anterior só é recoletado até março (carga inicial: desde 2019).
- Área: aproximada (UASG pelo tipo e UF, sem separar diretorias da Sede; SIAPE por nome abreviado, cerca de 3% "Não identificada" em 11/2026). Cobertura no status de pessoas.
- Pessoas: abono de permanência e aposentados não estão no arquivo de servidores ativos (há downloads próprios de aposentados e pensionistas); "saídas" só por saldo entre meses (não se guarda id de servidor).
- Power BI: 2ª versão (modelo em estrela, nove páginas) aberta no Desktop com dados reais em 22/12/2026; números conferidos contra os CSVs. Publicado na web pela TI (aviso de 30/12/2026), e republicado por Adriano no mesmo dia com a versão de 30/12: mesmo link, 19 páginas sem erro e os dois botões de limpar filtros conferidos no ar; card ligado no hub. Acompanhar por 7 dias se a atualização das 16h pega a coleta do dia (em 28/12 ela só ficou pronta às 15:39); se não, pedir à TI uma terceira, às 19h.
- Execução mensal: os 6 meses recusados na carga inicial foram recuperados pela execução diária; série completa de 01/2014 a 12/2026 (23/12/2026).
- Filtro de área: orçamento, contratos, licitações, PCA e viagens só distinguem Sede e Superintendências (diretorias não têm unidade gestora); escolher uma diretoria deixa essas páginas vazias, como as notas das páginas avisam. Arrecadação, folha e ingressos não respondem a UF e área.
- Auditoria da 3ª rodada (23/12/2026): `docs/20261223_auditoria_painel.md`.
- PCA: sem comparação com o ano anterior no cartão (plano em montagem contra plano fechado enganaria). Ao republicar o relatório,
  as colunas vazias de `SEM_ORIGEM` podem sair do CSV.
- Atividade-fim: Emergências ambientais (Siema) adiadas por decisão de Adriano (23/12/2026): a camada pública
  `01_Publicacoes/emergencias_ambientais` não recebe registros desde 10/2025. Autos de infração e embargos
  (PAMGIA) implementados em 24/12/2026; próxima: CTF. Licenciamento federal sem fonte pública viva (SISLIC parado em 2021 no CKAN desativado).
- Sinaflor: a camada não tem data de emissão (usa início da validade); área de PMFS/POA é de manejo, não de supressão.
  Área implausível na origem (polígonos de milhões de ha, 23/12/2026) vai em `alerta_qualidade` e fica fora das somas de
  área (acima de 100 mil ha em supressão, uso alternativo ou floresta plantada; de 1 milhão de ha em manejo).
- Focos, DETER e PRODES (23/12/2026): o PRODES é a soma dos polígonos mapeados, não a taxa oficial (estimada pelo
  INPE com correção de nuvens); nos primeiros anos, os biomas além da Amazônia têm PRODES bienal. O DETER só cobre a
  Amazônia Legal e o Cerrado e é alerta, não medição. Focos só do satélite de referência (o mensal de todos os
  satélites tem até 120 MB; a execução diária baixa o mês corrente e o anterior). A Amazônia do PRODES e do DETER é a
  Amazônia Legal; a dos focos é o bioma (duas entradas na dimensão Bioma).
- Autos e embargos (24/12/2026): a camada de embargos parece perder os já encerrados (dos termos citados nos autos, estão
  nela 98% dos de 2026 e 77% dos de 2012; a confirmar com a área técnica): anos antigos subestimados. O bioma falta em
  38% dos embargos (os que não citam o auto): os cruzamentos usam UF. O objeto "desmatamento" falta em autos de 2016 a
  2019, por isso o critério é o tipo "Flora"; em 2008, quase metade dos autos não tem tipo.
- Brigadistas (24/12/2026): contratos medidos pelo maior número visto num retrato mensal, sem guardar identificador (2025:
  2.578, contra 2.583 na contagem exata); o último mês de início é parcial. A UF é a da unidade, não a de onde a brigada atuou.
  Unidade nova sem UF no nome aparece na observação do `_status.csv`: completar em `config/brigada_uf.csv`.
- Multas (decisão de Adriano, 25/12/2026: não consultar as áreas antes de lançar; o painel mostra os dois números e diz que a fonte não explica): Ibama e FNMA somam R$ 778 mi em 2024 e o Relatório de Gestão, R$ 860 mi; e se
  "multas de legislação específica" em dívida ativa são todas do Ibama. Taxa de pagamento por auto (UF, tipo, faixa de valor)
  depende de chave do dados.gov.br ou de extração agregada do Qlik da arrecadação, ambos com Adriano.
- LAI: o arquivo do Fala.BR é por ano de registro e é regerado todo dia; a execução diária recoleta o ano corrente e o
  anterior. "No prazo" compara a resposta com `PrazoAtendimento` (já com a prorrogação).

## Convenções

pt-BR, sem travessão, sem dado inventado. Documentos levam prefixo `AAAAMMDD_`; código não (módulo Python
não pode começar com número). Commits com o e-mail noreply do GitHub (repositório público).
