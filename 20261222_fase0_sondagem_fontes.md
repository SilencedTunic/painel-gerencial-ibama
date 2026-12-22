# Fase 0: sondagem das fontes (22/12/2026)

Testes feitos a partir do PC do trabalho (IP brasileiro). Falta repetir no GitHub Actions (IP dos EUA).
Plano completo: ver o plano aprovado (arquitetura Power BI + CSV no GitHub + Actions).

## Códigos do Ibama confirmados nas próprias fontes

| Código | Valor | Onde foi confirmado |
|---|---|---|
| Siorg da entidade | **1812** (pai: 1927 = MMA) | API Siorg `/doc/unidade-organizacional/1812` |
| Órgão SIASG (Compras/contratos) | **20701** | Compras.gov.br, UASG 193099 |
| UASGs ativas do órgão 20701 | **58** (sede 193099, Supes 1931xx; inclui UGs antigas de parques, anteriores ao ICMBio) | `modulo-uasg/1_consultarUasg?cnpjCpfOrgao=03659166002156` |
| CNPJ raiz | 03659166 (cada grupo de UASGs tem filial própria: 0001-02, 0019-31, 0021-56, ...) | UASG, contratações, PCA |
| Unidade orçamentária | 44201 (Portal da Transparência, a testar com chave) | instituicao.md |

Consequência: **não filtrar por um único CNPJ.** Contratos filtram por órgão 20701; licitações por UASG; PCA por cada CNPJ da raiz 03659166 obtido da lista de UASGs.

## Resultado por fonte

| Área | Endpoint | Resultado |
|---|---|---|
| Contratos | `dadosabertos.compras.gov.br/modulo-contratos/1.2_consultarContratos_FimVigencia?codigoOrgao=20701&dataVigenciaFinalMin=<hoje>&dataVigenciaFinalMax=2040-12-31` | OK. **799 vigentes** em 22/12/2026, assinados de 2011 a 2026 (pedido de Adriano: todos os vigentes, inclusive de anos anteriores). 102 são tipo "Empenho" (separar dos contratos formais); 5 marcados `contratoExcluido` (descartar). Categorias: Serviços, Compras, TIC, Mão de obra, Engenharia, Locação de imóveis, Obras. |
| Contratos (PNCP) | `pncp.gov.br/api/consulta/v1/contratos?cnpjOrgao=...` | OK (178 publicados em 2026 no CNPJ 0001-02); filtro de data é da publicação. Fonte complementar. |
| Licitações (Lei 14.133) | `modulo-contratacoes/1_consultarContratacoes_PNCP_14133?unidadeOrgaoCodigoUnidade=<UASG>&codigoModalidade=<m>` | OK por UASG (sede: 11 dispensas em 2026). Por CNPJ ou por código de órgão volta vazio. **Modalidades na tabela do Compras.gov.br**: 05 Pregão, 06 Dispensa, 07 Inexigibilidade, 03 Concorrência, 12 Credenciamento, 20 Concurso. Máx. 500 por página. |
| PCA | `modulo-pgc/1_consultarPgcDetalhe?orgao=<CNPJ>&anoPcaProjetoCompra=<ano>` | OK para **2027** (CNPJ 0021-56: 344 itens; 0019-31: 335 itens). CNPJ 0001-02 vazio. Coletar ano corrente e seguintes (pedido de Adriano). PNCP `/v1/pca/atualizacao` voltou 204. |
| Siorg | `estruturaorganizacional.dados.gov.br/doc/estrutura-organizacional/resumida?codigoUnidade=1812` | OK. 461 unidades (454 administrativas, 6 colegiadas, 1 entidade). |
| Viagens | `portaldatransparencia.gov.br/download-de-dados/viagens/2026` → zip | OK. Redireciona para `dadosabertos-download.cgu.gov.br/.../2026_20261220_Viagens.zip` (148 MB, base de 20/12). |
| Pessoas | `.../download-de-dados/servidores/AAAAMM_Servidores_SIAPE` → zip | OK. 202611 disponível (88 MB). |
| Orçamento | API Portal da Transparência (`/despesas/por-orgao`, `/orcamento-despesa`) | Responde 401 sem chave: **precisa da chave de Adriano**. |
| DOU | `in.gov.br/leiturajornal` | Redireciona (302) sem navegador; manter Playwright ou INLABS (precisa de login). |

## Resultado no GitHub Actions (22/12/2026, execução 51166282660)

Idêntico ao teste local: as 10 consultas que funcionam no PC também funcionam no Actions (IP dos EUA);
nenhuma fonte bloqueia acesso estrangeiro. Pendentes nos dois ambientes:
- **Portal da Transparência (orçamento):** falta cadastrar o segredo `PORTAL_API_KEY`.
- **DOU:** a Leitura do Jornal não entrega mais o `<script id="params">` (timeout também no PC). A `ferramenta_dou`
  do `status_presidencia` provavelmente parou pelo mesmo motivo. Próximo passo: investigar a página nova ou usar o INLABS.

Decisão: **coleta toda no GitHub Actions**; o fallback local (Agendador de Tarefas) fica sem uso por enquanto.

## Observações técnicas

- Acentos chegam corretos em UTF-8; o "�" visto no terminal é só exibição do Windows.
- Manual oficial da API do Compras.gov.br (v2.0, 02/2026, 135 p.) lido; Swagger do PNCP só renderiza em JavaScript, a especificação JSON foi lida em `/api/consulta/v3/api-docs`.
