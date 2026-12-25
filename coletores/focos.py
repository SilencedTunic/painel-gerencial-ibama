"""Focos de calor no Brasil (INPE, Programa Queimadas), pelo satélite de referência, desde 2003.

Fonte: dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/ (sem chave).
- Anos fechados: anual/Brasil_sat_ref/focos_br_ref_AAAA.zip, só com o satélite de referência (AQUA_M-T), que o INPE
  usa para comparar anos (os outros satélites mudam ao longo do tempo).
- Ano corrente: mensal/Brasil/focos_mensal_br_AAAAMM.csv (.zip até 2023), com todos os satélites (777 mil focos em
  09/2026): filtrado por satelite = AQUA_M-T. Conferido em 23/12/2026: 09/2025 pelo arquivo mensal filtrado =
  28.214 focos, igual ao anual.

Contexto da atividade-fim, não ação do Ibama; Brasil inteiro, como o Sinaflor (decisão de Adriano, 23/12/2026).
Datas em GMT, como publica o INPE. Sem coordenadas nem município: só contagem por mês, UF e bioma.

Conferência a cada coleta com a estatística que o INPE publica em data.inpe.br/queimadas/estatisticas (outro caminho:
JSON já agregado). Em 25/12/2026 os 288 meses desde 2003 eram iguais. O INPE prepara a troca do satélite de referência
para o NOAA-20, que detecta várias vezes mais focos: quando a configuração dele mudar, o coletor avisa, e a série precisa de
decisão (não se compara AQUA com NOAA-20).

Tabela atividade_fim/focos_calor.csv: mes_ref, uf, bioma, focos e arquivo (anual ou mensal: o ano que fechou
troca os meses pelo arquivo anual quando ele sai).
"""

from __future__ import annotations

import csv
import io
import re
import tempfile
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

import requests

from .areas import UFS, norm
from .comum import SESSAO, ErroFonte, Saida, baixar_arquivo, get_json, hoje, ler_csv

BASE = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv"
URL_ANUAL = BASE + "/anual/Brasil_sat_ref/focos_br_ref_{ano}.zip"
URL_MENSAL = BASE + "/mensal/Brasil/focos_mensal_br_{ano}{mes:02d}.{ext}"
ESTATISTICA = "https://data.inpe.br/queimadas/estatisticas"
PASTA_REFERENCIA = "aqua_m-t"   # nome do satélite de referência na configuração da página de estatísticas do INPE
ANO_INICIAL = 2003
SATELITE_REFERENCIA = "AQUA_M-T"
ARQ = "atividade_fim/focos_calor.csv"
COLUNAS = ["mes_ref", "uf", "bioma", "focos", "arquivo"]
SEM_INFORMACAO = "Sem informação"
UF_DO_ESTADO = {nome: uf for uf, nome in UFS.items()}


def uf(estado: str) -> str:
    return UF_DO_ESTADO.get(norm(estado), "")


def _ler(caminho: Path):
    """Abre o CSV (solto ou dentro de um zip) como texto UTF-8."""
    if zipfile.is_zipfile(caminho):
        z = zipfile.ZipFile(caminho)
        nomes = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if not nomes:
            raise ErroFonte(f"{caminho.name}: zip sem CSV")
        return io.TextIOWrapper(z.open(nomes[0]), encoding="utf-8", errors="replace", newline="")
    return caminho.open(encoding="utf-8", errors="replace", newline="")


