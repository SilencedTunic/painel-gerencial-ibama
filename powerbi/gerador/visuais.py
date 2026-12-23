"""Blocos visuais em PBIR: página com coluna lateral fixa, indicadores, gráficos, tabelas e filtros.

Grade da página (1280 x 720):
- régua de cinco cores no topo (6 px);
- coluna lateral de 220 px: logo, navegação entre páginas, filtros sincronizados e "Limpar filtros";
- área de conteúdo de x = 236 a 1264: cabeçalho (título, subtítulo dinâmico, filtros da página),
  indicadores e gráficos em cartões brancos.
"""

from __future__ import annotations

from .base import (AGUA, BORDA, BRANCO, CINZA_ESCURO, FONTE, NAVY, NAVY_CLARO, PRETO, SCHEMA, TERRA, V_VISUAL,
                   coluna, cor, cor_medida, lit, medida, texto_medida)
from .modelo import CALENDARIO

LARGURA, ALTURA = 1280, 720
TRILHO = 220                # coluna lateral
X0, X1 = 236, 1264          # área de conteúdo
VAO = 12

# páginas na ordem da navegação: (nome interno, rótulo do botão)
NAVEGACAO = [("visao", "Visão geral"), ("orcamento", "Orçamento"), ("pessoas", "Pessoas"),
             ("contratos", "Contratos"), ("licitacoes", "Licitações"), ("pca", "PCA"), ("viagens", "Viagens"),
             ("estrutura", "Estrutura"), ("sobre", "Sobre os dados")]

# filtros globais da coluna lateral (sincronizados em todas as páginas)
FILTROS_GLOBAIS = [("Ano", CALENDARIO, "ano"), ("Mês", CALENDARIO, "mes_nome"), ("Região", "UF", "regiao"),
                   ("UF", "UF", "uf"), ("Tipo de unidade", "Área", "tipo_area"),
                   ("Área", "Área", "area_sigla")]

SEM_MOLDURA = {"background": [{"properties": {"show": lit(False)}}],
               "border": [{"properties": {"show": lit(False)}}],
               "padding": [{"properties": {"top": lit(0), "bottom": lit(0), "left": lit(0), "right": lit(0)}}],
               "title": [{"properties": {"show": lit(False)}}],
               "dropShadow": [{"properties": {"show": lit(False)}}]}


