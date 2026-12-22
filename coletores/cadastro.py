"""Cadastro do Ibama nas bases de compras: UASGs (Compras.gov.br) e CNPJs registrados no PNCP.

Por que existe: o Ibama não publica sob um CNPJ só. O PNCP registra dezenas de CNPJs com a raiz
03659166 (sede e filiais), e licitações e PCA ficam espalhados entre eles. A lista é redescoberta a
cada execução para não depender de uma relação fixa que envelhece.
"""

from __future__ import annotations

from .comum import (COMPRAS, CNPJ_ORGAO_UASG, CNPJ_RAIZ, ORGAO_SIASG, PNCP_API, ErroFonte, Saida,
                    buscar_compras, get_json, hoje, so_digitos)

COLUNAS_UASG = ["codigo_uasg", "nome_uasg", "uf", "municipio", "codigo_ibge", "cnpj_uasg", "codigo_siorg",
                "uso_sisg", "ativa"]
COLUNAS_CNPJ = ["cnpj", "razao_social", "origem", "qtde_unidades_pncp"]

# Termos de busca na razão social do cadastro de órgãos do PNCP; o filtro final é a raiz do CNPJ.
TERMOS_BUSCA = ("RECURSOS NATURAIS RENOVAVEIS", "IBAMA")


def coletar_uasgs() -> list[dict]:
    """UASGs do órgão 20701, ativas e inativas.

    Inativas entram porque contratos antigos ainda vigentes continuam ligados a UGs desativadas
    (em 22/12/2026, 39 contratos vigentes estavam nessa situação e ficavam sem UF).
    """
    linhas = {}
    for ativa in ("true", "false"):
        for u in buscar_compras(f"{COMPRAS}/modulo-uasg/1_consultarUasg",
                                {"cnpjCpfOrgao": CNPJ_ORGAO_UASG, "statusUasg": ativa}):
            if int(u.get("codigoOrgao") or 0) != ORGAO_SIASG:
                continue
            codigo = str(u["codigoUasg"])
            linhas[codigo] = {
                "codigo_uasg": codigo,
                "nome_uasg": (u.get("nomeUasg") or "").strip(),
                "uf": u.get("siglaUf") or "",
                "municipio": u.get("nomeMunicipioIbge") or "",
                "codigo_ibge": u.get("codigoMunicipioIbge") or "",
                "cnpj_uasg": cnpj14(u.get("cnpjCpfUasg")),
                "codigo_siorg": u.get("codigoSiorg") or "",
                "uso_sisg": u.get("usoSisg"),
                "ativa": ativa == "true",
            }
    return sorted(linhas.values(), key=lambda x: x["codigo_uasg"])


def cnpj14(valor) -> str:
    d = so_digitos(valor)
    return d.zfill(14) if d and int(d) else ""


def unidades_pncp(cnpj: str) -> int:
    try:
        return len(get_json(f"{PNCP_API}/v1/orgaos/{cnpj}/unidades") or [])
    except ErroFonte as e:
        if "HTTP 404" in str(e):  # 404 = "Órgão/entidade não possui unidades"
            return 0
        raise


def coletar_cnpjs(uasgs: list[dict]) -> list[dict]:
    """Todos os CNPJs com a raiz do Ibama, juntando três origens.

    A identidade do Ibama é fragmentada entre os sistemas: o CNPJ que o SIASG usa como "órgão"
    (03659166002156) publica PCA e licitações, mas não aparece no cadastro de órgãos do PNCP; o
    PNCP, por sua vez, registra dezenas de filiais. Juntar as origens evita perder qualquer uma.
    """
    origens: dict[str, set] = {}
    razoes: dict[str, str] = {}
    for termo in TERMOS_BUSCA:
        for pagina in range(1, 51):
            corpo = get_json(f"{PNCP_API}/v1/orgaos/", {"razaoSocial": termo, "pagina": pagina})
            if not corpo:
                break
            for o in corpo:
                cnpj = cnpj14(o.get("cnpj"))
                if cnpj.startswith(CNPJ_RAIZ):
                    origens.setdefault(cnpj, set()).add("cadastro PNCP")
                    razoes[cnpj] = (o.get("razaoSocial") or "").strip()
    origens.setdefault(CNPJ_ORGAO_UASG, set()).add("órgão SIASG")
    for u in uasgs:
        if u["cnpj_uasg"].startswith(CNPJ_RAIZ):
            origens.setdefault(u["cnpj_uasg"], set()).add("UASG")
    if len(origens) < 2:
        raise ErroFonte("Descoberta de CNPJs do Ibama voltou praticamente vazia")
    return [{"cnpj": c, "razao_social": razoes.get(c, ""), "origem": "; ".join(sorted(o)),
             "qtde_unidades_pncp": unidades_pncp(c)} for c, o in sorted(origens.items())]


def coletar() -> list[Saida]:
    ref = hoje().isoformat()
    uasgs = coletar_uasgs()
    return [
        Saida("cadastro/uasgs.csv", uasgs, COLUNAS_UASG, minimo_linhas=20, referencia=ref),
        Saida("cadastro/cnpjs_ibama.csv", coletar_cnpjs(uasgs), COLUNAS_CNPJ, minimo_linhas=10, referencia=ref),
    ]