def contar(caminho: Path, arquivo: str) -> tuple[dict[tuple, int], dict[str, int]]:
    """Focos por (mês, UF, bioma). arquivo = 'anual' (já é o satélite de referência) ou 'mensal' (filtra).
    Devolve também os estados sem UF reconhecida."""
    soma: dict[tuple, int] = defaultdict(int)
    sem_uf: dict[str, int] = defaultdict(int)
    with _ler(caminho) as f:
        leitor = csv.DictReader(f)
        campo_data = "data_pas" if arquivo == "anual" else "data_hora_gmt"
        faltam = {campo_data, "estado", "bioma"} - set(leitor.fieldnames or [])
        if arquivo == "mensal":
            faltam |= {"satelite"} - set(leitor.fieldnames or [])
        if faltam:
            raise ErroFonte(f"{caminho.name}: colunas ausentes {sorted(faltam)}")
        for l in leitor:
            if arquivo == "mensal" and l["satelite"] != SATELITE_REFERENCIA:
                continue
            if l.get("pais") and norm(l["pais"]) != "BRASIL":
                continue
            sigla = uf(l["estado"])
            if not sigla:
                sem_uf[l["estado"] or SEM_INFORMACAO] += 1
            soma[(l[campo_data][:7], sigla or SEM_INFORMACAO, (l["bioma"] or "").strip() or SEM_INFORMACAO)] += 1
    return dict(soma), dict(sem_uf)


def linhas_de(soma: dict[tuple, int], arquivo: str) -> list[dict]:
    return [{"mes_ref": m, "uf": u, "bioma": b, "focos": n, "arquivo": arquivo} for (m, u, b), n in soma.items()]


def plano(carga_inicial: bool, ref: date, anteriores: list[dict]) -> tuple[list[int], list[tuple[int, int]]]:
    """(anos pelo arquivo anual, meses pelo arquivo mensal) a coletar nesta execução.

    Carga: todos os anos fechados pelo anual e os meses do ano corrente. Diário: o ano que fechou pelo anual enquanto
    a tabela ainda o tiver pelos mensais (ou não o tiver); os meses do ano corrente que faltam, mais o mês corrente
    e o anterior (o INPE completa o mês nos dias seguintes)."""
    meses_correntes = [(ref.year, m) for m in range(1, ref.month + 1)]
    if carga_inicial or not anteriores:
        return list(range(ANO_INICIAL, ref.year)), meses_correntes
    origem = {}
    for l in anteriores:
        origem.setdefault(l["mes_ref"], set()).add(l["arquivo"])
    passado = ref.year - 1
    anos = [] if all(origem.get(f"{passado}-{m:02d}") == {"anual"} for m in range(1, 13)) else [passado]
    recentes = {(ref.year, ref.month)}
    recentes.add((ref.year, ref.month - 1) if ref.month > 1 else (passado, 12))
    meses = sorted({(a, m) for a, m in meses_correntes if f"{a}-{m:02d}" not in origem} | recentes)
    return anos, meses


def comparar_com_oficial(linhas: list[dict], historico: list[dict]) -> str:
    """Aviso se algum mês fechado difere da estatística do INPE. O mês mais recente muda de hora em hora: fica fora."""
    nosso, oficial = defaultdict(int), defaultdict(int)
    for l in linhas:
        nosso[l["mes_ref"]] += int(l["focos"])
    for h in historico:
        for m, n in h["meses"].items():
            oficial[f"{h['ano']}-{int(m):02d}"] += n or 0
    fechados = sorted(m for m in nosso if m < max(nosso))
    difere = [m for m in fechados if nosso[m] != oficial[m]]
    if not difere:
        return f"{len(fechados)} meses iguais à estatística do INPE"
    m = difere[-1]
    return (f"aviso: {len(difere)} mês(es) diferem da estatística do INPE, o último {m} "
            f"({nosso[m]} contra {oficial[m]})")


