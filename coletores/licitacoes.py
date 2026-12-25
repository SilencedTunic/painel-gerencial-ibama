"""Contratações do Ibama pela Lei 14.133/2021 (Compras.gov.br, módulo contratações, dados do PNCP).

Filtro: por CNPJ (orgaoEntidadeCnpj), para cada CNPJ da raiz do Ibama que tem unidade no PNCP
(lista em cadastro/cnpjs_pncp.csv). Filtrar só pelo código do órgão ou só pelo CNPJ da sede devolve
dados incompletos (testado em 22/12/2026).

Modalidades na tabela do Compras.gov.br (manual da API v2.0, seção 10.1), não na do PNCP.

Incremental: a cada execução recoleta o ano corrente e o anterior (situação e valor homologado mudam
meses depois da publicação); anos mais antigos são mantidos do arquivo já publicado.

Trava contra resposta vazia indevida: se um CNPJ tinha 20 ou mais contratações num ano recoletado e
agora volta zero, a coleta falha e a versão anterior continua publicada.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .comum import COMPRAS, ErroFonte, Saida, buscar_compras, data_iso, dividir_por_data, hoje, ler_csv

MODALIDADES = {
    3: "Concorrência",
    4: "Concorrência internacional",
    5: "Pregão",
    6: "Dispensa de licitação",
    7: "Inexigibilidade de licitação",
    12: "Credenciamento",
    20: "Concurso",
}
CONTRATACAO_DIRETA = {6, 7}
ANO_INICIAL = 2023  # Lei 14.133 obrigatória a partir de 2024; 2023 entra parcial (transição)

ARQUIVO = "licitacoes/contratacoes_14133.csv"
COLUNAS = [
    "numero_controle_pncp", "ano", "cnpj", "codigo_uasg", "nome_uasg", "uf", "municipio",
    "codigo_modalidade", "modalidade", "contratacao_direta", "modo_disputa", "amparo_legal", "srp",
    "numero_compra", "processo", "objeto", "situacao", "existe_resultado", "orcamento_sigiloso",
    "data_publicacao", "data_abertura_propostas", "data_encerramento_propostas", "data_atualizacao",
    "valor_estimado", "valor_homologado", "alerta_qualidade",
]
LIMITE_RAZAO = 20         # estimado sobre homologado: R$ 264 mi x R$ 4,4 mi num contrato com os Correios (11/2026)
LIMITE_ESTIMADO = 10e9   # acima disso é erro de digitação: o orçamento anual inteiro do Ibama não passa de R$ 3 bi


def alertas(estimado, homologado) -> str:
    """Sinaliza valores incoerentes sem alterar o dado de origem (defeito 9: R$ 36 bi estimados numa
    inexigibilidade homologada por R$ 6 mil). O painel deixa os sinalizados fora das somas de valor estimado."""
    e, h = float(estimado or 0), float(homologado or 0)
    a = []
    if e > LIMITE_ESTIMADO:
        a.append("valor estimado acima de R$ 10 bi")
    if h > 0 and e > LIMITE_RAZAO * h:
        a.append(f"valor estimado mais de {LIMITE_RAZAO}x o homologado")
    return "; ".join(a)


def transformar(x: dict, cod_modalidade: int) -> dict:
    data_pub = data_iso(x.get("dataPublicacaoPncp"))
    return {
        "numero_controle_pncp": x.get("numeroControlePNCP") or x.get("idCompra") or "",
        "ano": data_pub[:4],
        "cnpj": x.get("orgaoEntidadeCnpj") or "",
        "codigo_uasg": str(x.get("unidadeOrgaoCodigoUnidade") or ""),
        "nome_uasg": (x.get("unidadeOrgaoNomeUnidade") or "").strip(),
        "uf": x.get("unidadeOrgaoUfSigla") or "",
        "municipio": x.get("unidadeOrgaoMunicipioNome") or "",
        "codigo_modalidade": cod_modalidade,
        "modalidade": MODALIDADES[cod_modalidade],
        "contratacao_direta": cod_modalidade in CONTRATACAO_DIRETA,
        "modo_disputa": x.get("modoDisputaNomePncp") or "",
        "amparo_legal": x.get("amparoLegalNome") or "",
        "srp": x.get("srp"),
        "numero_compra": x.get("numeroCompra") or "",
        "processo": x.get("processo") or "",
        "objeto": " ".join((x.get("objetoCompra") or "").split()),
        "situacao": x.get("situacaoCompraNomePncp") or "",
        "existe_resultado": x.get("existeResultado"),
        "orcamento_sigiloso": x.get("orcamentoSigilosoDescricao") or "",
        "data_publicacao": data_pub,
        "data_abertura_propostas": data_iso(x.get("dataAberturaPropostaPncp")),
        "data_encerramento_propostas": data_iso(x.get("dataEncerramentoPropostaPncp")),
        "data_atualizacao": data_iso(x.get("dataAtualizacaoPncp")),
        "valor_estimado": x.get("valorTotalEstimado"),
        "valor_homologado": x.get("valorTotalHomologado"),
        "alerta_qualidade": alertas(x.get("valorTotalEstimado"), x.get("valorTotalHomologado")),
    }


def anos_a_coletar(carga_inicial: bool) -> list[int]:
    ref = hoje()
    if carga_inicial:
        return list(range(ANO_INICIAL, ref.year + 1))
    # o ano anterior é sempre recoletado: situação e valor homologado mudam meses depois da publicação
    return [ref.year - 1, ref.year]


def coletar_ano(ano: int, cnpjs: list[str]) -> list[dict]:
    ref = hoje()
    fim = ref.isoformat() if ano == ref.year else f"{ano}-12-31"
    linhas = []
    for cnpj in cnpjs:
        for cod in MODALIDADES:
            for x in buscar_compras(f"{COMPRAS}/modulo-contratacoes/1_consultarContratacoes_PNCP_14133",
                                    {"orgaoEntidadeCnpj": cnpj, "codigoModalidade": cod,
                                     "dataPublicacaoPncpInicial": f"{ano}-01-01",
                                     "dataPublicacaoPncpFinal": fim},
                                    divisor=dividir_por_data("dataPublicacaoPncpInicial",
                                                             "dataPublicacaoPncpFinal")):
                if x.get("contratacaoExcluida"):
                    continue
                linhas.append(transformar(x, cod))
    return linhas


def conferir_quedas(anteriores: list[dict], novas: list[dict], anos: list[int], minimo: int = 20) -> None:
    def contar(linhas):
        c = Counter()
        for l in linhas:
            if l.get("ano") and int(l["ano"]) in anos:
                c[(l["cnpj"], int(l["ano"]))] += 1
        return c
    antes, agora = contar(anteriores), contar(novas)
    sumiram = [f"{cnpj}/{ano} ({n})" for (cnpj, ano), n in antes.items() if n >= minimo and not agora[(cnpj, ano)]]
    if sumiram:
        raise ErroFonte(f"CNPJs que tinham contratações e voltaram vazios: {', '.join(sumiram)}")


def coletar(contexto: dict) -> list[Saida]:
    # todos os CNPJs da raiz, sem filtrar por unidade no PNCP (o 0021-56 não tem e publica)
    cnpjs = [c["cnpj"] for c in contexto["cnpjs"]]
    if not cnpjs:
        raise ErroFonte("cadastro de CNPJs do Ibama vazio; rode a fonte 'cadastro' primeiro")
    anos = anos_a_coletar(contexto.get("carga_inicial", False))
    novas = []
    for ano in anos:
        novas += coletar_ano(ano, cnpjs)

    anteriores = ler_csv(Path(contexto["dir_dados"]) / ARQUIVO)
    conferir_quedas(anteriores, novas, anos)
    mantidas = [l for l in anteriores if l.get("ano") and int(l["ano"]) not in anos]
    for l in mantidas:  # anos não recoletados também recebem colunas calculadas novas
        l["alerta_qualidade"] = alertas(l.get("valor_estimado"), l.get("valor_homologado"))
    por_chave = {}
    for l in mantidas + novas:  # a coleta nova prevalece
        por_chave[(l["numero_controle_pncp"], str(l["codigo_modalidade"]))] = l
    linhas = sorted(por_chave.values(), key=lambda l: (l["data_publicacao"], l["numero_controle_pncp"]))
    return [Saida(ARQUIVO, linhas, COLUNAS, minimo_linhas=50, referencia=hoje().isoformat(),
                  observacao=f"anos recoletados: {anos}; mantidos do arquivo anterior: {len(mantidas)}")]
