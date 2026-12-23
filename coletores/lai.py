"""Pedidos de acesso à informação (LAI) feitos ao Ibama, pelo download do Fala.BR (CGU).

Fonte: dadosabertos-download.cgu.gov.br/FalaBR/Arquivos_FalaBR/Pedidos_csv_AAAA.zip (sem chave). Um zip por ano de
registro do pedido, desde 2012, regerado todo dia pela CGU (o nome interno traz a data: AAAAMMDD_Pedidos_csv_AAAA.csv).
CSV em UTF-16 com BOM, separador ";", todo o Executivo federal; recorte: OrgaoDestinatario começando por "IBAMA".

Não são lidos o arquivo de solicitantes nem IdSolicitante; os campos de texto livre (DetalhamentoDecisao,
MotivoNegativaAcesso, que trazem trechos inteiros de respostas) não são publicados. Só categorias e contagens.

Tabela atividade_fim/lai_pedidos.csv: por mês do registro, situação, decisão, especificação da decisão, assunto,
origem, prorrogado, reencaminhado, faixa de tempo de resposta e "no prazo" (resposta até o prazo de atendimento):
pedidos e soma dos dias até a resposta (para o tempo médio). A coluna ano é a do arquivo (ano de registro na
CGU), que guia a recoleta; o mês vem da data de registro. LAI não tem UF nem área: o pedido vai ao órgão.
"""

from __future__ import annotations

import csv
import io
import re
import tempfile
import time
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from .areas import norm
from .comum import ErroFonte, Saida, baixar_arquivo, hoje, ler_csv

URL = "https://dadosabertos-download.cgu.gov.br/FalaBR/Arquivos_FalaBR/Pedidos_csv_{ano}.zip"
ANO_INICIAL = 2012
PAUSA_DOWNLOADS = 2.0
ARQ = "atividade_fim/lai_pedidos.csv"
SEM_INFORMACAO = "Sem informação"
# (dias até, rótulo): o número na frente ordena as faixas no painel
FAIXAS = [(10, "1. Até 10 dias"), (20, "2. 11 a 20 dias"), (30, "3. 21 a 30 dias"), (None, "4. Mais de 30 dias")]
SEM_RESPOSTA = "5. Sem resposta"
DIMENSOES = [("situacao", "Situacao"), ("decisao", "Decisao"), ("especificacao_decisao", "EspecificacaoDecisao"),
             ("assunto", "AssuntoPedido"), ("origem", "OrigemSolicitacao"), ("prorrogado", "FoiProrrogado"),
             ("reencaminhado", "FoiReencaminhado")]
COLUNAS = (["mes", "ano"] + [d for d, _ in DIMENSOES] + ["faixa_resposta", "no_prazo", "pedidos",
                                                         "dias_resposta"])


def eh_ibama(orgao: str) -> bool:
    return norm(orgao).startswith("IBAMA")


