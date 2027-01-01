"""Utilidades compartilhadas pelos coletores: HTTP com retry, paginação, CSV e mascaramento.

Tudo determinístico. Nenhum coletor grava arquivo diretamente: cada um devolve linhas
(lista de dicts) e o orquestrador (atualizar.py) valida antes de gravar.
"""

from __future__ import annotations

import csv
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

FUSO = ZoneInfo("America/Sao_Paulo")
COMPRAS = "https://dadosabertos.compras.gov.br"
PNCP_CONSULTA = "https://pncp.gov.br/api/consulta"
PNCP_API = "https://pncp.gov.br/api/pncp"

# Identificação do Ibama, confirmada nas próprias fontes em 22/12/2026
# (ver 20261222_fase0_sondagem_fontes.md).
ORGAO_SIASG = 20701
CNPJ_RAIZ = "03659166"
CNPJ_ORGAO_UASG = "03659166002156"  # cnpjCpfOrgao das UASGs do órgão 20701
SIORG_IBAMA = 1812

PAUSA_ENTRE_CHAMADAS = float(os.environ.get("PAUSA_ENTRE_CHAMADAS", "0.5"))
# Limite de taxa (HTTP 429): a API do Compras.gov.br freia rajadas de chamadas sem informar o limite
# nem Retry-After (visto em 22/12/2026). Espera crescente, sem acionar o disjuntor.
ESPERAS_429 = (15, 30, 60, 120, 240)
# Falha interna devolvida como "400 Requisição Inválida / Erro ao efetuar a consulta" para consultas
# válidas: a mesma chamada passou na tentativa seguinte (22/12/2026). Repetir com espera.
ESPERAS_400_PASSAGEIRO = (5, 15, 30, 60)
MARCA_400_PASSAGEIRO = "Erro ao efetuar a consulta"


def hoje() -> date:
    return datetime.now(FUSO).date()


def agora_iso() -> str:
    return datetime.now(FUSO).isoformat(timespec="seconds")


def criar_sessao() -> requests.Session:
    s = requests.Session()
    retry = Retry(
        total=5,
        backoff_factor=2,  # 2, 4, 8, 16, 32 s
        status_forcelist=(500, 502, 503, 504),  # 429 tem tratamento próprio em get_json
        allowed_methods=("GET", "HEAD"),
        respect_retry_after_header=True,
    )
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers.update({
        "User-Agent": "painel-gerencial-ibama (github.com/SilencedTunic/painel-gerencial-ibama)",
        "Accept": "application/json",
    })
    return s


SESSAO = criar_sessao()


class ErroFonte(RuntimeError):
    """Falha que impede confiar no resultado da fonte (nunca deve virar 'zero')."""


@dataclass
class Saida:
    """Uma tabela produzida por um coletor, ainda não gravada.

    arquivo: caminho relativo dentro de dados/ (ex.: 'contratos/contratos_vigentes.csv').
    minimo_linhas: abaixo disso a tabela é recusada.
    tolerancia_queda: fração mínima das linhas da versão anterior (0.7 = recusa queda > 30%).
    referencia: até quando vai o dado de origem (data do arquivo, da consulta etc.).
    """

    arquivo: str
    linhas: list[dict]
    colunas: list[str]
    minimo_linhas: int = 1
    tolerancia_queda: float | None = 0.7
    referencia: str = ""
    observacao: str = ""
    extra: dict = field(default_factory=dict)


# Disjuntor: servidor que esgotou as tentativas fica "fora" até o fim da execução. Sem isso, um portal
# fora do ar (o PNCP caiu em 22/12/2026) custa ~1 min de esperas por chamada e trava a coleta inteira.
SERVIDORES_FORA: dict[str, str] = {}


def _servidor(url: str) -> str:
    return url.split("/")[2] if "://" in url else url


