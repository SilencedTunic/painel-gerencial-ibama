"""Gera o projeto Power BI (PBIP) do Painel Gerencial do Ibama a partir desta especificação.

Uso:
    python powerbi/gerar_pbip.py                 # recria powerbi/PainelGerencialIbama.*
    python powerbi/gerar_pbip.py --logo <png>    # usa o logo oficial (skill ibama-visual-identity)

O que sai:
- PainelGerencialIbama.pbip: atalho que o Power BI Desktop abre;
- PainelGerencialIbama.SemanticModel/: modelo em TMDL. Cada tabela lê um CSV do branch `dados` por URL
  literal (fonte de nuvem anônima: o Power BI Service agenda a atualização sem gateway);
- PainelGerencialIbama.Report/: páginas e visuais em PBIR, tema da identidade visual do Ibama.

Não edite os arquivos gerados à mão: mude este script e gere de novo (o Desktop também pode salvar
por cima; nesse caso, este script deixa de ser a fonte e o ajuste deve ser trazido para cá).
Sem IA no ciclo: isto só roda quando o painel muda, nunca na atualização diária.
"""

from __future__ import annotations

import argparse
import json
import shutil
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
NOME = "PainelGerencialIbama"
URL = "https://raw.githubusercontent.com/SilencedTunic/painel-gerencial-ibama/dados/"
NS = uuid.UUID("6f1b2c1e-9a55-4f3e-9d0b-1b6e1d0a2026")

# paleta de trabalho da skill ibama-visual-identity (references/design-tokens.json)
NAVY, VERDE, AGUA, AGUA_TEXTO, TERRA = "#16316F", "#1DA838", "#0093DD", "#0076B1", "#9E441D"
AMARELO, AZUL_ACO = "#FBB901", "#387DC0"
PRETO, CINZA_ESCURO, CINZA_CLARO, BRANCO = "#1F1A17", "#595959", "#D9D9D9", "#FFFFFF"
FONTE = "Segoe UI"  # Rawline não existe no Power BI Service: substituta humanista sem serifa

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
V_VISUAL, V_PAGE, V_REPORT = "2.1.0", "2.0.0", "3.0.0"


def tag(*partes) -> str:
    return str(uuid.uuid5(NS, "/".join(partes)))


# ------------------------------------------------------------------------------- modelo (tabelas)
# (nome no modelo, arquivo no branch dados, {coluna: tipo}); colunas não listadas são texto.
T = {"int": ("int64", "Int64.Type"), "num": ("double", "type number"), "data": ("dateTime", "type date"),
     "bool": ("boolean", "type logical"), "txt": ("string", "type text"), "dh": ("dateTime", "type datetime")}

TABELAS = [
    ("Fontes", "_status.csv",
     ["fonte", "situacao", "ultima_tentativa:dh", "ultima_coleta_ok:dh", "referencia", "tabelas:int", "linhas:int",
      "segundos:int", "mensagem"]),
    ("Orçamento anual", "orcamento/serie_anual.csv",
     ["ano:int", "empenhado:num", "liquidado:num", "pago:num", "ipca_fator:num", "base_precos", "empenhado_real:num",
      "liquidado_real:num", "pago_real:num", "ano_parcial"]),
    ("Orçamento por ação", "orcamento/orcamento_despesa.csv",
     ["id", "ano:int", "orgao_codigo", "orgao_nome", "uo_codigo", "uo_nome", "funcao_codigo", "funcao_nome",
      "subfuncao_codigo", "subfuncao_nome", "programa_codigo", "programa_nome", "acao_codigo", "acao_nome",
      "categoria_economica_codigo", "categoria_economica_nome", "grupo_despesa_codigo", "grupo_despesa_nome",
      "elemento_despesa_codigo", "elemento_despesa_nome", "dotacao_inicial:num", "dotacao_atualizada:num",
      "empenhado:num", "executado:num"]),
    ("Orçamento diário", "historico/orcamento_acompanhamento.csv",
     ["data_coleta:data", "ano:int", "dotacao_inicial:num", "dotacao_atualizada:num", "empenhado:num",
      "liquidado:num", "pago:num", "pct_empenhado:num", "pct_pago:num"]),
    ("Contratos", "contratos/contratos_vigentes.csv",
     ["id_contrato", "codigo_ug", "nome_ug", "uf", "numero_contrato", "tipo", "eh_empenho:bool", "categoria",
      "subcategoria", "modalidade_compra", "numero_compra", "receita_despesa", "fornecedor_ni", "fornecedor_nome",
      "fornecedor_pf:bool", "processo", "objeto", "vigencia_inicio:data", "vigencia_fim:data", "ano_assinatura:int",
      "dias_para_vencer:int", "faixa_vencimento", "valor_global:num", "numero_parcelas:int", "valor_parcela:num",
      "valor_acumulado:num", "numero_controle_pncp", "data_inclusao:data", "alerta_qualidade"]),
    ("Licitações", "licitacoes/contratacoes_14133.csv",
     ["numero_controle_pncp", "ano:int", "cnpj", "codigo_uasg", "nome_uasg", "uf", "municipio",
      "codigo_modalidade:int", "modalidade", "contratacao_direta:bool", "modo_disputa", "amparo_legal", "srp:bool",
      "numero_compra", "processo", "objeto", "situacao", "existe_resultado:bool", "orcamento_sigiloso",
      "data_publicacao:data", "data_abertura_propostas:data", "data_encerramento_propostas:data",
      "data_atualizacao:data", "valor_estimado:num", "valor_homologado:num"]),
    ("PCA", "pca/pca_itens.csv",
     ["ano_pca:int", "cnpj", "codigo_uasg", "nome_uasg", "uf", "numero_artefato", "titulo_projeto",
      "descricao_projeto", "descricao_objeto_dfd", "tipo_item", "codigo_categoria_artefato", "codigo_item_catalogo",
      "item_catalogo", "grupo", "classe", "quantidade:num", "valor_unitario:num", "valor_total:num",
      "codigo_prioridade", "data_prevista_formalizacao:data", "data_inicio_processo:data", "data_fim_processo:data",
      "duracao_processo_dias:num", "codigo_status_execucao", "item_sustentavel", "data_publicacao_pncp:data",
      "chave"]),
    ("Pessoas", "pessoas/forca_trabalho.csv",
     ["mes:int", "categoria", "em_exercicio_no_ibama", "situacao_vinculo", "grupo_cargo", "uf_exercicio",
      "tipo_funcao", "nivel_funcao", "faixa_tempo_ibama", "faixa_tempo_servico_publico", "pessoas:int"]),
    ("Pessoas mensal", "historico/pessoas_serie.csv",
     ["mes:int", "categoria", "pessoas:int", "ingressos_no_mes:int", "remuneracao_basica_bruta:num"]),
    ("Folha", "pessoas/folha.csv",
     ["mes:int", "categoria", "grupo_cargo", "pessoas:int", "pessoas_com_pagamento:int",
      "remuneracao_basica_bruta:num", "gratificacao_natalina:num", "ferias:num", "outras_eventuais:num",
      "abate_teto:num", "remuneracao_apos_deducoes:num", "verbas_indenizatorias:num"]),
    ("Unidades", "siorg/unidades.csv",
     ["codigo", "codigo_pai", "sigla", "nome", "tipo", "codigo_categoria", "categoria", "area_atuacao", "nivel:int",
      "caminho", "codigo_nivel1", "sigla_nivel1", "nome_nivel1", "uf", "codigo_ibge_municipio", "normatizacao",
      "versao", "vigente_desde:data"]),
    ("Alterações na estrutura", "historico/siorg_alteracoes.csv",
     ["data_deteccao:data", "codigo", "sigla", "nome", "sigla_nivel1", "alteracao", "antes", "depois"]),
    ("Viagens", "viagens/viagens_resumo.csv",
     ["ano:int", "mes:int", "codigo_ug", "nome_ug", "uf_unidade", "situacao", "urgente", "ambito", "grupo_cargo",
      "antecedencia_passagem", "viagens:int", "qtde_diarias:num", "valor_diarias:num", "valor_passagens:num",
      "valor_outros:num", "valor_devolucao:num", "valor_total:num"]),
    ("Destinos", "viagens/destinos.csv",
     ["ano:int", "pais", "uf", "cidade", "ambito", "trechos:int", "viagens:int"]),
]
# coluna de competência (1º dia do mês) derivada de "mes" (AAAAMM), para eixos de tempo
COM_COMPETENCIA = {"Pessoas", "Pessoas mensal", "Folha"}

