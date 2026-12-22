"""Estrutura organizacional do Ibama pelo Siorg (API pública, sem chave).

Recorte: unidade 1812 (Ibama) e todas as subordinadas, de qualquer nível, inclusive Superintendências.

Tabelas:
- siorg/unidades.csv: retrato vigente, uma linha por unidade, com nível na hierarquia, caminho de
  siglas, unidade de 1º nível (diretoria, Superintendência, assessoria) e UF.
- historico/siorg_alteracoes.csv: diferenças entre o retrato anterior e o de hoje (criada, extinta,
  renomeada, nova sigla, nova subordinação, nova categoria). Só cresce. O Siorg não expõe histórico
  pela API; sem esse diff não há "alterações detectadas".
- historico/siorg_AAAAMM.csv: contagem mensal por unidade de 1º nível e categoria.

Cuidados:
- o endpoint orgao-entidade/completa ignora o filtro e devolve todos os órgãos do Executivo: usar
  estrutura-organizacional/completa?codigoUnidade=1812.
- códigos vêm como URI ("…/id/unidade-organizacional/1827"): fica só o número.
- a categoria vem só como código; o rótulo vem de /doc/categoria-unidade (sem ele, publica o código).
- retrato que encolhe demais não gera diff (seriam "extinções" falsas): a fonte falha antes.
"""

from __future__ import annotations

from pathlib import Path

from .comum import SIORG_IBAMA, ErroFonte, Saida, get_json, hoje, ler_csv

SIORG = "https://estruturaorganizacional.dados.gov.br"
ARQ_UNIDADES = "siorg/unidades.csv"
ARQ_ALTERACOES = "historico/siorg_alteracoes.csv"
MINIMO_UNIDADES = 300  # 461 em 22/12/2026
TIPOS = {"entidade": "Entidade", "unidade-administrativa": "Unidade administrativa",
         "unidade-colegiada": "Unidade colegiada", "orgao": "Órgão"}

COLUNAS = ["codigo", "codigo_pai", "sigla", "nome", "tipo", "codigo_categoria", "categoria",
           "area_atuacao", "nivel", "caminho", "codigo_nivel1", "sigla_nivel1", "nome_nivel1", "uf",
           "codigo_ibge_municipio", "normatizacao", "versao", "vigente_desde"]
COLUNAS_ALTERACOES = ["data_deteccao", "codigo", "sigla", "nome", "sigla_nivel1", "alteracao", "antes",
                      "depois"]
COLUNAS_MENSAL = ["mes", "codigo_nivel1", "sigla_nivel1", "nome_nivel1", "categoria", "unidades"]
COMPARADOS = [("nome", "renomeada"), ("sigla", "nova sigla"), ("codigo_pai", "nova subordinação"),
              ("codigo_categoria", "nova categoria")]


def codigo(uri) -> str:
    return str(uri).rstrip("/").split("/")[-1] if uri else ""


def categorias() -> dict[str, str]:
    try:
        dados = get_json(f"{SIORG}/doc/categoria-unidade", timeout=60) or {}
    except ErroFonte:
        return {}
    return {str(c["codigoCategoriaUnidade"]): c.get("descricaoCategoriaUnidade", "")
            for c in dados.get("categoriaUnidade", [])}


def montar(brutas: list[dict], rotulos: dict[str, str]) -> list[dict]:
    """Transforma a lista do Siorg em linhas com nível, caminho e unidade de 1º nível."""
    raiz = str(SIORG_IBAMA)
    por_codigo = {codigo(x["codigoUnidade"]): x for x in brutas}
    if raiz not in por_codigo:
        raise ErroFonte(f"a unidade {raiz} (Ibama) não veio na estrutura do Siorg")
    pai = {c: codigo(x.get("codigoUnidadePai")) for c, x in por_codigo.items()}

    def ancestrais(c: str) -> list[str]:
        cadeia, vistos = [c], {c}
        while cadeia[-1] != raiz:
            p = pai.get(cadeia[-1], "")
            if not p or p in vistos or p not in por_codigo:
                return []  # fora da árvore do Ibama (ou ciclo): não entra
            cadeia.append(p)
            vistos.add(p)
        return list(reversed(cadeia))  # raiz ... unidade

    linhas = []
    for c, x in por_codigo.items():
        cadeia = ancestrais(c)
        if not cadeia:
            continue
        n1 = por_codigo[cadeia[1]] if len(cadeia) > 1 else por_codigo[raiz]
        end = (x.get("endereco") or [{}])[0] or {}
        cat = codigo(x.get("codigoCategoriaUnidade"))
        linhas.append({
            "codigo": c, "codigo_pai": pai[c] if c != raiz else "", "sigla": (x.get("sigla") or "").strip(),
            "nome": (x.get("nome") or "").strip(),
            "tipo": TIPOS.get(codigo(x.get("codigoTipoUnidade")), codigo(x.get("codigoTipoUnidade"))),
            "codigo_categoria": cat, "categoria": rotulos.get(cat, ""),
            "area_atuacao": x.get("areaAtuacao") or "", "nivel": len(cadeia) - 1,
            "caminho": " > ".join((por_codigo[a].get("sigla") or a).strip() for a in cadeia),
            "codigo_nivel1": codigo(n1["codigoUnidade"]), "sigla_nivel1": (n1.get("sigla") or "").strip(),
            "nome_nivel1": (n1.get("nome") or "").strip(), "uf": end.get("uf") or "",
            "codigo_ibge_municipio": end.get("municipio") or "", "normatizacao": x.get("nivelNormatizacao") or "",
            "versao": x.get("versaoConsulta") or "", "vigente_desde": x.get("dataInicialVersaoConsulta") or "",
        })
    return sorted(linhas, key=lambda l: (int(l["nivel"]), l["caminho"]))