def get_json(url: str, params: dict | None = None, timeout: int = 120, headers: dict | None = None):
    """GET que devolve o JSON, None para 204 (sem conteúdo) e levanta ErroFonte no resto."""
    servidor = _servidor(url)
    if servidor in SERVIDORES_FORA:
        raise ErroFonte(f"{servidor} fora do ar nesta execução ({SERVIDORES_FORA[servidor]})")
    esperas_429, esperas_400 = list(ESPERAS_429), list(ESPERAS_400_PASSAGEIRO)
    while True:
        time.sleep(PAUSA_ENTRE_CHAMADAS)
        try:
            r = SESSAO.get(url, params=params, timeout=timeout, headers=headers)
        except requests.RequestException as e:
            SERVIDORES_FORA[servidor] = type(e).__name__
            raise ErroFonte(f"{type(e).__name__} em {url}: {e}") from e
        if r.status_code == 429:
            if not esperas_429:
                raise ErroFonte(f"HTTP 429 persistente em {url} (limite de taxa)")
            espera = esperas_429.pop(0)
            print(f"  aviso: limite de taxa em {servidor}; aguardando {espera} s", flush=True)
        elif r.status_code == 400 and MARCA_400_PASSAGEIRO in r.text and esperas_400:
            espera = esperas_400.pop(0)
            print(f"  aviso: erro 400 passageiro em {servidor}; nova tentativa em {espera} s", flush=True)
        else:
            break
        time.sleep(espera)
    if r.status_code == 204 or (r.status_code == 200 and not r.content.strip()):
        return None
    if r.status_code != 200:
        raise ErroFonte(f"HTTP {r.status_code} em {url} {params}: {r.text[:200]}")
    try:
        return r.json()
    except ValueError as e:
        raise ErroFonte(f"JSON inválido em {url}: {r.text[:200]}") from e


TAMANHO_PAGINA = 500  # máximo aceito pela API do Compras.gov.br (manual v2.0)


def _pagina_compras(url: str, params: dict, pagina: int = 1) -> tuple[list, int]:
    corpo = get_json(url, {**params, "pagina": pagina, "tamanhoPagina": TAMANHO_PAGINA})
    if corpo is None:
        return [], 0
    if "resultado" not in corpo:
        raise ErroFonte(f"Resposta sem 'resultado' em {url}: {str(corpo)[:200]}")
    return corpo["resultado"] or [], int(corpo.get("totalRegistros") or 0)


def _assinatura(item: dict) -> str:
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def dividir_por_data(campo_min: str, campo_max: str):
    """Divisor para buscar_compras: parte o intervalo [campo_min, campo_max] ao meio."""
    def dividir(params: dict) -> list[dict] | None:
        ini, fim = date.fromisoformat(params[campo_min]), date.fromisoformat(params[campo_max])
        if ini >= fim:
            return None  # um dia só: não dá para dividir mais
        meio = ini + (fim - ini) // 2
        return [{**params, campo_max: meio.isoformat()},
                {**params, campo_min: (meio + timedelta(days=1)).isoformat()}]
    return dividir


def dividir_por_valores(campo: str, valores: list[str]):
    """Divisor para buscar_compras: repete a consulta para cada valor do campo (ex.: cada UASG)."""
    def dividir(params: dict) -> list[dict] | None:
        if campo in params:
            return None
        return [{**params, campo: v} for v in valores]
    return dividir


def buscar_compras(url: str, params: dict, divisor=None) -> list[dict]:
    """Traz todos os registros de um endpoint da API Dados Abertos do Compras.gov.br.

    A paginação dessa API não tem ordenação estável: em 22/12/2026, a página 2 dos contratos do
    Ibama repetiu 62 registros da página 1 e omitiu outros 62. Por isso:
    1. se o total cabe numa página (até 500), uma chamada basta;
    2. se não cabe e há divisor, a consulta é partida (ex.: por faixa de datas) até caber;
    3. sem divisor possível, pagina e confere se os registros únicos somam o total informado;
       se não somarem, levanta ErroFonte (melhor falhar do que publicar dado incompleto).
    Registros idênticos (duplicados na própria base) são removidos.
    """
    return _sem_duplicatas(_buscar_bruto(url, params, divisor))