# ------------------------------------------------------------------------------- medidas (DAX)
MOEDA, INTEIRO, PCT = '"R$" #,0', "#,0", "0.0%"
MEDIDAS = [
    # fontes
    ("Coleta em", 'FORMAT(MAX(Fontes[ultima_tentativa]), "dd/mm/yyyy hh:nn")', None),
    ("Fontes em dia", 'FORMAT(CALCULATE(COUNTROWS(Fontes), Fontes[situacao] = "atualizado"), "0") & " de " & '
                      'FORMAT(COUNTROWS(Fontes), "0")', None),
    # orçamento: o ano é o maior selecionado (sem filtro, o mais recente)
    ("Ano do orçamento", "CALCULATE(MAX('Orçamento por ação'[ano]), ALLSELECTED('Orçamento por ação'))", "0"),
    ("Dotação inicial", "VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento por ação'[dotacao_inicial]), "
                        "'Orçamento por ação'[ano] = a)", MOEDA),
    ("Dotação atualizada", "VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento por ação'[dotacao_atualizada]), "
                           "'Orçamento por ação'[ano] = a)", MOEDA),
    ("Empenhado (ação)", "VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento por ação'[empenhado]), "
                         "'Orçamento por ação'[ano] = a)", MOEDA),
    ("Empenhado", "VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento anual'[empenhado]), "
                  "'Orçamento anual'[ano] = a)", MOEDA),
    ("Liquidado", "VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento anual'[liquidado]), "
                  "'Orçamento anual'[ano] = a)", MOEDA),
    ("Pago", "VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento anual'[pago]), 'Orçamento anual'[ano] = a)",
     MOEDA),
    ("% empenhado", "DIVIDE([Empenhado], [Dotação atualizada])", PCT),
    ("% pago", "DIVIDE([Pago], [Dotação atualizada])", PCT),
    ("Pago (valores correntes)", "SUM('Orçamento anual'[pago])", MOEDA),
    ("Pago (a preços de hoje)", "SUM('Orçamento anual'[pago_real])", MOEDA),
    ("Base do IPCA", '"A preços de " & MAX(\'Orçamento anual\'[base_precos]) & " (IPCA)"', None),
    # pessoas: o mês é o mais recente selecionado
    ("Mês de pessoas", "CALCULATE(MAX(Pessoas[mes]), ALLSELECTED(Pessoas))", "0"),
    ("Pessoas no Ibama", 'VAR m = [Mês de pessoas] RETURN CALCULATE(SUM(Pessoas[pessoas]), Pessoas[mes] = m, '
                         'Pessoas[em_exercicio_no_ibama] = "Sim")', INTEIRO),
    ("Efetivos", 'VAR m = [Mês de pessoas] RETURN CALCULATE(SUM(Pessoas[pessoas]), Pessoas[mes] = m, '
                 'Pessoas[categoria] = "Efetivo")', INTEIRO),
    ("Brigadistas", 'VAR m = [Mês de pessoas] RETURN CALCULATE(SUM(Pessoas[pessoas]), Pessoas[mes] = m, '
                    'Pessoas[categoria] = "Temporário: brigadista")', INTEIRO),
    ("Requisitados", 'VAR m = [Mês de pessoas] RETURN CALCULATE(SUM(Pessoas[pessoas]), Pessoas[mes] = m, '
                     'Pessoas[categoria] = "Requisitado ou em exercício vindo de outro órgão")', INTEIRO),
    ("Cedidos", 'VAR m = [Mês de pessoas] RETURN CALCULATE(SUM(Pessoas[pessoas]), Pessoas[mes] = m, '
                'Pessoas[categoria] = "Cedido a outro órgão")', INTEIRO),
    ("Com função", 'VAR m = [Mês de pessoas] RETURN CALCULATE(SUM(Pessoas[pessoas]), Pessoas[mes] = m, '
                   'Pessoas[em_exercicio_no_ibama] = "Sim", Pessoas[tipo_funcao] <> "Sem função")', INTEIRO),
    ("Pessoas (série)", "SUM('Pessoas mensal'[pessoas])", INTEIRO),
    ("Folha do mês", "VAR m = CALCULATE(MAX(Folha[mes]), ALLSELECTED(Folha)) RETURN "
                     "CALCULATE(SUM(Folha[remuneracao_basica_bruta]), Folha[mes] = m)", MOEDA),
    ("Pessoas na folha", "VAR m = CALCULATE(MAX(Folha[mes]), ALLSELECTED(Folha)) RETURN "
                         "CALCULATE(SUM(Folha[pessoas]), Folha[mes] = m)", INTEIRO),
    ("Remuneração média", "DIVIDE([Folha do mês], [Pessoas na folha])", MOEDA),
    # contratos (sem empenhos com força de contrato)
    ("Contratos vigentes", "CALCULATE(COUNTROWS(Contratos), Contratos[eh_empenho] = FALSE())", INTEIRO),
    ("Valor global vigente", "CALCULATE(SUM(Contratos[valor_global]), Contratos[eh_empenho] = FALSE())", MOEDA),
    ("Vencem em 30 dias", "CALCULATE([Contratos vigentes], Contratos[dias_para_vencer] <= 30)", INTEIRO),
    ("Vencem em 90 dias", "CALCULATE([Contratos vigentes], Contratos[dias_para_vencer] <= 90)", INTEIRO),
    # licitações
    ("Ano das licitações", "CALCULATE(MAX('Licitações'[ano]), ALLSELECTED('Licitações'))", "0"),
    ("Contratações no ano", "VAR a = [Ano das licitações] RETURN CALCULATE(COUNTROWS('Licitações'), "
                            "'Licitações'[ano] = a)", INTEIRO),
    ("Valor estimado no ano", "VAR a = [Ano das licitações] RETURN CALCULATE(SUM('Licitações'[valor_estimado]), "
                              "'Licitações'[ano] = a)", MOEDA),
    ("Valor homologado no ano", "VAR a = [Ano das licitações] RETURN CALCULATE(SUM('Licitações'[valor_homologado]), "
                                "'Licitações'[ano] = a)", MOEDA),
    ("% contratação direta", "DIVIDE(CALCULATE([Contratações no ano], 'Licitações'[contratacao_direta] = TRUE()), "
                             "[Contratações no ano])", PCT),
    # PCA: sem filtro, o ano corrente
    ("Ano do PCA", "IF(ISFILTERED(PCA[ano_pca]), MAX(PCA[ano_pca]), YEAR(TODAY()))", "0"),
    ("Itens do PCA", "VAR a = [Ano do PCA] RETURN CALCULATE(COUNTROWS(PCA), PCA[ano_pca] = a)", INTEIRO),
    ("Valor planejado", "VAR a = [Ano do PCA] RETURN CALCULATE(SUM(PCA[valor_total]), PCA[ano_pca] = a)", MOEDA),
    ("Valor planejado (todos os anos)", "SUM(PCA[valor_total])", MOEDA),
    # viagens
    ("Ano das viagens", "CALCULATE(MAX(Viagens[ano]), ALLSELECTED(Viagens))", "0"),
    ("Viagens no ano", "VAR a = [Ano das viagens] RETURN CALCULATE(SUM(Viagens[viagens]), Viagens[ano] = a)", INTEIRO),
    ("Gasto com viagens", "VAR a = [Ano das viagens] RETURN CALCULATE(SUM(Viagens[valor_total]), Viagens[ano] = a)",
     MOEDA),
    ("% urgentes", 'VAR a = [Ano das viagens] RETURN DIVIDE(CALCULATE(SUM(Viagens[viagens]), Viagens[ano] = a, '
                   'Viagens[urgente] = "Sim"), CALCULATE(SUM(Viagens[viagens]), Viagens[ano] = a, '
                   'Viagens[urgente] IN {"Sim", "Não"}))', PCT),
    ("% passagem até 10 dias", 'VAR a = [Ano das viagens] RETURN DIVIDE(CALCULATE(SUM(Viagens[viagens]), '
                               'Viagens[ano] = a, Viagens[antecedencia_passagem] IN {"1. até 5 dias", "2. 6 a 10 dias"}), '
                               'CALCULATE(SUM(Viagens[viagens]), Viagens[ano] = a, Viagens[antecedencia_passagem] IN '
                               '{"1. até 5 dias", "2. 6 a 10 dias", "3. 11 a 20 dias", "4. 21 a 30 dias", '
                               '"5. mais de 30 dias"}))', PCT),
    ("Gasto por ano", "SUM(Viagens[valor_total])", MOEDA),
    ("Viagens ao destino", "VAR a = CALCULATE(MAX(Destinos[ano]), ALLSELECTED(Destinos)) RETURN "
                           "CALCULATE(SUM(Destinos[viagens]), Destinos[ano] = a)", INTEIRO),
    # estrutura
    ("Unidades", "COUNTROWS(Unidades)", INTEIRO),
    ("Unidades de 1º nível", "CALCULATE(COUNTROWS(Unidades), Unidades[nivel] = 1)", INTEIRO),
    ("Superintendências", 'CALCULATE(COUNTROWS(Unidades), LEFT(Unidades[sigla], 6) = "Supes-")', INTEIRO),
    ("Alterações detectadas", "COUNTROWS('Alterações na estrutura') + 0", INTEIRO),
]
# "dado de origem até", por fonte, para o cabeçalho de cada página
for fonte in ("orcamento", "pessoas", "contratos", "licitacoes", "pca", "viagens", "siorg"):
    MEDIDAS.append((f"Origem {fonte}", f'"Dado de origem até " & CALCULATE(MAX(Fontes[referencia]), '
                                       f'Fontes[fonte] = "{fonte}")', None))


