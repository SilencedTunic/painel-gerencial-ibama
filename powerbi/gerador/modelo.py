"""Modelo semântico em estrela (TMDL): tabelas, dimensões, relações e medidas DAX.

Dimensões (todas montadas no Power Query, sem tabela calculada):
- Calendário: dias de 2000 a 2030, com ano, mês, mês/ano, trimestre e ano PRODES; marcado como tabela de datas.
- UF: as 27 UFs com a região.
- Área: unidades de 1º nível do Siorg (diretorias, Superintendências etc.), mais "Sede" (unidades centrais
  de compras e pagamento, sem separar diretorias), "Não identificada" e "Unidade antiga (hoje no ICMBio)".
- Unidade: UASGs e UGs do cadastro, com UF e área.

Cada fato liga no Calendário pela sua data e na Unidade (que leva a UF e Área) ou direto em UF e Área.
Medidas: cada fato tem uma "data de referência" (o mês mais recente dentro da seleção; sem filtro, o
último disponível); "no ano" soma de janeiro até ela e "ano anterior" soma o mesmo período do ano anterior.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from .base import CINZA_ESCURO, NAVY, NOME, SCHEMA, TERRA, URL, q, tag

T = {"int": ("int64", "Int64.Type"), "num": ("double", "type number"), "data": ("dateTime", "type date"),
     "bool": ("boolean", "type logical"), "txt": ("string", "type text"), "dh": ("dateTime", "type datetime")}
CALENDARIO = "Calendário"
ANO_FIM_CALENDARIO = 2030
INICIO_INTEGRADO = 2016   # primeiro ano em que os seis biomas têm PRODES todo ano
INICIO_MULTAS = 2013      # primeiro ano da arrecadação no Portal


@dataclass
class Tabela:
    nome: str
    arquivo: str | None
    colunas: list[str]                      # "coluna:tipo" (sem tipo = texto)
    derivadas: list[tuple[str, str, str]] = field(default_factory=list)  # (coluna, tipo, expressão M "each ...")
    m: str | None = None                    # M completo (dimensões que não vêm de um CSV só)
    ordenar: dict[str, str] = field(default_factory=dict)  # coluna -> coluna de ordenação
    chave: str | None = None
    datas: bool = False                     # tabela de datas (dataCategory Time)
    ocultas: set[str] = field(default_factory=set)

    def todas(self) -> list[tuple[str, str]]:
        base = [(s.split(":")[0], s.split(":")[1] if ":" in s else "txt") for s in self.colunas]
        return base + [(c, t) for c, t, _ in self.derivadas]


def competencia_aaaamm(col: str) -> tuple[str, str, str]:
    """Coluna inteira AAAAMM -> 1º dia do mês."""
    return ("competencia", "data", f"each if [{col}] = null then null else #date(Number.IntegerDivide([{col}], 100), "
                                   f"Number.Mod([{col}], 100), 1)")


def competencia_texto(col: str) -> tuple[str, str, str]:
    """Texto "AAAA-MM" -> 1º dia do mês."""
    return ("competencia", "data", f"each if [{col}] = null then null else #date(Number.From(Text.Start([{col}], 4)), "
                                   f"Number.From(Text.End([{col}], 2)), 1)")


def nome_legivel(col: str, nova: str) -> tuple[str, str, str]:
    """'CONTROLE E FISCALIZACAO AMBIENTAL' -> 'Controle e fiscalizacao ambiental' (só a 1ª letra maiúscula).
    A origem vem sem acento; o texto fica como está, só sem a caixa alta que alarga o rótulo."""
    return (nova, "txt", f"each if [{col}] = null then null else Text.Upper(Text.Start([{col}], 1)) & "
                         f"Text.Lower(Text.Middle([{col}], 1))")


def faixa_sem_prefixo(col: str, nova: str) -> tuple[str, str, str]:
    """'3. 11 a 15 anos' -> '11 a 15 anos' (o número só serve para ordenar; a ordem vem da coluna original)."""
    return (nova, "txt", f'each if [{col}] = null then null else if Text.Contains([{col}], ". ") then '
                         f'Text.AfterDelimiter([{col}], ". ") else [{col}]')


def resumo(col: str, nova: str, limite: int = 240) -> tuple[str, str, str]:
    """Texto longo (objeto de contrato, licitação, PCA) cortado no fim de uma palavra perto de `limite` caracteres,
    com reticências: a tabela mostra o essencial sem linhas de 30 linhas; o texto inteiro segue na coluna original."""
    return (nova, "txt", f"each if [{col}] = null then null else if Text.Length([{col}]) <= {limite} then [{col}] "
                         f"else Text.BeforeDelimiter(Text.Start([{col}], {limite}), \" \", {{0, RelativePosition.FromEnd}}) "
                         f"& \"…\"")


def primeiro_de_janeiro(col: str = "ano") -> tuple[str, str, str]:
    return ("data_ref", "data", f"each if [{col}] = null then null else #date([{col}], 1, 1)")


NOMES = {"cadastro": "Cadastro de unidades", "contratos": "Contratos", "licitacoes": "Licitações", "pca": "PCA",
         "orcamento": "Orçamento (série anual e dotação)", "orcamento_mensal": "Execução mensal",
         "receitas": "Arrecadação", "siorg": "Estrutura (Siorg)", "viagens": "Viagens", "pessoas": "Pessoas",
         "lai": "Acesso à informação (LAI)", "sinaflor": "Sinaflor", "focos": "Focos de calor (INPE)",
         "deter": "Alertas DETER (INPE)", "prodes": "Desmatamento PRODES (INPE)",
         "autos": "Autos de infração", "embargos": "Embargos"}
NOMES_FONTES = ("Record.FieldOrDefault([" + ", ".join(f'{k} = "{v}"' for k, v in NOMES.items()) + "], [fonte], [fonte])")

# ------------------------------------------------------------------------------------------------ dimensões
M_CALENDARIO = f"""let
    Inicio = #date(2000, 1, 1),   // PRODES desde 2001 (ano PRODES de ago/2000 a jul/2001), focos desde 2003
    Dias = Duration.Days(#date({ANO_FIM_CALENDARIO}, 12, 31) - Inicio) + 1,
    Lista = List.Dates(Inicio, Dias, #duration(1, 0, 0, 0)),
    Base = Table.FromList(Lista, Splitter.SplitByNothing(), {{"data"}}),
    Tipada = Table.TransformColumnTypes(Base, {{{{"data", type date}}}}),
    Ano = Table.AddColumn(Tipada, "ano", each Date.Year([data]), Int64.Type),
    Mes = Table.AddColumn(Ano, "mes", each Date.Month([data]), Int64.Type),
    MesNome = Table.AddColumn(Mes, "mes_nome", each Date.ToText([data], "MMM", "pt-BR"), type text),
    MesRef = Table.AddColumn(MesNome, "mes_ref", each Date.StartOfMonth([data]), type date),
    MesAno = Table.AddColumn(MesRef, "mes_ano", each Date.ToText([data], "MMM/yy", "pt-BR"), type text),
    Ordem = Table.AddColumn(MesAno, "ordem_mes_ano", each [ano] * 100 + [mes], Int64.Type),
    Tri = Table.AddColumn(Ordem, "trimestre_ano", each Text.From([ano]) & " T" & Text.From(Date.QuarterOfYear([data])),
        type text),
    OrdemTri = Table.AddColumn(Tri, "ordem_trimestre", each [ano] * 10 + Date.QuarterOfYear([data]), Int64.Type),
    // ano PRODES: agosto a julho, com o nome do ano em que termina
    AnoProdes = Table.AddColumn(OrdemTri, "ano_prodes", each if [mes] >= 8 then [ano] + 1 else [ano], Int64.Type)
in
    AnoProdes"""

UFS = [("AC", "Acre", "Norte"), ("AL", "Alagoas", "Nordeste"), ("AM", "Amazonas", "Norte"), ("AP", "Amapá", "Norte"),
       ("BA", "Bahia", "Nordeste"), ("CE", "Ceará", "Nordeste"), ("DF", "Distrito Federal", "Centro-Oeste"),
       ("ES", "Espírito Santo", "Sudeste"), ("GO", "Goiás", "Centro-Oeste"), ("MA", "Maranhão", "Nordeste"),
       ("MG", "Minas Gerais", "Sudeste"), ("MS", "Mato Grosso do Sul", "Centro-Oeste"),
       ("MT", "Mato Grosso", "Centro-Oeste"), ("PA", "Pará", "Norte"), ("PB", "Paraíba", "Nordeste"),
       ("PE", "Pernambuco", "Nordeste"), ("PI", "Piauí", "Nordeste"), ("PR", "Paraná", "Sul"),
       ("RJ", "Rio de Janeiro", "Sudeste"), ("RN", "Rio Grande do Norte", "Nordeste"), ("RO", "Rondônia", "Norte"),
       ("RR", "Roraima", "Norte"), ("RS", "Rio Grande do Sul", "Sul"), ("SC", "Santa Catarina", "Sul"),
       ("SE", "Sergipe", "Nordeste"), ("SP", "São Paulo", "Sudeste"), ("TO", "Tocantins", "Norte")]
M_UF = ("let\n    Fonte = #table(type table [uf = text, nome_uf = text, regiao = text], {\n        "
        + ",\n        ".join(f'{{"{u}", "{n}", "{r}"}}' for u, n, r in UFS) + "\n    })\nin\n    Fonte")

# biomas do IBGE (focos de calor) e os recortes do PRODES e do DETER, que usam a Amazônia Legal
# bioma_grupo junta "Amazônia" e "Amazônia Legal": sem ele, filtrar um bioma deixaria de fora o PRODES ou os autos
BIOMAS = [("Amazônia", 1), ("Amazônia Legal", 2), ("Cerrado", 3), ("Caatinga", 4), ("Mata Atlântica", 5),
          ("Pampa", 6), ("Pantanal", 7), ("Costeiro e Marinho", 8), ("Mais de um bioma", 9), ("Sem informação", 10)]
GRUPO_BIOMA = {"Amazônia Legal": ("Amazônia", 1)}
M_BIOMA = ("let\n    Fonte = #table(type table [bioma = text, ordem_bioma = Int64.Type, bioma_grupo = text, "
           "ordem_grupo = Int64.Type], {\n        "
           + ",\n        ".join('{{"{}", {}, "{}", {}}}'.format(b, o, *GRUPO_BIOMA.get(b, (b, o))) for b, o in BIOMAS)
           + "\n    })\nin\n    Fonte")
# tipos de infração com cor própria no gráfico empilhado; os menores vão para "Demais tipos"
TIPOS_INFRACAO = ["Flora", "Fauna", "Pesca", "Cadastro Técnico Federal", "Administração Ambiental",
                  "Controle Ambiental", "Qualidade Ambiental"]

# números oficiais dos Relatórios de Gestão do Ibama (TCU, Acórdão 1.970/2017): poucos anos e atualização manual, por isso
# vão dentro do modelo, e não num CSV do branch `dados`
ARQ_RELATORIO_GESTAO = Path(__file__).resolve().parent.parent.parent / "config" / "multas_relatorio_gestao.csv"


def m_relatorio_gestao() -> str:
    with ARQ_RELATORIO_GESTAO.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    tipos = ", ".join(f"{c} = " + ("Int64.Type" if c == "ano" else "text" if c == "fonte" else "nullable number")
                      for c in linhas[0])
    corpo = ",\n        ".join("{" + ", ".join(f'"{v}"' if c == "fonte" else v or "null" for c, v in l.items()) + "}"
                              for l in linhas)
    return f"let\n    Fonte = #table(type table [{tipos}], {{\n        {corpo}\n    }})\nin\n    Fonte"


AREAS_EXTRAS = [("Sede", "Sede (unidades centrais)", "Sede e unidades centrais"),
                ("Não identificada", "Não identificada", "Outras"),
                ("Unidade antiga (hoje no ICMBio)", "Unidade antiga (hoje no ICMBio)", "Outras")]
M_AREA = f"""let
    Fonte = Csv.Document(Web.Contents("{URL}siorg/unidades.csv"), [Delimiter = ",", Encoding = 65001,
        QuoteStyle = QuoteStyle.Csv]),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Nivel1 = Table.SelectRows(Cabecalho, each [nivel] = "0" or [nivel] = "1"),
    Colunas = Table.SelectColumns(Nivel1, {{"sigla", "nome"}}),
    Nomes = Table.RenameColumns(Colunas, {{{{"sigla", "area_sigla"}}, {{"nome", "area_nome"}}}}),
    Presidencia = Table.ReplaceValue(Nomes, each [area_nome], each if [area_sigla] = "IBAMA" then
        "Presidência e unidades ligadas a ela" else [area_nome], Replacer.ReplaceValue, {{"area_nome"}}),
    Tipo = Table.AddColumn(Presidencia, "tipo_area", each if Text.StartsWith([area_sigla], "Supes-") then
        "Superintendência" else "Sede e unidades centrais", type text),
    Extras = #table(type table [area_sigla = text, area_nome = text, tipo_area = text], {{
        {", ".join(f'{{"{a}", "{b}", "{c}"}}' for a, b, c in AREAS_EXTRAS)}}}),
    Juntas = Table.Combine({{Tipo, Extras}}),
    Unicas = Table.Distinct(Juntas, {{"area_sigla"}})
