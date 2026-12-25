"""Execução orçamentária mensal do Ibama desde 2014, pelo download "despesas-execucao" do Portal da Transparência.

Fonte: portaldatransparencia.gov.br/download-de-dados/despesas-execucao/AAAAMM (sem chave). Um zip por mês
(cerca de 8 MB, um CSV cp1252 separado por ";", com todo o Poder Executivo federal). O mês corrente já sai
parcial e é atualizado durante o mês.

Recorte: "Código Órgão Subordinado" = 20701 (Ibama, com Sede e Superintendências, todas as UOs do órgão).
São cerca de 600 linhas do Ibama por mês.

Tabela orcamento/execucao_mensal.csv: por mês, UG, UO, programa, ação, plano orçamentário, grupo, elemento,
modalidade e autor de emenda, com empenhado, liquidado, pago e restos a pagar (inscritos, cancelados, pagos)
lançados no mês. Valores negativos são anulações e estornos do próprio mês, não erro.

Conferência: a soma dos meses de cada ano completo é comparada com orcamento/serie_anual.csv (outro endpoint
do mesmo Portal). Diferença acima de 1% vira aviso no status; o dado não é alterado.
"""

from __future__ import annotations

import csv
import io
import tempfile
import time
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

from .comum import ErroFonte, Saida, baixar_arquivo, hoje, ler_csv
from .textos import legivel

URL = "https://portaldatransparencia.gov.br/download-de-dados/despesas-execucao/{mes}"
ORGAO = "20701"
MES_INICIAL = "201401"
PAUSA_DOWNLOADS = 2.0  # o Portal responde 405 depois de rajadas de downloads
ARQ = "orcamento/execucao_mensal.csv"
ARQ_SERIE_ANUAL = "orcamento/serie_anual.csv"
TOLERANCIA_CONFERENCIA = 0.01
LACUNAS_POR_EXECUCAO = 6      # meses antigos que faltam, tentados a cada execução diária

# (coluna de saída do código, coluna de saída do nome, trechos do código na origem, trechos do nome na origem)
DIMENSOES = [
    ("codigo_ug", "nome_ug", ("digo unidade gestora",), ("nome unidade gestora",)),
    ("codigo_uo", "nome_uo", ("digo unidade or",), ("nome unidade or",)),
    ("programa_codigo", "programa_nome", ("digo programa or",), ("nome programa or",)),
    ("acao_codigo", "acao_nome", ("digo a",), ("nome a",)),
    ("po_codigo", "po_nome", ("digo plano or",), ("plano or",)),
    ("grupo_codigo", "grupo_nome", ("digo grupo de despesa",), ("nome grupo de despesa",)),
    ("elemento_codigo", "elemento_nome", ("digo elemento de despesa",), ("nome elemento de despesa",)),
    ("modalidade_codigo", "modalidade_nome", ("digo modalidade da despesa",), ("modalidade da despesa",)),
    ("emenda_codigo", "emenda_autor", ("digo autor emenda",), ("nome autor emenda",)),
]
VALORES = [
    ("empenhado", ("valor empenhado",)),
    ("liquidado", ("valor liquidado",)),
    ("pago", ("valor pago",)),
    ("rap_inscritos", ("restos a pagar inscritos",)),
    ("rap_cancelados", ("restos a pagar cancelado",)),
    ("rap_pagos", ("restos a pagar pagos",)),
]
COLUNAS = (["mes", "uf_ug"] + [c for d in DIMENSOES for c in d[:2]] + [v for v, _ in VALORES])


def numero(texto) -> float:
    t = str(texto or "").strip()
    if not t:
        return 0.0
    return float(t.replace(".", "").replace(",", ".")) if "," in t else float(t)


def proximo_mes(mes: str) -> str:
    a, m = int(mes[:4]), int(mes[4:])
    return f"{a + 1}01" if m == 12 else f"{a}{m + 1:02d}"


def meses_a_coletar(carga_inicial: bool, ref: date) -> list[str]:
    """Carga: desde 2014-01. Diário: o ano corrente inteiro (o mês corrente é parcial) e, até fevereiro, também
    o ano anterior, cujos últimos lançamentos ainda podem ser republicados."""
    atual = f"{ref.year}{ref.month:02d}"
    inicio = MES_INICIAL if carga_inicial else (f"{ref.year - 1}01" if ref.month <= 2 else f"{ref.year}01")
    meses, mes = [], inicio
    while mes <= atual:
        meses.append(mes)
        mes = proximo_mes(mes)
    return meses