class DivisaoIncompleta(ErroFonte):
    """A soma das partes ficou abaixo do total da consulta original (a divisão não cobriu tudo)."""


def _buscar_bruto(url: str, params: dict, divisor=None) -> list[dict]:
    itens, total = _pagina_compras(url, params)
    if total <= TAMANHO_PAGINA:
        return itens
    partes = divisor(params) if divisor else None
    if partes:
        bruto = []
        for p in partes:
            bruto += _buscar_bruto(url, p, divisor)
        if len(bruto) < total:
            raise DivisaoIncompleta(f"Divisão incompleta em {url} {params}: partes somam {len(bruto)}, "
                                    f"total informado {total}")
        return bruto
    pagina = 1
    while len(itens) < total:
        pagina += 1
        mais, _ = _pagina_compras(url, params, pagina)
        if not mais:
            break
        itens += mais
    unicos = _sem_duplicatas(itens)
    if len(itens) != total or len(unicos) != total:
        raise ErroFonte(f"Paginação instável em {url} {params}: {len(itens)} recebidos, "
                        f"{len(unicos)} únicos, total informado {total}")
    return itens


def _sem_duplicatas(itens: list[dict]) -> list[dict]:
    vistos, saida = set(), []
    for i in itens:
        a = _assinatura(i)
        if a not in vistos:
            vistos.add(a)
            saida.append(i)
    return saida


def so_digitos(valor) -> str:
    return "".join(ch for ch in str(valor or "") if ch.isdigit())


def mascarar_ni(ni) -> tuple[str, bool]:
    """Devolve (identificador publicável, é_pessoa_física).

    CNPJ fica como está. CPF segue o padrão do Portal da Transparência (***.456.789-**).
    """
    d = so_digitos(ni)
    if len(d) == 11:
        return f"***.{d[3:6]}.{d[6:9]}-**", True
    return d, False


def nome_sem_cpf(nome) -> str:
    """Razão social sem o CPF: a do microempreendedor individual costuma terminar com o CPF do titular."""
    return " ".join(re.sub(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)", " ", str(nome or "")).split()).rstrip(" -")


def data_iso(valor) -> str:
    """'2027-06-15T00:00:00' -> '2027-06-15'; vazio continua vazio."""
    return str(valor)[:10] if valor else ""


def ler_csv(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    with caminho.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def gravar_csv(caminho: Path, linhas: list[dict], colunas: list[str]) -> None:
    """Grava de forma atômica (arquivo temporário + rename) em UTF-8, separador vírgula, ponto decimal."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colunas, extrasaction="ignore")
        w.writeheader()
        for linha in linhas:
            w.writerow({c: ("" if linha.get(c) is None else linha.get(c)) for c in colunas})
    os.replace(tmp, caminho)


ESPERAS_DOWNLOAD = (30, 60, 120)


def baixar_arquivo(url: str, destino: Path, ausente=(403, 404)) -> str | None:
    """Baixa um arquivo grande em blocos. Devolve a URL final (após redirecionamentos) ou None se ausente.

    O Portal da Transparência responde 405 ou 5xx de passagem depois de rajadas de downloads
    (405 em 202412 no meio de uma carga de 24 meses, em 22/12/2026; o mesmo arquivo baixou em seguida):
    repete com espera antes de desistir.
    """
    esperas = list(ESPERAS_DOWNLOAD)
    while True:
        try:
            with SESSAO.get(url, stream=True, timeout=(30, 600)) as r:
                if r.status_code in ausente:
                    return None
                if r.status_code == 200:
                    with destino.open("wb") as f:
                        for bloco in r.iter_content(1 << 20):
                            f.write(bloco)
                    return r.url
                motivo = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            motivo = f"{type(e).__name__}: {e}"
        if not esperas:
            raise ErroFonte(f"download de {url}: {motivo}")
        espera = esperas.pop(0)
        print(f"  aviso: download {motivo}; nova tentativa em {espera} s", flush=True)
        time.sleep(espera)
