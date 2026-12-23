"""Cadastro do Ibama nas bases de compras: CNPJs, órgãos SIASG e UASGs (Sede e Superintendências).

Recorte: só o Ibama. A âncora é a raiz do CNPJ (03659166), que identifica a pessoa jurídica do Ibama
e mais ninguém. Tudo o mais é descoberto a cada execução, porque a estrutura muda:

- o PNCP registra dezenas de CNPJs de filial do Ibama;
- o CNPJ que o SIASG usa como "órgão" (03659166002156) publica PCA e licitações, mas não aparece no
  cadastro de órgãos do PNCP;
- Superintendências estão migrando para códigos de órgão SIASG próprios: MT virou órgão 91343
  (CNPJ 0013-46) em 19/12/2025 e RJ virou órgão 59457 (CNPJ 0017-70) em 21/12/2026. Consultar só o
  órgão 20701 perderia essas unidades.
"""

from __future__ import annotations

import re
from pathlib import Path

from .areas import Areas
from .comum import (COMPRAS, CNPJ_ORGAO_UASG, CNPJ_RAIZ, ORGAO_SIASG, PNCP_API, ErroFonte, Saida,
                    buscar_compras, get_json, hoje, ler_csv, so_digitos)

COLUNAS_UASG = ["codigo_uasg", "nome_uasg", "tipo_unidade", "uf", "municipio", "codigo_ibge", "codigo_orgao",
                "cnpj_orgao", "cnpj_uasg", "codigo_siorg", "uso_sisg", "ativa", "origem", "area_sigla"]
COLUNAS_ORGAO = ["codigo_orgao", "nome_orgao", "cnpj_orgao", "ativo"]
COLUNAS_CNPJ = ["cnpj", "razao_social", "origem", "qtde_unidades_pncp"]

TERMOS_BUSCA = ("RECURSOS NATURAIS RENOVAVEIS", "IBAMA")
CONHECIDOS = Path(__file__).resolve().parent.parent / "config" / "cnpjs_ibama_conhecidos.csv"

# Classificação pelo nome (só para agrupar no painel; o nome original é mantido).
REGRAS_TIPO = [
    (r"SUPERINT|SUPES", "Superintendência"),
    (r"GER[EÊ]NCIA EXEC|GEREX", "Gerência executiva"),
    (r"ESCRIT[OÓ]RIO", "Escritório regional"),
    (r"PARQUE NAC|ESTA[CÇ][AÃ]O ECOL|RESERVA|FLORESTA|[AÁ]REA DE PROT|\bAPA\b|REBIO|RESEX",
     "Unidade de conservação (antiga, hoje no ICMBio)"),
    (r"CENTRO|CENT\.|CTR\.|LABORAT|CENIMA|CENEA|PREVFOGO", "Centro especializado"),
]


def tipo_unidade(nome: str, uf: str) -> str:
    n = nome.upper()
    for padrao, tipo in REGRAS_TIPO:
        if re.search(padrao, n):
            return tipo
    return "Sede e unidades centrais" if uf == "DF" else "Outra"


def cnpj14(valor) -> str:
    d = so_digitos(valor)
    return d.zfill(14) if d and int(d) else ""


def eh_ibama(cnpj: str) -> bool:
    return bool(cnpj) and cnpj.startswith(CNPJ_RAIZ)


def unidades_pncp(cnpj: str) -> list[str] | None:
    """Códigos de unidade que o PNCP liga ao CNPJ; None se o PNCP estiver indisponível."""
    try:
        return [str(u.get("codigoUnidade")) for u in (get_json(f"{PNCP_API}/v1/orgaos/{cnpj}/unidades") or [])]
    except ErroFonte as e:
        if "HTTP 404" in str(e):  # 404 = "Órgão/entidade não possui unidades"
            return []
        return None


