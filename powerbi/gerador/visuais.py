"""Blocos visuais em PBIR: página com coluna lateral fixa, indicadores, gráficos, tabelas e filtros.

Grade da página (1280 de largura; a altura cresce com o conteúdo, mínimo 720, e o relatório rola na vertical):
- régua de cinco cores no topo (6 px);
- coluna lateral de 220 px: logo, navegação entre páginas, filtros sincronizados e botão de limpar (desta página ou,
  na Visão geral, de todas);
- área de conteúdo de x = 236 a 1264: cabeçalho (título, subtítulo dinâmico, filtros da página),
  indicadores e gráficos em cartões brancos.
"""

from __future__ import annotations

import json
from copy import deepcopy

from .base import (AGUA, BORDA, BRANCO, CINZA_ESCURO, FAMILIAS, FONTE, NAVY, NAVY_CLARO, PRETO, SCHEMA, TERRA,
                   V_VISUAL, VERDE, coluna, cor, cor_medida, lit, medida, ref_medida, tag, texto_medida)
from .modelo import CALENDARIO, RECORTE, SO_DISCRICIONARIAS

LARGURA, ALTURA = 1280, 740   # ALTURA: mínima; cresce até o fim da coluna lateral e com o conteúdo
Y_CONTEUDO = 90               # primeira linha abaixo do cabeçalho
TRILHO = 220                # coluna lateral
X0, X1 = 236, 1264          # área de conteúdo
VAO = 12
ARQ_MAPA = "brasil_uf.json"   # contornos das UFs (malha do IBGE, com a sigla em cada UF); fonte em powerbi/recursos/
CLARA_ESCURA = {"fim": ("#DDF3E1", "#0B6B20"), "gestao": ("#DDE4F3", NAVY), "indicadores": ("#D9EDFA", "#005B8A")}   # pontas do degradê dos mapas
MEIO_TOM = {"#DDF3E1": "#7CCB8B", "#DDE4F3": "#8EA0C8"}   # fundo mais forte das matrizes: o número preto segue legível
PASSO_FILTRO = 198          # filtro da página no cabeçalho (190 de largura: o rótulo cabe inteiro)

# navegação em grupos, na ordem do relatório: (família ou None, [(nome interno, rótulo do botão)])
NAVEGACAO = [
    ("gestao", [("visao", "Visão geral"), ("superintendencias", "Superintendências"),
                ("orcamento", "Orçamento"), ("arrecadacao", "Arrecadação"),
                ("pessoas", "Pessoas"), ("contratos", "Contratos"), ("licitacoes", "Licitações"), ("pca", "PCA"),
                ("viagens", "Viagens"), ("viajantes", "Quem viaja"), ("estrutura", "Estrutura"), ("lai", "Acesso à informação")]),
    ("fim", [("sinaflor", "Sinaflor"), ("focos", "Focos e combate a incêndios"),
             ("desmatamento", "Desmatamento e fiscalização"), ("multas", "Multas: lavradas e pagas")]),
    ("indicadores", [("desempenho", "Desempenho: atividade-fim"), ("desempenho_gestao", "Desempenho: gestão"),
                     ("ficha", "Ficha do indicador")]),
    (None, [("sobre", "Sobre os dados")]),
]
FAMILIA_DA_PAGINA = {nome: fam for fam, itens in NAVEGACAO for nome, _ in itens}
ORDEM_PAGINAS = [nome for _, itens in NAVEGACAO for nome, _ in itens]

# filtros da coluna lateral, sincronizados entre as páginas que os têm. Cada página mostra só os que mudam o que ela mostra
# (FILTROS_DA_PAGINA): filtro que não faz nada parece defeito
FILTROS_GLOBAIS = [("Ano", CALENDARIO, "ano"), ("Mês", CALENDARIO, "mes_nome"), ("Região", "UF", "regiao"),
                   ("UF", "UF", "uf"), ("Tipo de unidade", "Área", "tipo_area"),
                   ("Área", "Área", "area_sigla"), ("Despesas do orçamento", RECORTE, "recorte")]
# filtro que só aceita um valor e já abre nele (Adriano, 01/01/2027: discreto, na lista). Seleção rígida (strictSingleSelect): o botão
# de limpar não mexe nele; com a comum, limpar deixaria "Todos", que é tudo com pessoal (testado no Desktop em 01/01/2027)
UNICO = {"recorte": SO_DISCRICIONARIAS}
FICA = "O botão não muda as despesas do orçamento."

TODOS = ("ano", "mes_nome", "regiao", "uf", "tipo_area", "area_sigla")
TEMPO, LOCAL = TODOS[:2], TODOS[2:4]
FILTROS_DA_PAGINA = {   # página -> (campos, explicação do que falta)
    "visao": ((*TODOS, "recorte"), None), "orcamento": ((*TODOS, "recorte"), FICA), "pessoas": (TODOS, None), "licitacoes": (TODOS, None),
    "viagens": (TODOS, None), "viajantes": (TODOS, None),
    "superintendencias": ((*TEMPO, "uf", "recorte"), "Escolha a UF para ver só a Superintendência dela. " + FICA),
    "arrecadacao": (TEMPO, "Sem UF e área: toda a receita é lançada na unidade Matriz."),
    "contratos": (TODOS[2:], "Sem período: a página mostra os contratos vigentes hoje."),
    "pca": (("ano", *TODOS[2:]), None),
    "estrutura": (TODOS[2:], "Sem período: a página mostra a estrutura de hoje."),
    "lai": (TEMPO, "Sem UF e área: o pedido é feito ao órgão."),
    "sinaflor": (TEMPO + LOCAL, "Sem área: quase tudo é emitido por estados e municípios."),
    "focos": (TEMPO + LOCAL, "Sem área: foco e brigada só têm UF."),
    "desmatamento": (TEMPO + LOCAL, "Sem área: a origem só informa a UF."),
    "multas": (("ano",), "Só o ano: a arrecadação não tem UF nem área."),
    "desempenho": (("ano",), "Sem mês e UF: o período é o mesmo em todos os anos comparados."),
    "desempenho_gestao": (("ano",), "Sem mês e UF: o período é o mesmo em todos os anos comparados."),
    "ficha": (("ano",), "Sem mês e UF: o mapa mostra as UFs, quando há."),
    "sobre": ((), None),
}

