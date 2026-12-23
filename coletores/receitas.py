"""Arrecadação do Ibama (receitas próprias) desde 2013, pelo download "receitas" do Portal da Transparência.

Fonte: portaldatransparencia.gov.br/download-de-dados/receitas/AAAA (sem chave). Um zip por ano (cerca de 2 MB, um
CSV cp1252 separado por ";", com todo o Poder Executivo federal), com uma linha por lançamento e a data dele.
O mesmo conjunto existe na API (/api-de-dados/receitas), mas só com totais anuais, sem data: serve de conferência.

Recorte: "Código Órgão" = 20701. Todo o lançamento cai na UG Matriz (193034): a arrecadação não tem UF nem área.

Tabela receitas/arrecadacao_mensal.csv: por mês do lançamento, UG, categoria, origem, espécie e detalhamento, com
grupo (TCFA, multas ambientais etc., por regra sobre o nome do detalhamento), parcela (principal, dívida ativa,
multas e juros), previsto atualizado, lançado e realizado, e o fator do IPCA que leva o ano a preços de hoje.
O detalhamento original é preservado; o grupo é só uma leitura para o painel.
"""

from __future__ import annotations

import csv
import io
import tempfile
import time
import zipfile
from collections import defaultdict
from pathlib import Path

from .comum import ErroFonte, Saida, baixar_arquivo, hoje, ler_csv
from .orcamento_mensal import _col, numero

URL = "https://portaldatransparencia.gov.br/download-de-dados/receitas/{ano}"
ORGAO = "20701"
ANO_INICIAL = 2013
PAUSA_DOWNLOADS = 2.0
ARQ = "receitas/arrecadacao_mensal.csv"
TOLERANCIA_CONFERENCIA = 0.01

# (trecho do detalhamento em maiúsculas, grupo): a 1ª regra que casar vale
GRUPOS = [
    ("CONTROLE E FISC", "TCFA"),
    ("DANOS AMBIENTAIS", "Multas ambientais"),
    ("MULTAS PREV", "Multas (legislação específica)"),
    ("PERD.POD.PUB", "Bens perdidos por infração"),
    ("RECURSOS MINERAIS", "CFEM"),
    ("REC.MINERAIS", "CFEM"),
    ("SERV.ADMIN", "Serviços administrativos"),
]
DIMENSOES = [
    ("codigo_ug", ("digo unidade gestora",), ()),
    ("nome_ug", ("nome unidade gestora",), ()),
    ("categoria", ("categoria",), ()),
    ("origem", ("origem",), ()),
    ("especie", ("esp",), ()),
    ("detalhamento", ("detalhamento",), ()),
]
VALORES = [("previsto", ("previsto",)), ("lancado", ("valor lan",)), ("realizado", ("valor realizado",))]
COLUNAS = (["mes", "ano"] + [d[0] for d in DIMENSOES] + ["grupo", "parcela"] + [v for v, _ in VALORES]
           + ["ipca_fator"])


def grupo(detalhamento: str) -> str:
    d = detalhamento.upper()
    return next((g for trecho, g in GRUPOS if trecho in d), "Outras")


def parcela(detalhamento: str) -> str:
    d = detalhamento.upper()
    if "MUL.JUR" in d or "MULTAS E JUROS" in d:
        return "Multas e juros"
    if "DIV.AT" in d or "DIV.ATIVA" in d or "DIVIDA ATIVA" in d:
        return "Dívida ativa"
    return "Principal"


def indices(cab: list[str]) -> dict:
    idx = {"orgao": _col(cab, ("digo", "rg"), excluir=("superior",)), "data": _col(cab, ("data",)),
           "ano": _col(cab, ("ano",))}
    for nome, trechos, excluir in DIMENSOES:
        idx[nome] = _col(cab, trechos, excluir=excluir)
    for v, trechos in VALORES:
        idx[v] = _col(cab, trechos)
    return idx


def mes_do_lancamento(data: str, ano: str) -> str:
    """'27/01/2025' -> '2025-01'. Lançamento sem data (previsão) fica em janeiro do exercício."""
    p = data.strip().split("/")
    if len(p) == 3 and p[2].isdigit():
        return f"{p[2]}-{int(p[1]):02d}"
    return f"{ano}-01"