def q(nome: str) -> str:
    """Nome TMDL: entre aspas simples se tiver espaço, acento ou símbolo."""
    return nome if nome.isidentifier() and nome.isascii() else "'" + nome.replace("'", "''") + "'"


def m_tabela(nome: str, arquivo: str, colunas: list[tuple[str, str]]) -> str:
    tipos = ", ".join(f'{{"{c}", {T[t][1]}}}' for c, t in colunas if t != "dh")
    dh = [c for c, t in colunas if t == "dh"]
    passos = [
        f'Fonte = Csv.Document(Web.Contents("{URL}{arquivo}"), [Delimiter = ",", Encoding = 65001, '
        f'QuoteStyle = QuoteStyle.Csv])',
        "Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true])",
        "SemVazio = Table.TransformColumns(Cabecalho, List.Transform(Table.ColumnNames(Cabecalho), "
        "(c) => {c, each if _ = \"\" then null else _}))",
        f'Tipos = Table.TransformColumnTypes(SemVazio, {{{tipos}}}, "en-US")',
    ]
    ultimo = "Tipos"
    if dh:  # "2026-12-22T18:59:40-03:00": mantém o horário de Brasília (o Service roda em UTC)
        trans = ", ".join(f'{{"{c}", each if _ = null then null else DateTimeZone.RemoveZone('
                          f'DateTimeZone.FromText(_)), type datetime}}' for c in dh)
        passos.append(f"Horas = Table.TransformColumns(Tipos, {{{trans}}})")
        ultimo = "Horas"
    if nome in COM_COMPETENCIA:
        passos.append(f'Competencia = Table.AddColumn({ultimo}, "competencia", each #date(Number.IntegerDivide('
                      f'[mes], 100), Number.Mod([mes], 100), 1), type date)')
        ultimo = "Competencia"
    corpo = ",\n".join("\t\t\t\t    " + p for p in passos)
    return f"\t\t\t\tlet\n{corpo}\n\t\t\t\tin\n\t\t\t\t    {ultimo}"