def titulo(texto: str, subtitulo: str | None = None) -> dict:
    c = {"title": [{"properties": {"show": lit(True), "text": lit(texto), "fontColor": cor(NAVY),
                                   "fontSize": lit(11), "bold": lit(True)}}]}
    if subtitulo:
        c["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitulo), "fontColor": cor(CINZA_ESCURO),
                                         "fontSize": lit(9)}}]
    return c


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
        self.trilho()
        self.cabecalho(exibicao, subtitulo_medida, filtros_pagina)

    # ------------------------------------------------------------------------------- base
    def add(self, tipo: str, x, y, w, h, query=None, objetos=None, container=None, ordenar=None, sync=None):
        n = len(self.visuais)
        v = {"$schema": f"{SCHEMA}item/report/definition/visualContainer/{V_VISUAL}/schema.json",
             "name": f"{self.nome}_v{n:02d}",
             "position": {"x": round(x), "y": round(y), "z": n * 1000, "height": round(h), "width": round(w),
                          "tabOrder": n * 1000},
             "visual": {"visualType": tipo}}
        if query:
            v["visual"]["query"] = {"queryState": {papel: {"projections": proj} for papel, proj in query.items()}}
            if ordenar:
                campo, direcao = ordenar
                v["visual"]["query"]["sortDefinition"] = {"sort": [{"field": campo["field"], "direction": direcao}],
                                                          "isDefaultSort": False}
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
        self.add("shape", 0, 0, TRILHO, ALTURA, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangle")}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BRANCO), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(False)}}]}, container=SEM_MOLDURA)
        self.add("shape", TRILHO, 0, 1, ALTURA, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangle")}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BORDA), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(False)}}]}, container=SEM_MOLDURA)
        self.add("image", 0, 0, LARGURA, 6, objetos={
            "general": [{"properties": {"imageUrl": imagem("regua_ibama.png")}}],
            "imageScaling": [{"properties": {"imageScalingType": lit("Fill")}}]}, container=SEM_MOLDURA)
        self.add("image", 16, 18, 40, 42, objetos={
            "general": [{"properties": {"imageUrl": imagem("logo_ibama.png")}}],
            "imageScaling": [{"properties": {"imageScalingType": lit("Fit")}}]}, container=SEM_MOLDURA)
        self.caixa_texto(62, 18, 152, 44, [("Painel Gerencial", {"tamanho": 12, "cor": NAVY, "negrito": True}),
                                           ("Ibama · dados públicos", {"tamanho": 8, "cor": CINZA_ESCURO})])
        y = 74
        for nome, rotulo in NAVEGACAO:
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
            y += 26
        y += 8
        self.caixa_texto(16, y, 190, 18, [("FILTROS", {"tamanho": 8, "cor": CINZA_ESCURO, "negrito": True})])
        y += 20
        for rotulo, tabela, campo in FILTROS_GLOBAIS:
            self.filtro(12, y, 196, 54, tabela, campo, rotulo, sync=f"global_{campo}")
            y += 56
        self.add("actionButton", 12, y + 2, 196, 26, objetos={
            "icon": [{"properties": {"show": lit(False)}}],
            "text": [{"properties": {"show": lit(True), "text": lit("Limpar filtros"), "fontFamily": lit(FONTE),
                                     "fontSize": lit(10), "fontColor": cor(NAVY)}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BRANCO), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(True), "lineColor": cor(NAVY), "weight": lit(1)}}],
            "shape": [{"properties": {"tileShape": lit("rectangleRounded"), "rectangleRoundedCurve": lit(6)}}]},
            container={**SEM_MOLDURA, "visualLink": [{"properties": {"show": lit(True),
                                                                      "type": lit("ClearAllSlicers")}}]})

    def cabecalho(self, texto: str, subtitulo_medida: str, filtros_pagina):
        filtros_pagina = list(filtros_pagina)
        limite = X1 - 168 * len(filtros_pagina) - 12   # o subtítulo não invade os filtros da página
        self.caixa_texto(X0, 8, limite - X0, 36, [(texto, {"tamanho": 18, "cor": NAVY, "negrito": True})])
        self.texto_medida_esquerda(X0, 44, limite - X0, 28, subtitulo_medida, tamanho=9, quebra=True)
        # filtros da página, alinhados à direita do cabeçalho
        x = X1
        for rotulo, tabela, campo in reversed(filtros_pagina):
            x -= 168
            self.filtro(x, 12, 160, 52, tabela, campo, rotulo, fundo=True)

    # ------------------------------------------------------------------------------- componentes
    def filtro(self, x, y, w, h, tabela, campo, rotulo, sync=None, fundo=False):
        cont = dict(SEM_MOLDURA)
        if fundo:
            cont = {"padding": [{"properties": {"top": lit(4), "bottom": lit(4), "left": lit(8), "right": lit(8)}}],
                    "title": [{"properties": {"show": lit(False)}}]}
        return self.add("slicer", x, y, w, h, query={"Values": [coluna(tabela, campo, rotulo)]}, objetos={
            "data": [{"properties": {"mode": lit("Dropdown")}}],
            "header": [{"properties": {"show": lit(True), "text": lit(rotulo), "fontColor": cor(CINZA_ESCURO),
                                       "fontSize": lit(8), "fontFamily": lit(FONTE)}}],
            "items": [{"properties": {"fontColor": cor(PRETO), "fontSize": lit(9), "fontFamily": lit(FONTE)}}],
            "selection": [{"properties": {"selectAllCheckboxEnabled": lit(True)}}]},
            container=cont, sync=sync)

    def indicador(self, x, y, w, h, rotulo: str, valor: str, variacao: str | None, serie: str | None,
                  destaque=False):
        """Cartão executivo: rótulo, número grande, minigráfico de 12 meses e variação colorida com seta.
        Cartão largo: minigráfico à direita do número. Estreito: minigráfico abaixo dele."""
        self.add("shape", x, y, w, h, objetos={
            "shape": [{"properties": {"tileShape": lit("rectangleRounded"), "rectangleRoundedCurve": lit(8)}}],
            "fill": [{"properties": {"show": lit(True), "fillColor": cor(BRANCO), "transparency": lit(0)}}],
            "outline": [{"properties": {"show": lit(True), "lineColor": cor(BORDA), "weight": lit(1)}}]},
            container=SEM_MOLDURA)
        self.caixa_texto(x + 12, y + 8, w - 24, 18, [(rotulo, {"tamanho": 9, "cor": CINZA_ESCURO})])
        largo = w >= 220
        cor_valor = TERRA if destaque else NAVY
        if largo:
            self.texto_medida_esquerda(x + 12, y + 26, (w * 0.64 if serie else w) - 12, 36, valor, tamanho=20,
                                       cor_texto=cor_valor, negrito=True)
            caixa_serie = (x + w * 0.65, y + 28, w * 0.35 - 10, h - 62)
        else:
            self.texto_medida_esquerda(x + 12, y + 24, w - 24, 32, valor, tamanho=17, cor_texto=cor_valor,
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
                         "dataPoint": [{"properties": {"fill": cor(AGUA)}}],
                         "lineStyles": [{"properties": {"strokeWidth": lit(2), "showMarker": lit(False)}}]},
                     container=SEM_MOLDURA, ordenar=(coluna(CALENDARIO, "mes_ref"), "Ascending"))

    def indicadores(self, specs: list[tuple], y, h=104, x0=X0, x1=X1):
        """specs: (rótulo, medida de valor, variação ou None, série ou None[, destaque])."""
        passo = (x1 - x0 - VAO * (len(specs) - 1)) / len(specs)
        for i, s in enumerate(specs):
            self.indicador(x0 + i * (passo + VAO), y, passo, h, *s)

    def grafico(self, tipo, x, y, w, h, texto, categoria, medidas, serie=None, subtitulo=None, ordem=None,
                rotulos=True, unidades=None, cores=None, legenda=None, empilhar_series=False):
        """categoria: (tabela, coluna); medidas: lista de nomes; serie: (tabela, coluna) opcional."""
        rotulos_medidas = {}
        if any(isinstance(mm, tuple) for mm in medidas):   # (medida, rótulo na legenda)
            rotulos_medidas = {mm[0]: mm[1] for mm in medidas if isinstance(mm, tuple)}
            medidas = [mm[0] if isinstance(mm, tuple) else mm for mm in medidas]
        query = {"Category": [coluna(*categoria)], "Y": [medida(mm, rotulos_medidas.get(mm)) for mm in medidas]}
        if serie:
            query["Series"] = [coluna(*serie)]
        rot = {"show": lit(rotulos), "color": cor(CINZA_ESCURO), "fontSize": lit(8)}
        if unidades:
            rot["labelDisplayUnits"] = lit(unidades)
            rot["labelPrecision"] = lit(1 if unidades >= 1e6 else 0)
        if tipo in ("clusteredBarChart", "clusteredColumnChart") and rotulos:
            rot["labelPosition"] = lit("OutsideEnd")
        objetos = {"labels": [{"properties": rot}],
                   "legend": [{"properties": {"show": lit(bool(serie) or len(medidas) > 1 if legenda is None
                                                       else legenda), "position": lit("Top")}}]}
        if unidades:
            objetos["valueAxis"] = [{"properties": {"labelDisplayUnits": lit(unidades)}}]
        if not serie:
            paleta = cores or ([NAVY] if len(medidas) == 1 else [NAVY, AGUA, NAVY_CLARO, TERRA])
            objetos["dataPoint"] = [{"properties": {"fill": cor(c)}, "selector": {"metadata": f"Medidas.{mm}"}}
                                    for mm, c in zip(medidas, paleta)]
        if tipo == "clusteredBarChart":   # rótulos das categorias com mais espaço (nomes de ação, fornecedor)
            objetos["categoryAxis"] = [{"properties": {"maxMarginFactor": lit(40)}}]
        if categoria[1] == "ano":   # ano é número: sem isto o eixo vira contínuo (2010 a 2030)
            objetos["categoryAxis"] = [{"properties": {"axisType": lit("Categorical")}}]
        if tipo == "lineChart":
            objetos["lineStyles"] = [{"properties": {"strokeWidth": lit(2), "showMarker": lit(False)}}]
        if ordem == "valor":
            ordenar = (medida(medidas[0]), "Descending")
        else:
            ordenar = (coluna(*categoria), "Ascending")
        return self.add(tipo, x, y, w, h, query=query, objetos=objetos, container=titulo(texto, subtitulo),
                        ordenar=ordenar)

    def treemap(self, x, y, w, h, texto, grupo, valor, subtitulo=None):
        return self.add("treemap", x, y, w, h, query={"Group": [coluna(*grupo)], "Values": [medida(valor)]},
                        objetos={"labels": [{"properties": {"show": lit(True), "fontSize": lit(9)}}],
                                 "legend": [{"properties": {"show": lit(False)}}]},
                        container=titulo(texto, subtitulo), ordenar=(medida(valor), "Descending"))

    def tabela(self, x, y, w, h, campos: list[dict], texto, ordenar=None, subtitulo=None, larguras=None):
        """larguras: largura de cada coluna em px (None = automática); texto longo é cortado na célula."""
        objetos = {"values": [{"properties": {"wordWrap": lit(False)}}],
                   "columnHeaders": [{"properties": {"wordWrap": lit(True)}}]}
        if larguras:
            objetos["columnWidth"] = [{"properties": {"value": lit(lg)}, "selector": {"metadata": c["queryRef"]}}
                                      for c, lg in zip(campos, larguras) if lg]
        return self.add("tableEx", x, y, w, h, query={"Values": campos}, objetos=objetos,
                        container=titulo(texto, subtitulo), ordenar=ordenar)

    def nota(self, texto: str, y=694):
        self.caixa_texto(X0, y, X1 - X0, 22, [(texto, {"tamanho": 8, "cor": CINZA_ESCURO})])

    def aviso_vazio(self, x, y, w, h, nome_medida):
        """Mensagem dentro de um visual que pode vir vazio (ex.: tabela sem alterações)."""
        return self.texto_dinamico(x, y, w, h, nome_medida, tamanho=9, cor_texto=CINZA_ESCURO)


def colunas_grade(n: int, i: int, span: int = 1, x0=X0, x1=X1) -> tuple[float, float]:
    """Posição x e largura de um bloco na grade de n colunas da área de conteúdo."""
    w = (x1 - x0 - VAO * (n - 1)) / n
    return x0 + i * (w + VAO), w * span + VAO * (span - 1)
