"""Plano de Contratações Anual (PCA) do Ibama, como publicado no PNCP.

Até 25/12/2026 a fonte era o módulo PGC do Compras.gov.br, abandonado por dois defeitos: trazia cerca de um
terço das contratações (o PCA de 2025 saía com 624 itens, contra 2.062 no plano publicado) e repetia a mesma
contratação em dois CNPJs. O PNCP é a publicação oficial (Lei 14.133, art. 12), sem repetição, e informa a
quantidade e o valor total de cada plano: a leitura só vale se os dois fecharem.

O PCA fica espalhado por CNPJs da raiz do Ibama, então a consulta percorre todos. Anos: o corrente e os dois
seguintes; até março, também o anterior; e os anos desde 2023 que ainda não estiverem na tabela.
"""

from __future__ import annotations

import csv
import io
import tempfile
from datetime import datetime
from pathlib import Path

from .comum import PNCP_API, ErroFonte, Saida, baixar_arquivo, data_iso, get_json, hoje, ler_csv

ARQUIVO = "pca/pca_itens.csv"
PRIMEIRO_ANO = 2023  # o plano de 2022 no PNCP tem só 278 itens (publicação parcial)
# colunas que só a fonte antiga informava: saem vazias porque o relatório publicado ainda as lê
SEM_ORIGEM = ["codigo_categoria_artefato", "codigo_prioridade", "data_inicio_processo", "data_fim_processo",
              "duracao_processo_dias", "codigo_status_execucao", "item_sustentavel", "descricao_projeto"]
COLUNAS = [
    "ano_pca", "cnpj", "codigo_uasg", "nome_uasg", "uf", "numero_artefato", "titulo_projeto",
    "descricao_projeto", "descricao_objeto_dfd", "tipo_item", "codigo_categoria_artefato",
    "codigo_item_catalogo", "item_catalogo", "grupo", "classe", "quantidade", "valor_unitario",
    "valor_total", "codigo_prioridade", "data_prevista_formalizacao", "data_inicio_processo",
    "data_fim_processo", "duracao_processo_dias", "codigo_status_execucao", "item_sustentavel",
    "data_publicacao_pncp", "chave",
]


def numero(texto: str) -> float:
    return float((texto or "0").replace(".", "").replace(",", "."))


def data_br(texto: str) -> str:
    return datetime.strptime(texto, "%d/%m/%Y").date().isoformat() if texto else ""


def ler_itens(texto: str) -> list[dict]:
    """Linhas do CSV do PNCP. As aspas são texto comum (polegadas, "in vitro"): tratá-las como delimitador
    juntava linhas e perdia 120 dos 3.363 itens de 2024."""
    linhas = list(csv.reader(io.StringIO(texto.lstrip("\ufeff")), delimiter=";", quoting=csv.QUOTE_NONE))
    cabecalho = [c.strip() for c in linhas[0]] if linhas else []
    itens = [l for l in linhas[1:] if l]
    if "Id do item no PCA" not in cabecalho or any(len(l) != len(cabecalho) for l in itens):
        raise ErroFonte("CSV do PCA no PNCP fora do formato esperado")
    return [dict(zip(cabecalho, (c.strip() for c in l))) for l in itens]


def transformar(x: dict, cnpj: str, ano: int, publicado: str, uasgs: dict[str, dict]) -> dict:
    uasg = x["UASG"]
    cadastro = uasgs.get(uasg, {})
    classe = x["Nome da Classificação Superior (Classe/Grupo)"]
    return {
        **dict.fromkeys(SEM_ORIGEM, ""),
        "ano_pca": ano, "cnpj": cnpj, "codigo_uasg": uasg,
        "nome_uasg": cadastro.get("nome_uasg") or x["Unidade Responsável"], "uf": cadastro.get("uf", ""),
        "numero_artefato": x["Identificador da Futura Contratação"],
        "titulo_projeto": x["Nome da Futura Contratação"], "descricao_objeto_dfd": x["Nome da Futura Contratação"],
        "tipo_item": x["Categoria do Item"], "codigo_item_catalogo": x["Código do Item"],
        "item_catalogo": x["Descrição do Item"] or x["Nome do PDM do Item"], "grupo": classe, "classe": classe,
        "quantidade": numero(x["Quantidade Estimada"]), "valor_unitario": numero(x["Valor Unitário Estimado (R$)"]),
        "valor_total": numero(x["Valor Total Estimado (R$)"]),
        "data_prevista_formalizacao": data_br(x["Data Desejada"]), "data_publicacao_pncp": publicado,
        "chave": f"{cnpj}-{ano}-{uasg}-{x['Id do item no PCA']}",
    }


