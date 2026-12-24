# Levantamento: dados da atividade-fim que cabem no Painel Gerencial

Feito em 23/12/2026. Todas as fontes foram testadas ao vivo nesse dia; contagens e datas são do teste.

Requisitos do painel usados como filtro: fonte pública e anônima, coleta 100% Python no GitHub Actions (sem chave
pessoal, sem IA), validação, CSV no branch `dados`, só agregados quando há dado pessoal (LGPD), recorte do Ibama.

## Achado principal: a fonte mudou

- **dadosabertos.ibama.gov.br (CKAN) foi desativado.** A página redireciona para o dados.gov.br e todos os links
  antigos de download (autos de infração, embargos, SISLIC) respondem 403. A API do dados.gov.br exige chave de
  usuário gov.br (401 sem ela).
- **A saída viável é o PAMGIA** (`https://pamgia.ibama.gov.br/server/rest/services`, ArcGIS Server 11.5 do Ibama):
  público nas pastas abertas, atualizado diariamente e com agregação no próprio servidor (`outStatistics` com
  `groupByFieldsForStatistics`). O pipeline recebe só contagens e somas; nome e CPF/CNPJ nunca passam pelo Actions.
- O PAMGIA recusa o User-Agent padrão do Python (403). Com o User-Agent do projeto (`coletores/comum.py`) responde.
- O ArcGIS devolve erro como HTTP 200 com `{"error": ...}` e corta respostas em 2.000 linhas (`maxRecordCount`).
- A acentuação chega correta em UTF-8 (a aparência corrompida no primeiro teste era só a exibição do terminal do
  Windows).

## Grupo A: prontas para entrar

| Base | Fonte | O que tem | Situação no teste |
|---|---|---|---|
| Autos de infração | PAMGIA `app_dadosabertos/adm_auto_infracao_p/MapServer/0` | 715.154 autos; tipo (Flora, Fauna, Pesca, Qualidade Ambiental, CTF etc.), valor, gravidade, UF, município, datas, cancelado S/N, tipo de pessoa | Até 21/12/2026. Não cancelados por ano: 14.774 (2014), 9.060 (2020), 15.553 (2025), 15.384 (2026). Em 2025, Flora: 6.814 autos e R$ 2,85 bi |
| Embargos | PAMGIA `01_Publicacoes_Bases/adm_embargos_ibama_a/MapServer/0`; zip diário em `https://ftp-pamgia.ibama.gov.br/dados/adm_embargos_ibama_a.zip` (70 MB) | 92.361 termos; área embargada e desmatada (ha), bioma, UF, município, unidade de controle, operação | Até 22/12/2026; 4.928 em 2025. Parece trazer só os vigentes: dos termos citados nos autos, estão na camada 98% dos de 2026 e 77% dos de 2012 (24/12/2026; a confirmar com a área técnica) |
| LAI (pedidos) | CGU, `https://dadosabertos-download.cgu.gov.br/FalaBR/Arquivos_FalaBR/Pedidos_csv_AAAA.zip` (sem chave) | Por pedido: órgão, situação, datas, prazo, prorrogação, assunto, decisão, motivo da negativa | Arquivo de 2025 gerado em 22/12/2026; 2.092 pedidos ao Ibama |
| Emergências ambientais (Siema) | PAMGIA `01_Publicacoes/emergencias_ambientais/MapServer/0` | 12.821 ocorrências; tipo de evento, substância, óleo, danos, UF, município, origem | 746 em 2025; algumas datas inválidas (ano 2201); 3.476 sem data do fato. **Parada:** último registro em 10/2025, nada em 2026 |
| Autorizações (Sinaflor) | PAMGIA `SINAFLORGEO/sinaflor_proj_externo_merge_a/MapServer/6` | 88.477 autorizações; órgão emissor, tipo de atividade, área (ha), validade, status, bioma, TI e UC | Até 22/12/2026. Quase tudo emitido por órgãos estaduais; cerca de 300 por Superintendências do Ibama |

## Grupo B: possíveis, com ressalva

| Base | Fonte | Ressalva |
|---|---|---|
| CTF/APP (universo regulado) | PAMGIA `CTF_APP/ctfapp_inscritos_cadastros/MapServer/2` (4.938.316 inscritos) | Tem nome, CPF e endereço: só agregação no servidor (UF, situação cadastral); retrato mensal |
| Focos de calor | INPE, `dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/` (anual do satélite de referência desde 2003; mensal com todos os satélites). O PAMGIA `sisfogo_focos` só tem o dia corrente | Indicador de contexto, não ação do Ibama. **Implementado em 23/12/2026** (`coletores/focos.py`) |
| Desmatamento (PRODES/DETER) | INPE TerraBrasilis (WFS público): DETER Amazônia Legal e Cerrado; PRODES nos seis biomas | Contexto; combina com autos de Flora e embargos. **Implementado em 23/12/2026** (`coletores/deter.py`, `coletores/prodes.py`) |
| Comércio CITES | PAMGIA `pro_especies/Pro_especies_siscites` (agregados) | Carga de 04/2026, sem rotina aparente |

## Grupo C: sem fonte pública viva

- **Licenciamento federal** (licenças emitidas, processos, prazos): o CSV do SISLIC ficou no CKAN desativado e parou
  em 2021; no PAMGIA só há retratos de 2023 e 2024 (`DDA/sislic_dda`, `21_SIGA_Geo`). Maior lacuna; depende de
  republicação pela Dilic/CGTI.
- **Termos de apreensão, destinação e suspensão; CETAS; DOF; SISPASS; brigadas do Prevfogo**: só retratos antigos
  na pasta `DDA` (2018 a 2024) e brigadas de 2022. Pastas `23_DIPRO_FISCALIZACAO`, `Coaer`, `CASV`, `PMOC` e
  `Recooperar` exigem login.
- **Ouvidoria (manifestações)**: o arquivo de manifestações do Fala.BR respondeu 403; o pacote "filtrado" (85 MB)
  está a conferir.
- **dados.gov.br**: com chave de API (usuário gov.br) seria possível listar os conjuntos do Ibama que migraram.

## Fila decidida por Adriano (23/12/2026)

1. LAI e Sinaflor (este último nacional, com destaque do que o Ibama emitiu): implementados em 23/12/2026.
   Emergências (Siema) adiadas: a camada parou em 10/2025.
2. Focos de calor e desmatamento (PRODES e DETER): implementados em 23/12/2026, fora da ordem, a pedido de Adriano.
3. Autos de infração e embargos: implementados em 24/12/2026 (`coletores/autos.py`, `coletores/embargos.py`), na página
   "Desmatamento e fiscalização".
4. Próximo: CTF.