def tmdl_tabela(nome: str, arquivo: str, specs: list[str]) -> str:
    colunas = [(s.split(":")[0], s.split(":")[1] if ":" in s else "txt") for s in specs]
    if nome in COM_COMPETENCIA:
        colunas_modelo = colunas + [("competencia", "data")]
    else:
        colunas_modelo = colunas
    linhas = [f"table {q(nome)}", f"\tlineageTag: {tag('t', nome)}", ""]
    for c, t in colunas_modelo:
        tipo = T[t][0]
        resumo = "sum" if t in ("num",) or c in ("pessoas", "viagens", "trechos") else "none"
        linhas += [f"\tcolumn {q(c)}", f"\t\tdataType: {tipo}"]
        if t in ("data", "dh"):
            linhas.append("\t\tformatString: dd/mm/yyyy" + (" hh:nn" if t == "dh" else ""))
        elif t == "num":
            linhas.append("\t\tformatString: #,0.00")
        elif t == "int" and c not in ("ano", "mes", "ano_pca", "ano_assinatura", "nivel", "codigo_modalidade"):
            linhas.append("\t\tformatString: #,0")
        elif t == "int":
            linhas.append("\t\tformatString: 0")
        linhas += [f"\t\tlineageTag: {tag('c', nome, c)}", f"\t\tsummarizeBy: {resumo}",
                   f"\t\tsourceColumn: {c}", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    linhas += [f"\tpartition {q(nome)} = m", "\t\tmode: import", "\t\tsource =", m_tabela(nome, arquivo, colunas), "",
               "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(linhas)


def tmdl_medidas() -> str:
    linhas = ["table Medidas", f"\tlineageTag: {tag('t', 'Medidas')}", ""]
    for nome, dax, fmt in MEDIDAS:
        linhas += [f"\tmeasure {q(nome)} = {dax}"]
        if fmt:
            linhas.append(f"\t\tformatString: {fmt}")
        linhas += [f"\t\tlineageTag: {tag('m', nome)}", ""]
    linhas += ["\tcolumn Value", "\t\tisHidden", "\t\tlineageTag: " + tag("c", "Medidas", "Value"),
               "\t\tsummarizeBy: sum", "\t\tisNameInferred", "\t\tsourceColumn: [Value]", "",
               "\t\tannotation SummarizationSetBy = Automatic", "",
               "\tpartition Medidas = calculated", "\t\tmode: import", '\t\tsource = ROW("Value", BLANK())', "",
               "\tannotation PBI_Id = " + tag("id", "Medidas").replace("-", ""), ""]
    return "\n".join(linhas)


def gerar_modelo(destino: Path) -> None:
    d = destino / f"{NOME}.SemanticModel"
    (d / "definition" / "tables").mkdir(parents=True)
    (d / "definition.pbism").write_text(json.dumps({
        "$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}}, indent=2), encoding="utf-8")
    (d / "definition" / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n\n", encoding="utf-8")
    refs = "\n".join(f"ref table {q(n)}" for n, _, _ in TABELAS) + "\nref table Medidas\n"
    (d / "definition" / "model.tmdl").write_text(
        "model Model\n\tculture: pt-BR\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: pt-BR\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        "annotation __PBI_TimeIntelligenceEnabled = 0\n\n" + refs + "\n", encoding="utf-8")
    for nome, arquivo, specs in TABELAS:
        arq = nome.replace(" ", "_").replace("ç", "c").replace("ã", "a").replace("õ", "o").replace("ó", "o") \
                  .replace("ç", "c").replace("é", "e").replace("í", "i").replace("ê", "e")
        (d / "definition" / "tables" / f"{arq}.tmdl").write_text(tmdl_tabela(nome, arquivo, specs), encoding="utf-8")
    (d / "definition" / "tables" / "Medidas.tmdl").write_text(tmdl_medidas(), encoding="utf-8")


# ------------------------------------------------------------------------------- relatório (PBIR)
def lit(v) -> dict:
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def cor(hexa: str) -> dict:
    return {"solid": {"color": lit(hexa)}}


def medida(nome: str) -> dict:
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "Medidas"}}, "Property": nome}},
            "queryRef": f"Medidas.{nome}", "nativeQueryRef": nome}


def coluna(tabela: str, nome: str, rotulo: str | None = None) -> dict:
    p = {"field": {"Column": {"Expression": {"SourceRef": {"Entity": tabela}}, "Property": nome}},
         "queryRef": f"{tabela}.{nome}", "nativeQueryRef": nome}
    if rotulo:
        p["displayName"] = rotulo
    return p


def titulo(texto: str) -> dict:
    return {"title": [{"properties": {"show": lit(True), "text": lit(texto), "fontColor": cor(NAVY),
                                      "fontSize": lit(11), "bold": lit(True)}}]}


class Pagina:
    def __init__(self, nome: str, exibicao: str, subtitulo: str, origem: str | None):
        self.nome, self.exibicao, self.visuais = nome, exibicao, []
        self.cabecalho(exibicao, subtitulo, origem)

    def add(self, tipo: str, x, y, w, h, query=None, objetos=None, container=None, ordenar=None):
        n = len(self.visuais)
        v = {"$schema": f"{SCHEMA}item/report/definition/visualContainer/{V_VISUAL}/schema.json",
             "name": f"{self.nome}_v{n:02d}", "position": {"x": x, "y": y, "z": n * 1000, "width": w, "height": h,
                                                           "tabOrder": n * 1000},
             "visual": {"visualType": tipo}}
        if query:
            v["visual"]["query"] = {"queryState": {papel: {"projections": proj} for papel, proj in query.items()}}
            if ordenar:
                campo, direcao = ordenar
                v["visual"]["query"]["sortDefinition"] = {"sort": [{"field": campo["field"], "direction": direcao}],
                                                          "isDefaultSort": False}
        if objetos:
            v["visual"]["objects"] = objetos
        if container:
            v["visual"]["visualContainerObjects"] = container
        v["visual"]["drillFilterOtherVisuals"] = True
        self.visuais.append(v)
        return v

    def cabecalho(self, texto: str, subtitulo: str, origem: str | None):
        self.add("image", 0, 0, 1280, 8, objetos={"general": [{"properties": {"imageUrl": imagem("regua_ibama.png")}}],
                                                  "imageScaling": [{"properties": {"imageScalingType": lit("Fill")}}]})
        self.add("image", 24, 18, 44, 46, objetos={"general": [{"properties": {"imageUrl": imagem("logo_ibama.png")}}],
                                                   "imageScaling": [{"properties": {"imageScalingType": lit("Fit")}}]})
        self.add("textbox", 80, 14, 760, 58, objetos={"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": texto, "textStyle": {"fontFamily": FONTE, "fontSize": "20pt", "fontWeight": "bold",
                                                         "color": NAVY}}]},
            {"textRuns": [{"value": subtitulo, "textStyle": {"fontFamily": FONTE, "fontSize": "10pt",
                                                             "color": CINZA_ESCURO}}]}]}}]})
        if origem:
            self.texto_dinamico(860, 22, 396, 40, f"Origem {origem}")

    def texto_dinamico(self, x, y, w, h, nome_medida, tamanho=10, cor_texto=CINZA_ESCURO, alinhar="right"):
        return self.add("card", x, y, w, h, query={"Values": [medida(nome_medida)]}, objetos={
            "labels": [{"properties": {"color": cor(cor_texto), "fontSize": lit(tamanho), "fontFamily": lit(FONTE)}}],
            "categoryLabels": [{"properties": {"show": lit(False)}}]},
            container={"title": [{"properties": {"show": lit(False)}}],
                       "background": [{"properties": {"show": lit(False)}}]})

    def cartoes(self, medidas: list[str], y=86, h=92, x0=24, largura=1232, destaque: set[str] = frozenset()):
        passo = (largura - 12 * (len(medidas) - 1)) / len(medidas)
        for i, m in enumerate(medidas):
            self.add("card", round(x0 + i * (passo + 12)), y, round(passo), h, query={"Values": [medida(m)]},
                     objetos={"labels": [{"properties": {"color": cor(TERRA if m in destaque else NAVY),
                                                         "fontSize": lit(24)}}],
                              "categoryLabels": [{"properties": {"show": lit(True), "color": cor(CINZA_ESCURO),
                                                                 "fontSize": lit(10)}}]},
                     container={"title": [{"properties": {"show": lit(False)}}],
                                "border": [{"properties": {"show": lit(True), "color": cor(CINZA_CLARO),
                                                           "radius": lit(6)}}]})

    def barras(self, x, y, w, h, tabela, campo, medidas, texto, tipo="clusteredBarChart", serie=None, ordem="desc",
               cores=None):
        query = {"Category": [coluna(tabela, campo)], "Y": [medida(m) for m in medidas]}
        if serie:
            query["Series"] = [coluna(tabela, serie)]
        objetos = {"labels": [{"properties": {"show": lit(True), "color": cor(CINZA_ESCURO), "fontSize": lit(9)}}]}
        if not serie:
            objetos["dataPoint"] = [{"properties": {"fill": cor(c)}, "selector": {"metadata": f"Medidas.{m}"}}
                                    for m, c in zip(medidas, cores or [NAVY, AGUA, VERDE])]
        campo_ordem = medida(medidas[0]) if ordem == "desc" else coluna(tabela, campo)
        self.add(tipo, x, y, w, h, query=query, objetos=objetos, container=titulo(texto),
                 ordenar=(campo_ordem, "Descending" if ordem == "desc" else "Ascending"))

    def linha(self, x, y, w, h, tabela, campo, medidas, texto):
        self.add("lineChart", x, y, w, h, query={"Category": [coluna(tabela, campo)],
                                                 "Y": [medida(m) for m in medidas]},
                 objetos={"dataPoint": [{"properties": {"fill": cor(c)}, "selector": {"metadata": f"Medidas.{m}"}}
                                        for m, c in zip(medidas, [NAVY, AGUA, VERDE])]},
                 container=titulo(texto), ordenar=(coluna(tabela, campo), "Ascending"))

    def tabela(self, x, y, w, h, campos: list[dict], texto, ordenar=None):
        self.add("tableEx", x, y, w, h, query={"Values": campos}, container=titulo(texto), ordenar=ordenar)

    def filtro(self, x, y, w, h, tabela, campo, texto):
        self.add("slicer", x, y, w, h, query={"Values": [coluna(tabela, campo)]},
                 objetos={"data": [{"properties": {"mode": lit("Dropdown")}}],
                          "header": [{"properties": {"show": lit(True), "text": lit(texto), "fontColor": cor(NAVY)}}]})

    def nota(self, x, y, w, h, texto, tamanho="9pt"):
        self.add("textbox", x, y, w, h, objetos={"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": t, "textStyle": {"fontFamily": FONTE, "fontSize": tamanho, "color": CINZA_ESCURO}}]}
            for t in texto.split("\n")]}}]})


