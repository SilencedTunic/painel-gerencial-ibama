# Painel Gerencial do Ibama

Painel da Assessoria da Presidência do Ibama, montado só com dados públicos. Não substitui as fontes oficiais.

Traz três famílias de páginas: gestão (orçamento, arrecadação, pessoas, contratos, licitações, PCA, viagens, estrutura e
acesso à informação), atividade-fim (Sinaflor, focos de calor, desmatamento, autos de infração, embargos e multas) e
indicadores institucionais. A página "Sobre os dados" do painel explica cada fonte, o recorte e os limites.

## Como funciona

1. Scripts Python determinísticos coletam as fontes todos os dias pelo GitHub Actions, sem inteligência artificial.
2. Cada tabela é validada antes de publicar; se uma fonte falha, fica a última versão boa.
3. As tabelas (CSV) saem no branch `dados`, que guarda só a versão mais recente. O Power BI lê esses arquivos.

Fontes: Portal da Transparência, Compras.gov.br, PNCP, Siorg, Fala.BR (CGU), PAMGIA (Ibama), INPE (Programa Queimadas e
TerraBrasilis) e Banco Central (IPCA).

## Para rodar

```
pip install -r requirements.txt
python atualizar.py --dir-dados <pasta>
python -m pytest -q tests
```

Detalhes de arquitetura, códigos e defeitos conhecidos das fontes: `CLAUDE.md`.
