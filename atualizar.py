"""Orquestrador da coleta diária do Painel Gerencial do Ibama.

Uso:
    python atualizar.py                         # todas as fontes, modo incremental
    python atualizar.py --fontes contratos pca  # só algumas
    python atualizar.py --carga-inicial         # recoleta o histórico completo
    python atualizar.py --pendentes             # só as fontes ainda sem coleta boa hoje (agendamentos)

Cada fonte roda isolada: a falha de uma não derruba as outras. Toda tabela passa pela validação
antes de substituir a versão publicada em dados/. O resultado de cada fonte vai para
dados/_status.csv (alimenta a "saúde das fontes" no painel) e o resumo para dados/_meta.json.

Código de saída: 0 se todas as fontes atualizaram; 1 se alguma ficou desatualizada ou deu erro; 2 se a conferência entre
tabelas (conferencia.py) achou erro ainda não avisado hoje: tentar de novo não resolve, e o workflow avisa na hora
(o workflow publica o que deu certo e depois falha, para o GitHub avisar por e-mail).
Sem IA: só requisições, transformações e regras fixas.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import traceback
from pathlib import Path

from coletores import (autos, cadastro, contratos, deter, embargos, focos, lai, licitacoes, orcamento, orcamento_mensal,
                       pca, pessoas, prodes, receitas, sinaflor, siorg, viagens)
from coletores.comum import agora_iso, gravar_csv, ler_csv
from conferencia import conferir
from indicadores import calcular
from validacao import validar

FONTES = {
    "cadastro": cadastro.coletar,
    "contratos": contratos.coletar,
    "licitacoes": licitacoes.coletar,
    "pca": pca.coletar,
    "orcamento": orcamento.coletar,
    "orcamento_mensal": orcamento_mensal.coletar,
    "receitas": receitas.coletar,
    "siorg": siorg.coletar,
    "viagens": viagens.coletar,
    "pessoas": pessoas.coletar,
    "lai": lai.coletar,
    "sinaflor": sinaflor.coletar,
    "focos": focos.coletar,
    "deter": deter.coletar,
    "prodes": prodes.coletar,
    "autos": autos.coletar,
    "embargos": embargos.coletar,
}
INDICADORES = "indicadores"   # não é fonte: é calculado com as tabelas das outras, ao fim de toda coleta
COLUNAS_STATUS = ["fonte", "situacao", "ultima_tentativa", "ultima_coleta_ok", "referencia", "tabelas",
                  "linhas", "segundos", "mensagem"]


def fontes_pendentes(fontes: list[str], status: dict[str, dict], hoje: str) -> list[str]:
    """Fontes sem coleta bem-sucedida em `hoje` (AAAA-MM-DD, horário de Brasília)."""
    return [f for f in fontes if (status.get(f, {}).get("ultima_coleta_ok") or "")[:10] != hoje]


def carregar_contexto(dir_dados: Path, carga_inicial: bool) -> dict:
    return {
        "dir_dados": str(dir_dados),
        "carga_inicial": carga_inicial,
        "uasgs": ler_csv(dir_dados / "cadastro/uasgs.csv"),
        "cnpjs": ler_csv(dir_dados / "cadastro/cnpjs_ibama.csv"),
        "orgaos": ler_csv(dir_dados / "cadastro/orgaos_siasg.csv"),
    }


def conferir_cobertura(nome: str, saidas: list, contexto: dict) -> list[str]:
    """Avisa quando uma linha aponta para unidade fora do cadastro do Ibama (Sede e Superintendências).

    Não descarta a linha: o recorte já é garantido na consulta (órgãos e CNPJs do Ibama). O aviso
    indica que o cadastro precisa ser revisto (ex.: Superintendência que migrou de órgão SIASG).
    """
    if nome in ("cadastro", INDICADORES):
        return []
    cadastro = {u["codigo_uasg"] for u in contexto.get("uasgs", [])}
    fora = {}
    for s in saidas:
        for l in s.linhas:
            cod = str(l.get("codigo_uasg") or l.get("codigo_ug") or "")
            if cod and not cod.startswith("-") and cod not in cadastro:  # "-11": UG sob sigilo na origem
                fora[cod] = fora.get(cod, 0) + 1
    if not fora:
        return []
    lista = ", ".join(f"{c} ({n})" for c, n in sorted(fora.items(), key=lambda x: -x[1])[:10])
    aviso = f"unidades fora do cadastro do Ibama: {lista}"
    print(f"  [{nome}] aviso: {aviso}", flush=True)
    return [aviso]


def rodar_fonte(nome: str, contexto: dict, dir_dados: Path, status_anterior: dict) -> dict:
    inicio = time.time()
    agora = agora_iso()
    base = {"fonte": nome, "ultima_tentativa": agora,
            "ultima_coleta_ok": status_anterior.get("ultima_coleta_ok", "")}
    try:
        funcao = calcular.coletar if nome == INDICADORES else FONTES[nome]
        saidas = funcao(contexto)
    except Exception as e:
        traceback.print_exc()
        return {**base, "situacao": "erro", "segundos": round(time.time() - inicio),
                "mensagem": f"{type(e).__name__}: {e}"[:500]}

    recusas, gravadas, linhas = [], [], 0
    avisos = conferir_cobertura(nome, saidas, contexto)
    for s in saidas:
        ok, motivo = validar(s, dir_dados)
        print(f"  [{nome}] {s.arquivo}: {'OK' if ok else 'RECUSADA'} ({motivo}) {s.observacao}", flush=True)
        if ok:
            gravar_csv(dir_dados / s.arquivo, s.linhas, s.colunas)
            gravadas.append(s.arquivo)
            linhas += len(s.linhas)
        else:
            recusas.append(f"{s.arquivo}: {motivo}")

    if nome == "cadastro":  # as outras fontes usam o cadastro recém-gravado (ou o anterior, se recusado)
        contexto.update(carregar_contexto(dir_dados, contexto["carga_inicial"]))

    situacao = "atualizado" if not recusas else "desatualizado"
    return {**base, "situacao": situacao,
            "ultima_coleta_ok": agora if not recusas else base["ultima_coleta_ok"],
            "referencia": max((s.referencia for s in saidas), default=""),
            "tabelas": len(gravadas), "linhas": linhas, "segundos": round(time.time() - inicio),
            "mensagem": "; ".join(recusas + avisos + sorted({s.observacao for s in saidas
                                                              if s.observacao and (nome == "cadastro" or "aviso" in s.observacao)}))[:500]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fontes", nargs="*", choices=list(FONTES), default=list(FONTES))
    ap.add_argument("--carga-inicial", action="store_true")
    ap.add_argument("--pendentes", action="store_true", help="só as fontes ainda sem coleta boa hoje")
    ap.add_argument("--dir-dados", default="dados")
    args = ap.parse_args()

    dir_dados = Path(args.dir_dados)
    dir_dados.mkdir(parents=True, exist_ok=True)
    status = {s["fonte"]: s for s in ler_csv(dir_dados / "_status.csv")}
    anterior = {f: dict(s) for f, s in status.items()}
    contexto = carregar_contexto(dir_dados, args.carga_inicial)

    ordem = [f for f in FONTES if f in args.fontes]
    if args.pendentes:
        ordem = fontes_pendentes(ordem, status, agora_iso()[:10])
        if not ordem and not fontes_pendentes([INDICADORES], status, agora_iso()[:10]):
            print("Todas as fontes já foram atualizadas hoje; nada a fazer.", flush=True)
            return 0
    if "cadastro" not in ordem and not contexto["cnpjs"] and set(ordem) & {"contratos", "licitacoes", "pca", "viagens",
                                                                                 "orcamento_mensal"}:
        ordem.insert(0, "cadastro")  # as outras fontes dependem dele

    for nome in ordem:
        print(f"== {nome}", flush=True)
        status[nome] = rodar_fonte(nome, contexto, dir_dados, status.get(nome, {}))
        print(f"   -> {status[nome]['situacao']} em {status[nome]['segundos']} s "
              f"{status[nome].get('mensagem', '')}", flush=True)

    # o que só aparece ao comparar tabelas; o achado fica na mensagem da fonte e, se for erro, a execução termina em falha
    for s in status.values():   # o achado de uma execução anterior pode já ter sido resolvido
        s["mensagem"] = re.sub(r"^(conferência, (erro|aviso): [^;]*; ?)+", "", s.get("mensagem") or "")
    achados, avisar = conferir(dir_dados, status), False
    for fonte, nivel, texto in achados:
        antes = anterior.get(fonte, {})   # um aviso por dia: a tentativa seguinte do mesmo dia não repete o e-mail
        ja_avisado = (texto in (antes.get("mensagem") or "")
                      and (antes.get("ultima_tentativa") or "")[:10] == agora_iso()[:10])
        avisar = avisar or (nivel == "erro" and not ja_avisado)
        print(f"CONFERÊNCIA, {nivel} [{fonte}]: {texto}", flush=True)
        if fonte in status:
            status[fonte]["mensagem"] = f"conferência, {nivel}: {texto}; {status[fonte].get('mensagem') or ''}"[:500]

    contexto["status"] = status
    print(f"== {INDICADORES}", flush=True)
    status[INDICADORES] = rodar_fonte(INDICADORES, contexto, dir_dados, status.get(INDICADORES, {}))
    print(f"   -> {status[INDICADORES]['situacao']} {status[INDICADORES].get('mensagem', '')}", flush=True)
    ordem.append(INDICADORES)

    gravar_csv(dir_dados / "_status.csv", [status[f] for f in (*FONTES, INDICADORES) if f in status], COLUNAS_STATUS)
    (dir_dados / "_meta.json").write_text(json.dumps({
        "gerado_em": agora_iso(),
        "carga_inicial": args.carga_inicial,
        "fontes_executadas": ordem,
        "status": {f: status[f]["situacao"] for f in ordem},
        "aviso": "Painel gerencial da Assessoria da Presidência do Ibama, a partir de dados públicos; "
                 "não substitui as fontes oficiais.",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    if avisar:
        return 2
    return 1 if any(status[f]["situacao"] != "atualizado" for f in ordem) else 0


if __name__ == "__main__":
    sys.exit(main())