def alteracoes(anteriores: list[dict], atuais: list[dict], data: str) -> list[dict]:
    antes = {l["codigo"]: l for l in anteriores}
    agora = {l["codigo"]: l for l in atuais}
    saida = []

    def reg(l, alteracao, de="", para=""):
        saida.append({"data_deteccao": data, "codigo": l["codigo"], "sigla": l["sigla"], "nome": l["nome"],
                      "sigla_nivel1": l.get("sigla_nivel1", ""), "alteracao": alteracao, "antes": de,
                      "depois": para})

    for c in sorted(agora.keys() - antes.keys()):
        reg(agora[c], "criada", para=agora[c]["caminho"])
    for c in sorted(antes.keys() - agora.keys()):
        reg(antes[c], "extinta", de=antes[c].get("caminho", ""))
    for c in sorted(agora.keys() & antes.keys()):
        for campo, rotulo in COMPARADOS:
            de, para = str(antes[c].get(campo, "")), str(agora[c].get(campo, ""))
            if de != para:
                if campo == "codigo_pai":
                    de, para = antes[c].get("caminho", de), agora[c]["caminho"]
                reg(agora[c], rotulo, de, para)
    return saida


def resumo_mensal(linhas: list[dict], mes: str) -> list[dict]:
    cont: dict[tuple, int] = {}
    for l in linhas:
        if int(l["nivel"]) == 0:
            continue
        k = (l["codigo_nivel1"], l["sigla_nivel1"], l["nome_nivel1"], l["categoria"] or l["codigo_categoria"])
        cont[k] = cont.get(k, 0) + 1
    return [{"mes": mes, "codigo_nivel1": k[0], "sigla_nivel1": k[1], "nome_nivel1": k[2], "categoria": k[3],
             "unidades": n} for k, n in sorted(cont.items())]


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    dados = get_json(f"{SIORG}/doc/estrutura-organizacional/completa", {"codigoUnidade": SIORG_IBAMA},
                     timeout=180) or {}
    servico = dados.get("servico") or {}
    if servico.get("codigoErro") not in (0, None):
        raise ErroFonte(f"Siorg respondeu erro {servico.get('codigoErro')}: {servico.get('mensagem')}")
    rotulos = categorias()
    linhas = montar(dados.get("unidades") or [], rotulos)

    if len(linhas) < MINIMO_UNIDADES:  # antes do diff: retrato recusado não pode virar alteração
        raise ErroFonte(f"Siorg devolveu {len(linhas)} unidades do Ibama, abaixo do mínimo de {MINIMO_UNIDADES}")
    anteriores = ler_csv(dir_dados / ARQ_UNIDADES)
    if anteriores and len(linhas) < 0.7 * len(anteriores):
        raise ErroFonte(f"estrutura do Siorg caiu de {len(anteriores)} para {len(linhas)} unidades; "
                        "retrato recusado (não gera extinções falsas)")
    data = hoje().isoformat()
    novas = alteracoes(anteriores, linhas, data) if anteriores else []
    hist = [l for l in ler_csv(dir_dados / ARQ_ALTERACOES) if l.get("data_deteccao") != data] + novas

    mes = data[:7].replace("-", "")
    obs = [f"{len(linhas)} unidades; {len(novas)} alterações detectadas hoje"]
    if not rotulos:
        obs.append("aviso: rótulos de categoria indisponíveis; publicado só o código")
    referencia = max((l["vigente_desde"] for l in linhas if l["vigente_desde"]), default=data)
    return [
        Saida(ARQ_UNIDADES, linhas, COLUNAS, minimo_linhas=MINIMO_UNIDADES, referencia=referencia,
              observacao="; ".join(obs)),
        Saida(ARQ_ALTERACOES, hist, COLUNAS_ALTERACOES, minimo_linhas=0, tolerancia_queda=1.0,
              referencia=referencia),
        Saida(f"historico/siorg_{mes}.csv", resumo_mensal(linhas, mes), COLUNAS_MENSAL, minimo_linhas=10,
              referencia=referencia),
    ]