def imagem(nome: str) -> dict:
    return {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1,
                                             "ItemName": nome}}}


FONTE_RODAPE = ("Fonte: dados públicos (Portal da Transparência, Compras.gov.br, PNCP, Siorg, Banco Central). "
                "Painel experimental da Assessoria da Presidência do Ibama; não substitui as fontes oficiais.")


def paginas() -> list[Pagina]:
    ps = []

    p = Pagina("visao", "Visão geral", "O essencial da gestão do Ibama, a partir de dados públicos", None)
    p.texto_dinamico(860, 18, 396, 22, "Coleta em", 10)
    p.cartoes(["% empenhado", "% pago", "Pessoas no Ibama", "Efetivos", "Brigadistas"], y=86)
    p.cartoes(["Contratos vigentes", "Vencem em 30 dias", "Contratações no ano", "Viagens no ano", "% urgentes"],
              y=190, destaque={"Vencem em 30 dias"})
    p.cartoes(["Unidades", "Superintendências", "Valor planejado", "Gasto com viagens", "Fontes em dia"], y=294)
    p.tabela(24, 400, 1232, 270, [coluna("Fontes", "fonte", "Fonte"), coluna("Fontes", "situacao", "Situação"),
                                  coluna("Fontes", "ultima_coleta_ok", "Última coleta com sucesso"),
                                  coluna("Fontes", "referencia", "Dado de origem até"),
                                  coluna("Fontes", "mensagem", "Observação")], "Saúde das fontes")
    p.nota(24, 680, 1232, 30, FONTE_RODAPE)
    ps.append(p)

    p = Pagina("orcamento", "Orçamento", "Dotação e execução do Ibama (órgão 20701, UO 44201)", "orcamento")
    p.filtro(24, 86, 160, 56, "Orçamento por ação", "ano", "Ano")
    p.cartoes(["Dotação atualizada", "Empenhado", "Liquidado", "Pago", "% empenhado", "% pago"], x0=196, largura=1060,
              y=86, h=80)
    p.barras(24, 180, 616, 490, "Orçamento por ação", "acao_nome", ["Dotação atualizada", "Empenhado (ação)"],
             "Dotação atualizada e empenhado por ação")
    p.linha(652, 180, 604, 250, "Orçamento anual", "ano", ["Pago (a preços de hoje)", "Pago (valores correntes)"],
            "Pago por ano, em valores correntes e a preços de hoje (IPCA)")
    p.barras(652, 440, 604, 230, "Orçamento por ação", "grupo_despesa_nome", ["Dotação atualizada",
                                                                              "Empenhado (ação)"],
             "Por grupo de despesa")
    p.nota(24, 680, 1232, 30, "Fonte: Portal da Transparência (despesas e orçamento da despesa) e IPCA do Banco "
                              "Central (série 433). Detalhamento no painel de orçamento do Ibama.")
    ps.append(p)

    p = Pagina("pessoas", "Pessoas", "Força de trabalho e folha (SIAPE, órgão 40701)", "pessoas")
    p.cartoes(["Pessoas no Ibama", "Efetivos", "Brigadistas", "Requisitados", "Cedidos", "Com função"], y=86, h=80)
    p.barras(24, 180, 616, 250, "Pessoas mensal", "competencia", ["Pessoas (série)"],
             "Pessoas por mês e categoria", tipo="columnChart", serie="categoria", ordem="asc")
    p.barras(652, 180, 604, 250, "Pessoas", "uf_exercicio", ["Pessoas no Ibama"], "Em exercício, por UF",
             tipo="clusteredColumnChart")
    p.barras(24, 440, 400, 230, "Pessoas", "grupo_cargo", ["Pessoas no Ibama"], "Por cargo")
    p.barras(436, 440, 400, 230, "Pessoas", "faixa_tempo_servico_publico", ["Efetivos"],
             "Efetivos por tempo de serviço público", ordem="asc")
    p.tabela(848, 440, 408, 230, [coluna("Folha", "categoria", "Categoria"), medida("Pessoas na folha"),
                                  medida("Folha do mês"), medida("Remuneração média")],
             "Folha do mês (remuneração básica bruta)")
    p.nota(24, 680, 1232, 30, "Fonte: Portal da Transparência, servidores do Executivo Federal (SIAPE). Só dados "
                              "agregados; sem nome, CPF ou remuneração individual.")
    ps.append(p)

    p = Pagina("contratos", "Contratos", "Contratos vigentes da Sede e das Superintendências", "contratos")
    p.cartoes(["Contratos vigentes", "Valor global vigente", "Vencem em 30 dias", "Vencem em 90 dias"], y=86, h=80,
              destaque={"Vencem em 30 dias"})
    p.barras(24, 180, 500, 230, "Contratos", "faixa_vencimento", ["Contratos vigentes"], "Contratos por prazo de "
             "vencimento", tipo="clusteredColumnChart", ordem="asc")
    p.barras(536, 180, 720, 230, "Contratos", "categoria", ["Valor global vigente"], "Valor global por categoria")
    p.tabela(24, 420, 1232, 250, [coluna("Contratos", "vigencia_fim", "Fim da vigência"),
                                  coluna("Contratos", "dias_para_vencer", "Dias"),
                                  coluna("Contratos", "uf", "UF"), coluna("Contratos", "numero_contrato", "Contrato"),
                                  coluna("Contratos", "fornecedor_nome", "Fornecedor"),
                                  coluna("Contratos", "objeto", "Objeto"),
                                  coluna("Contratos", "valor_global", "Valor global")],
             "Próximos vencimentos", ordenar=(coluna("Contratos", "dias_para_vencer"), "Ascending"))
    p.nota(24, 680, 1232, 30, "Fonte: Compras.gov.br (dados abertos, módulo contratos). Fornecedor pessoa física "
                              "com nome e CPF ocultos.")
    ps.append(p)

    p = Pagina("compras", "Licitações e PCA", "Contratações pela Lei 14.133 e Plano de Contratações Anual",
               "licitacoes")
    p.filtro(24, 86, 140, 56, "Licitações", "ano", "Ano")
    p.cartoes(["Contratações no ano", "Valor estimado no ano", "Valor homologado no ano", "% contratação direta"],
              x0=176, largura=620, y=86, h=80)
    p.filtro(808, 86, 140, 56, "PCA", "ano_pca", "Ano do PCA")
    p.cartoes(["Itens do PCA", "Valor planejado"], x0=960, largura=296, y=86, h=80)
    p.barras(24, 180, 600, 250, "Licitações", "modalidade", ["Contratações no ano"], "Contratações por modalidade")
    p.barras(636, 180, 620, 250, "PCA", "ano_pca", ["Valor planejado (todos os anos)"], "PCA: valor planejado por ano",
             tipo="clusteredColumnChart", ordem="asc")
    p.tabela(24, 440, 1232, 230, [coluna("Licitações", "data_publicacao", "Publicação"),
                                  coluna("Licitações", "uf", "UF"), coluna("Licitações", "modalidade", "Modalidade"),
                                  coluna("Licitações", "objeto", "Objeto"), coluna("Licitações", "situacao", "Situação"),
                                  coluna("Licitações", "valor_estimado", "Estimado"),
                                  coluna("Licitações", "valor_homologado", "Homologado")],
             "Contratações mais recentes", ordenar=(coluna("Licitações", "data_publicacao"), "Descending"))
    p.nota(24, 680, 1232, 30, "Fonte: Compras.gov.br (contratações da Lei 14.133 e PGC). Valores homologados "
                              "são atualizados meses depois da publicação.")
    ps.append(p)

    p = Pagina("viagens", "Viagens", "Viagens a serviço (SCDP), só dados agregados", "viagens")
    p.filtro(24, 86, 140, 56, "Viagens", "ano", "Ano")
    p.cartoes(["Viagens no ano", "Gasto com viagens", "% urgentes", "% passagem até 10 dias"], x0=176, largura=1080,
              y=86, h=80, destaque={"% urgentes"})
    p.barras(24, 180, 616, 240, "Viagens", "mes", ["Viagens no ano"], "Viagens por mês de início",
             tipo="clusteredColumnChart", ordem="asc")
    p.barras(652, 180, 604, 240, "Viagens", "ano", ["Gasto por ano"], "Gasto por ano (R$)",
             tipo="clusteredColumnChart", ordem="asc")
    p.barras(24, 430, 400, 240, "Viagens", "uf_unidade", ["Viagens no ano"], "Por UF da unidade pagadora")
    p.barras(436, 430, 400, 240, "Viagens", "grupo_cargo", ["Viagens no ano"], "Por cargo")
    p.barras(848, 430, 408, 240, "Destinos", "cidade", ["Viagens ao destino"], "Destinos mais frequentes")
    p.nota(24, 680, 1232, 30, "Fonte: Portal da Transparência, viagens a serviço. Antecedência medida pela "
                              "primeira emissão de passagem; em 2019 a origem não informa urgência.")
    ps.append(p)

    p = Pagina("estrutura", "Estrutura", "Estrutura organizacional vigente no Siorg (unidade 1812)", "siorg")
    p.cartoes(["Unidades", "Unidades de 1º nível", "Superintendências", "Alterações detectadas"], y=86, h=80)
    p.barras(24, 180, 616, 490, "Unidades", "sigla_nivel1", ["Unidades"], "Unidades por unidade de 1º nível")
    p.barras(652, 180, 604, 200, "Unidades", "categoria", ["Unidades"], "Por categoria")
    p.tabela(652, 390, 604, 280, [coluna("Alterações na estrutura", "data_deteccao", "Detectada em"),
                                  coluna("Alterações na estrutura", "sigla", "Sigla"),
                                  coluna("Alterações na estrutura", "alteracao", "Alteração"),
                                  coluna("Alterações na estrutura", "antes", "Antes"),
                                  coluna("Alterações na estrutura", "depois", "Depois")],
             "Alterações detectadas (desde 22/12/2026)",
             ordenar=(coluna("Alterações na estrutura", "data_deteccao"), "Descending"))
    p.nota(24, 680, 1232, 30, "Fonte: Siorg (estruturaorganizacional.dados.gov.br). Alterações detectadas pela "
                              "comparação diária dos retratos.")
    ps.append(p)

    p = Pagina("sobre", "Sobre os dados", "Como o painel é feito e o que cada número quer dizer", None)
    p.nota(24, 86, 1232, 580, "\n".join([
        "O que é: painel experimental da Assessoria da Presidência do Ibama, feito só com dados públicos. "
        "Não substitui as fontes oficiais.",
        "Atualização: todo dia às 5h (horário de Brasília), por scripts em Python no GitHub Actions, sem "
        "interpretação humana ou de inteligência artificial. Cada página mostra até quando vai o dado de origem.",
        "Recorte: só o Ibama, com Sede e Superintendências (CNPJ raiz 03659166; órgão SIAFI e SIASG 20701; "
        "órgão SIAPE 40701; Siorg 1812).",
        "Orçamento: Portal da Transparência. Dotação atualizada e empenhado por ação vêm do orçamento da "
        "despesa; empenhado, liquidado e pago do ano, das despesas por órgão. Valores a preços de hoje "
        "corrigidos pelo IPCA (Banco Central).",
        "Pessoas: arquivo mensal de servidores (SIAPE). Contagem por pessoa; quem tem função conta uma vez. "
        "Só agregados; a remuneração aparece somada por categoria, sem UF nem unidade.",
        "Contratos: contratos com vigência até hoje ou depois, de todas as unidades do Ibama, sem empenhos "
        "com força de contrato.",
        "Licitações e PCA: contratações publicadas no PNCP pela Lei 14.133 desde 2023 e itens do PCA do ano "
        "corrente e dos dois seguintes.",
        "Viagens: viagens a serviço (SCDP) cujo órgão solicitante é o Ibama. Urgência como registrada na "
        "origem; antecedência pela primeira emissão de passagem.",
        "Estrutura: Siorg. Alterações (criação, extinção, mudança de nome, sigla ou subordinação) são "
        "detectadas pela comparação diária.",
        "Dados pessoais: nenhum nome ou CPF de servidor é publicado. Fornecedor pessoa física aparece como "
        "\"Pessoa física\", com CPF mascarado.",
        "Código e dados: github.com/SilencedTunic/painel-gerencial-ibama (branch dados).",
    ]), tamanho="11pt")
    ps.append(p)
    return ps