def lacunas(meses_presentes: set[str], antes_de: str, limite: int = LACUNAS_POR_EXECUCAO) -> list[str]:
    """Meses antigos ausentes do arquivo (download recusado numa carga anterior), do mais antigo ao mais novo.
    A execução diária tenta alguns por vez, até a série ficar completa."""
    faltam, mes = [], MES_INICIAL
    while mes < antes_de and len(faltam) < limite:
        if f"{mes[:4]}-{mes[4:]}" not in meses_presentes:
            faltam.append(mes)
        mes = proximo_mes(mes)
    return faltam


def _col(cab: list[str], trechos: tuple[str, ...], excluir: tuple[str, ...] = ()) -> int:
    """Índice da 1ª coluna cujo nome contém todos os trechos (os nomes chegam com acento quebrado)."""
    for i, nome in enumerate(cab):
        n = nome.lower()
        if all(t in n for t in trechos) and not any(x in n for x in excluir):
            return i
    raise ErroFonte(f"coluna com {trechos} não encontrada no arquivo de execução: {cab}")


def indices(cab: list[str]) -> dict:
    """Mapeia as colunas de origem. O nome nunca pode ser confundido com o código (ex.: 'Plano Orçamentário'
    e 'Código Plano Orçamentário'), por isso o nome exclui 'código' ('digo')."""
    idx = {"orgao": _col(cab, ("digo", "rg", "subordinado")), "mes": _col(cab, ("ano e m",))}
    for cod, nome, t_cod, t_nome in DIMENSOES:
        excluir = ("autor",) if cod == "acao_codigo" else ()
        idx[cod] = _col(cab, t_cod, excluir=("nome",) + excluir)
        idx[nome] = _col(cab, t_nome, excluir=("digo",) + excluir)
    for v, trechos in VALORES:
        idx[v] = _col(cab, trechos)
    return idx


def processar(caminho: Path, mes: str, cadastro_ug: dict) -> list[dict]:
    """Agrega as linhas do Ibama de um zip mensal."""
    with zipfile.ZipFile(caminho) as z:
        nomes = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if not nomes:
            raise ErroFonte(f"zip de execução {mes} sem CSV (layout mudou?)")
        with io.TextIOWrapper(z.open(nomes[0]), encoding="cp1252", errors="replace", newline="") as f:
            leitor = csv.reader(f, delimiter=";")
            cab = [c.strip() for c in next(leitor)]
            idx = indices(cab)
            soma: dict[tuple, list[float]] = defaultdict(lambda: [0.0] * len(VALORES))
            nomes_dim: dict[tuple, dict] = {}
            esperado = f"{mes[:4]}/{mes[4:]}"
            for linha in leitor:
                if len(linha) < len(cab) or linha[idx["orgao"]].strip() != ORGAO:
                    continue
                if linha[idx["mes"]].strip() != esperado:
                    raise ErroFonte(f"arquivo de execução {mes} traz lançamento de {linha[idx['mes']]}")
                chave = tuple(linha[idx[d[0]]].strip() for d in DIMENSOES)
                acum = soma[chave]
                for k, (v, _) in enumerate(VALORES):
                    acum[k] += numero(linha[idx[v]])
                if chave not in nomes_dim:
                    nomes_dim[chave] = {d[1]: linha[idx[d[1]]].strip() for d in DIMENSOES}
    competencia = f"{mes[:4]}-{mes[4:]}"
    saida = []
    for chave, valores in soma.items():
        l = {"mes": competencia, **dict(zip((d[0] for d in DIMENSOES), chave)), **nomes_dim[chave]}
        l["uf_ug"] = cadastro_ug.get(l["codigo_ug"], {}).get("uf", "")
        l.update({v: round(x, 2) for (v, _), x in zip(VALORES, valores)})
        saida.append(l)
    return saida


def baixar(mes: str, pasta: Path) -> Path | None:
    destino = pasta / f"execucao_{mes}.zip"
    if baixar_arquivo(URL.format(mes=mes), destino) is None:
        return None
    if not zipfile.is_zipfile(destino):
        raise ErroFonte(f"download de execução {mes} não é um zip (portal fora do ar ou página de erro)")
    return destino


