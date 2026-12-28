"""Arrecadação do Ibama (receitas próprias) desde 2013, pelo download "receitas" do Portal da Transparência.

Fonte: portaldatransparencia.gov.br/download-de-dados/receitas/AAAA (sem chave). Um zip por ano (cerca de 2 MB, um
CSV cp1252 separado por ";", com todo o Poder Executivo federal), com uma linha por lançamento e a data dele.
O mesmo conjunto existe na API (/api-de-dados/receitas), mas só com totais anuais, sem data: serve de conferência.

Recorte: "Código Órgão" = 20701. Todo o lançamento cai na UG Matriz (193034): a arrecadação não tem UF nem área.

Tabela receitas/arrecadacao_mensal.csv: por mês do lançamento, UG, categoria, origem, espécie e detalhamento, com
grupo (TCFA, multas ambientais etc., por regra sobre o nome do detalhamento), parcela (principal, dívida ativa,
multas e juros), previsto atualizado, lançado e realizado, e o fator do IPCA que leva o ano a preços de hoje.
O detalhamento original é preservado; o grupo é só uma leitura para o painel.

Tabela receitas/arrecadacao_outros_orgaos.csv (decisão de Adriano, 25/12/2026, exceção ao recorte só do Ibama): a parte das
multas ambientais e da TCFA que o Portal lança em outros órgãos. Sem ela, "multas arrecadadas" mostraria só uma fração:
em 2024, R$ 509 mi no Ibama e mais R$ 269 mi no Fundo Nacional do Meio Ambiente. Fica em arquivo próprio, para nunca ser
somada por engano à receita do Ibama.
- FNMA (44204): parte das multas ambientais. Inclui a parte das multas do ICMBio, que o Portal não separa;
- Ministério da Fazenda (25000): 30% da TCFA em todos os anos desde 2018, o percentual da Desvinculação de Receitas da
  União. O órgão recebe também outras taxas de "controle e fiscalização" (R$ 1 a 2 bi por ano), que não são a TCFA.
Multa judicial por dano ambiental fica de fora: não nasce de auto de infração do Ibama.
"""

from __future__ import annotations

import csv
import io
import tempfile
import time
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

from .comum import ErroFonte, Saida, baixar_arquivo, hoje, ler_csv
from .orcamento_mensal import _col, numero
from .textos import receita

URL = "https://portaldatransparencia.gov.br/download-de-dados/receitas/{ano}"
ORGAO = "20701"
ANO_INICIAL = 2013
PAUSA_DOWNLOADS = 2.0
ARQ = "receitas/arrecadacao_mensal.csv"
ARQ_OUTROS = "receitas/arrecadacao_outros_orgaos.csv"
TOLERANCIA_CONFERENCIA = 0.01
# órgão no Portal -> (nome no painel, grupos de receita que interessam)
OUTROS_ORGAOS = {
    "44204": ("Fundo Nacional do Meio Ambiente", ("Multas ambientais", "Multas (legislação específica)")),
    "25000": ("União (Ministério da Fazenda)", ("TCFA",)),
}

# (trechos do detalhamento, sem acento e em maiúsculas, grupo): a 1ª regra em que todos os trechos aparecem vale
GRUPOS = [
    ("CONTROLE E FISC", "AMBIENTAL", "TCFA"),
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
           + ["ipca_fator", "receita"])
COLUNAS_OUTROS = ["mes", "ano", "orgao", "detalhamento", "grupo", "parcela"] + [v for v, _ in VALORES] + ["ipca_fator"]


def maiusculas(texto: str) -> str:
    """Sem acento, com a pontuação."""
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()


def grupo(detalhamento: str) -> str:
    d = maiusculas(detalhamento)
    return next((g for *trechos, g in GRUPOS if all(t in d for t in trechos)), "Outras")


def parcela(detalhamento: str) -> str:
    d = maiusculas(detalhamento)   # o Portal escreve DIV.ATIVA e DÍV.ATIVA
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


def interessa(orgao: str, detalhamento: str) -> bool:
    if orgao == ORGAO:
        return True
    return (orgao in OUTROS_ORGAOS and grupo(detalhamento) in OUTROS_ORGAOS[orgao][1]
            and "JUDICIA" not in detalhamento.upper())


