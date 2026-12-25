"""Força de trabalho e folha do Ibama, pelo download mensal de servidores do Portal da Transparência.

Recorte: órgão SIAPE 40701 (Ibama). Atenção: no SIAPE o Ibama é 40701, e não 20701 (código SIAFI);
por isso a API servidores/por-orgao com 20701 volta vazia. Entram quem tem exercício OU lotação no
Ibama (cedidos a outros órgãos aparecem em categoria própria).

LGPD: o arquivo traz nome, CPF parcial, matrícula e remuneração individual. Nada disso é publicado.
Só saem contagens e somas agregadas. A remuneração sai só por categoria e grupo de cargo, em nível
nacional (sem UF nem unidade), e nunca de menos de 5 pessoas pagas (proteger_folha): em 11/2026 havia grupos de uma
pessoa só, e a soma do grupo era o salário dela. Grupo de cargo pequeno se junta a outros da mesma categoria;
categoria pequena sai da folha e fica com a remuneração vazia na série, de modo que nenhum total publicado
permite chegar ao valor omitido por subtração. O nível da função (que tem valor tabelado) também não é publicado.

Tabelas (uma linha por mês de referência; meses anteriores ficam):
- pessoas/forca_trabalho.csv: pessoas por categoria, situação do vínculo, grupo de cargo, UF de
  exercício, tipo e nível de função, tempo no Ibama e tempo de serviço público.
- pessoas/por_unidade.csv: pessoas por unidade de exercício (UORG do SIAPE) e categoria.
- pessoas/folha.csv: remuneração por categoria e grupo de cargo.
- historico/pessoas_serie.csv: total por categoria e ingressos no Ibama no mês.
- atividade_fim/brigadistas.csv: brigadistas em campo por mês, unidade e mês de ingresso, desde 01/2013.
- atividade_fim/brigadistas_contratos.csv: contratos de brigadista por mês de início e UF.

Brigadistas: temporário lotado em unidade de brigada ou do Prevfogo (areas.e_brigada). Os contratos duram de 6 a 7
meses e muitos atravessam o ano (930 dos 2.583 iniciados em 2025 seguiam ativos em 01/2026): somar meses contaria
o mesmo contrato várias vezes. Como nenhum identificador é guardado, os contratos de um mês de início são o maior
número deles visto num mesmo retrato mensal (2025: 2.578 na soma das UFs, contra 2.583 na contagem exata pelos identificadores).

Cuidados com o arquivo do Portal:
- uma linha por vínculo: quem tem função aparece duas vezes (linha do cargo e linha da função);
  consolida por Id_SERVIDOR_PORTAL;
- mês ainda não publicado responde 403 (não 404); procura o mais recente para trás;
- CSV em cp1252 com bytes fora da tabela; valores "13974,74"; datas dd/mm/aaaa.
"""

from __future__ import annotations

import csv
import io
import tempfile
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from .areas import NAO_IDENTIFICADA, Areas, carregar_brigadas, e_brigada, municipio_da_brigada, norm, uf_do_nome
from .comum import ErroFonte, Saida, baixar_arquivo, hoje, ler_csv

URL = "https://portaldatransparencia.gov.br/download-de-dados/servidores/{mes}_Servidores_SIAPE"
ORGAO_SIAPE = "40701"
MESES_CARGA_INICIAL = 24
PROCURA_MESES = 4  # quantos meses para trás procurar o arquivo mais recente
INICIO_BRIGADAS = "201301"      # primeiro arquivo mensal do Portal
BRIGADAS_POR_EXECUCAO = 4       # meses antigos que faltam na série, recuperados por execução diária
FALHAS_SEGUIDAS = 3             # o Portal passou a recusar (HTTP 405): para e deixa o resto para a próxima execução

ARQ_FORCA = "pessoas/forca_trabalho.csv"
ARQ_UNIDADE = "pessoas/por_unidade.csv"
ARQ_FOLHA = "pessoas/folha.csv"
ARQ_SERIE = "historico/pessoas_serie.csv"
ARQ_BRIGADAS = "atividade_fim/brigadistas.csv"
ARQ_CONTRATOS_BRIGADA = "atividade_fim/brigadistas_contratos.csv"