RESUMO = "visao"   # página do botão que limpa todas (espelhar_filtros)
LIMPAR_PAGINA, LIMPAR_TODAS = "Limpar filtros desta página", "Limpar todas as páginas"

COM_BUSCA = {("Viajantes", "nome")}   # filtro com milhares de valores: abre com a caixa de busca

PAPEIS_ATIVOS = {"slicer": ["Values"], "scatterChart": ["Category", "X"], "pivotTable": ["Rows", "Columns"],
                 **dict.fromkeys(("lineChart", "clusteredColumnChart", "clusteredBarChart", "columnChart",
                                  "hundredPercentStackedColumnChart"), ["Category"])}

SEM_MOLDURA = {"background": [{"properties": {"show": lit(False)}}],
               "border": [{"properties": {"show": lit(False)}}],
               "padding": [{"properties": {"top": lit(0), "bottom": lit(0), "left": lit(0), "right": lit(0)}}],
               "title": [{"properties": {"show": lit(False)}}],
               "dropShadow": [{"properties": {"show": lit(False)}}]}


def escrita(texto: str) -> dict:
    """Texto fixo, ou o de uma medida quando vem entre colchetes: "[Ficha nome]"."""
    return texto_medida(texto[1:-1]) if texto.startswith("[") and texto.endswith("]") else lit(texto)


def titulo(texto: str, subtitulo: str | None = None) -> dict:
    c = {"title": [{"properties": {"show": lit(True), "text": escrita(texto), "fontColor": cor(NAVY),
                                   "fontSize": lit(11), "bold": lit(True)}}]}
    if subtitulo:
        c["subTitle"] = [{"properties": {"show": lit(True), "text": escrita(subtitulo), "fontColor": cor(CINZA_ESCURO),
                                         "fontSize": lit(9)}}]
    return c


def inteiro(n: int) -> dict:
    return {"expr": {"Literal": {"Value": f"{n}L"}}}


def imagem(nome: str) -> dict:
    return {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1,
                                             "ItemName": nome}}}


def paragrafos(linhas: list[tuple[str, dict]]) -> list[dict]:
    """[(texto, estilo)] -> parágrafos de caixa de texto. Estilo: tamanho, cor, negrito."""
    saida = []
    for t, e in linhas:
        estilo = {"fontFamily": FONTE, "fontSize": f"{e.get('tamanho', 10)}pt", "color": e.get("cor", PRETO)}
        if e.get("negrito"):
            estilo["fontWeight"] = "bold"
        saida.append({"textRuns": [{"value": t, "textStyle": estilo}]})
    return saida