def conferir_serie_anual(linhas: list[dict], serie: list[dict]) -> list[str]:
    """Compara a soma dos 12 meses de cada ano com a série anual do endpoint despesas/por-orgao."""
    meses_por_ano: dict[str, set] = defaultdict(set)
    total: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for l in linhas:
        ano = l["mes"][:4]
        meses_por_ano[ano].add(l["mes"])
        for v in ("empenhado", "liquidado", "pago"):
            total[ano][v] += float(l[v] or 0)
    avisos = []
    for s in serie:
        ano = str(s.get("ano", ""))
        if len(meses_por_ano.get(ano, ())) < 12:
            continue
        for v in ("empenhado", "liquidado", "pago"):
            ref = float(s.get(v) or 0)
            if ref and abs(total[ano][v] - ref) / ref > TOLERANCIA_CONFERENCIA:
                avisos.append(f"aviso: {v} de {ano} difere da série anual em "
                              f"{(total[ano][v] - ref) / ref:+.1%} ({total[ano][v]:,.0f} contra {ref:,.0f})")
    return avisos


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    carga = contexto.get("carga_inicial", False)
    cadastro_ug = {u["codigo_uasg"]: u for u in contexto.get("uasgs", [])}
    meses = meses_a_coletar(carga, ref)
    recentes = set(meses[-2:])  # o mês corrente (e o anterior, no começo do mês) pode ainda não ter arquivo
    previas = ler_csv(dir_dados / ARQ)
    retomar = [] if carga else lacunas({l["mes"] for l in previas if l.get("mes")}, meses[0])
    meses = retomar + meses
    novas, ok, obs = [], set(), []
    with tempfile.TemporaryDirectory() as tmp:
        for mes in meses:
            try:
                caminho = baixar(mes, Path(tmp))
            except ErroFonte as e:
                if not carga and mes not in retomar:
                    raise
                obs.append(f"aviso: {mes} não baixou ({e})")  # carga longa: segue e mantém o que havia
                continue
            if caminho is None:
                if mes in retomar:
                    obs.append(f"aviso: {mes} segue sem arquivo no Portal")
                    continue
                if mes in recentes:
                    obs.append(f"aviso: arquivo de {mes} ainda não publicado")
                    continue
                raise ErroFonte(f"arquivo de execução de {mes} não encontrado no Portal")
            linhas = processar(caminho, mes, cadastro_ug)
            caminho.unlink()
            if not linhas and mes not in recentes:
                raise ErroFonte(f"nenhuma linha do Ibama no arquivo de execução de {mes}; recorte ou layout mudou")
            novas += linhas
            ok.add(f"{mes[:4]}-{mes[4:]}")
            print(f"  {mes}: {len(linhas)} linhas", flush=True)
            time.sleep(PAUSA_DOWNLOADS)
    if not ok:
        raise ErroFonte("nenhum mês de execução foi coletado")

    anteriores = [l for l in previas if l.get("mes") and l["mes"] not in ok]
    for l in anteriores + novas:   # o Portal publica sem acento e em caixa alta; o código da ação é a chave
        l["acao_nome"] = legivel(l["acao_nome"])
    todas = sorted(anteriores + novas, key=lambda l: (l["mes"], l["codigo_ug"], l["acao_codigo"], l["po_codigo"],
                                                      l["elemento_codigo"], l["modalidade_codigo"],
                                                      l["emenda_codigo"], l["grupo_codigo"], l["codigo_uo"],
                                                      l["programa_codigo"]))
    obs += conferir_serie_anual(todas, ler_csv(dir_dados / ARQ_SERIE_ANUAL))
    sem_uf = {l["codigo_ug"] for l in novas if not l["uf_ug"]}
    if sem_uf:
        obs.append(f"aviso: UGs sem UF no cadastro: {', '.join(sorted(sem_uf))}")
    ultimo = max(ok)
    faltando = lacunas({l["mes"] for l in todas}, min(meses_a_coletar(False, ref)), limite=1000)
    if faltando:
        obs.append(f"aviso: {len(faltando)} meses antigos ainda sem dado ({', '.join(faltando)}); "
                   "a execução diária tenta de novo")
    obs.insert(0, f"{len(ok)} meses coletados, de {min(ok)} a {ultimo}")
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=300, referencia=ultimo, observacao="; ".join(obs))]
