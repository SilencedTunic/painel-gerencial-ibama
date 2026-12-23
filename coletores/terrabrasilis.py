"""Leitura de atributos das camadas do TerraBrasilis (GeoServer do INPE: PRODES e DETER), sem geometria.

Defeitos achados em 23/12/2026 e contornos:
- WFS 2.0.0 com propertyName quebra no PRODES de Caatinga, Mata Atlântica e Pantanal ("ArrayIndexOutOfBoundsException:
  Can handle 5 attributes only"): o PRODES é baixado pelo 1.0.0; a contagem (resultType=hits) vem do 2.0.0.
- O PRODES do Pampa ignora propertyName e manda a geometria junto: as colunas pedidas são separadas na leitura.
- O PRODES devolve no máximo 50 mil linhas por pedido e a paginação por deslocamento fica lenta no fim da camada:
  blocos por faixa de fid (CQL_FILTER), cada um com a contagem conferida antes (resultType=hits) e dividido ao
  meio se passar do limite (o fid se repete na Amazônia); a soma tem de bater com o numberMatched
  (DivisaoIncompleta).
- O DETER não tem esse limite, mas o FID se repete (a camada junta histórico e atual com o mesmo gid): baixa-se a
  camada inteira num pedido só e confere-se o número de linhas com o numberMatched.
- Erro chega como XML (ExceptionReport) ou página "Falha interna" com HTTP 200: vira nova tentativa e, no fim,
  ErroFonte.
"""

from __future__ import annotations

import csv
import re
import sys
import time
from collections.abc import Iterator

import requests

from .comum import SESSAO, DivisaoIncompleta, ErroFonte

BASE = "https://terrabrasilis.dpi.inpe.br/geoserver"
PAGINA = 50_000
ESPERAS = (15, 60, 180)
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))   # geometria do Pampa em uma célula


def _get(ws: str, params: dict, stream: bool = False) -> requests.Response:
    esperas = list(ESPERAS)
    while True:
        try:
            r = SESSAO.get(f"{BASE}/{ws}/ows", params={"service": "WFS", "request": "GetFeature", **params},
                           headers={"Accept": "*/*"}, timeout=(30, 1800), stream=stream)
            if r.status_code == 200:
                return r
            motivo = f"HTTP {r.status_code}"
            r.close()
        except requests.RequestException as e:
            motivo = f"{type(e).__name__}: {e}"
        if not esperas:
            raise ErroFonte(f"TerraBrasilis {ws}: {motivo}")
        espera = esperas.pop(0)
        print(f"  aviso: TerraBrasilis {ws} {motivo}; nova tentativa em {espera} s", flush=True)
        time.sleep(espera)


def contar(ws: str, camada: str, filtro: str | None = None) -> int:
    params = {"version": "2.0.0", "typeNames": f"{ws}:{camada}", "resultType": "hits"}
    if filtro:
        params["CQL_FILTER"] = filtro
    esperas = list(ESPERAS)
    while True:
        r = _get(ws, params)
        m = re.search(r'numberMatched="(\d+)"', r.text)
        if m:
            return int(m.group(1))
        if not esperas:
            raise ErroFonte(f"TerraBrasilis {ws}:{camada} sem numberMatched: {limpar(r.text)}")
        time.sleep(esperas.pop(0))