ARQ_EFETIVOS = "historico/efetivos_junho.csv"   # um retrato por ano, para comparar anos nos indicadores
# só contagens nacionais; `com_local` e `com_tempo` dizem de quantos se conhece o local e o tempo de serviço
COLUNAS_EFETIVOS = ["ano", "efetivos", "cedidos", "nas_supes", "com_local", "mais_30_anos", "com_tempo"]
CEDIDO, MAIS_DE_30 = "Cedido a outro órgão", "7. mais de 30 anos"

COLUNAS_FORCA = ["mes", "categoria", "em_exercicio_no_ibama", "situacao_vinculo", "grupo_cargo", "uf_exercicio",
                 "uf_unidade", "area_sigla",
                 "tipo_funcao", "nivel_funcao", "faixa_tempo_ibama", "faixa_tempo_servico_publico", "pessoas"]
COLUNAS_UNIDADE = ["mes", "codigo_uorg", "uorg", "uf_exercicio", "uf_unidade", "area_sigla", "categoria", "pessoas"]
VALORES = {"remuneracao_basica_bruta": "REMUNERAÇÃO BÁSICA BRUTA (R$)",
           "gratificacao_natalina": "GRATIFICAÇÃO NATALINA (R$)", "ferias": "FÉRIAS (R$)",
           "outras_eventuais": "OUTRAS REMUNERAÇÕES EVENTUAIS (R$)", "abate_teto": "ABATE-TETO (R$)",
           "remuneracao_apos_deducoes": "REMUNERAÇÃO APÓS DEDUÇÕES OBRIGATÓRIAS (R$)",
           "verbas_indenizatorias": "TOTAL DE VERBAS INDENIZATÓRIAS (R$)(*)"}
COLUNAS_FOLHA = ["mes", "categoria", "grupo_cargo", "pessoas", "pessoas_com_pagamento"] + list(VALORES)
COLUNAS_SERIE = ["mes", "categoria", "pessoas", "ingressos_no_mes", "remuneracao_basica_bruta"]
COLUNAS_BRIGADAS = ["mes_ref", "uf", "unidade", "mes_ingresso", "brigadistas", "brigada"]
COLUNAS_CONTRATOS_BRIGADA = ["mes_ingresso", "uf", "contratos"]
BRIGADISTA = "Temporário: brigadista"
MINIMO_FOLHA = 5                # nenhuma remuneração somada de menos pessoas do que isso
CARGOS_REUNIDOS = "Cargos reunidos (grupos pequenos)"
FAIXAS_ANOS = ((5, "1. até 5 anos"), (10, "2. 6 a 10 anos"), (15, "3. 11 a 15 anos"), (20, "4. 16 a 20 anos"),
               (25, "5. 21 a 25 anos"), (30, "6. 26 a 30 anos"))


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


def faixa_anos(inicio: date | None, ref: date) -> str:
    if not inicio:
        return "Sem informação"
    anos = (ref - inicio).days / 365.25
    for limite, rotulo in FAIXAS_ANOS:
        if anos <= limite:
            return rotulo
    return MAIS_DE_30


def grupo_cargo(cargo: str) -> str:
    c = (cargo or "").strip().upper()
    if not c or c in {"INVÁLIDO", "INVALIDO", "SEM INFORMAÇÃO", "SEM INFORMACAO", "-1"}:
        return "Sem cargo efetivo"
    for chave, grupo in (("ANALISTA AMBIENTAL", "Analista ambiental"), ("TECNICO AMBIENTAL", "Técnico ambiental"),
                         ("ANALISTA ADMINISTRATIVO", "Analista administrativo"),
                         ("TECNICO ADMINISTRATIVO", "Técnico administrativo"),
                         ("PROCURADOR", "Procurador federal"), ("AUXILIAR", "Auxiliar administrativo"),
                         ("AGENTE ADMINISTRATIVO", "Agente administrativo")):
        if chave in c:
            return grupo
    return "Outros cargos"


