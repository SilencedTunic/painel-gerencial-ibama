"""Viagens a serviço do Ibama (SCDP), pelo download anual do Portal da Transparência (sem chave).

Recorte: órgão solicitante 20701 (Ibama, com Sede e Superintendências; no SIAFI as Superintendências
continuam no órgão 20701). A unidade da viagem é a UG que mais pagou por ela, com UF pelo cadastro de
UASGs.

LGPD: o arquivo de origem traz nome, CPF parcial, cargo e motivo de cada viajante. Nada disso é
publicado. Só saem contagens e somas agregadas; o cargo vira grupo (analista ambiental, técnico
ambiental etc.); motivo e justificativa de urgência (texto livre) ficam de fora.

Tabelas:
- viagens/viagens_resumo.csv: por ano, mês de início, unidade, situação, urgência, âmbito (nacional ou
  internacional), grupo de cargo e antecedência da compra da passagem: viagens, diárias (quantidade),
  valores de diárias, passagens, outros gastos, devolução e total.
- viagens/destinos.csv: por ano, país, UF e cidade de destino: trechos e viagens.

Cuidados com o arquivo do Portal:
- zip de ~150 MB por ano, CSV em cp1252 com bytes fora da tabela (0x9d): leitura com substituição;
- valores no formato brasileiro ("1.749,88"); datas dd/mm/aaaa;
- o arquivo é por ano de início da viagem, e uma viagem pode ter passagem emitida no ano anterior;
- a data do arquivo (2026_20261220_Viagens.zip) é a "dado de origem até".
"""

from __future__ import annotations

import csv
import io
import re
import tempfile
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import requests

from .comum import SESSAO, ErroFonte, Saida, hoje, ler_csv

URL = "https://portaldatransparencia.gov.br/download-de-dados/viagens/{ano}"
ORGAO = "20701"
ANO_INICIAL = 2019
ARQ_RESUMO = "viagens/viagens_resumo.csv"
ARQ_DESTINOS = "viagens/destinos.csv"

COLUNAS_RESUMO = ["ano", "mes", "codigo_ug", "nome_ug", "uf_unidade", "situacao", "urgente", "ambito",
                  "grupo_cargo", "antecedencia_passagem", "viagens", "qtde_diarias", "valor_diarias",
                  "valor_passagens", "valor_outros", "valor_devolucao", "valor_total"]
COLUNAS_DESTINOS = ["ano", "pais", "uf", "cidade", "ambito", "trechos", "viagens"]
SEM_INFO = {"", "sem informação", "sem informacao", "-1", "-"}


def numero(texto) -> float:
    t = str(texto or "").strip()
    if not t:
        return 0.0
    return float(t.replace(".", "").replace(",", ".")) if "," in t else float(t)