in
    Unicas"""

TABELAS: list[Tabela] = [
    Tabela(CALENDARIO, None, ["data:data", "ano:int", "mes:int", "mes_nome", "mes_ref:data", "mes_ano",
                              "ordem_mes_ano:int", "trimestre_ano", "ordem_trimestre:int", "ano_prodes:int"],
           m=M_CALENDARIO, chave="data", datas=True,
           ordenar={"mes_nome": "mes", "mes_ano": "ordem_mes_ano", "trimestre_ano": "ordem_trimestre"},
           ocultas={"ordem_mes_ano", "ordem_trimestre"}),
    Tabela("UF", None, ["uf", "nome_uf", "regiao"], m=M_UF, chave="uf"),
    Tabela("Área", None, ["area_sigla", "area_nome", "tipo_area"], m=M_AREA, chave="area_sigla"),
    Tabela("Bioma", None, ["bioma", "ordem_bioma:int", "bioma_grupo", "ordem_grupo:int"], m=M_BIOMA, chave="bioma",
           ordenar={"bioma": "ordem_bioma", "bioma_grupo": "ordem_grupo"}, ocultas={"ordem_bioma", "ordem_grupo"}),
    Tabela("Unidade", "cadastro/uasgs.csv",
           ["codigo_uasg", "nome_uasg", "tipo_unidade", "uf", "municipio", "codigo_ibge", "codigo_orgao", "cnpj_orgao",
            "cnpj_uasg", "codigo_siorg", "uso_sisg", "ativa", "origem", "area_sigla"], chave="codigo_uasg"),
    # ---------------------------------------------------------------------------------------------- fatos
    Tabela("Fontes", "_status.csv",
           ["fonte", "situacao", "ultima_tentativa:dh", "ultima_coleta_ok:dh", "referencia", "tabelas:int",
            "linhas:int", "segundos:int", "mensagem"],
           derivadas=[("fonte_nome", "txt", "each " + NOMES_FONTES)]),
    Tabela("Orçamento anual", "orcamento/serie_anual.csv",
           ["ano:int", "empenhado:num", "liquidado:num", "pago:num", "ipca_fator:num", "base_precos",
            "empenhado_real:num", "liquidado_real:num", "pago_real:num", "ano_parcial"],
           derivadas=[primeiro_de_janeiro()]),
    Tabela("Orçamento por ação", "orcamento/orcamento_despesa.csv",
           ["id", "ano:int", "orgao_codigo", "orgao_nome", "uo_codigo", "uo_nome", "funcao_codigo", "funcao_nome",
            "subfuncao_codigo", "subfuncao_nome", "programa_codigo", "programa_nome", "acao_codigo", "acao_nome",
            "categoria_economica_codigo", "categoria_economica_nome", "grupo_despesa_codigo", "grupo_despesa_nome",
            "elemento_despesa_codigo", "elemento_despesa_nome", "dotacao_inicial:num", "dotacao_atualizada:num",
            "empenhado:num", "executado:num"],
           derivadas=[primeiro_de_janeiro(),
                      ("acao", "txt", 'each [acao_codigo] & " " & [acao_nome]')]),
    Tabela("Execução", "orcamento/execucao_mensal.csv",
           ["mes", "uf_ug", "codigo_ug", "nome_ug", "codigo_uo", "nome_uo", "programa_codigo", "programa_nome",
            "acao_codigo", "acao_nome", "po_codigo", "po_nome", "grupo_codigo", "grupo_nome", "elemento_codigo",
            "elemento_nome", "modalidade_codigo", "modalidade_nome", "emenda_codigo", "emenda_autor",
            "empenhado:num", "liquidado:num", "pago:num", "rap_inscritos:num", "rap_cancelados:num",
            "rap_pagos:num"],
           derivadas=[competencia_texto("mes"),
                      ("acao", "txt", 'each [acao_codigo] & " " & [acao_nome]'),
                      nome_legivel("acao_nome", "acao_nome_legivel"),
                      ("acao_rotulo", "txt", 'each [acao_codigo] & " · " & [acao_nome_legivel]'),
                      ("emenda", "txt", 'each if [emenda_codigo] = null then "Sem emenda" else "Emenda parlamentar"')]),
    Tabela("Contratos", "contratos/contratos_vigentes.csv",
           ["id_contrato", "codigo_ug", "nome_ug", "uf", "numero_contrato", "tipo", "eh_empenho:bool", "categoria",
            "subcategoria", "modalidade_compra", "numero_compra", "receita_despesa", "fornecedor_ni",
            "fornecedor_nome", "fornecedor_pf:bool", "processo", "objeto", "vigencia_inicio:data",
            "vigencia_fim:data", "ano_assinatura:int", "dias_para_vencer:int", "faixa_vencimento", "valor_global:num",
            "numero_parcelas:int", "valor_parcela:num", "valor_acumulado:num", "numero_controle_pncp",
            "data_inclusao:data", "alerta_qualidade"],
           derivadas=[faixa_sem_prefixo("faixa_vencimento", "prazo_vencimento"), resumo("objeto", "objeto_resumo")],
           ordenar={"prazo_vencimento": "faixa_vencimento"}),
    Tabela("Contratos (série)", "historico/contratos_serie.csv",
           ["mes_referencia", "codigo_ug", "uf", "categoria", "eh_empenho:bool", "qtde_contratos:int",
            "valor_global:num"], derivadas=[competencia_texto("mes_referencia")]),
    Tabela("Licitações", "licitacoes/contratacoes_14133.csv",
           ["numero_controle_pncp", "ano:int", "cnpj", "codigo_uasg", "nome_uasg", "uf", "municipio",
            "codigo_modalidade:int", "modalidade", "contratacao_direta:bool", "modo_disputa", "amparo_legal",
            "srp:bool", "numero_compra", "processo", "objeto", "situacao", "existe_resultado:bool",
            "orcamento_sigiloso", "data_publicacao:data", "data_abertura_propostas:data",
            "data_encerramento_propostas:data", "data_atualizacao:data", "valor_estimado:num",
            "valor_homologado:num"], derivadas=[resumo("objeto", "objeto_resumo")]),
    Tabela("PCA", "pca/pca_itens.csv",
           ["ano_pca:int", "cnpj", "codigo_uasg", "nome_uasg", "uf", "numero_artefato", "titulo_projeto",
            "descricao_projeto", "descricao_objeto_dfd", "tipo_item", "codigo_categoria_artefato",
            "codigo_item_catalogo", "item_catalogo", "grupo", "classe", "quantidade:num", "valor_unitario:num",
            "valor_total:num", "codigo_prioridade", "data_prevista_formalizacao:data", "data_inicio_processo:data",
            "data_fim_processo:data", "duracao_processo_dias:num", "codigo_status_execucao", "item_sustentavel",
            "data_publicacao_pncp:data", "chave"], derivadas=[resumo("descricao_objeto_dfd", "objeto_resumo")]),
    Tabela("Pessoas", "pessoas/forca_trabalho.csv",
           ["mes:int", "categoria", "em_exercicio_no_ibama", "situacao_vinculo", "grupo_cargo", "uf_exercicio",
            "uf_unidade", "area_sigla", "tipo_funcao", "nivel_funcao", "faixa_tempo_ibama",
            "faixa_tempo_servico_publico", "pessoas:int"],
           derivadas=[competencia_aaaamm("mes"), faixa_sem_prefixo("faixa_tempo_servico_publico", "tempo_servico"),
                      faixa_sem_prefixo("faixa_tempo_ibama", "tempo_ibama"),
                      ("funcao", "txt", 'each if [tipo_funcao] = "-11" or [tipo_funcao] = null then "Sem informação" '
                                        'else [tipo_funcao]')],
           ordenar={"tempo_servico": "faixa_tempo_servico_publico", "tempo_ibama": "faixa_tempo_ibama"}),
    Tabela("Pessoas mensal", "historico/pessoas_serie.csv",
           ["mes:int", "categoria", "pessoas:int", "ingressos_no_mes:int", "remuneracao_basica_bruta:num"],
           derivadas=[competencia_aaaamm("mes")]),
    Tabela("Folha", "pessoas/folha.csv",
           ["mes:int", "categoria", "grupo_cargo", "pessoas:int", "pessoas_com_pagamento:int",
            "remuneracao_basica_bruta:num", "gratificacao_natalina:num", "ferias:num", "outras_eventuais:num",
            "abate_teto:num", "remuneracao_apos_deducoes:num", "verbas_indenizatorias:num"],
           derivadas=[competencia_aaaamm("mes")]),
    Tabela("Estrutura", "siorg/unidades.csv",
           ["codigo", "codigo_pai", "sigla", "nome", "tipo", "codigo_categoria", "categoria", "area_atuacao",
            "nivel:int", "caminho", "codigo_nivel1", "sigla_nivel1", "nome_nivel1", "uf", "codigo_ibge_municipio",
            "normatizacao", "versao", "vigente_desde:data"]),
    Tabela("Alterações na estrutura", "historico/siorg_alteracoes.csv",
           ["data_deteccao:data", "codigo", "sigla", "nome", "sigla_nivel1", "alteracao", "antes", "depois"]),
    Tabela("Viagens", "viagens/viagens_resumo.csv",
           ["ano:int", "mes:int", "codigo_ug", "nome_ug", "uf_unidade", "situacao", "urgente", "ambito",
            "grupo_cargo", "antecedencia_passagem", "viagens:int", "qtde_diarias:num", "valor_diarias:num",
            "valor_passagens:num", "valor_outros:num", "valor_devolucao:num", "valor_total:num"],
           derivadas=[("data_ref", "data", "each if [ano] = null or [mes] = null then null else #date([ano], [mes], 1)"),
                      faixa_sem_prefixo("antecedencia_passagem", "antecedencia")],
           ordenar={"antecedencia": "antecedencia_passagem"}),
    Tabela("Destinos", "viagens/destinos.csv", ["ano:int", "pais", "uf", "cidade", "ambito", "trechos:int",
                                               "viagens:int"], derivadas=[primeiro_de_janeiro()]),
    Tabela("Arrecadação", "receitas/arrecadacao_mensal.csv",
           ["mes", "ano:int", "codigo_ug", "nome_ug", "categoria", "origem", "especie", "detalhamento", "grupo",
            "parcela", "previsto:num", "lancado:num", "realizado:num", "ipca_fator:num"],
           derivadas=[competencia_texto("mes"),
                      ("realizado_real", "num", "each if [ipca_fator] = null or [realizado] = null then null "
                                                "else [realizado] * [ipca_fator]"),
                      nome_legivel("detalhamento", "detalhamento_legivel")]),
    Tabela("LAI", "atividade_fim/lai_pedidos.csv",
           ["mes", "ano:int", "situacao", "decisao", "especificacao_decisao", "assunto", "origem", "prorrogado",
            "reencaminhado", "faixa_resposta", "no_prazo", "pedidos:int", "dias_resposta:int"],
           derivadas=[competencia_texto("mes"), faixa_sem_prefixo("faixa_resposta", "tempo_resposta")],
           ordenar={"tempo_resposta": "faixa_resposta"}),
    Tabela("Sinaflor", "atividade_fim/sinaflor.csv",
           ["ano:int", "mes:int", "mes_ref", "uf", "orgao_emissor", "tipo_atividade", "situacao", "bioma",
            "em_terra_indigena", "em_uc_federal", "em_uc_estadual", "emissor_ibama", "uf_emissor_ibama",
            "area_sigla", "autorizacoes:int", "area_ha:num", "alerta_qualidade"],
           derivadas=[competencia_texto("mes_ref")]),
    Tabela("Focos", "atividade_fim/focos_calor.csv", ["mes_ref", "uf", "bioma", "focos:int", "arquivo"],
           derivadas=[competencia_texto("mes_ref")]),
    Tabela("Brigadistas", "atividade_fim/brigadistas.csv",
           ["mes_ref", "uf", "unidade", "mes_ingresso", "brigadistas:int", "brigada"],
           derivadas=[competencia_texto("mes_ref"),
                      ("inicio_contrato", "txt", 'each if [mes_ingresso] = null then "Sem informação" else if '
                       'Text.Start([mes_ingresso], 4) = Text.Start([mes_ref], 4) then "Contratados no ano" else '
                       '"Contratados em ano anterior"')]),
    Tabela("Contratos de brigada", "atividade_fim/brigadistas_contratos.csv", ["mes_ingresso", "uf", "contratos:int"],
           derivadas=[competencia_texto("mes_ingresso")]),
    Tabela("Relatório de Gestão", None, ["ano:int", "autos_lavrados:num", "valor_lavrado:num", "pagos_do_ano:num",
                                         "valor_pago_do_ano:num", "valor_recolhido_no_ano:num", "fonte"],
           m=m_relatorio_gestao()),
    Tabela("DETER", "atividade_fim/deter_alertas.csv",
           ["mes_ref", "bioma", "uf", "classe", "grupo", "alertas:int", "area_km2:num", "area_uc_km2:num"],
           derivadas=[competencia_texto("mes_ref")]),
    Tabela("PRODES", "atividade_fim/prodes_desmatamento.csv",
           ["ano_prodes:int", "data_ref:data", "bioma", "uf", "area_km2:num", "poligonos:int", "feicoes_camada:int"]),
    Tabela("Autos", "atividade_fim/autos_infracao.csv",
           ["mes_ref", "uf", "tipo_infracao", "objeto", "bioma", "cancelado", "com_embargo", "autos:int",
            "valor_multas:num"],
           derivadas=[competencia_texto("mes_ref"),
                      ("tipo_grupo", "txt", "each if List.Contains({" + ", ".join(f'"{t}"' for t in TIPOS_INFRACAO)
                       + '}, [tipo_infracao]) then [tipo_infracao] else "Demais tipos"'),
                      ("ordem_tipo", "int", "each let p = List.PositionOf({" + ", ".join(f'"{t}"' for t in TIPOS_INFRACAO)
                       + "}, [tipo_infracao]) in if p < 0 then 99 else p")],
           ordenar={"tipo_grupo": "ordem_tipo"}, ocultas={"ordem_tipo"}),
    Tabela("Embargos", "atividade_fim/embargos.csv",
           ["mes_ref", "uf", "bioma", "objeto", "desmatamento", "termos:int", "termos_com_area:int", "area_ha:num"],
           derivadas=[competencia_texto("mes_ref")]),
]
POR_NOME = {t.nome: t for t in TABELAS}

# (tabela, coluna) -> (tabela, coluna), ativa
RELACOES = [
    ("Unidade", "uf", "UF", "uf", True),
    ("Unidade", "area_sigla", "Área", "area_sigla", True),
    ("Orçamento anual", "data_ref", CALENDARIO, "data", True),
    ("Orçamento por ação", "data_ref", CALENDARIO, "data", True),
    ("Execução", "competencia", CALENDARIO, "data", True),
    ("Execução", "codigo_ug", "Unidade", "codigo_uasg", True),
    ("Contratos", "vigencia_fim", CALENDARIO, "data", True),
    ("Contratos", "vigencia_inicio", CALENDARIO, "data", False),
    ("Contratos", "codigo_ug", "Unidade", "codigo_uasg", True),
    ("Contratos (série)", "competencia", CALENDARIO, "data", True),
    ("Contratos (série)", "codigo_ug", "Unidade", "codigo_uasg", True),
    ("Licitações", "data_publicacao", CALENDARIO, "data", True),
    ("Licitações", "codigo_uasg", "Unidade", "codigo_uasg", True),
    ("PCA", "data_prevista_formalizacao", CALENDARIO, "data", True),
    ("PCA", "codigo_uasg", "Unidade", "codigo_uasg", True),
    ("Pessoas", "competencia", CALENDARIO, "data", True),
    ("Pessoas", "uf_unidade", "UF", "uf", True),
    ("Pessoas", "area_sigla", "Área", "area_sigla", True),
    ("Pessoas mensal", "competencia", CALENDARIO, "data", True),
    ("Folha", "competencia", CALENDARIO, "data", True),
    ("Estrutura", "uf", "UF", "uf", True),
    ("Estrutura", "sigla_nivel1", "Área", "area_sigla", True),
    ("Alterações na estrutura", "data_deteccao", CALENDARIO, "data", True),
    ("Alterações na estrutura", "sigla_nivel1", "Área", "area_sigla", True),
    ("Viagens", "data_ref", CALENDARIO, "data", True),
    ("Viagens", "codigo_ug", "Unidade", "codigo_uasg", True),
    ("Destinos", "data_ref", CALENDARIO, "data", True),
    ("Arrecadação", "competencia", CALENDARIO, "data", True),   # sem UF e área: tudo cai na Matriz
    ("LAI", "competencia", CALENDARIO, "data", True),           # sem UF e área: o pedido vai ao órgão
    ("Sinaflor", "competencia", CALENDARIO, "data", True),
    ("Sinaflor", "uf", "UF", "uf", True),                       # UF do empreendimento
    ("Sinaflor", "area_sigla", "Área", "area_sigla", True),     # só as emitidas pelo Ibama têm área
    # contexto da atividade-fim (INPE), Brasil inteiro: UF e bioma, sem área do Ibama
    ("Focos", "competencia", CALENDARIO, "data", True),
    ("Focos", "uf", "UF", "uf", True),
    ("Focos", "bioma", "Bioma", "bioma", True),
    ("Brigadistas", "competencia", CALENDARIO, "data", True),   # UF da unidade da brigada; não tem bioma
    ("Brigadistas", "uf", "UF", "uf", True),
    ("Contratos de brigada", "competencia", CALENDARIO, "data", True),   # mês de início do contrato
    ("Contratos de brigada", "uf", "UF", "uf", True),
    ("DETER", "competencia", CALENDARIO, "data", True),
    ("DETER", "uf", "UF", "uf", True),
    ("DETER", "bioma", "Bioma", "bioma", True),
    ("PRODES", "data_ref", CALENDARIO, "data", True),           # ano PRODES (ago a jul) em 31/07
    ("PRODES", "uf", "UF", "uf", True),
    ("PRODES", "bioma", "Bioma", "bioma", True),
    # fiscalização do Ibama: UF e bioma da infração, sem área (a camada não diz a unidade que autuou)
    ("Autos", "competencia", CALENDARIO, "data", True),
    ("Autos", "uf", "UF", "uf", True),
    ("Autos", "bioma", "Bioma", "bioma", True),
    ("Embargos", "competencia", CALENDARIO, "data", True),
    ("Embargos", "uf", "UF", "uf", True),
    ("Embargos", "bioma", "Bioma", "bioma", True),
]

# ------------------------------------------------------------------------------------------------ medidas
MOEDA, INTEIRO, PCT, PP = '"R$" #,0', "#,0", "0.0%", "0.0"
MEDIDAS: list[tuple[str, str, str | None]] = []
CAL = q(CALENDARIO)


def m(nome: str, dax: str, fmt: str | None = None) -> str:
    MEDIDAS.append((nome, dax, fmt))
    return nome


def ref(fato: str, col: str) -> str:
    """Mês mais recente do fato dentro da seleção (slicers e filtros da página); sem filtro, o último."""
    return f"CALCULATE(MAX({q(fato)}[{col}]), ALLSELECTED())"


def no_ano(base: str, data_ref: str, filtros: str = "") -> str:
    return (f"VAR d = [{data_ref}] RETURN CALCULATE([{base}], REMOVEFILTERS({CAL}), "
            f"{CAL}[data] >= DATE(YEAR(d), 1, 1) && {CAL}[data] <= EOMONTH(d, 0){filtros})")


def ano_anterior(base: str, data_ref: str, filtros: str = "") -> str:
    return (f"VAR d = [{data_ref}] RETURN CALCULATE([{base}], REMOVEFILTERS({CAL}), "
            f"{CAL}[data] >= DATE(YEAR(d) - 1, 1, 1) && {CAL}[data] <= EOMONTH(EDATE(d, -12), 0){filtros})")


def no_mes(base: str, data_ref: str, meses_atras: int = 0, filtros: str = "") -> str:
    d = "d" if not meses_atras else f"EDATE(d, -{meses_atras})"
    return f"VAR d = [{data_ref}] RETURN CALCULATE([{base}], REMOVEFILTERS({CAL}), {CAL}[mes_ref] = {d}{filtros})"


def ultimos_12(serie: str, data_ref: str) -> str:
    """Minigráfico: a série mensal só nos 12 meses até a data de referência."""
    return (f"VAR u = [{data_ref}] VAR d = MAX({CAL}[mes_ref]) RETURN "
            f"IF(d > EDATE(u, -12) && d <= u, [{serie}])")


def movel_12(base: str, data_ref: str, fato: str, col: str, media: bool = False, inicio: str | None = None) -> str:
    """Soma (ou média mensal) dos 12 meses que terminam no mês do eixo. Contra picos de lançamentos pontuais
    (empenho em janeiro, multa grande num mês só) e para a tendência das séries sazonais. Em branco depois do último
    mês com dado e nos 11 primeiros meses da série (janela incompleta pareceria queda). inicio: data DAX mínima."""
    p = f"CALCULATE(MIN({q(fato)}[{col}]), REMOVEFILTERS({CAL}))"
    if inicio:
        p = f"MAX({p}, {inicio})"
    valor = (f"CALCULATE([{base}], REMOVEFILTERS({CAL}), {CAL}[data] > EOMONTH(d, -12) && "
             f"{CAL}[data] <= EOMONTH(d, 0))")
    if media:
        valor = f"DIVIDE({valor}, 12)"
    return (f"VAR d = MAX({CAL}[mes_ref]) VAR u = [{data_ref}] VAR p = {p} "
            f"RETURN IF(ISBLANK(u) || d > u || d < EDATE(DATE(YEAR(p), MONTH(p), 1), 11), BLANK(), {valor})")


def texto(nome_medida: str, tipo: str) -> str:
    """Valor formatado para cartão: "R$ 2,66 bi", "5.743", "92,1%" (sem cortar nem arredondar demais)."""
    v = f"[{nome_medida}]"
    if tipo == "moeda":
        corpo = ('"R$ " & IF(ABS(v) >= 1E9, FORMAT(v / 1E9, "#,0.00", "pt-BR") & " bi", '
                 'IF(ABS(v) >= 1E6, FORMAT(v / 1E6, "#,0.0", "pt-BR") & " mi", '
                 'IF(ABS(v) >= 1E3, FORMAT(v / 1E3, "#,0.0", "pt-BR") & " mil", FORMAT(v, "#,0", "pt-BR"))))')
    elif tipo == "pct":
        corpo = 'FORMAT(v, "0.0%", "pt-BR")'
    else:
        corpo = 'FORMAT(v, "#,0", "pt-BR")'
    return m(f"{nome_medida} (texto)", f'VAR v = {v} RETURN IF(ISBLANK(v), "sem dado", {corpo})')


def variacao(nome: str, atual: str, anterior: str, sentido: str, pontos: bool = False,
             contra: str = "sobre o ano anterior") -> tuple[str, str]:
    """Texto com seta e cor (navy favorável, terra desfavorável, cinza neutro). A seta e as palavras levam
    o sentido; a cor só reforça (regra de daltonismo da skill)."""
    calc = "a - b" if pontos else "DIVIDE(a - b, ABS(b))"
    fmt = 'FORMAT(ABS(v) * 100, "0.0", "pt-BR") & " p.p."' if pontos else 'FORMAT(ABS(v), "0.0%", "pt-BR")'
    t = m(f"Var {nome} (texto)",
          f"VAR a = [{atual}] VAR b = [{anterior}] VAR v = {calc} RETURN "
          f'IF(ISBLANK(a) || ISBLANK(b) || b = 0, "sem base de comparação", '
          f'IF(v >= 0, "▲ ", "▼ ") & {fmt} & " {contra}")')
    favoravel, desfavoravel = (NAVY, TERRA) if sentido == "+" else (TERRA, NAVY)
    if sentido == "0":
        favoravel = desfavoravel = CINZA_ESCURO
    c = m(f"Var {nome} (cor)",
          f"VAR a = [{atual}] VAR b = [{anterior}] VAR v = {calc} RETURN "
          f'IF(ISBLANK(a) || ISBLANK(b) || b = 0, "{CINZA_ESCURO}", IF(v >= 0, "{favoravel}", "{desfavoravel}"))')
    return t, c


def kf(filtros: str) -> str:
    """Filtros booleanos de CALCULATE dentro de KEEPFILTERS: sem isso, um gráfico ou filtro que fatie a mesma coluna
    é sobrescrito (ex.: "Com função" por tipo de função repetia o total em todas as barras)."""
    partes, nivel, atual = [], 0, ""
    for ch in filtros:   # separa só nas vírgulas de fora de {...} e (...)
        nivel += ch in "{(" and 1 or (-1 if ch in "})" else 0)
        if ch == "," and nivel == 0:
            partes.append(atual)
            atual = ""
        else:
            atual += ch
    partes.append(atual)
    return ", ".join(f"KEEPFILTERS({f.strip()})" for f in partes if f.strip())


def montar_medidas() -> None:
    MEDIDAS.clear()
    # ---- fontes e cabeçalho
    m("Coleta em", 'FORMAT(MAX(Fontes[ultima_tentativa]), "dd/mm/yyyy hh:nn")')
    m("Fontes em dia", 'FORMAT(CALCULATE(COUNTROWS(Fontes), Fontes[situacao] = "atualizado"), "0") & " de " & '
                       'FORMAT(COUNTROWS(Fontes), "0") & " fontes atualizadas"')
    m("Período", f'IF(ISFILTERED({CAL}[ano]) || ISFILTERED({CAL}[mes_nome]), "Período filtrado: " & '
                 f'CONCATENATEX(VALUES({CAL}[ano]), {CAL}[ano], ", ", {CAL}[ano], ASC), '
                 f'BLANK())')
    for fonte in ("orcamento", "orcamento_mensal", "pessoas", "contratos", "licitacoes", "pca", "viagens", "siorg",
                  "receitas", "lai", "sinaflor", "focos", "deter", "prodes", "autos", "embargos"):
        m(f"Origem {fonte}", f'"Dado de origem até " & CALCULATE(MAX(Fontes[referencia]), Fontes[fonte] = "{fonte}")')

    # ---- orçamento: execução mensal (responde a UF e área) e orçamento da despesa (nacional)
    m("Ref execução", ref("Execução", "competencia"), "mmm/yyyy")
    m("Ano do orçamento", "YEAR([Ref execução])", "0")
    for col, rot in (("empenhado", "Empenhado"), ("liquidado", "Liquidado"), ("pago", "Pago"),
                     ("rap_pagos", "RAP pagos")):
        m(f"{rot} (mês)", f"SUM('Execução'[{col}])", MOEDA)
        m(f"{rot} no ano", no_ano(f"{rot} (mês)", "Ref execução"), MOEDA)
        m(f"{rot} no ano anterior", ano_anterior(f"{rot} (mês)", "Ref execução"), MOEDA)
        texto(f"{rot} no ano", "moeda")
        variacao(rot, f"{rot} no ano", f"{rot} no ano anterior", "+")
        m(f"{rot} (12 meses)", ultimos_12(f"{rot} (mês)", "Ref execução"), MOEDA)
        if rot in ("Liquidado", "Pago"):   # o empenho fica de fora: ver o gráfico em paginas.orcamento
            m(f"{rot} (12 meses móveis)", movel_12(f"{rot} (mês)", "Ref execução", "Execução", "competencia"),
              MOEDA)
    sem_local = "REMOVEFILTERS('Unidade'), REMOVEFILTERS('UF'), REMOVEFILTERS('Área')"
    for col, rot in (("dotacao_atualizada", "Dotação atualizada"), ("dotacao_inicial", "Dotação inicial")):
        m(rot, f"VAR a = [Ano do orçamento] RETURN CALCULATE(SUM('Orçamento por ação'[{col}]), "
               f"REMOVEFILTERS({CAL}), 'Orçamento por ação'[ano] = a)", MOEDA)
        m(f"{rot} do ano anterior", f"VAR a = [Ano do orçamento] - 1 RETURN CALCULATE(SUM('Orçamento por ação'"
                                    f"[{col}]), REMOVEFILTERS({CAL}), 'Orçamento por ação'[ano] = a)", MOEDA)
    texto("Dotação atualizada", "moeda")
    variacao("Dotação atualizada", "Dotação atualizada", "Dotação atualizada do ano anterior", "+",
             contra="sobre o ano anterior")
    m("Dotação por ação", "SUM('Orçamento por ação'[dotacao_atualizada])", MOEDA)
    m("Empenhado por ação", "SUM('Orçamento por ação'[empenhado])", MOEDA)
    for rot in ("Empenhado", "Pago"):
        m(f"% {rot.lower()}", f"DIVIDE(CALCULATE([{rot} no ano], {sem_local}), [Dotação atualizada])", PCT)
        m(f"% {rot.lower()} no ano anterior", f"DIVIDE(CALCULATE([{rot} no ano anterior], {sem_local}), "
                                              f"[Dotação atualizada do ano anterior])", PCT)
        texto(f"% {rot.lower()}", "pct")
        variacao(f"% {rot.lower()}", f"% {rot.lower()}", f"% {rot.lower()} no ano anterior", "+", pontos=True)
    for rot, delta in (("ano de referência", 0), ("ano anterior", 1)):
        corte = ("IF(a = YEAR(u) && mm > MONTH(u), BLANK(), " if delta == 0 else "(")
        m(f"Empenhado acumulado ({rot})",
          f"VAR u = [Ref execução] VAR a = YEAR(u) - {delta} VAR mm = MAX({CAL}[mes]) RETURN {corte}"
          f"CALCULATE([Empenhado (mês)], REMOVEFILTERS({CAL}), {CAL}[ano] = a, {CAL}[mes] <= mm))", MOEDA)
    m("Pago (valores correntes)", "SUM('Orçamento anual'[pago])", MOEDA)
    m("Pago (a preços de hoje)", "SUM('Orçamento anual'[pago_real])", MOEDA)
    m("Base do IPCA", "\"Valores de cada ano corrigidos para \" & MAX('Orçamento anual'[base_precos]) & \" pelo IPCA\"")

    # ---- pessoas: estoque no mês de referência
    m("Ref pessoas", ref("Pessoas", "competencia"), "mmm/yyyy")
    m("Pessoas (soma)", "SUM(Pessoas[pessoas])", INTEIRO)
    grupos = {
        "Pessoas no Ibama": 'Pessoas[em_exercicio_no_ibama] = "Sim"',
        "Efetivos": 'Pessoas[categoria] = "Efetivo"',
        "Brigadistas": 'Pessoas[categoria] = "Temporário: brigadista"',
        "Requisitados": 'Pessoas[categoria] = "Requisitado ou em exercício vindo de outro órgão"',
        "Cedidos": 'Pessoas[categoria] = "Cedido a outro órgão"',
        "Com função": 'Pessoas[em_exercicio_no_ibama] = "Sim", Pessoas[tipo_funcao] <> "Sem função"',
    }
    for nome, filtro in grupos.items():
        m(f"{nome} (mês)", f"CALCULATE([Pessoas (soma)], {kf(filtro)})", INTEIRO)
        m(nome, no_mes(f"{nome} (mês)", "Ref pessoas"), INTEIRO)
        m(f"{nome} há 12 meses", no_mes(f"{nome} (mês)", "Ref pessoas", 12), INTEIRO)
        texto(nome, "inteiro")
        variacao(nome, nome, f"{nome} há 12 meses", "0", contra="em 12 meses")
        m(f"{nome} (12 meses)", ultimos_12(f"{nome} (mês)", "Ref pessoas"), INTEIRO)
        m(f"{nome} (média 12 meses)", movel_12(f"{nome} (mês)", "Ref pessoas", "Pessoas", "competencia", True),
          INTEIRO)
    # UF vazia (cedidos e requisitados sem unidade) fica fora do gráfico por UF: o rótulo "(Em branco)" saía cortado
    m("Pessoas por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Pessoas no Ibama])", INTEIRO)
    m("Ingressos no mês", "SUM('Pessoas mensal'[ingressos_no_mes])", INTEIRO)
    m("Ref folha", ref("Folha", "competencia"), "mmm/yyyy")
    m("Folha (mês)", "SUM(Folha[remuneracao_basica_bruta])", MOEDA)
    m("Pessoas na folha (mês)", "SUM(Folha[pessoas])", INTEIRO)
    m("Folha do mês", no_mes("Folha (mês)", "Ref folha"), MOEDA)
    m("Pessoas na folha", no_mes("Pessoas na folha (mês)", "Ref folha"), INTEIRO)
    m("Remuneração média", "DIVIDE([Folha do mês], [Pessoas na folha])", MOEDA)

    # ---- contratos: retrato de hoje (o filtro de período não muda o estoque de vigentes)
    vig = f"REMOVEFILTERS({CAL}), Contratos[eh_empenho] = FALSE()"
    m("Contratos vigentes", f"CALCULATE(COUNTROWS(Contratos), {vig})", INTEIRO)
    m("Valor global vigente", f"CALCULATE(SUM(Contratos[valor_global]), {vig})", MOEDA)
    m("Vencem em 30 dias", f"CALCULATE(COUNTROWS(Contratos), {vig}, Contratos[dias_para_vencer] <= 30)", INTEIRO)
    m("Vencem em 90 dias", f"CALCULATE(COUNTROWS(Contratos), {vig}, Contratos[dias_para_vencer] <= 90)", INTEIRO)
    for nome in ("Contratos vigentes", "Vencem em 30 dias", "Vencem em 90 dias"):
        texto(nome, "inteiro")
    texto("Valor global vigente", "moeda")
    m("Ref contratos (série)", ref("Contratos (série)", "competencia"), "mmm/yyyy")
    m("Vigentes (série)", "CALCULATE(SUM('Contratos (série)'[qtde_contratos]), "
                          "'Contratos (série)'[eh_empenho] = FALSE())", INTEIRO)
    m("Vigentes há 12 meses", no_mes("Vigentes (série)", "Ref contratos (série)", 12), INTEIRO)
    m("Vigentes no último retrato", no_mes("Vigentes (série)", "Ref contratos (série)"), INTEIRO)
    variacao("Contratos vigentes", "Vigentes no último retrato", "Vigentes há 12 meses", "0", contra="em 12 meses")
    hoje_mes = "DATE(YEAR(TODAY()), MONTH(TODAY()), 1)"
    janela = f"VAR i = MIN({CAL}[data]) RETURN IF(i >= {hoje_mes} && i < EDATE({hoje_mes}, 24), "
    m("Contratos a vencer", f"{janela}CALCULATE(COUNTROWS(Contratos), Contratos[eh_empenho] = FALSE()))", INTEIRO)
    m("Valor a vencer", f"{janela}CALCULATE(SUM(Contratos[valor_global]), Contratos[eh_empenho] = FALSE()))", MOEDA)
    m("Contratos por ano de início", f"IF(NOT ISBLANK(SELECTEDVALUE({CAL}[ano])), CALCULATE(COUNTROWS(Contratos), "
                                     f"USERELATIONSHIP(Contratos[vigencia_inicio], {CAL}[data]), "
                                     "Contratos[eh_empenho] = FALSE()))", INTEIRO)
    m("Valor dos 10 maiores fornecedores", "IF(RANKX(ALLSELECTED(Contratos[fornecedor_nome]), "
                                           "[Valor global vigente]) <= 10, [Valor global vigente])", MOEDA)
    m("% do valor nos 10 maiores", "DIVIDE(SUMX(TOPN(10, VALUES(Contratos[fornecedor_nome]), "
                                   "[Valor global vigente]), [Valor global vigente]), [Valor global vigente])", PCT)
    texto("% do valor nos 10 maiores", "pct")

    # ---- licitações
    m("Ref licitações", ref("Licitações", "data_publicacao"), "dd/mm/yyyy")
    m("Contratações (período)", "COUNTROWS('Licitações')", INTEIRO)
    m("Contratações diretas (período)", "CALCULATE(COUNTROWS('Licitações'), "
                                        "KEEPFILTERS('Licitações'[contratacao_direta] = TRUE()))",
      INTEIRO)
    # valor estimado incoerente (mesma regra de coletores/licitacoes.py, alerta_qualidade) fica fora da soma
    m("Valor estimado (período)", "SUMX(FILTER('Licitações', NOT('Licitações'[valor_estimado] > 10000000000 || "
      "('Licitações'[valor_homologado] > 0 && 'Licitações'[valor_estimado] > 100 * 'Licitações'[valor_homologado]))), "
      "'Licitações'[valor_estimado])", MOEDA)
    m("Valor homologado (período)", "SUM('Licitações'[valor_homologado])", MOEDA)
    m("% contratação direta (período)", "DIVIDE([Contratações diretas (período)], [Contratações (período)])", PCT)
    for base, rot, tipo in (("Contratações (período)", "Contratações no ano", "inteiro"),
                            ("Contratações diretas (período)", "Contratações diretas no ano", "inteiro"),
                            ("Valor estimado (período)", "Valor estimado no ano", "moeda"),
                            ("Valor homologado (período)", "Valor homologado no ano", "moeda")):
        m(rot, no_ano(base, "Ref licitações"), MOEDA if tipo == "moeda" else INTEIRO)
        m(f"{rot} (ano anterior)", ano_anterior(base, "Ref licitações"), MOEDA if tipo == "moeda" else INTEIRO)
        texto(rot, tipo)
    variacao("Contratações no ano", "Contratações no ano", "Contratações no ano (ano anterior)", "0")
    variacao("Valor estimado no ano", "Valor estimado no ano", "Valor estimado no ano (ano anterior)", "0")
    m("% contratação direta", "DIVIDE([Contratações diretas no ano], [Contratações no ano])", PCT)
    m("% contratação direta (ano anterior)", "DIVIDE([Contratações diretas no ano (ano anterior)], "
                                             "[Contratações no ano (ano anterior)])", PCT)
    texto("% contratação direta", "pct")
    variacao("% contratação direta", "% contratação direta", "% contratação direta (ano anterior)", "-", pontos=True)
    m("Contratações (12 meses)", ultimos_12("Contratações (período)", "Ref licitações"), INTEIRO)
    for base in ("Valor estimado", "Valor homologado"):
        m(f"{base} (12 meses móveis)", movel_12(f"{base} (período)", "Ref licitações", "Licitações",
                                                "data_publicacao"), MOEDA)

    # ---- PCA: sem filtro de ano, o ano corrente
    m("Ano do PCA", f"IF(ISFILTERED({CAL}[ano]), MAX({CAL}[ano]), YEAR(TODAY()))", "0")
    m("Itens do PCA", f"VAR a = [Ano do PCA] RETURN CALCULATE(COUNTROWS(PCA), REMOVEFILTERS({CAL}), PCA[ano_pca] = a)",
      INTEIRO)
    m("Valor planejado", f"VAR a = [Ano do PCA] RETURN CALCULATE(SUM(PCA[valor_total]), REMOVEFILTERS({CAL}), "
                         "PCA[ano_pca] = a)", MOEDA)
    m("Valor planejado do ano anterior", f"VAR a = [Ano do PCA] - 1 RETURN CALCULATE(SUM(PCA[valor_total]), "
                                         f"REMOVEFILTERS({CAL}), PCA[ano_pca] = a)", MOEDA)
    texto("Itens do PCA", "inteiro")
    texto("Valor planejado", "moeda")
    variacao("Valor planejado", "Valor planejado", "Valor planejado do ano anterior", "0", contra="sobre o PCA anterior")
    m("Valor planejado (todos os anos)", f"CALCULATE(SUM(PCA[valor_total]), REMOVEFILTERS({CAL}))", MOEDA)
    m("Valor planejado (período)", "VAR a = [Ano do PCA] RETURN CALCULATE(SUM(PCA[valor_total]), PCA[ano_pca] = a)",
      MOEDA)
    m("Itens planejados (período)", "VAR a = [Ano do PCA] RETURN CALCULATE(COUNTROWS(PCA), PCA[ano_pca] = a)", INTEIRO)

    # ---- viagens
    m("Ref viagens", ref("Viagens", "data_ref"), "mmm/yyyy")
    for col, rot, tipo in (("viagens", "Viagens", "inteiro"), ("valor_total", "Gasto com viagens", "moeda"),
                           ("valor_diarias", "Diárias", "moeda"), ("valor_passagens", "Passagens", "moeda")):
        m(f"{rot} (mês)", f"SUM(Viagens[{col}])", INTEIRO if tipo == "inteiro" else MOEDA)
        m(f"{rot} no ano", no_ano(f"{rot} (mês)", "Ref viagens"), INTEIRO if tipo == "inteiro" else MOEDA)
        m(f"{rot} no ano anterior", ano_anterior(f"{rot} (mês)", "Ref viagens"), INTEIRO if tipo == "inteiro" else MOEDA)
        texto(f"{rot} no ano", tipo)
        m(f"{rot} (12 meses)", ultimos_12(f"{rot} (mês)", "Ref viagens"), INTEIRO if tipo == "inteiro" else MOEDA)
        m(f"{rot} (média 12 meses)", movel_12(f"{rot} (mês)", "Ref viagens", "Viagens", "data_ref", True),
          INTEIRO if tipo == "inteiro" else MOEDA)
    variacao("Viagens", "Viagens no ano", "Viagens no ano anterior", "0")
    variacao("Gasto com viagens", "Gasto com viagens no ano", "Gasto com viagens no ano anterior", "-")
    urg, com_info = 'Viagens[urgente] = "Sim"', 'Viagens[urgente] IN {"Sim", "Não"}'
    faixas_ate10 = '{"1. até 5 dias", "2. 6 a 10 dias"}'
    faixas_com = '{"1. até 5 dias", "2. 6 a 10 dias", "3. 11 a 20 dias", "4. 21 a 30 dias", "5. mais de 30 dias"}'
    m("% urgentes (período)", f"DIVIDE(CALCULATE([Viagens (mês)], {kf(urg)}), CALCULATE([Viagens (mês)], "
                              f"{kf(com_info)}))", PCT)
    m("% passagem até 10 dias (período)", f"DIVIDE(CALCULATE([Viagens (mês)], KEEPFILTERS(Viagens[antecedencia_passagem] "
                                          f"IN {faixas_ate10})), CALCULATE([Viagens (mês)], KEEPFILTERS("
                                          f"Viagens[antecedencia_passagem] IN {faixas_com})))", PCT)
    # só viagens com passagem emitida: as sem passagem (cerca de 80%) escondiam as faixas de antecedência
    m("Viagens com passagem (mês)", f"CALCULATE([Viagens (mês)], KEEPFILTERS(Viagens[antecedencia_passagem] IN "
                                   f"{faixas_com}))", INTEIRO)
    for base, rot in (("% urgentes (período)", "% urgentes"), ("% passagem até 10 dias (período)",
                                                               "% passagem até 10 dias")):
        m(rot, no_ano(base, "Ref viagens"), PCT)
        m(f"{rot} (ano anterior)", ano_anterior(base, "Ref viagens"), PCT)
        texto(rot, "pct")
        variacao(rot, rot, f"{rot} (ano anterior)", "-", pontos=True)
        m(f"{rot} (12 meses)", ultimos_12(base, "Ref viagens"), PCT)
    # unidades protegidas por sigilo não têm UF: ficam fora do gráfico por UF (o rótulo "(Em branco)" saía cortado)
    m("Viagens por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Viagens no ano])", INTEIRO)
    m("Viagens ao destino", f"VAR a = YEAR([Ref viagens]) RETURN CALCULATE(SUM(Destinos[viagens]), "
                            f"REMOVEFILTERS({CAL}), Destinos[ano] = a)", INTEIRO)

    m("Viagens ao destino (10 maiores)", "IF(RANKX(ALLSELECTED(Destinos[cidade]), [Viagens ao destino]) <= 10, "
                                         "[Viagens ao destino])", INTEIRO)

    # ---- estrutura
    m("Unidades", "COUNTROWS(Estrutura)", INTEIRO)
    m("Unidades de 1º nível", "CALCULATE(COUNTROWS(Estrutura), Estrutura[nivel] = 1)", INTEIRO)
    m("Superintendências", 'CALCULATE(COUNTROWS(Estrutura), LEFT(Estrutura[sigla], 6) = "Supes-")', INTEIRO)
    m("Alterações detectadas", "COUNTROWS('Alterações na estrutura') + 0", INTEIRO)
    for nome in ("Unidades", "Unidades de 1º nível", "Superintendências", "Alterações detectadas"):
        texto(nome, "inteiro")
    m("Sem alterações", "IF(COUNTROWS('Alterações na estrutura') = 0, \"Nenhuma alteração detectada desde o "
                        "primeiro retrato (22/12/2026). As mudanças aparecem aqui quando o Siorg muda.\", \"\")")

    # ---- arrecadação (receitas próprias; só a Matriz, não responde a UF e área)
    m("Ref arrecadação", ref("Arrecadação", "competencia"), "mmm/yyyy")
    grupos_rec = {"Arrecadado": "", "Multas": ", KEEPFILTERS('Arrecadação'[grupo] IN {\"Multas ambientais\", "
                                              "\"Multas (legislação específica)\"})",
                  "TCFA": ", KEEPFILTERS('Arrecadação'[grupo] = \"TCFA\")"}
    for rot, filtro in grupos_rec.items():
        m(f"{rot} (mês)", f"CALCULATE(SUM('Arrecadação'[realizado]){filtro})", MOEDA)
        m(f"{rot} arrecadado no ano" if rot != "Arrecadado" else "Arrecadado no ano",
          no_ano(f"{rot} (mês)", "Ref arrecadação"), MOEDA)
    for rot in ("Arrecadado", "Multas", "TCFA"):
        nome = "Arrecadado no ano" if rot == "Arrecadado" else f"{rot} arrecadado no ano"
        m(f"{nome} (ano anterior)", ano_anterior(f"{rot} (mês)", "Ref arrecadação"), MOEDA)
        texto(nome, "moeda")
        variacao(nome, nome, f"{nome} (ano anterior)", "0")
        m(f"{rot} (12 meses)", ultimos_12(f"{rot} (mês)", "Ref arrecadação"), MOEDA)
    m("Arrecadado (mês, desde 2016)", f"IF(MAX({CAL}[ano]) >= 2016, [Arrecadado (mês)])", MOEDA)
    m("Previsto no ano", f"VAR a = YEAR([Ref arrecadação]) RETURN CALCULATE(SUM('Arrecadação'[previsto]), "
                         f"REMOVEFILTERS({CAL}), 'Arrecadação'[ano] = a)", MOEDA)
    m("Previsto (período)", "SUM('Arrecadação'[previsto])", MOEDA)
    m("Arrecadado (período)", "SUM('Arrecadação'[realizado])", MOEDA)
    m("Arrecadado (a preços de hoje)", "SUM('Arrecadação'[realizado_real])", MOEDA)
    m("% da previsão", "DIVIDE([Arrecadado no ano], [Previsto no ano])", PCT)
    m("% da previsão (ano anterior)", f"VAR a = YEAR([Ref arrecadação]) - 1 RETURN DIVIDE([Arrecadado no ano "
                                      f"(ano anterior)], CALCULATE(SUM('Arrecadação'[previsto]), REMOVEFILTERS({CAL}), "
                                      f"'Arrecadação'[ano] = a))", PCT)
    texto("% da previsão", "pct")
    variacao("% da previsão", "% da previsão", "% da previsão (ano anterior)", "+", pontos=True)
    for rot, delta in (("ano de referência", 0), ("ano anterior", 1)):
        corte = ("IF(a = YEAR(u) && mm > MONTH(u), BLANK(), " if delta == 0 else "(")
        m(f"Arrecadado acumulado ({rot})",
          f"VAR u = [Ref arrecadação] VAR a = YEAR(u) - {delta} VAR mm = MAX({CAL}[mes]) RETURN {corte}"
          f"CALCULATE([Arrecadado (mês)], REMOVEFILTERS({CAL}), {CAL}[ano] = a, {CAL}[mes] <= mm))", MOEDA)

    # ---- LAI: pedidos de acesso à informação (sem UF e área)
    m("Ref LAI", ref("LAI", "competencia"), "mmm/yyyy")
    respondidos = "KEEPFILTERS(LAI[faixa_resposta] <> \"5. Sem resposta\")"
    m("Pedidos LAI (mês)", "SUM(LAI[pedidos])", INTEIRO)
    m("Pedidos LAI no ano", no_ano("Pedidos LAI (mês)", "Ref LAI"), INTEIRO)
    m("Pedidos LAI no ano anterior", ano_anterior("Pedidos LAI (mês)", "Ref LAI"), INTEIRO)
    texto("Pedidos LAI no ano", "inteiro")
    variacao("Pedidos LAI", "Pedidos LAI no ano", "Pedidos LAI no ano anterior", "0")
    m("Pedidos LAI (12 meses)", ultimos_12("Pedidos LAI (mês)", "Ref LAI"), INTEIRO)
    m("Pedidos LAI (média 12 meses)", movel_12("Pedidos LAI (mês)", "Ref LAI", "LAI", "competencia", True), INTEIRO)
    m("% no prazo (período)", "DIVIDE(CALCULATE([Pedidos LAI (mês)], KEEPFILTERS(LAI[no_prazo] = \"Sim\")), "
                              "CALCULATE([Pedidos LAI (mês)], KEEPFILTERS(LAI[no_prazo] IN {\"Sim\", \"Não\"})))", PCT)
    m("Tempo médio de resposta (período)", f"DIVIDE(SUM(LAI[dias_resposta]), CALCULATE([Pedidos LAI (mês)], "
                                           f"{respondidos}))", "0.0")
    for decisao, rot in (("Acesso Concedido", "% acesso concedido"), ("Acesso Negado", "% acesso negado")):
        m(f"{rot} (período)", f"DIVIDE(CALCULATE([Pedidos LAI (mês)], KEEPFILTERS(LAI[decisao] = \"{decisao}\")), "
                              f"CALCULATE([Pedidos LAI (mês)], {respondidos}))", PCT)
    for base, rot, sentido in (("% no prazo (período)", "% no prazo", "+"),
                               ("% acesso concedido (período)", "% acesso concedido", "+"),
                               ("% acesso negado (período)", "% acesso negado", "-")):
        m(rot, no_ano(base, "Ref LAI"), PCT)
        m(f"{rot} (ano anterior)", ano_anterior(base, "Ref LAI"), PCT)
        texto(rot, "pct")
        variacao(rot, rot, f"{rot} (ano anterior)", sentido, pontos=True)
        m(f"{rot} (12 meses)", ultimos_12(base, "Ref LAI"), PCT)
    m("Tempo médio de resposta", no_ano("Tempo médio de resposta (período)", "Ref LAI"), "0.0")
    m("Tempo médio de resposta (ano anterior)", ano_anterior("Tempo médio de resposta (período)", "Ref LAI"), "0.0")
    m("Tempo médio de resposta (texto)", 'VAR v = [Tempo médio de resposta] RETURN IF(ISBLANK(v), "sem dado", '
                                         'FORMAT(v, "0.0", "pt-BR") & " dias")')
    variacao("Tempo médio de resposta", "Tempo médio de resposta", "Tempo médio de resposta (ano anterior)", "-")
    m("Tempo médio de resposta (12 meses)", ultimos_12("Tempo médio de resposta (período)", "Ref LAI"), "0.0")
    m("Assuntos LAI (10 maiores)", "IF(RANKX(ALLSELECTED(LAI[assunto]), [Pedidos LAI no ano]) <= 10, "
                                   "[Pedidos LAI no ano])", INTEIRO)

    # ---- Sinaflor: país inteiro (exceção ao recorte), com o que o Ibama emitiu à parte
    m("Ref Sinaflor", ref("Sinaflor", "competencia"), "mmm/yyyy")
    ibama = "KEEPFILTERS(Sinaflor[emissor_ibama] = \"Sim\")"
    # área implausível na origem (coletores/sinaflor.py, alerta_qualidade) fica fora das somas de área
    area_ok = "KEEPFILTERS(Sinaflor[alerta_qualidade] = BLANK())"
    sem_manejo = f"KEEPFILTERS(Sinaflor[tipo_atividade] <> \"PMFS/POA\"), {area_ok}"
    manejo = f"KEEPFILTERS(Sinaflor[tipo_atividade] = \"PMFS/POA\"), {area_ok}"
    series_sf = {
        "Autorizações": ("SUM(Sinaflor[autorizacoes])", INTEIRO, "inteiro"),
        "Área autorizada": (f"CALCULATE(SUM(Sinaflor[area_ha]), {sem_manejo})", "#,0", "ha"),
        "Área de manejo": (f"CALCULATE(SUM(Sinaflor[area_ha]), {manejo})", "#,0", "ha"),
        "Autorizações do Ibama": (f"CALCULATE(SUM(Sinaflor[autorizacoes]), {ibama})", INTEIRO, "inteiro"),
        "Área autorizada pelo Ibama": (f"CALCULATE(SUM(Sinaflor[area_ha]), {ibama}, {area_ok})", "#,0", "ha"),
        "Em terra indígena": ("CALCULATE(SUM(Sinaflor[autorizacoes]), "
                              "KEEPFILTERS(Sinaflor[em_terra_indigena] = \"Sim\"))", INTEIRO, "inteiro"),
        "Em UC federal": ("CALCULATE(SUM(Sinaflor[autorizacoes]), KEEPFILTERS(Sinaflor[em_uc_federal] = \"Sim\"))",
                          INTEIRO, "inteiro"),
        "Em UC estadual": ("CALCULATE(SUM(Sinaflor[autorizacoes]), "
                           "KEEPFILTERS(Sinaflor[em_uc_estadual] = \"Sim\"))", INTEIRO, "inteiro"),
    }
    for rot, (dax, fmt, tipo) in series_sf.items():
        m(f"{rot} (mês)", dax, fmt)
        m(f"{rot} no ano", no_ano(f"{rot} (mês)", "Ref Sinaflor"), fmt)
        m(f"{rot} no ano anterior", ano_anterior(f"{rot} (mês)", "Ref Sinaflor"), fmt)
        if tipo == "ha":
            m(f"{rot} no ano (texto)", f"VAR v = [{rot} no ano] RETURN IF(ISBLANK(v), \"sem dado\", "
                                       "IF(v >= 1E6, FORMAT(v / 1E6, \"#,0.00\", \"pt-BR\") & \" mi ha\", "
                                       "IF(v >= 1E3, FORMAT(v / 1E3, \"#,0.0\", \"pt-BR\") & \" mil ha\", "
                                       "FORMAT(v, \"#,0\", \"pt-BR\") & \" ha\")))")
        else:
            texto(f"{rot} no ano", "inteiro")
        variacao(rot, f"{rot} no ano", f"{rot} no ano anterior", "0")
        m(f"{rot} (12 meses)", ultimos_12(f"{rot} (mês)", "Ref Sinaflor"), fmt)
    m("Autorizações (média 12 meses)", movel_12("Autorizações (mês)", "Ref Sinaflor", "Sinaflor", "competencia", True),
      INTEIRO)
    m("Órgãos emissores (15 maiores)", "IF(RANKX(ALLSELECTED(Sinaflor[orgao_emissor]), [Autorizações no ano]) <= 15, "
                                       "[Autorizações no ano])", INTEIRO)

    # ---- contexto da atividade-fim (INPE), Brasil inteiro: focos de calor, alertas DETER e PRODES
    m("Ref focos", ref("Focos", "competencia"), "mmm/yyyy")
    m("Focos (mês)", "SUM(Focos[focos])", INTEIRO)
    m("Focos no ano", no_ano("Focos (mês)", "Ref focos"), INTEIRO)
    m("Focos no ano anterior", ano_anterior("Focos (mês)", "Ref focos"), INTEIRO)
    texto("Focos no ano", "inteiro")
    variacao("Focos", "Focos no ano", "Focos no ano anterior", "-")
    m("Focos (12 meses)", ultimos_12("Focos (mês)", "Ref focos"), INTEIRO)
    m("Focos (média 12 meses)", movel_12("Focos (mês)", "Ref focos", "Focos", "competencia", True), INTEIRO)
    m("Focos no mês de pico (texto)",
      f"VAR d = [Ref focos] VAR meses = CALCULATETABLE(VALUES({CAL}[mes_ref]), REMOVEFILTERS({CAL}), "
      f"{CAL}[data] >= DATE(YEAR(d), 1, 1) && {CAL}[data] <= EOMONTH(d, 0)) "
      f"VAR n = MAXX(meses, [Focos (mês)]) VAR pico = MAXX(FILTER(meses, [Focos (mês)] = n), {CAL}[mes_ref]) "
      f"RETURN IF(ISBLANK(n), \"sem dado\", FORMAT(n, \"#,0\", \"pt-BR\") & \" em \" & "
      f"FORMAT(pico, \"mmmm\", \"pt-BR\"))")
    for rot, delta in (("ano de referência", 0), ("ano anterior", 1)):
        corte = ("IF(a = YEAR(u) && mm > MONTH(u), BLANK(), " if delta == 0 else "(")
        m(f"Focos acumulados ({rot})",
          f"VAR u = [Ref focos] VAR a = YEAR(u) - {delta} VAR mm = MAX({CAL}[mes]) RETURN {corte}"
          f"CALCULATE([Focos (mês)], REMOVEFILTERS({CAL}), {CAL}[ano] = a, {CAL}[mes] <= mm))", INTEIRO)
    m("Focos por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Focos no ano])", INTEIRO)
    m("Focos: variação no ano", "DIVIDE([Focos no ano] - [Focos no ano anterior], [Focos no ano anterior])", "+0.0%;-0.0%;0.0%")

    # ---- brigadas do Prevfogo. Em campo = estoque do mês, de contratos de qualquer ano; contratados no ano = contratos
    # pelo mês de início, cada um uma vez (duram de 6 a 7 meses e muitos atravessam o ano: somar meses repetiria)
    m("Ref brigadas", ref("Brigadistas", "competencia"), "mmm/yyyy")
    m("Brigadistas em campo (mês)", "SUM(Brigadistas[brigadistas])", INTEIRO)
    m("Brigadistas em campo", no_mes("Brigadistas em campo (mês)", "Ref brigadas"), INTEIRO)
    m("Brigadistas em campo há 12 meses", no_mes("Brigadistas em campo (mês)", "Ref brigadas", 12), INTEIRO)
    texto("Brigadistas em campo", "inteiro")
    variacao("Brigadistas em campo", "Brigadistas em campo", "Brigadistas em campo há 12 meses", "0",
             contra="em 12 meses")
    m("Brigadistas em campo (12 meses)", ultimos_12("Brigadistas em campo (mês)", "Ref brigadas"), INTEIRO)
    meses_brigada = (f"VAR d = [Ref brigadas] VAR meses = CALCULATETABLE(VALUES({CAL}[mes_ref]), REMOVEFILTERS({CAL}), "
                     f"{CAL}[data] >= DATE(YEAR(d), 1, 1) && {CAL}[data] <= EOMONTH(d, 0)) "
                     "VAR n = MAXX(meses, [Brigadistas em campo (mês)]) ")
    m("Pico de brigadistas no ano", f"{meses_brigada}RETURN n", INTEIRO)
    m("Pico de brigadistas no ano (texto)",
      f"{meses_brigada}VAR pico = MAXX(FILTER(meses, [Brigadistas em campo (mês)] = n), {CAL}[mes_ref]) "
      "RETURN IF(ISBLANK(n), \"sem dado\", FORMAT(n, \"#,0\", \"pt-BR\") & \" em \" & FORMAT(pico, \"mmm\", \"pt-BR\"))")
    m("Pico de brigadistas (por ano)", f"MAXX(VALUES({CAL}[mes_ref]), [Brigadistas em campo (mês)])", INTEIRO)
    m("Pico de brigadistas por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Pico de brigadistas no ano])", INTEIRO)
    m("UFs com brigada", "COUNTROWS(FILTER(VALUES(UF[uf]), [Brigadistas em campo] > 0))", INTEIRO)
    m("Brigadas em campo", no_mes("Brigadas (mês)", "Ref brigadas"), INTEIRO)
    m("Brigadas (mês)", "DISTINCTCOUNTNOBLANK(Brigadistas[brigada])", INTEIRO)
    m("UFs e brigadas (texto)", 'IF(ISBLANK([Brigadas em campo]), "sem dado", FORMAT([UFs com brigada], "0") & " UFs, " & '
                                'FORMAT([Brigadas em campo], "0") & " brigadas")')
    m("Contratos de brigada (mês)", "SUM('Contratos de brigada'[contratos])", INTEIRO)
    m("Brigadistas contratados no ano", no_ano("Contratos de brigada (mês)", "Ref brigadas"), INTEIRO)
    m("Brigadistas contratados no ano anterior", ano_anterior("Contratos de brigada (mês)", "Ref brigadas"), INTEIRO)
    texto("Brigadistas contratados no ano", "inteiro")
    variacao("Brigadistas contratados", "Brigadistas contratados no ano", "Brigadistas contratados no ano anterior", "0")
    for rot, col in (("ano de referência", "Brigadistas contratados no ano"),
                     ("ano anterior", "Brigadistas contratados no ano anterior")):
        m(f"Contratados por UF ({rot})", f"IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [{col}])", INTEIRO)
    m("Focos por brigadista", "DIVIDE([Focos no ano], [Pico de brigadistas no ano])", "#,0.0")
    m("Focos (mês, desde 2013)", f"IF(MAX({CAL}[ano]) >= 2013, [Focos (mês)])", INTEIRO)
    m("Brigadas (15 maiores)", "IF(RANKX(ALLSELECTED(Brigadistas[brigada]), [Brigadistas em campo]) <= 15, "
                               "[Brigadistas em campo])", INTEIRO)
    # perfil do ano: cada mês do ano de referência contra a média do mesmo mês nos cinco anos anteriores
    for base, rot, data_ref, tabela in (("Focos (mês)", "Focos", "Ref focos", "Focos"),
                                        ("Brigadistas em campo (mês)", "Brigadistas", "Ref brigadas", "Brigadistas"),
                                        ("Contratos de brigada (mês)", "Contratos de brigada", "Ref brigadas", None)):
        eixo_mes = f"VAR u = [{data_ref}] VAR a = YEAR(u) VAR mm = MAX({CAL}[mes]) RETURN "
        m(f"{rot}: ano de referência", f"{eixo_mes}IF(mm > MONTH(u), BLANK(), CALCULATE([{base}], REMOVEFILTERS({CAL}), "
                                       f"{CAL}[ano] = a, {CAL}[mes] = mm))", INTEIRO)
        if tabela:   # só os anos que a fonte tem naquele mês entram na média
            cinco = f"REMOVEFILTERS({CAL}), {CAL}[ano] >= a - 5 && {CAL}[ano] < a, {CAL}[mes] = mm"
            m(f"{rot}: média dos 5 anos anteriores",
              f"{eixo_mes}DIVIDE(CALCULATE([{base}], {cinco}), CALCULATE(DISTINCTCOUNT({tabela}[competencia]), "
              f"ALL({tabela}), {cinco}))", INTEIRO)
        else:
            m(f"{rot}: ano anterior", f"{eixo_mes}CALCULATE([{base}], REMOVEFILTERS({CAL}), {CAL}[ano] = a - 1, "
                                      f"{CAL}[mes] = mm)", INTEIRO)
    for eixo_d, base in (("X", "Focos por UF"), ("Y", "Pico de brigadistas por UF")):
        m(f"Limite do eixo {eixo_d} (fogo)", f"MAXX(ALLSELECTED(UF[uf]), [{base}]) * 1.12", INTEIRO)
        # começo um pouco abaixo de zero: a bolha de quem tem quase nada não sai cortada na borda
        m(f"Início do eixo {eixo_d} (fogo)", f"MAXX(ALLSELECTED(UF[uf]), [{base}]) * -0.05", INTEIRO)

    m("Ref DETER", ref("DETER", "competencia"), "mmm/yyyy")
    desm = "KEEPFILTERS(DETER[grupo] = \"Desmatamento\")"
    m("Alertas DETER (mês)", "SUM(DETER[alertas])", INTEIRO)
    m("Área em alertas (mês)", "SUM(DETER[area_km2])", "#,0.0")
    m("Área desmatada DETER (mês)", f"CALCULATE(SUM(DETER[area_km2]), {desm})", "#,0.0")
    for rot, fmt in (("Alertas DETER", INTEIRO), ("Área desmatada DETER", "#,0.0"), ("Área em alertas", "#,0.0")):
        m(f"{rot} no ano", no_ano(f"{rot} (mês)", "Ref DETER"), fmt)
        m(f"{rot} no ano anterior", ano_anterior(f"{rot} (mês)", "Ref DETER"), fmt)
        texto(f"{rot} no ano", "inteiro")
        variacao(rot, f"{rot} no ano", f"{rot} no ano anterior", "-")
        m(f"{rot} (12 meses)", ultimos_12(f"{rot} (mês)", "Ref DETER"), fmt)
    m("Área desmatada DETER (média 12 meses)",
      movel_12("Área desmatada DETER (mês)", "Ref DETER", "DETER", "competencia", True), "#,0.0")
    m("Área desmatada DETER por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Área desmatada DETER no ano])",
      "#,0.0")

    # último ano que todos os biomas da seleção já têm (o Cerrado publica antes: 2026 enquanto os outros param em 2025)
    m("Ref PRODES", "CALCULATE(MINX(VALUES(PRODES[bioma]), CALCULATE(MAX(PRODES[data_ref]))), ALLSELECTED())", "yyyy")
    m("Desmatamento PRODES (km²)", "SUM(PRODES[area_km2])", "#,0")
    m("Desmatamento PRODES no ano",
      f"VAR a = YEAR([Ref PRODES]) RETURN CALCULATE(SUM(PRODES[area_km2]), REMOVEFILTERS({CAL}), "
      f"PRODES[ano_prodes] = a)", "#,0")
    m("Desmatamento PRODES no ano anterior",
      f"VAR a = YEAR([Ref PRODES]) - 1 RETURN CALCULATE(SUM(PRODES[area_km2]), REMOVEFILTERS({CAL}), "
      f"PRODES[ano_prodes] = a)", "#,0")
    texto("Desmatamento PRODES no ano", "inteiro")
    variacao("Desmatamento PRODES", "Desmatamento PRODES no ano", "Desmatamento PRODES no ano anterior", "-",
             contra="sobre o ano PRODES anterior")
    m("Ano PRODES (texto)", 'VAR a = YEAR([Ref PRODES]) RETURN IF(ISBLANK([Ref PRODES]), "sem dado", '
                            '"ago/" & RIGHT(a - 1, 2) & " a jul/" & RIGHT(a, 2))')
    m("Desmatamento PRODES por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Desmatamento PRODES no ano])", "#,0")

    # ---- fiscalização: autos de infração (só os não cancelados) e embargos
    m("Ref autos", ref("Autos", "competencia"), "mmm/yyyy")
    m("Ref embargos", ref("Embargos", "competencia"), "mmm/yyyy")
    valido, flora = 'KEEPFILTERS(Autos[cancelado] = "Não")', 'KEEPFILTERS(Autos[tipo_infracao] = "Flora")'
    km2 = "#,0"
    series_fisc = {   # rótulo: (DAX, formato, tipo do texto, medida de referência)
        "Autos": (f"CALCULATE(SUM(Autos[autos]), {valido})", INTEIRO, "inteiro", "Ref autos"),
        "Multas aplicadas": (f"CALCULATE(SUM(Autos[valor_multas]), {valido})", MOEDA, "moeda", "Ref autos"),
        "Autos de Flora": (f"CALCULATE(SUM(Autos[autos]), {valido}, {flora})", INTEIRO, "inteiro", "Ref autos"),
        "Multas em Flora": (f"CALCULATE(SUM(Autos[valor_multas]), {valido}, {flora})", MOEDA, "moeda", "Ref autos"),
        "Embargos": ("SUM(Embargos[termos])", INTEIRO, "inteiro", "Ref embargos"),
        "Área embargada": ("DIVIDE(SUM(Embargos[area_ha]), 100)", km2, "inteiro", "Ref embargos"),
    }
    for rot, (dax, fmt, tipo, data_ref) in series_fisc.items():
        m(f"{rot} (mês)", dax, fmt)
        m(f"{rot} no ano", no_ano(f"{rot} (mês)", data_ref), fmt)
        m(f"{rot} no ano anterior", ano_anterior(f"{rot} (mês)", data_ref), fmt)
        texto(f"{rot} no ano", tipo)
        variacao(rot, f"{rot} no ano", f"{rot} no ano anterior", "0")   # neutra: mais autuação não é melhor nem pior
        m(f"{rot} (12 meses)", ultimos_12(f"{rot} (mês)", data_ref), fmt)
    m("Autos de Flora por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Autos de Flora no ano])", INTEIRO)
    m("Embargos por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Embargos no ano])", INTEIRO)
    m("% dos autos de Flora com embargo", 'DIVIDE(CALCULATE([Autos de Flora (mês)], KEEPFILTERS(Autos[com_embargo] = '
                                          '"Sim")), [Autos de Flora (mês)])', PCT)
    com_area = "DIVIDE(SUM(Embargos[termos_com_area]), SUM(Embargos[termos]))"
    m("% dos embargos com área", com_area, PCT)

    # ---- desmatamento x fiscalização, no mesmo ano PRODES (agosto a julho). De 2016 em diante: antes, Cerrado, Caatinga,
    # Mata Atlântica e Pantanal têm anos sem PRODES, e a soma dos biomas cairia sem o desmatamento ter caído
    eixo = f"VAR a = MAX({CAL}[ano_prodes]) RETURN IF(a >= {INICIO_INTEGRADO} && a <= YEAR([Ref PRODES]), "
    for base, rot, fmt in (("Desmatamento PRODES (km²)", "Desmatamento PRODES", km2),
                           ("Área desmatada DETER (mês)", "Área desmatada DETER", km2),
                           ("Área embargada (mês)", "Área embargada", km2),
                           ("Autos de Flora (mês)", "Autos de Flora", INTEIRO),
                           ("Multas em Flora (mês)", "Multas em Flora", MOEDA),
                           ("Embargos (mês)", "Embargos", INTEIRO)):
        m(f"{rot} (ano PRODES)", f"{eixo}[{base}])", fmt)
        if rot != "Desmatamento PRODES":   # o do PRODES já existe: "Desmatamento PRODES no ano"
            m(f"{rot} no último ano PRODES", f"VAR a = YEAR([Ref PRODES]) RETURN CALCULATE([{base}], "
                                             f"REMOVEFILTERS({CAL}), {CAL}[ano_prodes] = a)", fmt)
    m("Autos de Flora por 100 km²", "DIVIDE([Autos de Flora no último ano PRODES], [Desmatamento PRODES no ano]) * 100",
      "#,0.0")
    # fim dos eixos da dispersão com folga: sem ela, a bolha da maior UF sai cortada na borda
    for eixo_d, base in (("X", "Desmatamento PRODES por UF"), ("Y", "Autos de Flora no último ano PRODES")):
        m(f"Limite do eixo {eixo_d} (UF)", f"MAXX(ALLSELECTED(UF[uf]), [{base}]) * 1.12", INTEIRO)
    # mês a mês, só no período que o DETER cobre: o eixo fica igual ao do gráfico de alertas
    no_deter = (f"VAR d = MAX({CAL}[mes_ref]) VAR p = CALCULATE(MIN(DETER[competencia]), REMOVEFILTERS({CAL}), "
                "REMOVEFILTERS(UF)) RETURN IF(d >= p && d <= [Ref DETER], ")
    m("Autos de Flora (mês, período do DETER)", f"{no_deter}[Autos de Flora (mês)])", INTEIRO)
    m("Autos de Flora (média 12 meses)",
      movel_12("Autos de Flora (mês)", "Ref autos", "Autos", "competencia", True, "DATE(2016, 8, 1)"), INTEIRO)

    # ---- multas: da lavratura ao pagamento. Só totais nacionais: a arrecadação é toda lançada na Matriz, então o lado
    # lavrado também ignora UF e bioma (senão um filtro de UF compararia uma UF com o país)
    m("Multas lavradas (mês)", "CALCULATE([Multas aplicadas (mês)], REMOVEFILTERS(UF), REMOVEFILTERS(Bioma))", MOEDA)
    m("Ref multas", "MIN([Ref autos], [Ref arrecadação])", "mmm/yyyy")
    divida = "KEEPFILTERS('Arrecadação'[parcela] = \"Dívida ativa\")"
    m("Multas em dívida ativa (mês)", f"CALCULATE([Multas (mês)], {divida})", MOEDA)
    m("Multas em cobrança administrativa (mês)", "[Multas (mês)] - [Multas em dívida ativa (mês)]", MOEDA)

    def doze(base, atras=0):
        fim = "EOMONTH(d, 0)" if not atras else f"EOMONTH(d, -{atras})"
        return (f"VAR d = [Ref multas] RETURN CALCULATE([{base}], REMOVEFILTERS({CAL}), {CAL}[data] > "
                f"EOMONTH(d, -{12 + atras}) && {CAL}[data] <= {fim})")
    for base, rot in (("Multas lavradas (mês)", "Multas lavradas"), ("Multas (mês)", "Multas arrecadadas"),
                      ("Multas em dívida ativa (mês)", "Multas em dívida ativa")):
        m(f"{rot} em 12 meses", doze(base), MOEDA)
        m(f"{rot} nos 12 meses anteriores", doze(base, 12), MOEDA)
        texto(f"{rot} em 12 meses", "moeda")
        variacao(f"{rot} em 12 meses", f"{rot} em 12 meses", f"{rot} nos 12 meses anteriores", "0",
                 contra="sobre os 12 meses anteriores")
    m("% das multas pela dívida ativa", "DIVIDE([Multas em dívida ativa em 12 meses], [Multas arrecadadas em 12 meses])",
      PCT)
    m("% das multas pela dívida ativa (texto)", 'VAR v = [% das multas pela dívida ativa] RETURN IF(ISBLANK(v), '
                                                '"sem dado", FORMAT(v, "0.0%", "pt-BR"))')
    # janela de cinco anos: o que se paga num ano vem quase todo de autos antigos (em 2024, 0,06% do valor lavrado no ano foi
    # pago no próprio ano), então dividir um ano pelo mesmo ano engana. Cada ano corrigido pelo mesmo fator do IPCA
    soma5 = (f"SUMX(FILTER(ALL({CAL}[ano]), {CAL}[ano] >= a - 4 && {CAL}[ano] <= a), VAR y = {CAL}[ano] RETURN "
             f"CALCULATE([{{base}}], REMOVEFILTERS({CAL}), {CAL}[ano] = y) * CALCULATE(AVERAGE('Arrecadação'[ipca_fator]), "
             f"ALL('Arrecadação'), REMOVEFILTERS({CAL}), {CAL}[ano] = y))")
    razao5 = (f"100 * DIVIDE({soma5.format(base='Multas (mês)')}, {soma5.format(base='Multas lavradas (mês)')})")
    m("Arrecadado a cada R$ 100 lavrados (5 anos)",
      f"VAR a = MAX({CAL}[ano]) RETURN IF(a >= {INICIO_MULTAS + 4} && a <= YEAR([Ref multas]), {razao5})", '"R$" #,0.00')
    m("Arrecadado a cada R$ 100 lavrados", f"VAR a = YEAR([Ref multas]) RETURN IF(a >= {INICIO_MULTAS + 4}, {razao5})",
      '"R$" #,0.00')
    m("Arrecadado a cada R$ 100 lavrados (texto)", 'VAR v = [Arrecadado a cada R$ 100 lavrados] RETURN IF(ISBLANK(v), '
                                                   '"sem dado", "R$ " & FORMAT(v, "0.00", "pt-BR"))')
    for base, rot in (("Multas lavradas (mês)", "Multas lavradas (por ano)"),
                      ("Multas (mês)", "Multas arrecadadas (por ano)"),
                      ("Multas em dívida ativa (mês)", "Dívida ativa (por ano)"),
                      ("Multas em cobrança administrativa (mês)", "Cobrança administrativa (por ano)")):
        m(rot, f"IF(MAX({CAL}[ano]) >= {INICIO_MULTAS}, [{base}])", MOEDA)
    for base, rot in (("Multas em dívida ativa (mês)", "Dívida ativa (mês, desde 2016)"),
                      ("Multas em cobrança administrativa (mês)", "Cobrança administrativa (mês, desde 2016)")):
        m(rot, f"IF(MAX({CAL}[ano]) >= 2016, [{base}])", MOEDA)
    rg = "'Relatório de Gestão'"
    m("RG autos lavrados", f"SUM({rg}[autos_lavrados])", INTEIRO)
    m("RG valor lavrado", f"SUM({rg}[valor_lavrado])", MOEDA)
    m("RG pagos no próprio ano", f"SUM({rg}[pagos_do_ano])", INTEIRO)
    m("RG valor pago no próprio ano", f"SUM({rg}[valor_pago_do_ano])", MOEDA)
    m("RG valor recolhido", f"SUM({rg}[valor_recolhido_no_ano])", MOEDA)
    m("RG % dos autos pagos no próprio ano", "DIVIDE([RG pagos no próprio ano], [RG autos lavrados])", PCT)
    m("RG % do valor pago no próprio ano", "DIVIDE([RG valor pago no próprio ano], [RG valor lavrado])", "0.00%")

    # ---- mapas de gestão: só as Superintendências (a Sede fica no DF e apagaria as outras UFs)
    supes = "KEEPFILTERS('Área'[tipo_area] = \"Superintendência\")"
    for base, rot, fmt in (("Efetivos", "Efetivos nas Superintendências", INTEIRO),
                           ("Viagens no ano", "Viagens das Superintendências", INTEIRO),
                           ("Valor global vigente", "Contratos das Superintendências", MOEDA),
                           ("Contratações (período)", "Contratações das Superintendências", INTEIRO),
                           ("Empenhado no ano", "Empenhado nas Superintendências", MOEDA)):
        m(rot, f"IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), CALCULATE([{base}], {supes}))", fmt)
    m("Brigadistas por UF", "IF(NOT ISBLANK(SELECTEDVALUE(UF[uf])), [Brigadistas])", INTEIRO)

    # ---- subtítulos dinâmicos das páginas
    sep = ' & " · " & '
    subt = {
        "visão": ['"Coleta de " & [Coleta em]', "[Fontes em dia]", "[Período]"],
        "arrecadação": ['"Receitas próprias do Ibama até " & FORMAT([Ref arrecadação], "mmm/yyyy", "pt-BR")',
                        "[Origem receitas]", "[Período]"],
        "orçamento": ['"Execução de " & FORMAT([Ref execução], "mmm/yyyy", "pt-BR") & " (órgão 20701)"',
                      "[Origem orcamento_mensal]", "[Período]"],
        "pessoas": ['"Mês de referência " & FORMAT([Ref pessoas], "mmm/yyyy", "pt-BR") & " (SIAPE, órgão 40701)"',
                    "[Período]"],
        "contratos": ['"Contratos vigentes hoje"', "[Origem contratos]"],
        "licitações": ['"Contratações da Lei 14.133 publicadas no PNCP"', "[Origem licitacoes]", "[Período]"],
        "pca": ['"Plano de Contratações Anual de " & [Ano do PCA]', "[Origem pca]"],
        "viagens": ['"Viagens a serviço (SCDP) até " & FORMAT([Ref viagens], "mmm/yyyy", "pt-BR")',
                    "[Origem viagens]", "[Período]"],
        "estrutura": ['"Estrutura vigente no Siorg (unidade 1812)"', "[Origem siorg]"],
        "lai": ['"Pedidos de acesso à informação ao Ibama até " & FORMAT([Ref LAI], "mmm/yyyy", "pt-BR")',
                "[Origem lai]", "[Período]"],
        "sinaflor": ['"Autorizações no Brasil inteiro, por início da validade, até " & '
                     'FORMAT([Ref Sinaflor], "mmm/yyyy", "pt-BR")', "[Origem sinaflor]", "[Período]"],
        "focos": ['"Focos de calor no Brasil (satélite de referência do INPE) até " & '
                  'FORMAT([Ref focos], "mmm/yyyy", "pt-BR")',
                  '"brigadistas do Ibama até " & FORMAT([Ref brigadas], "mmm/yyyy", "pt-BR")', "[Período]"],
        "multas": ['"Multas lavradas e arrecadadas até " & FORMAT([Ref multas], "mmm/yyyy", "pt-BR") & ", Brasil"',
                   "[Período]"],
        "desmatamento": ['"PRODES até o ano " & YEAR([Ref PRODES]) & " e alertas DETER até " & '
                         'FORMAT([Ref DETER], "mmm/yyyy", "pt-BR")',
                         '"autos até " & FORMAT([Ref autos], "mmm/yyyy", "pt-BR") & " e embargos até " & '
                         'FORMAT([Ref embargos], "mmm/yyyy", "pt-BR")', "[Período]"],
        "sobre": ['"Como o painel é feito e o que cada número quer dizer"', '"Coleta de " & [Coleta em]'],
    }
    for pagina, partes in subt.items():
        # o período só aparece quando há filtro de ano ou mês (vazio não deixa separador sobrando)
        fixas = [x for x in partes if x != "[Período]"]
        extra = ' & IF(LEN([Período]) > 0, " · " & [Período])' if "[Período]" in partes else ""
        m(f"Subtítulo {pagina}", sep.join(fixas) + extra)


# ------------------------------------------------------------------------------------------------ TMDL
def m_tabela(t: Tabela) -> str:
    if t.m:
        corpo = t.m
    else:
        colunas = [(s.split(":")[0], s.split(":")[1] if ":" in s else "txt") for s in t.colunas]
        tipos = ", ".join(f'{{"{c}", {T[tp][1]}}}' for c, tp in colunas if tp != "dh")
        dh = [c for c, tp in colunas if tp == "dh"]
        passos = [
            f'Fonte = Csv.Document(Web.Contents("{URL}{t.arquivo}"), [Delimiter = ",", Encoding = 65001, '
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
        for i, (c, tp, expr) in enumerate(t.derivadas):
            passos.append(f'D{i} = Table.AddColumn({ultimo}, "{c}", {expr}, {T[tp][1]})')
            ultimo = f"D{i}"
        corpo = "let\n" + ",\n".join("    " + p for p in passos) + f"\nin\n    {ultimo}"
    return "\n".join("\t\t\t\t" + linha for linha in corpo.split("\n"))


def tmdl_tabela(t: Tabela) -> str:
    linhas = [f"table {q(t.nome)}", f"\tlineageTag: {tag('t', t.nome)}"]
    if t.datas:
        linhas.append("\tdataCategory: Time")
    linhas.append("")
    for c, tp in t.todas():
        resumo = "sum" if tp == "num" or c in ("pessoas", "viagens", "trechos", "qtde_contratos", "brigadistas",
                                             "contratos") else "none"
        linhas += [f"\tcolumn {q(c)}", f"\t\tdataType: {T[tp][0]}"]
        if c == t.chave:
            linhas.append("\t\tisKey")
        if c in t.ocultas:
            linhas.append("\t\tisHidden")
        if tp in ("data", "dh"):
            linhas.append("\t\tformatString: dd/mm/yyyy" + (" hh:nn" if tp == "dh" else ""))
        elif tp == "num" and c.startswith("valor_"):   # valores em tabela com "R$", como as medidas
            linhas.append('\t\tformatString: "R$" #,0.00')
        elif tp == "num":
            linhas.append("\t\tformatString: #,0.00")
        elif tp == "int" and c not in ("ano", "mes", "ano_pca", "ano_prodes", "ano_assinatura", "nivel", "codigo_modalidade",
                                       "ordem_mes_ano", "ordem_trimestre"):
            linhas.append("\t\tformatString: #,0")
        elif tp == "int":
            linhas.append("\t\tformatString: 0")
        linhas += [f"\t\tlineageTag: {tag('c', t.nome, c)}", f"\t\tsummarizeBy: {resumo}", f"\t\tsourceColumn: {c}"]
        if c in t.ordenar:
            linhas.append(f"\t\tsortByColumn: {q(t.ordenar[c])}")
        linhas += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    linhas += [f"\tpartition {q(t.nome)} = m", "\t\tmode: import", "\t\tsource =", m_tabela(t), "",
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


def tmdl_relacoes() -> str:
    linhas = []
    for de, cde, para, cpara, ativa in RELACOES:
        linhas += [f"relationship {tag('r', de, cde, para, cpara)}"]
        if not ativa:
            linhas.append("\tisActive: false")
        linhas += [f"\tfromColumn: {q(de)}.{q(cde)}", f"\ttoColumn: {q(para)}.{q(cpara)}", ""]
    return "\n".join(linhas)


def gerar_modelo(destino: Path) -> None:
    montar_medidas()
    d = destino / f"{NOME}.SemanticModel"
    (d / "definition" / "tables").mkdir(parents=True, exist_ok=True)
    (d / "definition.pbism").write_text(json.dumps({
        "$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}}, indent=2), encoding="utf-8")
    (d / "definition" / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1600\n\n", encoding="utf-8")
    refs = "\n".join(f"ref table {q(t.nome)}" for t in TABELAS) + "\nref table Medidas\n"
    ordem = json.dumps([t.nome for t in TABELAS], ensure_ascii=False)
    (d / "definition" / "model.tmdl").write_text(
        "model Model\n\tculture: pt-BR\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: pt-BR\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        "annotation __PBI_TimeIntelligenceEnabled = 0\n\n"
        f"annotation PBI_QueryOrder = {ordem}\n\n" + refs + "\n", encoding="utf-8")
    (d / "definition" / "relationships.tmdl").write_text(tmdl_relacoes(), encoding="utf-8")
    for t in TABELAS:  # o Desktop nomeia o arquivo com o nome da tabela; mesmo padrão, para não haver diferença
        (d / "definition" / "tables" / f"{t.nome}.tmdl").write_text(tmdl_tabela(t), encoding="utf-8")
    (d / "definition" / "tables" / "Medidas.tmdl").write_text(tmdl_medidas(), encoding="utf-8")
