"""Plano de Contratações Anual (PCA) do Ibama (Compras.gov.br, módulo PGC).

Recorte: ano corrente e os dois seguintes (pedido de Adriano: interessa também o PCA dos anos
seguintes; o de 2027 já estava publicado em 22/12/2026). Na carga inicial entra também o ano
anterior. O parâmetro 'orgao' é o CNPJ sem máscara; o PCA fica espalhado por vários CNPJs da raiz
do Ibama, então a consulta percorre todos os que têm unidade no PNCP.

Códigos sem tabela oficial confirmada (categoria do artefato, prioridade, status de execução) são
publicados como vieram, sem rótulo inventado.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .comum import (COMPRAS, DivisaoIncompleta, ErroFonte, Saida, buscar_compras, data_iso, dividir_por_valores,
                    hoje, ler_csv)

ARQUIVO = "pca/pca_itens.csv"
TIPO_ITEM = {"M": "Material", "S": "Serviço"}
COLUNAS = [
    "ano_pca", "cnpj", "codigo_uasg", "nome_uasg", "uf", "numero_artefato", "titulo_projeto",
    "descricao_projeto", "descricao_objeto_dfd", "tipo_item", "codigo_categoria_artefato",
    "codigo_item_catalogo", "item_catalogo", "grupo", "classe", "quantidade", "valor_unitario",
    "valor_total", "codigo_prioridade", "data_prevista_formalizacao", "data_inicio_processo",
    "data_fim_processo", "duracao_processo_dias", "codigo_status_execucao", "item_sustentavel",
    "data_publicacao_pncp", "chave",
]


def transformar(x: dict, uf_por_uasg: dict[str, str]) -> dict:
    uasg = str(x.get("codigoUasg") or "")
    # chave = assinatura do registro bruto: itens distintos repetem orgao/ano/UASG/artefato/item
    # (344 itens viravam 285 chaves em 22/12/2026), então só registros idênticos são fundidos
    chave = hashlib.sha1(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return {
        "ano_pca": x.get("anoPcaProjetoCompra"),
        "cnpj": x.get("orgao") or "",
        "codigo_uasg": uasg,
        "nome_uasg": (x.get("nomeUasg") or "").strip(),
        "uf": uf_por_uasg.get(uasg, ""),
        "numero_artefato": x.get("descricaoArtefato") or x.get("numeroArtefato") or "",
        "titulo_projeto": (x.get("tituloProjetoCompra") or "").strip(),
        "descricao_projeto": " ".join((x.get("descricaoProjetoCompra") or "").split()),
        "descricao_objeto_dfd": " ".join((x.get("descricaoObjetoDfd") or "").split()),
        "tipo_item": TIPO_ITEM.get(x.get("tipoItem"), x.get("tipoItem") or ""),
        "codigo_categoria_artefato": x.get("codigoCategoriaArtefato"),
        "codigo_item_catalogo": x.get("codigoItemCatalogo") or "",
        "item_catalogo": (x.get("descricaoItemCatalogo") or "").strip(),
        "grupo": x.get("nomeGrupoServico") or x.get("nomeGrupoMaterial") or "",
        "classe": x.get("nomeClasseServico") or x.get("nomeClasseMaterial") or "",
        "quantidade": x.get("quantidadeItem"),
        "valor_unitario": x.get("valorUnitarioItem"),
        "valor_total": x.get("valorTotalItem"),
        "codigo_prioridade": x.get("nivelPrioridadeDfd"),
        "data_prevista_formalizacao": data_iso(x.get("dataPrevistaFormalizacaoDemanda")),
        "data_inicio_processo": data_iso(x.get("dataInicioProcessoCompra")),
        "data_fim_processo": data_iso(x.get("dataFimProcessoCompra")),
        "duracao_processo_dias": x.get("duracaoProcessoCompra"),
        "codigo_status_execucao": x.get("statusContratacaoExecucao"),
        "item_sustentavel": x.get("itemSustentavel"),
        "data_publicacao_pncp": data_iso(x.get("dataHoraPublicacaoPncp")),
        "chave": chave,
    }


def anos_a_coletar(carga_inicial: bool) -> list[int]:
    ano = hoje().year
    anos = [ano, ano + 1, ano + 2]
    return [ano - 1] + anos if carga_inicial else anos


def coletar(contexto: dict) -> list[Saida]:
    # todos os CNPJs da raiz, sem filtrar por unidade no PNCP (o 0021-56 não tem e publica)
    cnpjs = [c["cnpj"] for c in contexto["cnpjs"]]
    if not cnpjs:
        raise ErroFonte("cadastro de CNPJs do Ibama vazio; rode a fonte 'cadastro' primeiro")
    uf_por_uasg = {u["codigo_uasg"]: u["uf"] for u in contexto.get("uasgs", [])}
    anos = anos_a_coletar(contexto.get("carga_inicial", False))
    # se um CNPJ tiver mais de 500 itens no ano, a consulta é repetida UASG a UASG: primeiro as ativas
    # (barato); se a soma não fechar com o total, com todas as UASGs do cadastro
    ativas = sorted(u["codigo_uasg"] for u in contexto.get("uasgs", []) if str(u.get("ativa")) == "True")
    por_ativas = dividir_por_valores("codigoUasg", ativas)
    por_todas = dividir_por_valores("codigoUasg", sorted(uf_por_uasg))
    novas = []
    for ano in anos:
        for cnpj in cnpjs:
            url, params = f"{COMPRAS}/modulo-pgc/1_consultarPgcDetalhe", {"orgao": cnpj, "anoPcaProjetoCompra": ano}
            try:
                itens = buscar_compras(url, params, divisor=por_ativas)
            except DivisaoIncompleta:
                itens = buscar_compras(url, params, divisor=por_todas)
            novas += [transformar(x, uf_por_uasg) for x in itens]

    anteriores = ler_csv(Path(contexto["dir_dados"]) / ARQUIVO)
    mantidas = [l for l in anteriores if l.get("ano_pca") and int(l["ano_pca"]) not in anos]
    por_chave = {l["chave"]: l for l in mantidas + novas}
    linhas = sorted(por_chave.values(), key=lambda l: (str(l["ano_pca"]), l["codigo_uasg"], l["chave"]))
    return [Saida(ARQUIVO, linhas, COLUNAS, minimo_linhas=50, referencia=hoje().isoformat(),
                  observacao=f"anos recoletados: {anos}; mantidos do arquivo anterior: {len(mantidas)}")]