def processar(caminho: Path, ano: int) -> tuple[list[dict], list[dict]]:
    """(linhas do Ibama, linhas de multas e TCFA lançadas em outros órgãos)."""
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
                if len(linha) < len(cab):
                    continue
                orgao = linha[idx["orgao"]].strip()
                if not interessa(orgao, linha[idx["detalhamento"]]):
                    continue
                exercicio = linha[idx["ano"]].strip() or str(ano)
                chave = (orgao, mes_do_lancamento(linha[idx["data"]], exercicio), exercicio,
                         *(linha[idx[d[0]]].strip() for d in DIMENSOES))
                acum = soma[chave]
                for k, (v, _) in enumerate(VALORES):
                    acum[k] += numero(linha[idx[v]])
    saida, outros = [], []
    for (orgao, *chave), valores in soma.items():
        l = dict(zip(["mes", "ano"] + [d[0] for d in DIMENSOES], chave))
        l["grupo"], l["parcela"] = grupo(l["detalhamento"]), parcela(l["detalhamento"])
        l.update({v: round(x, 2) for (v, _), x in zip(VALORES, valores)})
        if orgao == ORGAO:
            saida.append(l)
        else:
            outros.append({k: v for k, v in l.items() if k in COLUNAS_OUTROS} | {"orgao": OUTROS_ORGAOS[orgao][0]})
    return saida, outros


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
    # sem a tabela dos outros órgãos (criada em 25/12/2026), recoleta tudo: a série dela precisa nascer completa
    anos = anos_a_coletar(carga or not (dir_dados / ARQ_OUTROS).exists(), ref)
    novas, novas_outros, ok, obs = [], [], set(), []
    with tempfile.TemporaryDirectory() as tmp:
        for ano in anos:
            caminho = baixar(ano, Path(tmp))
            if caminho is None:
                if ano == ref.year and ref.month == 1:
                    obs.append(f"aviso: arquivo de receitas de {ano} ainda não publicado")
                    continue
                raise ErroFonte(f"arquivo de receitas de {ano} não encontrado no Portal")
            linhas, outros = processar(caminho, ano)
            caminho.unlink()
            if not linhas and ano == ref.year and ref.month == 1:   # nos primeiros dias do ano pode sair só o cabeçalho
                obs.append(f"aviso: arquivo de receitas de {ano} ainda sem lançamento do Ibama")
                continue
            if not linhas:
                raise ErroFonte(f"nenhuma linha do Ibama no arquivo de receitas de {ano}; recorte ou layout mudou")
            novas += linhas
            novas_outros += outros
            ok.add(str(ano))
            print(f"  {ano}: {len(linhas)} linhas", flush=True)
            time.sleep(PAUSA_DOWNLOADS)
    if not ok:
        raise ErroFonte("nenhum ano de receitas foi coletado")

    def juntar(arq: str, linhas: list[dict]) -> list[dict]:
        return [l for l in ler_csv(dir_dados / arq) if l.get("ano") and l["ano"] not in ok] + linhas

    todas, todas_outros = juntar(ARQ, novas), juntar(ARQ_OUTROS, novas_outros)
    fatores, base = fatores_ipca()
    if base.startswith("aviso"):
        obs.append(base)
    for l in todas + todas_outros:
        f = fatores.get(int(l["ano"]))
        l["ipca_fator"] = round(f, 6) if f else ""
    todas.sort(key=lambda l: (l["mes"], l["codigo_ug"], l["detalhamento"], l["ano"]))
    todas_outros.sort(key=lambda l: (l["mes"], l["orgao"], l["detalhamento"], l["ano"]))
    for l in todas:
        l["receita"] = receita(l["detalhamento"])   # nome por extenso; o detalhamento original é preservado
    aviso = conferir_api(todas, ref.year if ref.month > 1 else ref.year - 1)
    if aviso:
        obs.append(aviso)
    ultimo = max(l["mes"] for l in todas)
    obs.insert(0, f"anos coletados: {', '.join(sorted(ok))}" + (f"; preços de {base}" if base and
                                                                 not base.startswith("aviso") else ""))
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=100, referencia=ultimo, observacao="; ".join(obs)),
            Saida(ARQ_OUTROS, todas_outros, COLUNAS_OUTROS, minimo_linhas=20, referencia=ultimo)]
