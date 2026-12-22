# CLAUDE.md · Painel Gerencial do Ibama

Fonte de verdade deste projeto. Visão do ecossistema: `../CLAUDE.md`.
Repositório público: `SilencedTunic/painel-gerencial-ibama`.

## O que é

Painel gerencial aberto a todo o Ibama (link público), só com dados públicos: orçamento, pessoas,
licitações, contratos, PCA, Diário Oficial, Siorg e viagens; numa 2ª fase, a atividade-fim (autos de
infração, embargos, multas, licenças, LAI).

**Regra central: a atualização diária é 100% Python + GitHub Actions, sem IA.** Agentes e skills servem
só para construir e manter, acionados por Adriano.

## Arquitetura

```
Fontes públicas → GitHub Actions (cron 08:00 UTC = 05:00 BRT, atualizar.py) → validação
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
| `coletores/cadastro.py` | UASGs (ativas e inativas) e CNPJs do Ibama |
| `coletores/contratos.py` | contratos vigentes (todos os anos) + retrato mensal em `historico/` |
| `coletores/licitacoes.py` | contratações da Lei 14.133 desde 2023 |
| `coletores/pca.py` | PCA do ano corrente e dos dois seguintes |
| `sonda/sonda.py` | teste de acesso a todas as fontes (workflow "Sonda das fontes") |
| `tests/` | testes dos contornos, sem rede |

## Códigos do Ibama (confirmados nas fontes em 22/12/2026)

Siorg **1812** · órgão SIASG **20701** · UO **44201** · CNPJ raiz **03659166** (dezenas de filiais) ·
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

Outros: a API do PNCP responde 204 para "sem conteúdo" e 404 para "órgão sem unidades" (tratados como
vazio). Acentos chegam em UTF-8; "�" no terminal do Windows é só exibição.

## Dados pessoais (LGPD)

Painel público: fornecedor pessoa física sai com CPF mascarado (`***.456.789-**`) e nome substituído por
"Pessoa física". Pessoas e viagens (quando entrarem) só agregadas, sem nome nem CPF de servidor.

## Pendências

- Chave do Portal da Transparência: cadastrada como segredo, mas recusada ("Chave de API inválida") em 22/12/2026.
- DOU: a Leitura do Jornal não entrega mais `<script id="params">`; avaliar página nova ou INLABS.
- Próximas fontes: Siorg, viagens, pessoas, orçamento. Depois: Power BI (PBIP + tema pela skill `ibama-visual-identity`).
- Códigos do PCA sem tabela oficial confirmada (categoria, prioridade, status): publicados sem rótulo.

## Convenções

pt-BR, sem travessão, sem dado inventado. Documentos levam prefixo `AAAAMMDD_`; código não (módulo Python
não pode começar com número). Commits com o e-mail noreply do GitHub (repositório público).