def categoria(p: dict) -> str:
    """Classificação da força de trabalho a partir do vínculo principal."""
    lot, exe = p["org_lotacao"] == ORGAO_SIAPE, p["org_exercicio"] == ORGAO_SIAPE
    regime, sit = p["regime"].upper(), p["situacao"].upper()
    if lot and not exe:
        return "Cedido a outro órgão"
    if exe and not lot:
        return "Requisitado ou em exercício vindo de outro órgão"
    if "TEMPORARIO" in regime or "TEMPORARIO" in sit:
        return BRIGADISTA if e_brigada(p["uorg"]) else "Temporário: outros"
    if "COMIS" in sit and p["grupo_cargo"] == "Sem cargo efetivo":
        return "Comissionado sem vínculo"
    if "CONSOLIDACAO" in regime:
        return "Empregado (CLT)"
    if "ATIVO EM OUTRO" in sit or "CEDIDO" in sit:
        return "Cedido a outro órgão"
    if p["grupo_cargo"] == "Sem cargo efetivo":
        return "Outros vínculos"
    return "Efetivo"


def mes_anterior(mes: str, n: int = 1) -> str:
    a, m = int(mes[:4]), int(mes[4:])
    for _ in range(n):
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    return f"{a}{m:02d}"


def baixar(mes: str, pasta: Path) -> Path | None:
    destino = pasta / f"servidores_{mes}.zip"
    if baixar_arquivo(URL.format(mes=mes), destino) is None:
        return None
    if not zipfile.is_zipfile(destino):
        raise ErroFonte(f"download de servidores {mes} não é um zip")
    return destino


def _ler(z: zipfile.ZipFile, sufixo: str):
    nomes = [n for n in z.namelist() if n.endswith(sufixo)]
    if not nomes:
        raise ErroFonte(f"arquivo *{sufixo} ausente no zip de servidores (layout mudou?)")
    leitor = csv.reader(io.TextIOWrapper(z.open(nomes[0]), encoding="cp1252", errors="replace", newline=""),
                        delimiter=";")
    cab = [c.strip() for c in next(leitor)]
    return {c: i for i, c in enumerate(cab)}, leitor


def _idx(cab: dict, nome: str) -> int:
    if nome not in cab:
        raise ErroFonte(f"coluna {nome} ausente no arquivo de servidores (layout mudou?)")
    return cab[nome]


def ler_pessoas(caminho: Path, com_remuneracao: bool = True) -> list[dict]:
    """Uma entrada por pessoa do Ibama no arquivo do mês, já com a categoria."""
    with zipfile.ZipFile(caminho) as z:
        cab, leitor = _ler(z, "_Cadastro.csv")
        c = {n: _idx(cab, n) for n in ("Id_SERVIDOR_PORTAL", "DESCRICAO_CARGO", "SIGLA_FUNCAO", "NIVEL_FUNCAO",
                                       "COD_UORG_EXERCICIO", "UORG_EXERCICIO", "COD_ORG_LOTACAO",
                                       "COD_ORG_EXERCICIO", "TIPO_VINCULO", "SITUACAO_VINCULO",
                                       "REGIME_JURIDICO", "DATA_INGRESSO_ORGAO",
                                       "DATA_DIPLOMA_INGRESSO_SERVICOPUBLICO", "UF_EXERCICIO")}
        ultimo = max(c.values())
        vinculos = defaultdict(list)
        for l in leitor:
            if len(l) <= ultimo:
                continue
            if l[c["COD_ORG_EXERCICIO"]].strip() != ORGAO_SIAPE and l[c["COD_ORG_LOTACAO"]].strip() != ORGAO_SIAPE:
                continue
            vinculos[l[c["Id_SERVIDOR_PORTAL"]].strip()].append({k: l[i].strip() for k, i in c.items()})

        remun = defaultdict(lambda: defaultdict(float))
        if com_remuneracao:
            cab, leitor = _ler(z, "_Remuneracao.csv")
            i_id = _idx(cab, "Id_SERVIDOR_PORTAL")
            iv = {k: _idx(cab, n) for k, n in VALORES.items()}
            for l in leitor:
                if len(l) > max(iv.values()) and l[i_id].strip() in vinculos:
                    for k, i in iv.items():
                        remun[l[i_id].strip()][k] += numero(l[i])

    pessoas = []
    for idp, vs in vinculos.items():
        principal = next((v for v in vs if v["TIPO_VINCULO"].lower() != "função"), vs[0])
        funcao = next((v for v in vs if v["SIGLA_FUNCAO"] not in ("", "-1")), None)
        uf = next((v["UF_EXERCICIO"] for v in vs if v["UF_EXERCICIO"] not in ("", "-1")), "")
        p = {"org_lotacao": principal["COD_ORG_LOTACAO"], "org_exercicio": principal["COD_ORG_EXERCICIO"],
             "regime": principal["REGIME_JURIDICO"], "situacao": principal["SITUACAO_VINCULO"],
             "uorg": principal["UORG_EXERCICIO"], "codigo_uorg": principal["COD_UORG_EXERCICIO"],
             "grupo_cargo": grupo_cargo(principal["DESCRICAO_CARGO"]), "uf": uf,
             "tipo_funcao": funcao["SIGLA_FUNCAO"] if funcao else "Sem função",
             "nivel_funcao": funcao["NIVEL_FUNCAO"] if funcao else "",
             "ingresso": data_br(principal["DATA_INGRESSO_ORGAO"]),
             "servico_publico": data_br(principal["DATA_DIPLOMA_INGRESSO_SERVICOPUBLICO"]),
             "remun": remun.get(idp)}
        if principal["TIPO_VINCULO"].lower() == "função" and p["grupo_cargo"] == "Sem cargo efetivo":
            p["categoria"] = "Comissionado sem vínculo" if p["org_exercicio"] == ORGAO_SIAPE else "Cedido a outro órgão"
        else:
            p["categoria"] = categoria(p)
        pessoas.append(p)
    return pessoas