def data_br(texto: str) -> date | None:
    try:
        return datetime.strptime((texto or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def limpo(texto: str) -> str:
    t = (texto or "").replace("\x00", "").strip()
    return t or SEM_INFORMACAO


def faixa(dias: int | None) -> str:
    if dias is None:
        return SEM_RESPOSTA
    return next(r for lim, r in FAIXAS if lim is None or dias <= lim)


def classificar(d: dict) -> tuple[str, str, int | None]:
    """(faixa do tempo de resposta, no prazo Sim/Não/Sem resposta, dias até a resposta)."""
    registro, resposta, prazo = data_br(d.get("DataRegistro")), data_br(d.get("DataResposta")), \
        data_br(d.get("PrazoAtendimento"))
    if not registro or not resposta:
        return SEM_RESPOSTA, "Sem resposta", None
    dias = max((resposta - registro).days, 0)
    no_prazo = SEM_INFORMACAO if not prazo else ("Sim" if resposta <= prazo else "Não")
    return faixa(dias), no_prazo, dias


def referencia_do_nome(nome: str) -> str:
    m = re.match(r"(\d{4})(\d{2})(\d{2})_", Path(nome).name)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


def processar(caminho: Path, ano: int) -> tuple[list[dict], str]:
    with zipfile.ZipFile(caminho) as z:
        nomes = [n for n in z.namelist() if n.lower().endswith(".csv") and "solicitante" not in n.lower()]
        if not nomes:
            raise ErroFonte(f"zip de pedidos LAI {ano} sem CSV de pedidos (layout mudou?)")
        bruto = z.open(nomes[0])
        inicio = bruto.read(2)
        bruto.close()
        codificacao = "utf-16" if inicio in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        with io.TextIOWrapper(z.open(nomes[0]), encoding=codificacao, errors="replace", newline="") as f:
            leitor = csv.reader(f, delimiter=";")
            cab = [c.strip() for c in next(leitor)]
            faltam = {"OrgaoDestinatario", "DataRegistro", "DataResposta", "PrazoAtendimento"} - set(cab)
            faltam |= {c for _, c in DIMENSOES} - set(cab)
            if faltam:
                raise ErroFonte(f"pedidos LAI {ano}: colunas ausentes {sorted(faltam)}")
            soma: dict[tuple, list] = defaultdict(lambda: [0, 0])
            for linha in leitor:
                if len(linha) != len(cab):
                    continue
                d = dict(zip(cab, linha))
                if not eh_ibama(d["OrgaoDestinatario"]):
                    continue
                registro = data_br(d["DataRegistro"])
                mes = f"{registro.year}-{registro.month:02d}" if registro else f"{ano}-01"
                fx, prazo, dias = classificar(d)
                chave = (mes, str(ano),
                         *(limpo(d[c]) for _, c in DIMENSOES), fx, prazo)
                soma[chave][0] += 1
                soma[chave][1] += dias or 0
    linhas = []
    for chave, (n, dias) in soma.items():
        l = dict(zip(COLUNAS[:-2], chave))
        l["pedidos"], l["dias_resposta"] = n, dias
        linhas.append(l)
    return linhas, referencia_do_nome(nomes[0])


def anos_a_coletar(carga_inicial: bool, ref: date) -> list[int]:
    """Carga: desde 2012. Diário: o ano corrente e o anterior (resposta, recurso e situação mudam depois)."""
    if carga_inicial:
        return list(range(ANO_INICIAL, ref.year + 1))
    return [ref.year - 1, ref.year]


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    anos = anos_a_coletar(contexto.get("carga_inicial", False), ref)
    novas, ok, obs, refs = [], set(), [], []
    with tempfile.TemporaryDirectory() as tmp:
        for ano in anos:
            destino = Path(tmp) / f"lai_{ano}.zip"
            if baixar_arquivo(URL.format(ano=ano), destino) is None:
                if ano == ref.year and ref.month == 1:
                    obs.append(f"aviso: arquivo de pedidos LAI de {ano} ainda não publicado")
                    continue
                raise ErroFonte(f"arquivo de pedidos LAI de {ano} não encontrado no Fala.BR")
            if not zipfile.is_zipfile(destino):
                raise ErroFonte(f"download de pedidos LAI {ano} não é um zip (portal fora do ar ou página de erro)")
            linhas, data_arquivo = processar(destino, ano)
            destino.unlink()
            if not linhas and ano < ref.year:
                raise ErroFonte(f"nenhum pedido ao Ibama no arquivo de {ano}; recorte ou layout mudou")
            novas += linhas
            ok.add(str(ano))
            if data_arquivo:
                refs.append(data_arquivo)
            print(f"  {ano}: {sum(l['pedidos'] for l in linhas)} pedidos", flush=True)
            time.sleep(PAUSA_DOWNLOADS)
    if not ok:
        raise ErroFonte("nenhum ano de pedidos LAI foi coletado")
    # o arquivo é por ano de registro: as linhas de anos não baixados agora vêm da versão anterior
    anteriores = [l for l in ler_csv(dir_dados / ARQ) if l.get("ano") and l["ano"] not in ok]
    todas = anteriores + novas
    todas.sort(key=lambda l: tuple(str(l[c]) for c in COLUNAS[:-2]))
    obs.insert(0, f"anos coletados: {', '.join(sorted(ok))}")
    return [Saida(ARQ, todas, COLUNAS, minimo_linhas=100, referencia=min(refs) if refs else "",
                  observacao="; ".join(obs))]