def processar(caminho: Path, ano: int) -> list[dict]:
    with zipfile.ZipFile(caminho) as z:
        nomes = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if not nomes:
            raise ErroFonte(f"zip de receitas {ano} sem CSV (layout mudou?)")
        with io.TextIOWrapper(z.open(nomes[0]), encoding="cp1252", errors="replace", newline="") as f:
            leitor = csv.reader(f, delimiter=";")
            cab = [c.strip() for c in next(leitor)]
            idx = indices(cab)
            soma: dict[tuple, list[float]] = defaultdict(lambda: [0.0] * len(VALORES))
            for linha in leitor:
                if len(linha) < len(cab) or linha[idx["orgao"]].strip() != ORGAO:
                    continue
                exercicio = linha[idx["ano"]].strip() or str(ano)
                chave = (mes_do_lancamento(linha[idx["data"]], exercicio), exercicio,
                         *(linha[idx[d[0]]].strip() for d in DIMENSOES))
                acum = soma[chave]
                for k, (v, _) in enumerate(VALORES):
                    acum[k] += numero(linha[idx[v]])
    saida = []
    for chave, valores in soma.items():
        l = dict(zip(["mes", "ano"] + [d[0] for d in DIMENSOES], chave))
        l["grupo"], l["parcela"] = grupo(l["detalhamento"]), parcela(l["detalhamento"])
        l.update({v: round(x, 2) for (v, _), x in zip(VALORES, valores)})
        saida.append(l)
    return saida


def anos_a_coletar(carga_inicial: bool, ref) -> list[int]:
    """Carga: desde 2013. Diário: o ano corrente e, até março, também o anterior (lançamentos de fechamento)."""
    if carga_inicial:
        return list(range(ANO_INICIAL, ref.year + 1))
    return ([ref.year - 1] if ref.month <= 3 else []) + [ref.year]


def baixar(ano: int, pasta: Path) -> Path | None:
    destino = pasta / f"receitas_{ano}.zip"
    if baixar_arquivo(URL.format(ano=ano), destino) is None:
        return None
    if not zipfile.is_zipfile(destino):
        raise ErroFonte(f"download de receitas {ano} não é um zip (portal fora do ar ou página de erro)")
    return destino


def fatores_ipca() -> tuple[dict[int, float], str]:
    from .orcamento import fatores_deflacao, ipca_indices
    try:
        return fatores_deflacao(ipca_indices(ANO_INICIAL))
    except ErroFonte as e:
        return {}, f"aviso: IPCA indisponível ({e}); valores a preços de hoje ficam vazios"


def conferir_api(linhas: list[dict], ano: int) -> str:
    """Compara o realizado do ano com o total da API do Portal (que tem chave só no Actions)."""
    import os
    if not os.environ.get("PORTAL_API_KEY", "").strip():
        return ""
    from .orcamento import numero_br, portal
    try:
        api = portal("receitas", {"anoInicio": ano, "anoFim": ano, "orgao": ORGAO})
    except ErroFonte as e:
        return f"aviso: conferência com a API de receitas não rodou ({e})"
    ref = sum(numero_br(x.get("valorRealizado")) for x in api)
    total = sum(float(l["realizado"]) for l in linhas if l["ano"] == str(ano))
    if ref and abs(total - ref) / ref > TOLERANCIA_CONFERENCIA:
        return f"aviso: realizado de {ano} difere da API em {(total - ref) / ref:+.1%} ({total:,.0f} contra {ref:,.0f})"
    return ""


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    carga = contexto.get("carga_inicial", False)
    anos = anos_a_coletar(carga, ref)
    novas, ok, obs = [], set(), []
    with tempfile.TemporaryDirectory() as tmp:
        for ano in anos:
            caminho = baixar(ano, Path(tmp))
            if caminho is None:
                if ano == ref.year and ref.month == 1:
                    obs.append(f"aviso: arquivo de receitas de {ano} ainda não publicado")
                    continue
                raise ErroFonte(f"arquivo de receitas de {ano} não encontrado no Portal")
            linhas = processar(caminho, ano)
            caminho.unlink()
            if not linhas:
                raise ErroFonte(f"nenhuma linha do Ibama no arquivo de receitas de {ano}; recorte ou layout mudou")
            novas += linhas
            ok.add(str(ano))
            print(f"  {ano}: {len(linhas)} linhas", flush=True)
            time.sleep(PAUSA_DOWNLOADS)
    if not ok:
        raise ErroFonte("nenhum ano de receitas foi coletado")

    anteriores = [l for l in ler_csv(dir_dados / ARQ) if l.get("ano") and l["ano"] not in ok]
    todas = anteriores + novas
    fatores, base = fatores_ipca()
    if base.startswith("aviso"):
        obs.append(base)
    for l in todas:
        f = fatores.get(int(l["ano"]))
        l["ipca_fator"] = round(f, 6) if f else ""
    todas.sort(key=lambda l: (l["mes"], l["codigo_ug"], l["detalhamento"], l["ano"]))
    aviso = conferir_api(todas, ref.year if ref.month > 1 else ref.year - 1)
    if aviso:
        obs.append(aviso)
    ultimo = max(l["mes"] for l in todas)
    obs.insert(0, f"anos coletados: {', '.join(sorted(ok))}" + (f"; preços de {base}" if base and
                                                                 not base.startswith("aviso") else ""))
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=100, referencia=ultimo, observacao="; ".join(obs))]