def conferir_inpe(linhas: list[dict]) -> list[str]:
    try:
        obs = [comparar_com_oficial(linhas, get_json(f"{ESTATISTICA}/media/estatistica/{PASTA_REFERENCIA}/paises/"
                                                     "brasil.json")["historico_mensal"])]
        r = SESSAO.get(f"{ESTATISTICA}/config-sa/satelite.yaml", timeout=60)
        r.raise_for_status()
        atual = re.search(r'^pasta_do_satelite:\s*"?([\w-]*)', r.text, re.M)
        if not atual or atual.group(1) not in ("", PASTA_REFERENCIA):
            obs.append(f"aviso: o INPE trocou o satélite de referência ({atual.group(1) if atual else 'não lido'}); "
                       "a série de focos precisa de decisão")
        return obs
    except (ErroFonte, requests.RequestException, KeyError, TypeError, ValueError) as e:
        return [f"aviso: conferência com a estatística do INPE não rodou ({type(e).__name__})"]


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    anteriores = ler_csv(dir_dados / ARQ)
    anos, meses = plano(contexto.get("carga_inicial", False), ref, anteriores)
    novas: list[dict] = []
    substituidos: set[str] = set()   # meses (AAAA-MM) refeitos nesta execução
    obs, sem_uf_total = [], defaultdict(int)
    with tempfile.TemporaryDirectory() as tmp:
        anuais_ok = set()
        for ano in anos:
            destino = Path(tmp) / f"anual_{ano}.zip"
            if baixar_arquivo(URL_ANUAL.format(ano=ano), destino) is None:
                if ano == ref.year - 1:   # o anual do ano que fechou ainda não saiu: segue pelos mensais
                    # só os meses que a tabela ainda não tem: o mensal chega a 120 MB e o anual pode demorar meses
                    tem = {l["mes_ref"] for l in anteriores}
                    meses = sorted(set(meses) | {(ano, m) for m in range(1, 13) if f"{ano}-{m:02d}" not in tem})
                    obs.append(f"arquivo anual de {ano} ainda não publicado; usados os mensais")
                    continue
                raise ErroFonte(f"arquivo anual de focos de {ano} não encontrado")
            soma, sem_uf = contar(destino, "anual")
            destino.unlink()
            if not soma:
                raise ErroFonte(f"arquivo anual de focos de {ano} vazio")
            novas += linhas_de(soma, "anual")
            substituidos |= {f"{ano}-{m:02d}" for m in range(1, 13)}
            anuais_ok.add(ano)
            for k, v in sem_uf.items():
                sem_uf_total[k] += v
            print(f"  focos {ano}: {sum(soma.values())} (anual)", flush=True)
        for ano, mes in meses:
            if ano in anuais_ok:
                continue
            destino = Path(tmp) / f"mensal_{ano}{mes:02d}"
            achou = None
            for ext in ("csv", "zip"):
                achou = baixar_arquivo(URL_MENSAL.format(ano=ano, mes=mes, ext=ext), destino)
                if achou:
                    break
            if not achou:
                if (ano, mes) == (ref.year, ref.month):
                    obs.append(f"arquivo de {mes:02d}/{ano} ainda não publicado")
                    continue
                raise ErroFonte(f"arquivo mensal de focos de {mes:02d}/{ano} não encontrado")
            soma, sem_uf = contar(destino, "mensal")
            destino.unlink()
            novas += linhas_de(soma, "mensal")
            substituidos.add(f"{ano}-{mes:02d}")
            for k, v in sem_uf.items():
                sem_uf_total[k] += v
            print(f"  focos {mes:02d}/{ano}: {sum(soma.values())} (mensal, {SATELITE_REFERENCIA})", flush=True)
    if not novas and not anteriores:
        raise ErroFonte("nenhum arquivo de focos coletado")
    mantidas = [l for l in anteriores if l["mes_ref"] not in substituidos]
    todas = mantidas + novas
    todas.sort(key=lambda l: (l["mes_ref"], l["uf"], l["bioma"]))
    if sem_uf_total:
        obs.append(f"aviso: focos com estado sem UF reconhecida: {dict(sem_uf_total)}")
    total_ano = sum(int(l["focos"]) for l in todas if l["mes_ref"].startswith(str(ref.year)))
    obs = [f"{total_ano} focos em {ref.year}", *conferir_inpe(todas), *obs]
    ultimo = max((l["mes_ref"] for l in todas), default="")
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=1000, referencia=ultimo, observacao="; ".join(obs))]