def cnpjs_cadastro_pncp() -> dict[str, str]:
    achados = {}
    for termo in TERMOS_BUSCA:
        for pagina in range(1, 51):
            corpo = get_json(f"{PNCP_API}/v1/orgaos/", {"razaoSocial": termo, "pagina": pagina})
            if not corpo:
                break
            for o in corpo:
                cnpj = cnpj14(o.get("cnpj"))
                if eh_ibama(cnpj):
                    achados[cnpj] = (o.get("razaoSocial") or "").strip()
    return achados


def orgaos_do_cnpj(cnpj: str) -> list[dict]:
    saida = []
    for ativo in ("true", "false"):
        for o in buscar_compras(f"{COMPRAS}/modulo-uasg/2_consultarOrgao",
                                {"cnpjCpfOrgao": cnpj, "statusOrgao": ativo}):
            saida.append({"codigo_orgao": int(o["codigoOrgao"]), "nome_orgao": (o.get("nomeOrgao") or "").strip(),
                          "cnpj_orgao": cnpj14(o.get("cnpjCpfOrgao")), "ativo": ativo == "true"})
    return saida


def linha_uasg(u: dict, ativa: bool, origem: str) -> dict:
    nome = (u.get("nomeUasg") or "").strip()
    uf = u.get("siglaUf") or ""
    return {
        "codigo_uasg": str(u["codigoUasg"]),
        "nome_uasg": nome,
        "tipo_unidade": tipo_unidade(nome, uf),
        "uf": uf,
        "municipio": u.get("nomeMunicipioIbge") or "",
        "codigo_ibge": u.get("codigoMunicipioIbge") or "",
        "codigo_orgao": u.get("codigoOrgao") or "",
        "cnpj_orgao": cnpj14(u.get("cnpjCpfOrgao")),
        "cnpj_uasg": cnpj14(u.get("cnpjCpfUasg")),
        "codigo_siorg": u.get("codigoSiorg") or "",
        "uso_sisg": u.get("usoSisg"),
        "ativa": ativa,
        "origem": origem,
    }


def uasgs_por_filtro(params: dict, origem: str) -> list[dict]:
    saida = []
    for ativa in ("true", "false"):
        for u in buscar_compras(f"{COMPRAS}/modulo-uasg/1_consultarUasg", {**params, "statusUasg": ativa}):
            saida.append(linha_uasg(u, ativa == "true", origem))
    return saida