def tema() -> dict:
    return {
        "name": "Ibama",
        "dataColors": [NAVY, AGUA, VERDE, TERRA, AZUL_ACO, CINZA_ESCURO, "#5C7AB8", "#7CC4EA", "#7FD18F", "#C98A6A"],
        "background": BRANCO, "foreground": PRETO, "tableAccent": NAVY,
        "good": VERDE, "neutral": AGUA, "bad": TERRA, "maximum": NAVY, "center": AGUA, "minimum": "#E8EEF8",
        "textClasses": {
            "title": {"fontFace": FONTE, "fontSize": 11, "color": NAVY},
            "callout": {"fontFace": FONTE, "fontSize": 24, "color": NAVY},
            "label": {"fontFace": FONTE, "fontSize": 10, "color": PRETO},
            "header": {"fontFace": FONTE, "fontSize": 12, "color": NAVY},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": True, "color": {"solid": {"color": BRANCO}}}],
                "border": [{"show": False}],
                "visualHeader": [{"show": False}],
                "valueAxis": [{"gridlineColor": {"solid": {"color": CINZA_CLARO}}, "labelColor": {"solid": {"color": CINZA_ESCURO}}}],
                "categoryAxis": [{"labelColor": {"solid": {"color": CINZA_ESCURO}}}],
                "legend": [{"labelColor": {"solid": {"color": CINZA_ESCURO}}}],
            }},
            "page": {"*": {"background": [{"color": {"solid": {"color": BRANCO}}, "transparency": 0}],
                           "outspace": [{"color": {"solid": {"color": "#F2F2F2"}}}]}},
            "tableEx": {"*": {
                "columnHeaders": [{"fontColor": {"solid": {"color": BRANCO}},
                                   "backColor": {"solid": {"color": NAVY}}, "bold": True}],
                "values": [{"fontColorPrimary": {"solid": {"color": PRETO}}, "backColorPrimary": {"solid": {"color": BRANCO}},
                            "fontColorSecondary": {"solid": {"color": PRETO}},
                            "backColorSecondary": {"solid": {"color": "#F2F2F2"}}}],
                "grid": [{"gridVertical": False, "outlineColor": {"solid": {"color": CINZA_CLARO}}}],
            }},
        },
    }