def data_br(texto) -> date | None:
    try:
        return datetime.strptime(str(texto).strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def grupo_cargo(cargo: str) -> str:
    c = (cargo or "").strip().upper()
    if not c or c in {"-1", "SEM INFORMAÇÃO"}:
        return "Sem cargo efetivo (colaborador, militar ou comissionado)"
    if "SIGILO" in c:
        return "Protegido por sigilo"
    for chave, grupo in (("ANALISTA AMBIENTAL", "Analista ambiental"), ("TECNICO AMBIENTAL", "Técnico ambiental"),
                         ("ANALISTA ADMINISTRATIVO", "Analista administrativo"),
                         ("TECNICO ADMINISTRATIVO", "Técnico administrativo"),
                         ("AUXILIAR", "Auxiliar")):
        if chave in c:
            return grupo
    return "Outros cargos"


def faixa_antecedencia(dias: int | None) -> str:
    if dias is None:
        return "Sem passagem"
    for limite, rotulo in ((5, "1. até 5 dias"), (10, "2. 6 a 10 dias"), (20, "3. 11 a 20 dias"),
                           (30, "4. 21 a 30 dias")):
        if dias <= limite:
            return rotulo
    return "5. mais de 30 dias"


def baixar(ano: int, pasta: Path) -> tuple[Path, str] | None:
    """Baixa o zip do ano; devolve (arquivo, data da base) ou None se o ano não existe no Portal."""
    destino = pasta / f"viagens_{ano}.zip"
    try:
        with SESSAO.get(URL.format(ano=ano), stream=True, timeout=(30, 600), allow_redirects=True) as r:
            if r.status_code == 404:
                return None
            if r.status_code != 200:
                raise ErroFonte(f"download de viagens {ano}: HTTP {r.status_code}")
            with destino.open("wb") as f:
                for bloco in r.iter_content(1 << 20):
                    f.write(bloco)
            m = re.search(r"(\d{8})_Viagens\.zip", r.url)
    except requests.RequestException as e:
        raise ErroFonte(f"download de viagens {ano}: {type(e).__name__}: {e}") from e
    if not zipfile.is_zipfile(destino):
        raise ErroFonte(f"download de viagens {ano} não é um zip (portal fora do ar ou página de erro)")
    base = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else ""
    return destino, base


def _ler(z: zipfile.ZipFile, sufixo: str):
    nomes = [n for n in z.namelist() if n.endswith(sufixo)]
    if not nomes:
        raise ErroFonte(f"arquivo *{sufixo} ausente no zip de viagens (layout mudou?)")
    f = io.TextIOWrapper(z.open(nomes[0]), encoding="cp1252", errors="replace", newline="")
    leitor = csv.reader(f, delimiter=";")
    cab = [c.strip() for c in next(leitor)]
    return cab, leitor


def _col(cab: list[str], *trechos: str) -> int:
    """Índice da coluna cujo nome contém todos os trechos (nomes vêm com acento quebrado e espaços)."""
    for i, nome in enumerate(cab):
        n = nome.lower()
        if all(t.lower() in n for t in trechos):
            return i
    raise ErroFonte(f"coluna com {trechos} não encontrada no arquivo de viagens: {cab}")


def processar(caminho: Path, ano: int, cadastro_ug: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    with zipfile.ZipFile(caminho) as z:
        # 1) viagens do Ibama
        cab, leitor = _ler(z, "_Viagem.csv")
        i_id, i_sit, i_urg = _col(cab, "identificador"), _col(cab, "situa"), _col(cab, "viagem urgente")
        i_org, i_cargo, i_ini = _col(cab, "digo", "solicitante"), _col(cab, "cargo"), _col(cab, "data de in")
        i_vd, i_vp = _col(cab, "valor di"), _col(cab, "valor passagens")
        i_dev, i_out = _col(cab, "valor devolu"), _col(cab, "valor outros")
        viagens = {}
        for l in leitor:
            if len(l) <= i_out or l[i_org].strip() != ORGAO:
                continue
            ini = data_br(l[i_ini])
            viagens[l[i_id].strip()] = {
                "inicio": ini, "situacao": l[i_sit].strip(),
                "urgente": "Sim" if l[i_urg].strip().upper().startswith("S") else "Não",
                "grupo_cargo": grupo_cargo(l[i_cargo]), "valor_diarias": numero(l[i_vd]),
                "valor_passagens": numero(l[i_vp]), "valor_outros": numero(l[i_out]),
                "valor_devolucao": numero(l[i_dev]), "internacional": False, "qtde_diarias": 0.0,
                "emissao": None, "tem_passagem": False, "ug": defaultdict(float)}

        # 2) pagamentos: UG que mais pagou define a unidade
        cab, leitor = _ler(z, "_Pagamento.csv")
        i_id, i_ug, i_val = _col(cab, "identificador"), _col(cab, "digo da unidade gestora"), _col(cab, "valor")
        for l in leitor:
            v = viagens.get(l[i_id].strip()) if len(l) > i_val else None
            if v is not None:
                v["ug"][l[i_ug].strip()] += numero(l[i_val])

        # 3) trechos: diárias, âmbito e destinos
        cab, leitor = _ler(z, "_Trecho.csv")
        i_id, i_seq = _col(cab, "identificador"), _col(cab, "sequ")
        i_op, i_oc = _col(cab, "origem", "pa"), _col(cab, "origem", "cidade")
        i_dp, i_du, i_dc = _col(cab, "destino", "pa"), _col(cab, "destino", "uf"), _col(cab, "destino", "cidade")
        i_nd = _col(cab, "mero di")
        trechos = defaultdict(list)
        for l in leitor:
            v = viagens.get(l[i_id].strip()) if len(l) > i_nd else None
            if v is None:
                continue
            v["qtde_diarias"] += numero(l[i_nd])
            pais = l[i_dp].strip()
            if pais and pais.lower() not in SEM_INFO and pais != "Brasil":
                v["internacional"] = True
            seq = int(numero(l[i_seq]) or 0)
            trechos[l[i_id].strip()].append((seq, l[i_oc].strip(), pais, l[i_du].strip(), l[i_dc].strip()))

        # 4) passagens: primeira emissão, para a antecedência
        cab, leitor = _ler(z, "_Passagem.csv")
        i_id, i_em = _col(cab, "identificador"), _col(cab, "data da emiss")
        for l in leitor:
            v = viagens.get(l[i_id].strip()) if len(l) > i_em else None
            if v is not None:
                v["tem_passagem"] = True
            d = data_br(l[i_em]) if v is not None else None
            if d and (v["emissao"] is None or d < v["emissao"]):
                v["emissao"] = d

    # o Portal não marcava urgência em anos antigos (2019: todas "NÃO"): sem nenhum "Sim" no ano,
    # a urgência é publicada como "Sem informação", e não como 0% de urgentes
    if viagens and not any(v["urgente"] == "Sim" for v in viagens.values()):
        for v in viagens.values():
            v["urgente"] = "Sem informação"
    resumo: dict[tuple, dict] = {}
    for v in viagens.values():
        ug = max(v["ug"].items(), key=lambda x: x[1])[0] if v["ug"] else ""
        cad = cadastro_ug.get(ug, {})
        if not cad:  # sem pagamento (viagem sem custo) ou UG sob sigilo ("-11") no arquivo de origem
            cad = {"nome_uasg": "Sem pagamento registrado" if not ug else
                   ("Informação protegida por sigilo" if ug.startswith("-") else ""), "uf": ""}
        dias = (v["inicio"] - v["emissao"]).days if v["inicio"] and v["emissao"] else None
        chave = (ano, v["inicio"].month if v["inicio"] else "", ug, cad.get("nome_uasg", ""), cad.get("uf", ""),
                 v["situacao"], v["urgente"], "Internacional" if v["internacional"] else "Nacional",
                 v["grupo_cargo"],
                 "Sem data de emissão" if v["tem_passagem"] and dias is None else faixa_antecedencia(dias))
        a = resumo.setdefault(chave, {"viagens": 0, "qtde_diarias": 0.0, "valor_diarias": 0.0,
                                      "valor_passagens": 0.0, "valor_outros": 0.0, "valor_devolucao": 0.0})
        a["viagens"] += 1
        for c in ("qtde_diarias", "valor_diarias", "valor_passagens", "valor_outros", "valor_devolucao"):
            a[c] += v[c]
    linhas = []
    for k, a in resumo.items():
        linha = dict(zip(COLUNAS_RESUMO[:10], k))
        linha.update({c: round(x, 2) for c, x in a.items()})
        linha["valor_total"] = round(a["valor_diarias"] + a["valor_passagens"] + a["valor_outros"]
                                     - a["valor_devolucao"], 2)
        linhas.append(linha)

    # destinos: trechos cujo destino não é a cidade de partida da viagem (exclui a volta para casa)
    dest: dict[tuple, dict] = {}
    for idv, ts in trechos.items():
        ts.sort()
        casa = ts[0][1]
        vistos = set()
        for _, _, pais, uf, cidade in ts:
            if not cidade or cidade == casa or cidade.lower() in SEM_INFO:
                continue
            k = (ano, pais, uf, cidade, "Nacional" if pais in ("Brasil", "") else "Internacional")
            d = dest.setdefault(k, {"trechos": 0, "viagens": 0})
            d["trechos"] += 1
            if k not in vistos:
                d["viagens"] += 1
                vistos.add(k)
    destinos = [dict(zip(COLUNAS_DESTINOS[:5], k)) | d for k, d in dest.items()]
    return linhas, destinos


def anos_a_coletar(carga_inicial: bool, ref: date) -> list[int]:
    if carga_inicial:
        return list(range(ANO_INICIAL, ref.year + 1))
    # o ano anterior ainda recebe prestações de contas no 1º trimestre
    return [ref.year - 1, ref.year] if ref.month <= 3 else [ref.year]


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    cadastro_ug = {u["codigo_uasg"]: u for u in contexto.get("uasgs", [])}
    anos = anos_a_coletar(contexto.get("carga_inicial", False), ref)
    resumo, destinos, bases, obs, anos_ok = [], [], [], [], set()
    with tempfile.TemporaryDirectory() as tmp:
        for ano in anos:
            baixado = baixar(ano, Path(tmp))
            if baixado is None:
                if ano == ref.year and ref.month == 1:
                    obs.append(f"aviso: arquivo de {ano} ainda não publicado")
                    continue
                raise ErroFonte(f"arquivo de viagens de {ano} não encontrado no Portal")
            caminho, base = baixado
            r, d = processar(caminho, ano, cadastro_ug)
            caminho.unlink()
            if not r and ano < ref.year:
                raise ErroFonte(f"nenhuma viagem do Ibama no arquivo de {ano}; recorte ou layout mudou")
            resumo += r
            destinos += d
            bases.append(base)
            anos_ok.add(ano)
            n = sum(x["viagens"] for x in r)
            obs.append(f"{ano}: {n} viagens (base {base or 'sem data'})")
            print(f"  {ano}: {n} viagens; base {base}", flush=True)

    ant_r = [l for l in ler_csv(dir_dados / ARQ_RESUMO) if l.get("ano") and int(l["ano"]) not in anos_ok]
    ant_d = [l for l in ler_csv(dir_dados / ARQ_DESTINOS) if l.get("ano") and int(l["ano"]) not in anos_ok]
    sem_uf = sum(x["viagens"] for x in resumo if not x["uf_unidade"] and x["codigo_ug"]
                 and not str(x["codigo_ug"]).startswith("-"))
    if sem_uf:
        obs.append(f"aviso: {sem_uf} viagens sem UF da unidade (UG fora do cadastro do Ibama)")
    referencia = max((b for b in bases if b), default=ref.isoformat())
    chave = lambda l: tuple(str(l.get(c, "")) for c in ("ano", "mes", "codigo_ug"))
    return [
        Saida(ARQ_RESUMO, sorted(ant_r + resumo, key=chave), COLUNAS_RESUMO, minimo_linhas=100,
              referencia=referencia, observacao="; ".join(obs)),
        Saida(ARQ_DESTINOS, sorted(ant_d + destinos, key=lambda l: (str(l["ano"]), str(l["uf"]), str(l["cidade"]))),
              COLUNAS_DESTINOS, minimo_linhas=50, referencia=referencia),
    ]