def coletar_tudo(anteriores: list[dict] | None = None) -> tuple[list[dict], list[dict], list[dict], list[str]]:
    avisos = []
    # 1. CNPJs: cadastro do PNCP + CNPJ do órgão no SIASG (+ lista anterior se o PNCP cair)
    try:
        razoes = cnpjs_cadastro_pncp()
    except ErroFonte as e:
        # o cadastro de órgãos do PNCP responde 503 com frequência (visto no Actions em 22/12/2026);
        # os CNPJs já conhecidos continuam valendo, os novos entram na próxima execução
        razoes = {c["cnpj"]: c.get("razao_social", "") for c in (anteriores or [])}
        avisos.append(f"cadastro de órgãos do PNCP indisponível, usados {len(razoes)} CNPJs da versão anterior")
        print(f"  aviso: {avisos[-1]} ({str(e)[:120]})", flush=True)
    origens: dict[str, set] = {c: {"cadastro PNCP"} for c in razoes}
    for c in (anteriores or []):
        origens.setdefault(c["cnpj"], set()).update(o.strip() for o in c.get("origem", "").split(";") if o.strip())
    origens.setdefault(CNPJ_ORGAO_UASG, set()).add("órgão SIASG")
    # piso versionado: CNPJs já confirmados nunca saem da consulta, mesmo com o PNCP fora do ar
    for c in ler_csv(CONHECIDOS):
        if eh_ibama(c["cnpj"]):
            origens.setdefault(c["cnpj"], set()).add("lista conhecida")

    # 2. Órgãos SIASG cujo CNPJ é do Ibama (20701 sempre entra)
    orgaos: dict[int, dict] = {}
    for cnpj in sorted(origens):
        for o in orgaos_do_cnpj(cnpj):
            orgaos[o["codigo_orgao"]] = o
    orgaos.setdefault(ORGAO_SIASG, {"codigo_orgao": ORGAO_SIASG, "nome_orgao": "IBAMA",
                                    "cnpj_orgao": CNPJ_ORGAO_UASG, "ativo": True})

    # 3. UASGs de cada órgão do Ibama
    uasgs: dict[str, dict] = {}
    for o in list(orgaos.values()):
        for u in uasgs_por_filtro({"cnpjCpfOrgao": o["cnpj_orgao"]}, f"órgão {o['codigo_orgao']}"):
            uasgs.setdefault(u["codigo_uasg"], u)
    for u in uasgs.values():
        if eh_ibama(u["cnpj_uasg"]):
            origens.setdefault(u["cnpj_uasg"], set()).add("UASG")

    # 4. Unidades que o PNCP liga aos CNPJs do Ibama e ainda não estão no cadastro
    contagem, sem_unidades = {}, 0
    for cnpj in sorted(origens):
        codigos = unidades_pncp(cnpj)
        if codigos is None:
            sem_unidades += 1
            codigos = []
        contagem[cnpj] = len(codigos)
        for cod in codigos:
            if cod and cod not in uasgs:
                for u in uasgs_por_filtro({"codigoUasg": cod}, f"unidade PNCP do CNPJ {cnpj}"):
                    uasgs.setdefault(u["codigo_uasg"], u)
                    if u["codigo_orgao"] and eh_ibama(u["cnpj_orgao"]):
                        orgaos.setdefault(int(u["codigo_orgao"]), {
                            "codigo_orgao": int(u["codigo_orgao"]), "nome_orgao": u["nome_uasg"],
                            "cnpj_orgao": u["cnpj_orgao"], "ativo": True})

    if sem_unidades:
        avisos.append(f"unidades do PNCP indisponíveis para {sem_unidades} CNPJs")
    if len(origens) < 2 or len(uasgs) < 20:
        raise ErroFonte(f"Cadastro do Ibama incompleto: {len(origens)} CNPJs, {len(uasgs)} UASGs")

    lista_cnpjs = [{"cnpj": c, "razao_social": razoes.get(c, ""), "origem": "; ".join(sorted(o)),
                    "qtde_unidades_pncp": contagem.get(c, 0)} for c, o in sorted(origens.items())]
    return (sorted(orgaos.values(), key=lambda o: o["codigo_orgao"]),
            sorted(uasgs.values(), key=lambda u: u["codigo_uasg"]), lista_cnpjs, avisos)


def coletar(contexto: dict) -> list[Saida]:
    ref = hoje().isoformat()
    orgaos, uasgs, cnpjs, avisos = coletar_tudo(contexto.get("cnpjs"))
    # área pela estrutura do Siorg já publicada (o Siorg roda depois; a versão anterior basta)
    siorg = ler_csv(Path(contexto["dir_dados"]) / "siorg/unidades.csv") if contexto.get("dir_dados") else []
    if siorg:
        areas = Areas(siorg)
        for u in uasgs:
            u["area_sigla"] = areas.de_uasg(u)
    else:
        avisos.append("aviso: siorg/unidades.csv ausente; UASGs sem área")
    obs = "; ".join(avisos)
    return [
        Saida("cadastro/orgaos_siasg.csv", orgaos, COLUNAS_ORGAO, minimo_linhas=1, referencia=ref, observacao=obs),
        Saida("cadastro/uasgs.csv", uasgs, COLUNAS_UASG, minimo_linhas=20, referencia=ref, observacao=obs),
        Saida("cadastro/cnpjs_ibama.csv", cnpjs, COLUNAS_CNPJ, minimo_linhas=10, referencia=ref, observacao=obs),
    ]
