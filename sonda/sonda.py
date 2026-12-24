"""Sonda da Fase 0: testa se cada fonte pública responde a partir do ambiente atual.

Uso:
    python sonda/sonda.py            # testes HTTP
    python sonda/sonda.py --dou      # inclui o DOU via Playwright (precisa de chromium)

Gera sonda_resultado.json e imprime uma tabela em Markdown (também no resumo do
GitHub Actions, se GITHUB_STEP_SUMMARY existir). Não usa IA: só requisições.
A chave do Portal da Transparência vem da variável de ambiente PORTAL_API_KEY.
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import date, timedelta

import requests

HOJE = date.today()
UA = {"User-Agent": "Mozilla/5.0 (painel-gerencial-ibama; sonda)", "Accept": "application/json"}
TIMEOUT = 90

COMPRAS = "https://dadosabertos.compras.gov.br"
PNCP = "https://pncp.gov.br/api/consulta"
SIORG = "https://estruturaorganizacional.dados.gov.br"
PORTAL_API = "https://api.portaldatransparencia.gov.br/api-de-dados"
PORTAL_DL = "https://portaldatransparencia.gov.br/download-de-dados"
FALABR = "https://dadosabertos-download.cgu.gov.br/FalaBR/Arquivos_FalaBR"
PAMGIA = "https://pamgia.ibama.gov.br/server/rest/services"
INPE_FOCOS = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv"


def _contar(corpo):
    """Extrai uma contagem de registros dos formatos de resposta conhecidos."""
    if isinstance(corpo, list):
        return len(corpo)
    if isinstance(corpo, dict):
        for chave in ("totalRegistros", "quantidadeTotal", "count"):
            if chave in corpo:
                return corpo[chave]
        for chave in ("resultado", "data", "unidades"):
            if isinstance(corpo.get(chave), list):
                return len(corpo[chave])
        if "unidade" in corpo:
            return 1 if corpo["unidade"] else 0
    return None


def testar_json(nome, url, params=None, headers=None, minimo=1):
    inicio = time.time()
    try:
        r = requests.get(url, params=params, headers={**UA, **(headers or {})}, timeout=TIMEOUT)
        seg = round(time.time() - inicio, 1)
        if r.status_code == 204:
            return {"fonte": nome, "ok": False, "http": 204, "registros": 0, "seg": seg, "obs": "sem conteúdo (204)"}
        corpo = r.json() if "json" in r.headers.get("Content-Type", "") else None
        n = _contar(corpo)
        ok = r.status_code == 200 and n is not None and n >= minimo
        obs = "" if ok else (r.text[:160].replace("\n", " ") if r.status_code != 200 else "contagem abaixo do mínimo")
        if ok and os.environ.get("SONDA_AMOSTRA") and isinstance(corpo, list) and corpo:
            obs = json.dumps(corpo[0], ensure_ascii=False)[:400]
        return {"fonte": nome, "ok": ok, "http": r.status_code, "registros": n, "seg": seg, "obs": obs}
    except Exception as e:  # rede, timeout, JSON inválido
        return {"fonte": nome, "ok": False, "http": None, "registros": None,
                "seg": round(time.time() - inicio, 1), "obs": f"{type(e).__name__}: {e}"[:200]}


def testar_download(nome, url):
    """Segue o redirecionamento do Portal e confere o tamanho do zip sem baixá-lo."""
    inicio = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=TIMEOUT, allow_redirects=False, stream=True)
        r.close()
        destino = r.headers.get("Location", "")
        if r.status_code == 200:   # servido direto, sem redirecionamento (Fala.BR)
            destino = url
        elif r.status_code not in (301, 302, 303, 307, 308) or not destino:
            return {"fonte": nome, "ok": False, "http": r.status_code, "registros": None,
                    "seg": round(time.time() - inicio, 1), "obs": "sem redirecionamento para o arquivo"}
        h = requests.head(destino, headers=UA, timeout=TIMEOUT, allow_redirects=True)
        tam = int(h.headers.get("Content-Length", 0))
        ok = h.status_code == 200 and tam > 1_000_000
        return {"fonte": nome, "ok": ok, "http": h.status_code, "registros": None,
                "seg": round(time.time() - inicio, 1),
                "obs": f"{destino.rsplit('/', 1)[-1]} ({tam / 1e6:.0f} MB)"}
    except Exception as e:
        return {"fonte": nome, "ok": False, "http": None, "registros": None,
                "seg": round(time.time() - inicio, 1), "obs": f"{type(e).__name__}: {e}"[:200]}


def testar_wfs(nome, ws, camada, minimo=1000):
    """Contagem de uma camada do TerraBrasilis (INPE): PRODES e DETER."""
    inicio = time.time()
    url = f"https://terrabrasilis.dpi.inpe.br/geoserver/{ws}/ows"
    try:
        r = requests.get(url, params={"service": "WFS", "request": "GetFeature", "version": "2.0.0",
                                      "typeNames": f"{ws}:{camada}", "resultType": "hits"},
                         headers=UA, timeout=TIMEOUT)
        m = re.search(r'numberMatched="(\d+)"', r.text)
        n = int(m.group(1)) if m else None
        return {"fonte": nome, "ok": bool(n and n >= minimo), "http": r.status_code, "registros": n,
                "seg": round(time.time() - inicio, 1), "obs": "" if m else r.text[:150]}
    except Exception as e:
        return {"fonte": nome, "ok": False, "http": None, "registros": None,
                "seg": round(time.time() - inicio, 1), "obs": f"{type(e).__name__}: {e}"[:200]}


def ultimo_mes_servidores():
    """O arquivo de servidores sai com defasagem; tenta o mês anterior e o retrasado."""
    primeiro = HOJE.replace(day=1)
    m1 = primeiro - timedelta(days=1)
    m2 = m1.replace(day=1) - timedelta(days=1)
    return [m1.strftime("%Y%m"), m2.strftime("%Y%m")]


def testar_dou():
    """Abre a Leitura do Jornal com navegador real, como a ferramenta_dou do status_presidencia."""
    inicio = time.time()
    # último dia útil (DOU não circula no fim de semana)
    d = HOJE
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    url = f"https://www.in.gov.br/leiturajornal?data={d.strftime('%d-%m-%Y')}&secao=do1"
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            nav = p.chromium.launch(headless=True)
            pag = nav.new_page(locale="pt-BR", user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"))
            resp = pag.goto(url, timeout=60000, wait_until="domcontentloaded")
            pag.wait_for_selector("script#params", timeout=60000, state="attached")
            dados = json.loads(pag.locator("script#params").text_content())
            nav.close()
        n = len(dados.get("jsonArray") or [])
        return {"fonte": "DOU (Leitura do Jornal, Playwright)", "ok": n > 0, "http": resp.status if resp else None,
                "registros": n, "seg": round(time.time() - inicio, 1), "obs": f"edição de {d.isoformat()}, seção 1"}
    except Exception as e:
        return {"fonte": "DOU (Leitura do Jornal, Playwright)", "ok": False, "http": None, "registros": None,
                "seg": round(time.time() - inicio, 1), "obs": f"{type(e).__name__}: {e}"[:200]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dou", action="store_true", help="inclui o teste do DOU com Playwright")
    args = ap.parse_args()

    ano = HOJE.year
    ini_ano = f"{ano}-01-01"
    hoje = HOJE.isoformat()
    chave = os.environ.get("PORTAL_API_KEY", "").strip()

    testes = [
        lambda: testar_json("Contratos vigentes (Compras, órgão 20701)",
                            f"{COMPRAS}/modulo-contratos/1.2_consultarContratos_FimVigencia",
                            {"codigoOrgao": 20701, "dataVigenciaFinalMin": hoje,
                             "dataVigenciaFinalMax": "2040-12-31", "pagina": 1, "tamanhoPagina": 10}),
        lambda: testar_json("UASGs do Ibama (Compras)",
                            f"{COMPRAS}/modulo-uasg/1_consultarUasg",
                            {"cnpjCpfOrgao": "03659166002156", "statusUasg": "true", "pagina": 1}),
        lambda: testar_json("Licitações 14.133 (Compras, UASG 193099, dispensa)",
                            f"{COMPRAS}/modulo-contratacoes/1_consultarContratacoes_PNCP_14133",
                            {"unidadeOrgaoCodigoUnidade": "193099", "codigoModalidade": 6,
                             "dataPublicacaoPncpInicial": ini_ano, "dataPublicacaoPncpFinal": hoje,
                             "pagina": 1, "tamanhoPagina": 10}),
        lambda: testar_json(f"PCA {ano + 1} (Compras, CNPJ 03659166002156)",
                            f"{COMPRAS}/modulo-pgc/1_consultarPgcDetalhe",
                            {"orgao": "03659166002156", "anoPcaProjetoCompra": ano + 1,
                             "pagina": 1, "tamanhoPagina": 10}),
        lambda: testar_json("Contratos (PNCP, CNPJ 03659166000102)",
                            f"{PNCP}/v1/contratos",
                            {"dataInicial": f"{ano}0101", "dataFinal": HOJE.strftime("%Y%m%d"),
                             "cnpjOrgao": "03659166000102", "pagina": 1, "tamanhoPagina": 10}),
        lambda: testar_json("Siorg (unidade 1812)", f"{SIORG}/doc/unidade-organizacional/1812"),
        lambda: testar_json("Siorg (estrutura resumida 1812)",
                            f"{SIORG}/doc/estrutura-organizacional/resumida", {"codigoUnidade": 1812},
                            minimo=100),
        lambda: testar_download(f"Viagens {ano} (download Portal)", f"{PORTAL_DL}/viagens/{ano}"),
        lambda: testar_download(f"Receitas {ano} (download Portal)", f"{PORTAL_DL}/receitas/{ano}"),
        lambda: testar_download(f"Pedidos LAI {ano} (download Fala.BR)", f"{FALABR}/Pedidos_csv_{ano}.zip"),
        lambda: testar_json("Sinaflor (PAMGIA, contagem)",
                            f"{PAMGIA}/SINAFLORGEO/sinaflor_proj_externo_merge_a/MapServer/6/query",
                            {"f": "json", "where": "1=1", "returnCountOnly": "true"}, minimo=1000),
        lambda: testar_json("Autos de infração (PAMGIA, contagem)", f"{PAMGIA}/app_dadosabertos/adm_auto_infracao_p/MapServer/0/query",
                            {"f": "json", "where": "1=1", "returnCountOnly": "true"}, minimo=1000),
        lambda: testar_json("Embargos (PAMGIA, contagem)", f"{PAMGIA}/01_Publicacoes_Bases/adm_embargos_ibama_a/MapServer/0/query",
                            {"f": "json", "where": "1=1", "returnCountOnly": "true"}, minimo=1000),
        lambda: testar_download(f"Focos de calor {ano - 1} (INPE, satélite de referência)",
                                f"{INPE_FOCOS}/anual/Brasil_sat_ref/focos_br_ref_{ano - 1}.zip"),
        lambda: testar_wfs("DETER Amazônia Legal (TerraBrasilis)", "deter-amz", "deter_amz"),
        lambda: testar_wfs("DETER Cerrado (TerraBrasilis)", "deter-cerrado-nb", "deter_cerrado"),
        lambda: testar_wfs("PRODES Amazônia Legal (TerraBrasilis)", "prodes-legal-amz", "yearly_deforestation"),
        lambda: testar_wfs("PRODES Pantanal (TerraBrasilis)", "prodes-pantanal-nb", "yearly_deforestation"),
    ]
    for mes in ultimo_mes_servidores():
        testes.append(lambda mes=mes: testar_download(f"Servidores {mes} (download Portal)",
                                                       f"{PORTAL_DL}/servidores/{mes}_Servidores_SIAPE"))
    if chave:
        h = {"chave-api-dados": chave}
        testes += [
            lambda: testar_json("Portal API: órgãos SIAFI com 'MEIO AMBIENTE'", f"{PORTAL_API}/orgaos-siafi",
                                {"descricao": "Recursos Naturais", "pagina": 1}, h),
            lambda: testar_json("Portal API: órgão SIAFI 20701", f"{PORTAL_API}/orgaos-siafi",
                                {"codigo": "20701", "pagina": 1}, h),
            lambda: testar_json(f"Portal API: despesas por órgão {ano} (orgao=20701)",
                                f"{PORTAL_API}/despesas/por-orgao", {"ano": ano, "orgao": "20701", "pagina": 1}, h),
            lambda: testar_json(f"Portal API: despesas por órgão {ano} (orgaoSuperior=44000)",
                                f"{PORTAL_API}/despesas/por-orgao",
                                {"ano": ano, "orgaoSuperior": "44000", "pagina": 1}, h),
            lambda: testar_json(f"Portal API: orçamento-despesa {ano} (UO 44201)", f"{PORTAL_API}/orcamento-despesa",
                                {"ano": ano, "codUnidadeOrcamentaria": "44201", "pagina": 1}, h),
            lambda: testar_json(f"Portal API: servidores por órgão (exercício 20701)",
                                f"{PORTAL_API}/servidores/por-orgao", {"orgaoExercicio": "20701", "pagina": 1}, h),
        ]
    else:
        testes.append(lambda: {"fonte": "Portal API (orçamento)", "ok": False, "http": None, "registros": None,
                               "seg": 0, "obs": "PORTAL_API_KEY não configurada"})
    if args.dou:
        testes.append(testar_dou)

    resultados = []
    for t in testes:
        res = t()
        resultados.append(res)
        print(("OK   " if res["ok"] else "FALHA") + f" {res['fonte']} | http={res['http']} | n={res['registros']} | {res['obs']}",
              flush=True)

    with open("sonda_resultado.json", "w", encoding="utf-8") as f:
        json.dump({"data": hoje, "ambiente": os.environ.get("GITHUB_ACTIONS") and "github-actions" or "local",
                   "resultados": resultados}, f, ensure_ascii=False, indent=2)

    linhas = ["| Fonte | Resultado | HTTP | Registros | Tempo (s) | Observação |", "|---|---|---|---|---|---|"]
    for r in resultados:
        linhas.append(f"| {r['fonte']} | {'OK' if r['ok'] else 'FALHA'} | {r['http']} | {r['registros']} | {r['seg']} | {r['obs']} |")
    tabela = "\n".join(linhas)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write("## Sonda das fontes\n\n" + tabela + "\n")
    # sai com 0 sempre: a sonda informa, não bloqueia
    return 0


if __name__ == "__main__":
    sys.exit(main())