class Pagina:
    def __init__(self, nome: str, exibicao: str, subtitulo_medida: str, filtros_pagina=()):
        self.nome, self.exibicao, self.visuais = nome, exibicao, []
        self.familia = FAMILIA_DA_PAGINA.get(nome)
        self.acento = FAMILIAS[self.familia][0] if self.familia else NAVY
        self.filtros_pagina = list(filtros_pagina)
        self.y, self.altura, self.altura_minima = Y_CONTEUDO, ALTURA, ALTURA
        self.interacoes = []   # exceções à regra "todo filtro muda todo visual" (page.json, visualInteractions)
        self.trilho()
        self.cabecalho(exibicao, subtitulo_medida, filtros_pagina)

    # ------------------------------------------------------------------------------- layout em fluxo
    def linha(self, h) -> float:
        """Reserva uma faixa de altura h no cursor e devolve o y dela."""
        y = self.y
        self.y += h + VAO
        return y

    def secao(self, texto: str, descricao: str):
        """Abre um bloco da página: título navy e uma linha do que ele mostra."""
        self.y += 8
        y = self.linha(48)
        self.caixa_texto(X0, y, X1 - X0, 48, [(texto, {"tamanho": 13, "cor": NAVY, "negrito": True}),
                                              (descricao, {"tamanho": 9, "cor": CINZA_ESCURO})])

    def fechar(self, nota: str | None = None):
        """Nota no pé, altura final da página e coluna lateral até o fim."""
        if nota:   # cerca de 190 caracteres por linha em 8 pt na largura útil
            h = 10 + 15 * (len(nota) // 180 + 1)
            self.caixa_texto(X0, self.y, X1 - X0, h, [(nota, {"tamanho": 8, "cor": CINZA_ESCURO})])
            self.y += h
        self.altura = max(self.altura_minima, round(self.y + 16))
        for v in self._altura_total:
            v["position"]["height"] = self.altura
        return self

    # ------------------------------------------------------------------------------- base
    def add(self, tipo: str, x, y, w, h, query=None, objetos=None, container=None, ordenar=None, sync=None):
        n = len(self.visuais)
        v = {"$schema": f"{SCHEMA}item/report/definition/visualContainer/{V_VISUAL}/schema.json",
             "name": f"{self.nome}_v{n:02d}",
             "position": {"x": round(x), "y": round(y), "z": n * 1000, "height": round(h), "width": round(w),
                          "tabOrder": n * 1000},
             "visual": {"visualType": tipo}}
        if query:
            for papel in PAPEIS_ATIVOS.get(tipo, ()):   # o Desktop grava isto ao salvar: mesmo padrão, sem diferença
                query[papel] = [p | {"active": True} for p in query[papel]]
            v["visual"]["query"] = {"queryState": {papel: {"projections": proj} for papel, proj in query.items()}}
            if ordenar:
                campo, direcao = ordenar
                v["visual"]["query"]["sortDefinition"] = {"sort": [{"field": campo["field"], "direction": direcao}]}
        if objetos:
            if tipo in ("shape", "actionButton"):
                # formas e botões têm formatação por estado (padrão, passar o mouse, pressionado): sem o seletor
                # "default" o Desktop ignora cor, texto e contorno; já o "mostrar" vale para todos os estados e
                # fica numa entrada sem seletor (no estado "default" o Desktop o ignora e esconde o texto)
                novos = {}
                for k, lista in objetos.items():
                    novos[k] = []
                    for e in lista:
                        props = dict(e["properties"])
                        if "selector" not in e and "show" in props:
                            novos[k].append({"properties": {"show": props.pop("show")}})
                        if props:
                            novos[k].append({"properties": props, "selector": e.get("selector", {"id": "default"})})
                objetos = novos
            v["visual"]["objects"] = objetos
        if container:
            v["visual"]["visualContainerObjects"] = container
        if sync:
            v["visual"]["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        v["visual"]["drillFilterOtherVisuals"] = True
        self.visuais.append(v)
        return v

    def caixa_texto(self, x, y, w, h, linhas: list[tuple[str, dict]], fundo=False):
        cont = dict(SEM_MOLDURA)
        if fundo:
            cont = {k: v for k, v in SEM_MOLDURA.items() if k not in ("background", "border", "padding")}
        return self.add("textbox", x, y, w, h, objetos={"general": [{"properties": {"paragraphs": paragrafos(linhas)}}]},
                        container=cont)

    def texto_dinamico(self, x, y, w, h, nome_medida, tamanho=9, cor_texto=CINZA_ESCURO, negrito=False,
                       alinhar="left"):
        """Cartão sem moldura que mostra o texto de uma medida (subtítulo, data de origem, aviso)."""
        return self.add("card", x, y, w, h, query={"Values": [medida(nome_medida)]}, objetos={
            "labels": [{"properties": {"color": cor(cor_texto), "fontSize": lit(tamanho), "fontFamily": lit(FONTE),
                                       "bold": lit(negrito)}}],
            "categoryLabels": [{"properties": {"show": lit(False)}}],
            "wordWrap": [{"properties": {"show": lit(True)}}]},
            container=SEM_MOLDURA)

    def texto_medida_esquerda(self, x, y, w, h, nome_medida, tamanho=9, cor_texto=CINZA_ESCURO, negrito=False,
                              quebra=False):
        """Texto de uma medida alinhado à esquerda: título dinâmico de uma forma invisível (o cartão clássico
        só centraliza). cor_texto pode ser um hexa ou o nome de uma medida de cor."""
        fonte_cor = cor(cor_texto) if cor_texto.startswith("#") else cor_medida(cor_texto)
        return self.add("shape", x, y, w, h, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangle")}}],
            "fill": [{"properties": {"show": lit(False)}}],
            "outline": [{"properties": {"show": lit(False)}}]},
            container={**SEM_MOLDURA, "title": [{"properties": {
                "show": lit(True), "text": texto_medida(nome_medida), "fontColor": fonte_cor,
                "fontSize": lit(tamanho), "fontFamily": lit(FONTE), "bold": lit(negrito),
                "alignment": lit("left"), "titleWrap": lit(quebra)}}]})

    # ------------------------------------------------------------------------------- moldura da página
    def trilho(self):
        fundo = self.add("shape", 0, 0, TRILHO, ALTURA, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangle")}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BRANCO), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(False)}}]}, container=SEM_MOLDURA)
        borda = self.add("shape", TRILHO, 0, 1, ALTURA, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangle")}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BORDA), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(False)}}]}, container=SEM_MOLDURA)
        self._altura_total = [fundo, borda]
        self.add("image", 0, 0, LARGURA, 6, objetos={
            "general": [{"properties": {"imageUrl": imagem("regua_ibama.png")}}],
            "imageScaling": [{"properties": {"imageScalingType": lit("Fill")}}]}, container=SEM_MOLDURA)
        self.add("image", 16, 18, 40, 42, objetos={
            "general": [{"properties": {"imageUrl": imagem("logo_ibama.png")}}],
            "imageScaling": [{"properties": {"imageScalingType": lit("Fit")}}]}, container=SEM_MOLDURA)
        self.caixa_texto(62, 18, 152, 44, [("Painel Gerencial", {"tamanho": 12, "cor": NAVY, "negrito": True}),
                                           ("Ibama · dados públicos", {"tamanho": 8, "cor": CINZA_ESCURO})])
        y = 74
        for familia, itens in NAVEGACAO:
            if familia:
                self.caixa_texto(16, y, 190, 20, [(FAMILIAS[familia][1], {"tamanho": 8, "cor": CINZA_ESCURO,
                                                                            "negrito": True})])
                y += 20
            for nome, rotulo in itens:
                self.botao_pagina(y, nome, rotulo, familia)
                y += 26
            y += 6
        y += 2
        campos, falta = FILTROS_DA_PAGINA[self.nome]
        if not campos and not self.filtros_pagina:   # página de texto: nada a filtrar
            self.altura_minima = max(ALTURA, y + 14)
            return
        self.caixa_texto(16, y, 190, 20, [("FILTROS", {"tamanho": 8, "cor": CINZA_ESCURO, "negrito": True})])
        y += 22
        for rotulo, tabela, campo in (f for f in FILTROS_GLOBAIS if f[2] in campos):
            self.filtro(12, y, 196, 54, tabela, campo, rotulo, sync=f"global_{campo}", unico=UNICO.get(campo))
            y += 56
        todas = self.nome == RESUMO
        self.add("actionButton", 12, y + 2, 196, 26, objetos={
            "icon": [{"properties": {"show": lit(False)}}],
            "text": [{"properties": {"show": lit(True), "text": lit(LIMPAR_TODAS if todas else LIMPAR_PAGINA),
                                     "fontFamily": lit(FONTE), "fontSize": lit(10),
                                     "fontColor": cor(BRANCO if todas else NAVY)}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(NAVY if todas else BRANCO),
                                     "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(True), "lineColor": cor(NAVY), "weight": lit(1)}}],
            "shape": [{"properties": {"tileShape": lit("rectangleRounded"), "rectangleRoundedCurve": lit(6)}}]},
            container={**SEM_MOLDURA, "visualLink": [{"properties": {"show": lit(True),
                                                                      "type": lit("ClearAllSlicers")}}]})
        y += 2 + 26
        if todas:
            falta = "Limpa os filtros daqui e os de todas as outras páginas. Não muda as despesas do orçamento."
        if falta:
            self.caixa_texto(12, y + 6, 196, 64, [(falta, {"tamanho": 8, "cor": CINZA_ESCURO})])
            y += 70
        self.altura_minima = max(ALTURA, y + 14)

    def faixa(self, x, y, w, h, c):
        """Retângulo sólido sem contorno (marcador e faixa de família)."""
        return self.add("shape", x, y, w, h, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangle")}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(c), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(False)}}]}, container=SEM_MOLDURA)

    def botao_pagina(self, y, nome, rotulo, familia):
        """Botão de navegação; na família atividade-fim, com o marcador verde à esquerda."""
        ativa = nome == self.nome
        self.add("actionButton", 12, y, 196, 24, objetos={
            "icon": [{"properties": {"show": lit(False)}}],
            "text": [{"properties": {"show": lit(True), "text": lit(rotulo), "fontFamily": lit(FONTE),
                                     "fontSize": lit(10), "bold": lit(ativa),
                                     "fontColor": cor(BRANCO if ativa else NAVY)}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(NAVY if ativa else BRANCO),
                                     "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(False)}}],
            "shape": [{"properties": {"tileShape": lit("rectangleRounded"), "rectangleRoundedCurve": lit(6)}}]},
            container={**SEM_MOLDURA, "visualLink": [{"properties": {
                "show": lit(True), "type": lit("PageNavigation"), "navigationSection": lit(nome)}}]})
        if familia and familia != "gestao":   # marcador da família à esquerda do botão
            self.faixa(12, y + 2, 4, 20, FAMILIAS[familia][0])

    def cabecalho(self, texto: str, subtitulo_medida: str, filtros_pagina):
        filtros_pagina = list(filtros_pagina)
        cor_subtitulo = subtitulo_medida.replace("Subtítulo", "Cor do subtítulo", 1)   # terracota quando há atraso
        limite = X1 - PASSO_FILTRO * len(filtros_pagina) - 12   # o título não invade os filtros da página
        if self.familia:   # faixa na cor da família e o nome dela acima do título (a cor nunca vem sozinha)
            self.faixa(X0, 14, 4, 40, self.acento)
            # caixas com folga sobre a altura do texto: a caixa de texto do Power BI mostra barra de rolagem quando
            # o texto encosta na borda (7 pt em 14 px e 18 pt em 32 px mostravam, 23/12/2026)
            self.caixa_texto(X0 + 12, 7, 240, 20, [(FAMILIAS[self.familia][1], {"tamanho": 7, "cor": CINZA_ESCURO,
                                                                                "negrito": True})])
            self.caixa_texto(X0 + 12, 20, limite - X0 - 12, 44, [(texto, {"tamanho": 18, "cor": NAVY,
                                                                          "negrito": True})])
            self.texto_medida_esquerda(X0 + 12, 62, X1 - X0 - 12, 26, subtitulo_medida, tamanho=9,
                                       cor_texto=cor_subtitulo, quebra=True)
        else:
            self.caixa_texto(X0, 10, limite - X0, 44, [(texto, {"tamanho": 18, "cor": NAVY, "negrito": True})])
            self.texto_medida_esquerda(X0, 54, X1 - X0, 30, subtitulo_medida, tamanho=9,
                                       cor_texto=cor_subtitulo, quebra=True)
        # filtros da página, alinhados à direita do cabeçalho
        x = X1
        for rotulo, tabela, campo in reversed(filtros_pagina):
            x -= PASSO_FILTRO
            self.filtro(x, 12, PASSO_FILTRO - 8, 52, tabela, campo, rotulo, fundo=True)

    # ------------------------------------------------------------------------------- componentes
    def cartao(self, x, y, w, h):
        """Fundo branco com borda, para textos de medida."""
        self.add("shape", x, y, w, h, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangleRounded"), "rectangleRoundedCurve": lit(8)}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BRANCO), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(True), "lineColor": cor(BORDA), "weight": lit(1)}}]},
            container=SEM_MOLDURA)
        self.faixa(x + 1, y + 10, 4, h - 20, self.acento)

    def filtro(self, x, y, w, h, tabela, campo, rotulo, sync=None, fundo=False, unico=None):
        """unico: valor já escolhido ao abrir, num filtro que só aceita um."""
        cont = dict(SEM_MOLDURA)
        if fundo:
            cont = {"padding": [{"properties": {"top": lit(4), "bottom": lit(4), "left": lit(8), "right": lit(8)}}],
                    "title": [{"properties": {"show": lit(False)}}]}
        inicial = {} if not unico else {"general": [{"properties": {"filter": {"filter": {
            "Version": 2, "From": [{"Name": "t", "Entity": tabela, "Type": 0}], "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": campo}}],
                "Values": [[{"Literal": {"Value": f"'{unico}'"}}]]}}}]}}}}]}
        if (tabela, campo) in COM_BUSCA:
            inicial = {"general": [{"properties": {"selfFilterEnabled": lit(True)}}]}
        return sem_vazio(self.add("slicer", x, y, w, h, query={"Values": [coluna(tabela, campo, rotulo)]}, objetos={
            **inicial,
            "data": [{"properties": {"mode": lit("Dropdown")}}],
            "header": [{"properties": {"show": lit(True), "text": lit(rotulo), "fontColor": cor(CINZA_ESCURO),
                                       "textSize": lit(8), "fontFamily": lit(FONTE)}}],   # no filtro é textSize
            "items": [{"properties": {"fontColor": cor(PRETO), "textSize": lit(9), "fontFamily": lit(FONTE)}}],
            "selection": [{"properties": {"strictSingleSelect" if campo in UNICO else "singleSelect": lit(True)} if unico else
                           {"selectAllCheckboxEnabled": lit(True)}}]},
            container=cont, sync=sync), tabela, campo)

    def indicador(self, x, y, w, h, rotulo: str, valor: str, variacao: str | None, serie: str | None,
                  destaque=False):
        """Cartão executivo: rótulo, número grande, minigráfico de 12 meses e variação colorida com seta.
        Cartão largo: minigráfico à direita do número. Estreito: minigráfico abaixo dele."""
        self.add("shape", x, y, w, h, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangleRounded"), "rectangleRoundedCurve": lit(8)}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BRANCO), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(True), "lineColor": cor(BORDA), "weight": lit(1)}}]},
            container=SEM_MOLDURA)
        if self.familia in ("fim", "indicadores"):
            self.faixa(x + 1, y + 10, 4, h - 20, self.acento)
        if rotulo.startswith("["):   # rótulo que muda com um filtro: texto de uma medida
            self.texto_medida_esquerda(x + 12, y + 6, w - 24, 21, rotulo[1:-1])
        else:
            self.caixa_texto(x + 12, y + 6, w - 24, 21, [(rotulo, {"tamanho": 9, "cor": CINZA_ESCURO})])
        largo = w >= 220
        cor_valor = TERRA if destaque else NAVY
        if largo:
            self.texto_medida_esquerda(x + 12, y + 26, (w * 0.74 if serie else w) - 12, 36, valor, tamanho=19,
                                       cor_texto=cor_valor, negrito=True)
            caixa_serie = (x + w * 0.75, y + 28, w * 0.25 - 10, h - 62)
        else:
            self.texto_medida_esquerda(x + 12, y + 24, w - 24, 32, valor, tamanho=16, cor_texto=cor_valor,
                                       negrito=True)
            caixa_serie = (x + 10, y + 52, w - 20, h - 88)
        if variacao:
            topo = y + h - (30 if largo else 36)
            self.texto_medida_esquerda(x + 12, topo, w - 24, y + h - 2 - topo, f"Var {variacao} (texto)", tamanho=8,
                                       cor_texto=f"Var {variacao} (cor)", quebra=True)
        if serie:
            self.add("lineChart", *caixa_serie,
                     query={"Category": [coluna(CALENDARIO, "mes_ref")], "Y": [medida(serie)]}, objetos={
                         "categoryAxis": [{"properties": {"show": lit(False)}}],
                         "valueAxis": [{"properties": {"show": lit(False), "gridlineShow": lit(False)}}],
                         "legend": [{"properties": {"show": lit(False)}}],
                         "dataPoint": [{"properties": {"fill": cor(VERDE if self.familia == "fim" else AGUA)}}],
                         "lineStyles": [{"properties": {"strokeWidth": lit(2), "showMarker": lit(False)}}]},
                     container=SEM_MOLDURA, ordenar=(coluna(CALENDARIO, "mes_ref"), "Ascending"))

    def indicadores(self, specs: list[tuple], y=None, h=104, x0=X0, x1=X1):
        """specs: (rótulo, medida de valor, variação ou None, série ou None[, destaque]). Sem y: próxima linha."""
        if y is None:
            y = self.linha(h)
        passo = (x1 - x0 - VAO * (len(specs) - 1)) / len(specs)
        for i, s in enumerate(specs):
            self.indicador(x0 + i * (passo + VAO), y, passo, h, *s)

    def grafico(self, tipo, x, y, w, h, texto, categoria, medidas, serie=None, subtitulo=None, ordem=None,
                rotulos=True, unidades=None, cores=None, legenda=None, empilhar_series=False, margem=40,
                tracejadas=(), eixo_max=None, quadros=None, do_zero=False, casas=None):
        """quadros: (tabela, coluna) que divide o gráfico em pequenos quadros, um por valor. categoria: (tabela, coluna); medidas: lista de nomes; serie: (tabela, coluna) opcional;
        tracejadas: medidas de linha em traço fino (média de 12 meses sobre a série mensal). rotulos="total": em colunas
        empilhadas, só a soma no topo de cada uma. casas: decimais do rótulo."""
        so_total, rotulos = rotulos == "total", rotulos is True
        rotulos_medidas = {}
        if any(isinstance(mm, tuple) for mm in medidas):   # (medida, rótulo na legenda)
            rotulos_medidas = {mm[0]: mm[1] for mm in medidas if isinstance(mm, tuple)}
            medidas = [mm[0] if isinstance(mm, tuple) else mm for mm in medidas]
        query = {"Category": [coluna(*categoria)], "Y": [medida(mm, rotulos_medidas.get(mm)) for mm in medidas]}
        if serie:
            query["Series"] = [coluna(*serie)]
        if quadros:
            query["Rows"] = [coluna(*quadros[:2])]
        rot = {"show": lit(rotulos), "color": cor(CINZA_ESCURO), "fontSize": lit(8)}
        # contagem e percentual sem unidade automática (o Power BI escreveria "5 Mil" para 5.743)
        # "auto" só onde o mesmo gráfico vai de uma pessoa (mil) ao Ibama inteiro (milhões); 0 = automática no Power BI
        rot["labelDisplayUnits"] = lit(0 if unidades == "auto" else unidades or 1)
        if tipo in ("clusteredBarChart", "clusteredColumnChart") and rotulos:
            # rótulo dentro da barra longa ficaria cinza sobre navy: fundo branco o deixa legível dentro e fora
            rot.update({"enableBackground": lit(True), "backgroundColor": cor(BRANCO),
                        "backgroundTransparency": lit(15)})
        if unidades:
            rot["labelPrecision"] = lit(1 if unidades == "auto" or unidades >= 1e6 else 0)
        if casas is not None:
            rot["labelPrecision"] = lit(casas)
        if tipo == "hundredPercentStackedColumnChart":   # rótulo dentro da faixa: a cor fica com o Power BI, clara ou escura
            rot.pop("color")
        objetos = {"labels": [{"properties": rot}],
                   "legend": [{"properties": {"show": lit(bool(serie) or len(medidas) > 1 if legenda is None
                                                       else legenda), "position": lit("Top"),
                                         "showTitle": lit(False)}}]}   # sem o nome do campo ("grupo") na legenda
        if so_total:
            objetos["totals"] = [{"properties": {**rot, "show": lit(True)}}]
        objetos["valueAxis"] = [{"properties": {"labelDisplayUnits": rot["labelDisplayUnits"], "fontSize": lit(8)}}]
        if eixo_max is not None:   # percentual perto do topo: sem teto fixo, o rótulo da barra alta some
            objetos["valueAxis"][0]["properties"].update({"start": lit(0), "end": lit(eixo_max)})
        elif do_zero:   # linhas comparadas em gráficos alinhados: eixo cortado exageraria a variação
            objetos["valueAxis"][0]["properties"]["start"] = lit(0)
        if not serie:
            if self.familia == "fim":
                paleta = cores or ([VERDE] if len(medidas) == 1 else [VERDE, NAVY, AGUA, TERRA])
            elif self.familia == "indicadores":
                paleta = cores or [AGUA, CINZA_ESCURO, NAVY]
            else:
                paleta = cores or ([NAVY] if len(medidas) == 1 else [NAVY, AGUA, NAVY_CLARO, TERRA])
            objetos["dataPoint"] = [{"properties": {"fill": cor(c)}, "selector": {"metadata": f"Medidas.{mm}"}}
                                    for mm, c in zip(medidas, paleta)]
            if len(medidas) == 1:   # barra e coluna de uma medida só ignoram a cor com seletor (saíam em navy)
                objetos["dataPoint"].insert(0, {"properties": {"fill": cor(paleta[0])}})
        eixo = {"fontSize": lit(9)}
        if tipo == "clusteredBarChart":   # rótulos das categorias com espaço para o nome inteiro
            eixo["maxMarginFactor"] = lit(margem)
        if categoria[1] in ("ano", "ano_pca", "ano_prodes", "nivel"):   # número: sem isto o eixo vira contínuo (2010 a 2030)
            eixo["axisType"] = lit("Categorical")
        objetos["categoryAxis"] = [{"properties": eixo}]
        if serie or len(medidas) > 1:
            objetos["legend"][0]["properties"]["fontSize"] = lit(9)
        if tipo in ("lineChart", "stackedAreaChart"):
            objetos["lineStyles"] = [{"properties": {"strokeWidth": lit(2), "showMarker": lit(False)}}]
            objetos["lineStyles"] += [{"properties": {"strokeWidth": lit(2), "lineStyle": lit("dashed")},
                                       "selector": {"metadata": f"Medidas.{mm}"}} for mm in tracejadas]
        if quadros:   # (tabela, coluna, colunas da grade, linhas da grade)
            objetos["smallMultiplesLayout"] = [{"properties": {"gridLineType": lit("inner"), "gridLineColor": cor(BORDA),
                                                               "columnCount": inteiro(quadros[2]),
                                                               "rowCount": inteiro(quadros[3])}}]
            objetos["subheader"] = [{"properties": {"fontSize": lit(9), "fontColor": cor(NAVY), "bold": lit(True),
                                                    "wordWrap": lit(True)}}]
        if ordem == "valor":
            ordenar = (medida(medidas[0]), "Descending")
        else:
            ordenar = (coluna(*categoria), "Ascending")
        return self.add(tipo, x, y, w, h, query=query, objetos=objetos, container=titulo(texto, subtitulo),
                        ordenar=ordenar)

    def dispersao(self, x, y, w, h, texto, categoria, eixo_x, eixo_y, tamanho, subtitulo=None,
                  limites=(None, None), inicios=(None, None)):
        """Dispersão com bolha: um ponto por categoria, com o nome ao lado. eixo_x, eixo_y e tamanho: (medida, rótulo);
        limites e inicios: medidas com o fim e o começo de cada eixo (folga para a bolha da borda)."""
        def eixo(rotulo, limite, inicio):
            fim = {"end": texto_medida(limite)} if limite else {}
            if inicio:
                fim["start"] = texto_medida(inicio)
            return [{"properties": {**fim, "show": lit(True), "showAxisTitle": lit(True), "titleText": lit(rotulo),
                                    "fontSize": lit(8), "labelDisplayUnits": lit(1)}}]
        c = VERDE if self.familia == "fim" else NAVY
        return self.add("scatterChart", x, y, w, h, query={
            "Category": [coluna(*categoria)], "X": [medida(*eixo_x)], "Y": [medida(*eixo_y)],
            "Size": [medida(*tamanho)]}, objetos={
            "categoryAxis": eixo(eixo_x[1], limites[0], inicios[0]), "valueAxis": eixo(eixo_y[1], limites[1], inicios[1]),
            "bubbles": [{"properties": {"bubbleSize": lit(-15)}}],
            "categoryLabels": [{"properties": {"show": lit(True), "color": cor(CINZA_ESCURO), "fontSize": lit(9)}}],
            "legend": [{"properties": {"show": lit(False)}}],
            "dataPoint": [{"properties": {"fill": cor(c)}}]}, container=titulo(texto, subtitulo))

    def mapa(self, x, y, w, h, texto, valor, subtitulo=None, dicas=(), categoria=("UF", "uf"), escura=None,
             clara=None):
        """Mapa do Brasil por UF ("Mapa de formas" nativo, com os contornos do IBGE embutidos no relatório). valor e
        dicas: medida ou (medida, rótulo). Degradê de uma cor só; UF sem dado fica cinza. O mapa não escreve valores
        sobre as UFs: vai sempre acompanhado de barras ou de um quadro por UF."""
        valor = valor if isinstance(valor, tuple) else (valor, None)
        clara_padrao, forte = CLARA_ESCURA[self.familia or "gestao"]
        def ponta(c):
            return {"color": {"Literal": {"Value": f"'{c}'"}}}
        degrade = {"solid": {"color": {"expr": {"FillRule": {
            "Input": ref_medida(valor[0]),
            "FillRule": {"linearGradient2": {"min": ponta(clara or clara_padrao), "max": ponta(escura or forte),
                                             "nullColoringStrategy": {"strategy": {"Literal": {
                                                 "Value": "'noColor'"}}}}}}}}}}
        query = {"Category": [coluna(*categoria)], "Value": [medida(*valor)]}
        if dicas:
            query["Tooltips"] = [medida(*(d if isinstance(d, tuple) else (d, None))) for d in dicas]
        return self.add("shapeMap", x, y, w, h, query=query, objetos={
            "shape": [{"properties": {
                "map": {"geoJson": {"type": lit("packaged"), "name": lit(ARQ_MAPA), "content": imagem(ARQ_MAPA)}},
                "projectionEnum": lit("mercator")}}],
            "dataPoint": [{"properties": {"fill": degrade},
                           "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
            "defaultColors": [{"properties": {"defaultShow": lit(True), "defaultColor": cor("#ECEEF2"),
                                              "borderColor": cor("#A6AEBD"), "borderThickness": lit(1)}}],
            "legend": [{"properties": {"show": lit(False)}}],
            "zoom": [{"properties": {"autoZoom": lit(False), "selectionZoom": lit(False),
                                     "manualZoom": lit(False)}}]}, container=titulo(texto, subtitulo))

    def matriz_calor(self, x, y, w, h, texto, linhas, colunas_, valor, subtitulo=None):
        """Matriz com a célula colorida pelo valor (degradê de uma cor): linhas e colunas_ são (tabela, coluna)."""
        clara, forte = CLARA_ESCURA["fim" if self.familia == "fim" else "gestao"]
        def ponta(c):
            return {"color": {"Literal": {"Value": f"'{c}'"}}}
        fundo = {"solid": {"color": {"expr": {"FillRule": {"Input": ref_medida(valor), "FillRule": {"linearGradient2": {
            "min": ponta("#FFFFFF"), "max": ponta(MEIO_TOM[clara]),
            "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}}}}}}
        return self.add("pivotTable", x, y, w, h, query={
            "Rows": [coluna(*linhas, "Ano")], "Columns": [coluna(*colunas_)], "Values": [medida(valor)]}, objetos={
            "values": [{"properties": {"backColor": fundo},
                        "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                     "metadata": f"Medidas.{valor}"}},
                       {"properties": {"fontSize": lit(8)}}],
            "columnHeaders": [{"properties": {"fontSize": lit(9), "fontColor": cor(NAVY), "alignment": lit("Right")}}],
            "rowHeaders": [{"properties": {"fontSize": lit(9), "fontColor": cor(NAVY)}}],
            "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(True)}}],
            "grid": [{"properties": {"rowPadding": lit(3)}}]},
            container=titulo(texto, subtitulo), ordenar=(coluna(*linhas), "Descending"))

    def treemap(self, x, y, w, h, texto, grupo, valor, subtitulo=None):
        return self.add("treemap", x, y, w, h, query={"Group": [coluna(*grupo)], "Values": [medida(valor)]},
                        objetos={"labels": [{"properties": {"show": lit(True), "fontSize": lit(9)}}],
                                 "legend": [{"properties": {"show": lit(False)}}]},
                        container=titulo(texto, subtitulo), ordenar=(medida(valor), "Descending"))

    def tabela(self, x, y, w, h, campos: list[dict], texto, ordenar=None, subtitulo=None, larguras=None, quebra=True,
               totais=True, cores=None):
        """cores: {medida da coluna: medida que dá a cor do texto}. larguras: largura de cada coluna em px (None = automática); com quebra, texto longo vai para a linha
        de baixo em vez de ser cortado."""
        objetos = {"values": [{"properties": {"wordWrap": lit(quebra), "fontSize": lit(9)}}],
                   "columnHeaders": [{"properties": {"wordWrap": lit(True)}}]}
        for nome_coluna, nome_cor in (cores or {}).items():
            objetos["values"].append({"properties": {"fontColor": cor_medida(nome_cor)}, "selector": {
                "data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"Medidas.{nome_coluna}"}})
        if not totais:
            objetos["total"] = [{"properties": {"totals": lit(False)}}]
        if larguras:
            objetos["columnWidth"] = [{"properties": {"value": lit(lg)}, "selector": {"metadata": c["queryRef"]}}
                                      for c, lg in zip(campos, larguras) if lg]
        return self.add("tableEx", x, y, w, h, query={"Values": campos}, objetos=objetos,
                        container=titulo(texto, subtitulo), ordenar=ordenar)


    def aviso_vazio(self, x, y, w, h, nome_medida):
        """Mensagem dentro de um visual que pode vir vazio (ex.: tabela sem alterações)."""
        return self.texto_dinamico(x, y, w, h, nome_medida, tamanho=9, cor_texto=CINZA_ESCURO)


def sem_vazio(visual: dict, tabela: str, campo: str) -> dict:
    """Tira "(Em branco)" da lista do filtro. Ele aparece quando um fato aponta para fora da dimensão: há contratos que vencem
    depois do último ano do Calendário."""
    alvo = {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": campo}}],
            "Values": [[{"Literal": {"Value": "null"}}]]}
    visual["filterConfig"] = {"filters": [{
        "name": tag("vazio", visual["name"], campo)[:20], "field": coluna(tabela, campo)["field"], "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "t", "Entity": tabela, "Type": 0}],
                   "Where": [{"Condition": {"Not": {"Expression": {"In": alvo}}}}]},
        "objects": {"general": [{"properties": {"isInvertedSelectionMode": lit(True)}}]}}]}
    return visual


def so_com(visual: dict, tabela: str, campo: str, valores: tuple[str, ...]) -> dict:
    """Filtro fixo do visual, que o leitor não vê nem muda: só as linhas com um dos valores."""
    visual.setdefault("filterConfig", {"filters": []})["filters"] += [{
        "name": tag("filtro", visual["name"], campo)[:20], "field": coluna(tabela, campo)["field"], "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "t", "Entity": tabela, "Type": 0}], "Where": [{"Condition": {"In": {
            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": campo}}],
            "Values": [[{"Literal": {"Value": f"'{v}'"}}] for v in valores]}}}]}}]
    return visual


def espelhar_filtros(resumo: Pagina, paginas: list[Pagina]) -> None:
    """Faz o "Limpar todas as páginas" alcançar os filtros próprios de cada página.

    A ação nativa (ClearAllSlicers) só limpa os filtros da página aberta. Por isso cada filtro próprio ganha uma cópia
    na página de resumo, no mesmo grupo de sincronização: limpar a cópia limpa o original. As cópias ficam atrás do fundo
    branco da coluna lateral, e não ocultas (`isHidden`), porque a ação ignora filtro oculto; e não mudam nenhum visual do
    resumo (NoFilter). Filtro de seleção única (Ficha) fica de fora: o
    indicador escolhido não é recorte. Conferido no Desktop em 30/12/2026."""
    fundo = resumo.visuais[0]
    alvos = [v["name"] for v in resumo.visuais if '"Expression"' in json.dumps(v["visual"])]   # só o que lê dado
    espelhos = []
    for p in paginas:
        for v in p.visuais:
            vis = v["visual"]
            if vis["visualType"] != "slicer" or "syncGroup" in vis or "ingleSelect" in json.dumps(vis["objects"]):
                continue
            campo = vis["query"]["queryState"]["Values"]["projections"][0]["queryRef"]
            vis["syncGroup"] = {"groupName": f"pagina_{p.nome}_{campo}", "fieldChanges": True, "filterChanges": True}
            copia = deepcopy(v)
            n = len(espelhos)
            copia["name"] = f"{resumo.nome}_espelho{n:02d}"
            for f in copia.get("filterConfig", {}).get("filters", ()):
                f["name"] = tag("filtro", copia["name"], f["name"])[:20]
            copia["position"] = {"x": 12, "y": 80, "z": n * 10, "height": 52, "width": 190,
                                 "tabOrder": (len(resumo.visuais) + n) * 1000}
            espelhos.append(copia)
    fundo["position"]["z"] = 500   # acima dos espelhos (0 a 490), abaixo de todo o resto (1000 em diante)
    assert len(espelhos) < 50, "espelhos demais para ficarem atrás do fundo: rever a ordem z"
    nomes = [e["name"] for e in espelhos]
    resumo.interacoes += [{"source": o, "target": d, "type": "NoFilter"} for o in nomes for d in alvos + nomes if d != o]
    resumo.visuais += espelhos


def altura_barras(n: int, por_item: int = 22) -> int:
    """Altura de um gráfico de barras horizontais que mostra todas as n categorias, sem rolagem."""
    return 86 + n * por_item


def colunas_grade(n: int, i: int, span: int = 1, x0=X0, x1=X1) -> tuple[float, float]:
    """Posição x e largura de um bloco na grade de n colunas da área de conteúdo."""
    w = (x1 - x0 - VAO * (n - 1)) / n
    return x0 + i * (w + VAO), w * span + VAO * (span - 1)