def conferir(itens: list[dict], resumo: dict, rotulo: str) -> None:
    """A quantidade tem de ser a informada pelo PNCP; o valor, com folga para arredondamento."""
    valor, oficial = sum(numero(x["Valor Total Estimado (R$)"]) for x in itens), float(resumo.get("valorTotal") or 0)
    if len(itens) != resumo["quantidade"] or abs(valor - oficial) > max(1.0, 1e-6 * oficial):
        raise ErroFonte(f"PCA {rotulo}: {len(itens)} itens e R$ {valor:.2f} no arquivo, {resumo['quantidade']} itens "
                        f"e R$ {oficial:.2f} no resumo do PNCP")


def resumo_do_plano(cnpj: str, ano: int) -> dict | None:
    try:
        return get_json(f"{PNCP_API}/v1/orgaos/{cnpj}/pca/{ano}/consolidado", timeout=60)
    except ErroFonte as e:
        if str(e).startswith("HTTP 404"):   # este CNPJ não publicou plano no ano
            return None
        raise


def plano(cnpj: str, ano: int, uasgs: dict[str, dict]) -> list[dict]:
    for tentativa in (1, 2):   # o plano pode ser republicado entre o resumo e o arquivo
        resumo = resumo_do_plano(cnpj, ano)
        if not resumo or not resumo.get("quantidade"):
            return []
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "pca.csv"
            if baixar_arquivo(f"{PNCP_API}/v1/orgaos/{cnpj}/pca/{ano}/csv", destino) is None:
                raise ErroFonte(f"PCA {cnpj}/{ano}: o PNCP informa {resumo['quantidade']} itens, mas não entrega o arquivo")
            itens = ler_itens(destino.read_text(encoding="utf-8"))
        try:
            conferir(itens, resumo, f"{cnpj}/{ano}")
            break
        except ErroFonte:
            if tentativa == 2:
                raise
    publicado = data_iso(resumo.get("dataAtualizacao") or resumo.get("dataPublicacaoPncp"))
    return [transformar(x, cnpj, ano, publicado, uasgs) for x in itens]


def anos_a_coletar(presentes: set[int], carga_inicial: bool = False) -> list[int]:
    ano = hoje().year
    anos = set(range(PRIMEIRO_ANO, ano)) if carga_inicial else set(range(PRIMEIRO_ANO, ano)) - presentes
    if hoje().month <= 3:
        anos.add(ano - 1)
    return sorted(anos | {ano, ano + 1, ano + 2})


def coletar(contexto: dict) -> list[Saida]:
    cnpjs = [c["cnpj"] for c in contexto["cnpjs"]]
    if not cnpjs:
        raise ErroFonte("cadastro de CNPJs do Ibama vazio; rode a fonte 'cadastro' primeiro")
    uasgs = {u["codigo_uasg"]: u for u in contexto.get("uasgs", [])}
    # a chave com hífen é a do PNCP; linhas da fonte antiga não são aproveitadas
    anteriores = [l for l in ler_csv(Path(contexto["dir_dados"]) / ARQUIVO) if "-" in l["chave"]]
    anos = anos_a_coletar({int(l["ano_pca"]) for l in anteriores}, contexto.get("carga_inicial", False))
    novas = [l for ano in anos for cnpj in cnpjs for l in plano(cnpj, ano, uasgs)]
    if not any(l["ano_pca"] == hoje().year for l in novas):
        raise ErroFonte(f"nenhum item do PCA de {hoje().year} no PNCP")
    mantidas = [l for l in anteriores if int(l["ano_pca"]) not in anos]
    linhas = sorted(mantidas + novas, key=lambda l: (str(l["ano_pca"]), l["codigo_uasg"], l["chave"]))
    return [Saida(ARQUIVO, linhas, COLUNAS, minimo_linhas=500, referencia=hoje().isoformat(),
                  observacao=f"anos recoletados: {anos}; mantidos do arquivo anterior: {len(mantidas)}")]