def uf_unidade(uorg: str, uf_exercicio: str, brigadas: dict[str, tuple[str, str]]) -> str:
    """UF da unidade pelo nome ("BRIGADA PORTO VELHO-RO" vem com UF de exercício DF no SIAPE). Brigada sem UF no
    nome: config/brigada_uf.csv; se nem assim, fica vazia (a UF de exercício das brigadas costuma ser a sede)."""
    if e_brigada(uorg):
        return brigadas.get(norm(uorg), ("", ""))[0] or uf_do_nome(uorg)
    return uf_do_nome(uorg) or uf_exercicio


def linhas_brigadas(pessoas: list[dict], mes: str) -> list[dict]:
    """Brigadistas do mês por unidade e mês de ingresso (a UF entra depois, em completar_brigadas)."""
    n = defaultdict(int)
    for p in pessoas:
        if p["categoria"] == BRIGADISTA:
            n[(p["uorg"], f"{p['ingresso']:%Y-%m}" if p["ingresso"] else "")] += 1
    if not n:   # entressafra (03 e 04/2017): o zero fica registrado, senão o mês pareceria não baixado
        n[("", "")] = 0
    return [{"mes_ref": f"{mes[:4]}-{mes[4:]}", "uf": "", "unidade": u, "mes_ingresso": i, "brigadistas": q}
            for (u, i), q in n.items()]


def completar_brigadas(linhas: list[dict]) -> list[dict]:
    """UF e nome curto da brigada de todas as linhas, inclusive as já publicadas: uma correção em config/brigada_uf.csv vale para a série
    inteira sem baixar de novo os arquivos."""
    brigadas = carregar_brigadas()
    for l in linhas:
        l["uf"] = uf_unidade(l["unidade"], "", brigadas)
        municipio = brigadas.get(norm(l["unidade"]), ("", ""))[1] or municipio_da_brigada(l["unidade"])
        l["brigada"] = f"{municipio} ({l['uf']})" if l["uf"] else municipio
    return sorted(linhas, key=lambda l: (l["mes_ref"], l["unidade"], l["mes_ingresso"]))


def contratos_brigada(linhas: list[dict]) -> list[dict]:
    """Contratos por mês de início e UF: o maior número visto num mesmo retrato mensal."""
    retratos = defaultdict(int)
    for l in linhas:
        if l["mes_ingresso"] >= f"{INICIO_BRIGADAS[:4]}-{INICIO_BRIGADAS[4:]}":
            retratos[(l["mes_ingresso"], l["uf"], l["mes_ref"])] += int(l["brigadistas"])
    maior = defaultdict(int)
    for (ingresso, uf, _), q in retratos.items():
        maior[(ingresso, uf)] = max(maior[(ingresso, uf)], q)
    return [{"mes_ingresso": i, "uf": u, "contratos": q} for (i, u), q in sorted(maior.items())]