def regua(caminho: Path) -> None:
    from PIL import Image
    cores = [VERDE, AGUA, AMARELO, TERRA, AZUL_ACO]
    im = Image.new("RGB", (1280, 8))
    for i, c in enumerate(cores):
        rgb = tuple(int(c[k:k + 2], 16) for k in (1, 3, 5))
        for x in range(i * 256, (i + 1) * 256):
            for y in range(8):
                im.putpixel((x, y), rgb)
    im.save(caminho)


def gerar_relatorio(destino: Path, logo: Path | None) -> list[Path]:
    d = destino / f"{NOME}.Report"
    defs = d / "definition"
    recursos = d / "StaticResources" / "RegisteredResources"
    recursos.mkdir(parents=True)
    (defs / "pages").mkdir(parents=True)
    escritos = []

    def gravar(caminho: Path, dados: dict):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        escritos.append(caminho)

    gravar(d / "definition.pbir", {"$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json",
                                   "version": "4.0",
                                   "datasetReference": {"byPath": {"path": f"../{NOME}.SemanticModel"}}})
    gravar(defs / "version.json", {"$schema": SCHEMA + "item/report/definition/versionMetadata/1.0.0/schema.json",
                                   "version": "2.0.0"})
    gravar(recursos / "Ibama.json", tema())
    regua(recursos / "regua_ibama.png")
    itens = [{"name": "Ibama.json", "path": "Ibama.json", "type": "CustomTheme"},
             {"name": "regua_ibama.png", "path": "regua_ibama.png", "type": "Image"}]
    if logo:
        from PIL import Image
        im = Image.open(logo)
        alto = 160
        im.resize((round(im.width * alto / im.height), alto), Image.LANCZOS).save(recursos / "logo_ibama.png")
        itens.append({"name": "logo_ibama.png", "path": "logo_ibama.png", "type": "Image"})
    gravar(defs / "report.json", {
        "$schema": f"{SCHEMA}item/report/definition/report/{V_REPORT}/schema.json",
        "themeCollection": {"customTheme": {"name": "Ibama.json", "type": "RegisteredResources",
                                            "reportVersionAtImport": {"visual": V_VISUAL, "page": V_PAGE,
                                                                      "report": V_REPORT}}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": itens}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True},
    })
    ps = paginas()
    gravar(defs / "pages" / "pages.json", {"$schema": SCHEMA + "item/report/definition/pagesMetadata/1.0.0/schema.json",
                                           "pageOrder": [p.nome for p in ps], "activePageName": ps[0].nome})
    for p in ps:
        gravar(defs / "pages" / p.nome / "page.json", {
            "$schema": f"{SCHEMA}item/report/definition/page/{V_PAGE}/schema.json",
            "name": p.nome, "displayName": p.exibicao, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for v in p.visuais:
            if not logo and "logo_ibama.png" in json.dumps(v):
                continue
            gravar(defs / "pages" / p.nome / "visuals" / v["name"] / "visual.json", v)
    return escritos


def gerar_pbip(destino: Path) -> Path:
    caminho = destino / f"{NOME}.pbip"
    caminho.write_text(json.dumps({"$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                   "artifacts": [{"report": {"path": f"{NOME}.Report"}}],
                                   "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    return caminho


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--destino", default=str(RAIZ))
    ap.add_argument("--logo", help="PNG do logo oficial (assets/logo_ibama.png da skill ibama-visual-identity)")
    args = ap.parse_args()
    destino = Path(args.destino)
    for sufixo in (".SemanticModel", ".Report"):
        alvo = destino / f"{NOME}{sufixo}"
        if alvo.exists():
            shutil.rmtree(alvo)
    destino.mkdir(parents=True, exist_ok=True)
    gerar_modelo(destino)
    escritos = gerar_relatorio(destino, Path(args.logo) if args.logo else None)
    gerar_pbip(destino)
    print(f"PBIP gerado em {destino}: {len(TABELAS)} tabelas, {len(MEDIDAS)} medidas, "
          f"{sum(1 for e in escritos if e.name == 'visual.json')} visuais")


if __name__ == "__main__":
    main()