def limpar(texto: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", texto or ""))[:200].strip()


def _csv(ws: str, camada: str, campos: list[str], params: dict) -> list[dict]:
    """Um pedido em CSV; devolve as linhas com FID e os campos pedidos (descarta o resto, como a geometria)."""
    esperas = list(ESPERAS)
    while True:
        r = _get(ws, {"propertyName": ",".join(campos), "outputFormat": "csv", **params}, stream=True)
        r.encoding = "utf-8"
        try:
            linhas = r.iter_lines(decode_unicode=True)
            cab = next(linhas, "") or ""
            if cab.startswith("FID"):
                colunas = next(csv.reader([cab]))
                faltam = [c for c in campos if c not in colunas]
                if faltam:
                    raise ErroFonte(f"TerraBrasilis {ws}:{camada} sem as colunas {faltam}")
                return [{"FID": l["FID"], **{c: l[c] for c in campos}}
                        for l in csv.DictReader(linhas, fieldnames=colunas)]
            motivo = limpar(cab + " " + " ".join(l for _, l in zip(range(8), linhas)))
        except requests.RequestException as e:
            motivo = f"{type(e).__name__}: {e}"
        finally:
            r.close()
        if not esperas:
            raise ErroFonte(f"TerraBrasilis {ws}:{camada} {params.get('startIndex', '')}: {motivo}")
        espera = esperas.pop(0)
        print(f"  aviso: TerraBrasilis {ws}:{camada} {motivo}; nova tentativa em {espera} s", flush=True)
        time.sleep(espera)


def _bloco(ws: str, camada: str, campos: list[str], de: int, ate: int) -> list[dict]:
    """Feições com de <= fid < ate. Confere a contagem do bloco antes de baixar; acima do limite do servidor,
    divide o bloco ao meio (o fid se repete na Amazônia: 50.074 feições entre 0 e 50 mil, 23/12/2026)."""
    filtro = f"fid >= {de} AND fid < {ate}"
    n = contar(ws, camada, filtro)
    if n == 0:
        return []
    if n > PAGINA:
        if ate - de <= 1:
            raise ErroFonte(f"TerraBrasilis {ws}:{camada}: {n} feições com fid {de}, acima do limite do servidor")
        meio = (de + ate) // 2
        return _bloco(ws, camada, campos, de, meio) + _bloco(ws, camada, campos, meio, ate)
    esperas = list(ESPERAS)
    while True:   # resposta cortada no meio (45.301 de 50.000 no Cerrado, 23/12/2026): repete o bloco
        linhas = _csv(ws, camada, campos, {"version": "1.0.0", "typeName": f"{ws}:{camada}", "maxFeatures": PAGINA,
                                           "CQL_FILTER": filtro})
        if len(linhas) == n:
            return linhas
        if not esperas:
            raise DivisaoIncompleta(f"TerraBrasilis {ws}:{camada} {filtro}: {len(linhas)} linhas de {n}")
        espera = esperas.pop(0)
        print(f"  aviso: {ws} {filtro}: {len(linhas)} linhas de {n}; nova tentativa em {espera} s", flush=True)
        time.sleep(espera)


def baixar_por_fid(ws: str, camada: str, campos: list[str], total: int | None = None) -> Iterator[dict]:
    """PRODES: blocos por faixa de fid (inteiro de 1 a N) pelo WFS 1.0.0, sem ordenação.

    Bloco por filtro em vez de página por deslocamento: o deslocamento fica mais lento a cada página (28 s no fim
    do Cerrado contra 3 s do filtro, 23/12/2026) e não garante a ordem. Cada bloco confere a própria contagem; o
    total tem de bater com o numberMatched da camada. Para quando alcança o total ou depois de 20 blocos vazios
    seguidos (fid acima do maior existente)."""
    total = contar(ws, camada) if total is None else total
    n, inicio, vazios = 0, 0, 0
    while n < total and vazios < 20:
        bloco = _bloco(ws, camada, campos, inicio, inicio + PAGINA)
        vazios = 0 if bloco else vazios + 1
        n += len(bloco)
        yield from bloco
        inicio += PAGINA
        print(f"  {ws}: {n}/{total}", flush=True)
    if n != total:
        raise DivisaoIncompleta(f"TerraBrasilis {ws}:{camada}: {n} feições de {total}")


def baixar_inteira(ws: str, camada: str, campos: list[str]) -> list[dict]:
    """DETER: a camada inteira num pedido (WFS 2.0.0); o número de linhas tem de bater com o numberMatched."""
    total = contar(ws, camada)
    linhas = _csv(ws, camada, campos, {"version": "2.0.0", "typeNames": f"{ws}:{camada}", "count": total + 1000})
    if len(linhas) != total:
        raise DivisaoIncompleta(f"TerraBrasilis {ws}:{camada}: {len(linhas)} linhas de {total}")
    return linhas