def brigadas_do_mes(mes: str) -> tuple[str, list[dict] | None, str]:
    """Só os brigadistas de um mês antigo: (mês, linhas ou None, erro)."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            caminho = baixar(mes, Path(tmp))
            if not caminho:
                return mes, None, "não publicado"
            pessoas = ler_pessoas(caminho, com_remuneracao=False)
        except (ErroFonte, zipfile.BadZipFile) as e:
            return mes, None, str(e)
    if len(pessoas) < 1000:
        return mes, None, f"só {len(pessoas)} pessoas do Ibama; recorte ou layout mudou"
    return mes, linhas_brigadas(pessoas, mes), ""


def meses_de_brigada_ausentes(publicados: set[str], ultimo: str) -> list[str]:
    """Meses da série que faltam, do mais recente ao mais antigo."""
    saida, mes = [], ultimo
    while mes >= INICIO_BRIGADAS:
        if f"{mes[:4]}-{mes[4:]}" not in publicados:
            saida.append(mes)
        mes = mes_anterior(mes)
    return saida


def local_da_unidade(uorg: str, area: str) -> str:
    """"Supes", "Nacional" ou "" (não dá para saber). A área resolve quase tudo; nos anos antigos sobram nomes abreviados,
    e deles só se aproveita o que é inequívoco. "SUPERINTENDENCIA DE APUR. DE INFR. AMBIE" (2022) é nacional."""
    n = norm(uorg)
    if area.startswith("Supes-") or (n.startswith("SUPERIN") and " IBAMA " in n) or n.startswith("UNIDADE TEC"):
        return "Supes"
    if area not in ("", NAO_IDENTIFICADA) or n.startswith(("COORD", "CENTRO", "DIRET", "GABINETE", "SUPERINTENDENCIA DE APUR")):
        return "Nacional"
    return ""


def retrato_efetivos(vinculos) -> dict[str, int]:
    """Uma linha de ARQ_EFETIVOS, a partir de (categoria, local ou None, faixa de tempo ou None, pessoas); None = não se sabe
    nesta tabela, e a contagem vem da outra."""
    r = dict.fromkeys(COLUNAS_EFETIVOS[1:], 0)
    for categoria_, local, faixa, n in vinculos:
        if faixa is not None:
            r["cedidos"] += n * (categoria_ == CEDIDO)
            r["efetivos"] += n * (categoria_ == "Efetivo")
            r["mais_30_anos"] += n * (categoria_ == "Efetivo" and faixa == MAIS_DE_30)
            r["com_tempo"] += n * (categoria_ == "Efetivo" and faixa != "Sem informação")
        if local is not None and categoria_ == "Efetivo":
            r["nas_supes"] += n * (local == "Supes")
            r["com_local"] += n * (local != "")
    return r


def efetivos_do_mes(mes: str, areas: Areas) -> tuple[dict[str, int] | None, str]:
    """Retrato dos efetivos num mês antigo, com a mesma classificação da série mensal: (retrato ou None, erro)."""
    ref = date(int(mes[:4]), int(mes[4:]), 1)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            caminho = baixar(mes, Path(tmp))
            if not caminho:
                return None, "não publicado"
            pessoas = ler_pessoas(caminho, com_remuneracao=False)
        except (ErroFonte, zipfile.BadZipFile) as e:
            return None, str(e)
    if len(pessoas) < 1000:
        return None, f"só {len(pessoas)} pessoas do Ibama; recorte ou layout mudou"
    return retrato_efetivos((p["categoria"], local_da_unidade(p["uorg"], areas.de_uorg(p["uorg"])[0]),
                             faixa_anos(p["servico_publico"], ref), 1) for p in pessoas), ""


def completar_efetivos(publicados: list[dict], forca: list[dict], unidades: list[dict], ultimo: str,
                       areas: Areas | None) -> tuple[list[dict], list[str]]:
    """Retrato de junho de cada ano desde 2013: os da série mensal valem; os que faltam são baixados, um por vez."""
    anos = {int(l["ano"]): {c: int(l[c]) for c in COLUNAS_EFETIVOS[1:] if l.get(c)} for l in publicados}
    de_junho = defaultdict(list)
    for linhas, chave in ((forca, lambda l: (None, l["faixa_tempo_servico_publico"])),
                          (unidades, lambda l: (local_da_unidade(l["uorg"], l["area_sigla"]), None))):
        for l in linhas:
            if str(l["mes"]).endswith("06"):
                de_junho[int(str(l["mes"])[:4])].append((l["categoria"], *chave(l), int(l["pessoas"])))
    anos.update({a: retrato_efetivos(g) for a, g in de_junho.items()})
    faltam = [a for a in range(int(ultimo[:4]), int(INICIO_BRIGADAS[:4]) - 1, -1)
              if len(anos.get(a, {})) < len(COLUNAS_EFETIVOS) - 1 and f"{a}06" <= ultimo]
    avisos = []
    for ano in faltam if areas else []:
        r, erro = efetivos_do_mes(f"{ano}06", areas)
        if r is None:   # o Portal recusa em sequência depois de muitos pedidos: o resto fica para a próxima execução
            avisos.append(f"aviso: efetivos de 06/{ano} não lidos ({erro})")
            break
        anos[ano] = r
        print(f"  efetivos 06/{ano}: {r}", flush=True)
    return [{"ano": a, **dict.fromkeys(COLUNAS_EFETIVOS[1:], ""), **r} for a, r in sorted(anos.items())], avisos


def processar(caminho: Path, mes: str, areas: Areas | None = None) -> tuple[list, list, list, dict]:
    ref = date(int(mes[:4]), int(mes[4:]), 1)
    pessoas = ler_pessoas(caminho)
    brigadas = carregar_brigadas()

    forca, unidade, folha, serie = defaultdict(int), defaultdict(int), {}, {}
    sem_area = 0
    for p in pessoas:
        exe = "Sim" if p["org_exercicio"] == ORGAO_SIAPE else "Não"
        uf_unid = uf_unidade(p["uorg"], p["uf"], brigadas)
        area = areas.de_uorg(p["uorg"])[0] if areas else ""
        sem_area += area == NAO_IDENTIFICADA
        forca[(mes, p["categoria"], exe, p["situacao"], p["grupo_cargo"], p["uf"], uf_unid, area, p["tipo_funcao"],
               p["nivel_funcao"], faixa_anos(p["ingresso"], ref), faixa_anos(p["servico_publico"], ref))] += 1
        unidade[(mes, p["codigo_uorg"], p["uorg"], p["uf"], uf_unid, area, p["categoria"])] += 1
        f = folha.setdefault((mes, p["categoria"], p["grupo_cargo"]),
                             {"pessoas": 0, "pessoas_com_pagamento": 0, **{k: 0.0 for k in VALORES}})
        f["pessoas"] += 1
        if p["remun"]:
            f["pessoas_com_pagamento"] += 1
            for k in VALORES:
                f[k] += p["remun"][k]
        s = serie.setdefault(p["categoria"], {"pessoas": 0, "ingressos_no_mes": 0, "remuneracao_basica_bruta": 0.0})
        s["pessoas"] += 1
        s["ingressos_no_mes"] += int(bool(p["ingresso"]) and p["ingresso"].year == ref.year
                                     and p["ingresso"].month == ref.month)
        s["remuneracao_basica_bruta"] += (p["remun"] or {}).get("remuneracao_basica_bruta", 0.0)

    l_forca = [dict(zip(COLUNAS_FORCA, k + (n,))) for k, n in forca.items()]
    l_unid = [dict(zip(COLUNAS_UNIDADE, k + (n,))) for k, n in unidade.items()]
    l_folha = [dict(zip(COLUNAS_FOLHA[:3], k)) | {a: (round(b, 2) if isinstance(b, float) else b) for a, b in v.items()}
               for k, v in folha.items()]
    l_serie = [{"mes": mes, "categoria": k, **{a: (round(b, 2) if isinstance(b, float) else b) for a, b in v.items()}}
               for k, v in serie.items()]
    return l_forca, l_unid, l_folha, {"serie": l_serie, "pessoas": len(pessoas), "sem_area": sem_area,
                                     "brigadas": linhas_brigadas(pessoas, mes)}


def _quantos(linha: dict) -> int:
    """Pessoas por trás do valor: só as que receberam no mês."""
    return min(int(linha["pessoas"]), int(linha["pessoas_com_pagamento"]))


def _somar(linhas: list[dict]) -> dict:
    soma = {"mes": linhas[0]["mes"], "categoria": linhas[0]["categoria"], "grupo_cargo": CARGOS_REUNIDOS}
    for k in ("pessoas", "pessoas_com_pagamento"):
        soma[k] = sum(int(l[k]) for l in linhas)
    for k in VALORES:
        soma[k] = round(sum(float(l[k] or 0) for l in linhas), 2)
    return soma


def proteger_folha(folha: list[dict], serie: list[dict]) -> tuple[list[dict], list[dict]]:
    """Folha e série sem remuneração de menos de MINIMO_FOLHA pessoas. Trabalha sobre as linhas já agregadas, para
    valer também nos meses publicados antes da regra; aplicar de novo não muda nada."""
    grupos = defaultdict(list)
    for l in folha:
        grupos[(str(l["mes"]), l["categoria"])].append(l)
    saida, publicadas = [], set()
    for chave, linhas in grupos.items():
        linhas = sorted(linhas, key=_quantos)
        reunidos = [l for l in linhas if _quantos(l) < MINIMO_FOLHA]
        restantes = linhas[len(reunidos):]
        while reunidos and restantes and sum(map(_quantos, reunidos)) < MINIMO_FOLHA:
            reunidos.append(restantes.pop(0))   # reúne também o menor grupo seguinte: senão o total da categoria o revelaria
        if reunidos and sum(map(_quantos, reunidos)) < MINIMO_FOLHA:
            continue                            # a categoria inteira é pequena: fora da folha
        saida += restantes + ([_somar(reunidos)] if reunidos else [])
        publicadas.add(chave)
    serie = [l if (str(l["mes"]), l["categoria"]) in publicadas else l | {"remuneracao_basica_bruta": ""} for l in serie]
    return sorted(saida, key=lambda l: (str(l["mes"]), l["categoria"], l["grupo_cargo"])), serie


def sem_nivel_da_funcao(linhas: list[dict]) -> list[dict]:
    """Soma as linhas que só diferiam pelo nível da função. A coluna fica, vazia: o relatório publicado ainda a lê."""
    n = defaultdict(int)
    for l in linhas:
        n[tuple("" if c == "nivel_funcao" else str(l[c]) for c in COLUNAS_FORCA[:-1])] += int(l["pessoas"])
    return [dict(zip(COLUNAS_FORCA, k + (q,))) for k, q in n.items()]


def coletar(contexto: dict) -> list[Saida]:
    dir_dados = Path(contexto["dir_dados"])
    ref = hoje()
    atual = f"{ref.year}{ref.month:02d}"
    carga = contexto.get("carga_inicial", False)
    novos = {"forca": [], "unidade": [], "folha": [], "serie": [], "brigadas": []}
    meses_ok, obs = [], []
    siorg = ler_csv(dir_dados / "siorg/unidades.csv")
    areas = Areas(siorg) if siorg else None
    if not areas:
        obs.append("aviso: siorg/unidades.csv ausente; pessoas sem área")
    with tempfile.TemporaryDirectory() as tmp:
        # o mais recente publicado
        mais_recente = None
        for n in range(PROCURA_MESES + 1):
            mes = mes_anterior(atual, n)
            caminho = baixar(mes, Path(tmp))
            if caminho:
                mais_recente = (mes, caminho)
                break
        if not mais_recente:
            raise ErroFonte(f"nenhum arquivo de servidores publicado nos últimos {PROCURA_MESES} meses")
        fila = [mais_recente]
        if carga:
            fila += [(mes_anterior(mais_recente[0], n), None) for n in range(1, MESES_CARGA_INICIAL)]
        for mes, caminho in fila:
            try:
                caminho = caminho or baixar(mes, Path(tmp))
            except ErroFonte as e:  # mês antigo da carga inicial: avisa e segue com os outros
                obs.append(f"aviso: {mes} não baixou ({e})")
                continue
            if not caminho:
                obs.append(f"aviso: arquivo de {mes} não encontrado")
                continue
            f, u, fo, extra = processar(caminho, mes, areas)
            caminho.unlink()
            if extra["pessoas"] < 1000:
                raise ErroFonte(f"só {extra['pessoas']} pessoas do Ibama em {mes}; recorte ou layout mudou")
            novos["forca"] += f
            novos["unidade"] += u
            novos["folha"] += fo
            novos["serie"] += extra["serie"]
            novos["brigadas"] += extra["brigadas"]
            if not meses_ok and areas:  # cobertura do casamento de áreas no mês mais recente
                obs.append(f"área não identificada para {extra['sem_area']} de {extra['pessoas']} pessoas "
                           f"({extra['sem_area'] / extra['pessoas']:.1%})")
            meses_ok.append(mes)
            print(f"  {mes}: {extra['pessoas']} pessoas", flush=True)

    # série de brigadistas desde 2013: só os meses que faltam, todos na carga inicial e alguns por dia no resto. Um
    # download por vez: com três ao mesmo tempo, o Portal passou a responder 405 a tudo (24/12/2026)
    lidos = {f"{m[:4]}-{m[4:]}" for m in meses_ok}
    brigadas = [l for l in ler_csv(dir_dados / ARQ_BRIGADAS) if l["mes_ref"] not in lidos] + novos["brigadas"]
    faltam = meses_de_brigada_ausentes({l["mes_ref"] for l in brigadas}, meses_ok[0])
    falhas, seguidas = [], 0
    for mes in faltam if carga else faltam[:BRIGADAS_POR_EXECUCAO]:
        mes, linhas, erro = brigadas_do_mes(mes)
        if linhas is None:
            falhas.append(f"{mes} ({erro})")
            seguidas += 1
            if seguidas == FALHAS_SEGUIDAS:
                break
            continue
        seguidas = 0
        brigadas += linhas
        print(f"  brigadistas {mes}: {sum(l['brigadistas'] for l in linhas)}", flush=True)
    brigadas = completar_brigadas(brigadas)
    faltam = meses_de_brigada_ausentes({l["mes_ref"] for l in brigadas}, meses_ok[0])
    if faltam:
        obs.append(f"aviso: série de brigadistas sem {len(faltam)} mês(es), ex.: {', '.join(faltam[:6])}")
    if falhas:
        obs.append("aviso: brigadistas não lidos em " + "; ".join(falhas[:6]))
    sem_uf = sum(int(l["brigadistas"]) for l in brigadas if not l["uf"])
    if sem_uf:
        total = sum(int(l["brigadistas"]) for l in brigadas)
        obs.append(f"brigadistas em unidade sem UF identificada: {sem_uf / total:.1%} da série")
    obs.insert(0, f"meses processados: {', '.join(meses_ok)}")

    def juntar(arq, linhas):
        mantidas = [l for l in ler_csv(dir_dados / arq) if l.get("mes") not in meses_ok]
        return sorted(mantidas + linhas, key=lambda l: tuple(str(v) for v in l.values()))

    efetivos, avisos = completar_efetivos(ler_csv(dir_dados / ARQ_EFETIVOS), juntar(ARQ_FORCA, novos["forca"]),
                                          juntar(ARQ_UNIDADE, novos["unidade"]), meses_ok[0], areas)
    obs += avisos

    referencia = f"{meses_ok[0][:4]}-{meses_ok[0][4:]}"
    folha, serie = proteger_folha(juntar(ARQ_FOLHA, novos["folha"]), juntar(ARQ_SERIE, novos["serie"]))
    return [
        Saida(ARQ_FORCA, sem_nivel_da_funcao(juntar(ARQ_FORCA, novos["forca"])), COLUNAS_FORCA, minimo_linhas=100,
              referencia=referencia, observacao="; ".join(obs)),
        Saida(ARQ_UNIDADE, juntar(ARQ_UNIDADE, novos["unidade"]), COLUNAS_UNIDADE, minimo_linhas=100,
              referencia=referencia),
        # tolerância menor: recusar a folha por ter menos linhas manteria no ar os grupos pequenos que a proteção reuniu
        Saida(ARQ_FOLHA, folha, COLUNAS_FOLHA, minimo_linhas=5, tolerancia_queda=0.4, referencia=referencia),
        Saida(ARQ_SERIE, serie, COLUNAS_SERIE, minimo_linhas=3,
              tolerancia_queda=0.9, referencia=referencia),   # um mês refeito pode perder uma categoria
        Saida(ARQ_BRIGADAS, brigadas, COLUNAS_BRIGADAS, minimo_linhas=20, referencia=referencia),
        Saida(ARQ_CONTRATOS_BRIGADA, contratos_brigada(brigadas), COLUNAS_CONTRATOS_BRIGADA, minimo_linhas=5,
              referencia=referencia),
        Saida(ARQ_EFETIVOS, efetivos, COLUNAS_EFETIVOS, minimo_linhas=1, referencia=referencia),
    ]
