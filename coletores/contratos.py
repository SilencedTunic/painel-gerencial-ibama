"""Contratos vigentes do Ibama (Compras.gov.br, módulo contratos).

Recorte: só o Ibama (Sede e Superintendências). Todo contrato cuja vigência final é hoje ou depois,
qualquer que seja o ano de assinatura (pedido de Adriano, 22/12/2026). A consulta percorre todos os
órgãos SIASG do Ibama descobertos no cadastro (20701 e os das Superintendências que migraram).

Regras:
- contratos marcados como excluídos (contratoExcluido) são descartados;
- tipo "Empenho" (nota de empenho com força de contrato) é mantido, mas marcado em eh_empenho,
  para o painel separar dos contratos formais;
- fornecedor pessoa física: CPF mascarado e nome substituído (minimização de dados pessoais).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path

from .comum import (COMPRAS, ORGAO_SIASG, Saida, buscar_compras, data_iso, dividir_por_data, hoje, ler_csv,
                    mascarar_ni, nome_sem_cpf)

COLUNAS = [
    "id_contrato", "codigo_ug", "nome_ug", "uf", "numero_contrato", "tipo", "eh_empenho", "categoria",
    "subcategoria", "modalidade_compra", "numero_compra", "receita_despesa", "fornecedor_ni",
    "fornecedor_nome", "fornecedor_pf", "processo", "objeto", "vigencia_inicio", "vigencia_fim",
    "ano_assinatura", "dias_para_vencer", "faixa_vencimento", "valor_global", "numero_parcelas",
    "valor_parcela", "valor_acumulado", "numero_controle_pncp", "data_inclusao", "alerta_qualidade",
]
COLUNAS_HIST = ["mes_referencia", "categoria", "eh_empenho", "qtde_contratos", "valor_global"]
# série única (o Power Query não lista pasta): um retrato por mês, por UG, substituído ao longo do mês
ARQ_SERIE = "historico/contratos_serie.csv"
COLUNAS_SERIE = ["mes_referencia", "codigo_ug", "uf", "categoria", "eh_empenho", "qtde_contratos", "valor_global"]

# contratos por prazo indeterminado (água, energia, Imprensa Nacional) vêm com fim em 2070 ou 2099: o limite antigo,
# 2060, deixava 36 contratos vigentes fora do painel (25/12/2026)
VIGENCIA_MAXIMA = "2199-12-31"


def faixa_vencimento(dias: int) -> str:
    if dias <= 30:
        return "1. até 30 dias"
    if dias <= 60:
        return "2. 31 a 60 dias"
    if dias <= 90:
        return "3. 61 a 90 dias"
    if dias <= 180:
        return "4. 91 a 180 dias"
    if dias <= 365:
        return "5. 181 a 365 dias"
    return "6. mais de 1 ano"


def alertas(c: dict, inicio: str, fim: str, ref: date) -> str:
    """Sinaliza registros suspeitos sem alterar o dado de origem."""
    a = []
    vg, va = float(c.get("valorGlobal") or 0), float(c.get("valorAcumulado") or 0)
    if vg <= 0:
        a.append("valor global zerado")
    elif va > 5 * vg:
        a.append("valor acumulado maior que 5x o global")
    if fim and date.fromisoformat(fim).year > ref.year + 10:
        a.append("vigência termina em mais de 10 anos")
    if inicio and fim and inicio > fim:
        a.append("início depois do fim")
    if (c.get("codigoCategoria") or "").upper() == "ADEFINIR":
        a.append("categoria a definir")
    return "; ".join(a)


def transformar(c: dict, cadastro_ug: dict[str, dict], ref: date) -> dict | None:
    if c.get("contratoExcluido"):
        return None
    fim = data_iso(c.get("dataVigenciaFinal"))
    if not fim:
        return None
    dias = (date.fromisoformat(fim) - ref).days
    if dias < 0:
        return None
    ni, pf = mascarar_ni(c.get("niFornecedor"))
    ug = str(c.get("codigoUnidadeGestora") or "")
    inicio = data_iso(c.get("dataVigenciaInicial"))
    tipo = (c.get("nomeTipo") or "").strip()
    return {
        "id_contrato": f"{ug}-{c.get('numeroContrato') or ''}-{c.get('codigoTipo') or ''}",
        "codigo_ug": ug,
        "nome_ug": cadastro_ug.get(ug, {}).get("nome_uasg") or (c.get("nomeUnidadeGestora") or "").strip(),
        "uf": cadastro_ug.get(ug, {}).get("uf", ""),
        "numero_contrato": c.get("numeroContrato") or "",
        "tipo": tipo,
        "eh_empenho": tipo.lower() == "empenho",
        "categoria": (c.get("nomeCategoria") or "").strip(),
        "subcategoria": (c.get("nomeSubcategoria") or "").strip(),
        "modalidade_compra": (c.get("nomeModalidadeCompra") or "").strip(),
        "numero_compra": c.get("numeroCompra") or "",
        "receita_despesa": c.get("receitaDespesa") or "",
        "fornecedor_ni": ni,
        "fornecedor_nome": "Pessoa física" if pf else nome_sem_cpf(c.get("nomeRazaoSocialFornecedor")),
        "fornecedor_pf": pf,
        "processo": c.get("processo") or "",
        "objeto": " ".join((c.get("objeto") or "").split()),
        "vigencia_inicio": inicio,
        "vigencia_fim": fim,
        "ano_assinatura": inicio[:4],
        "dias_para_vencer": dias,
        "faixa_vencimento": faixa_vencimento(dias),
        "valor_global": c.get("valorGlobal"),
        "numero_parcelas": c.get("numeroParcelas"),
        "valor_parcela": c.get("valorParcela"),
        "valor_acumulado": c.get("valorAcumulado"),
        "numero_controle_pncp": c.get("numeroControlePncpContrato") or "",
        "data_inclusao": data_iso(c.get("dataHoraInclusao")),
        "alerta_qualidade": alertas(c, inicio, fim, ref),
    }


def agregar_mes(linhas: list[dict], ref: date) -> list[dict]:
    soma = defaultdict(lambda: [0, 0.0])
    for l in linhas:
        k = (l["categoria"], l["eh_empenho"])
        soma[k][0] += 1
        soma[k][1] += float(l["valor_global"] or 0)
    mes = ref.strftime("%Y-%m")
    return [{"mes_referencia": mes, "categoria": cat, "eh_empenho": emp, "qtde_contratos": q,
             "valor_global": round(v, 2)} for (cat, emp), (q, v) in sorted(soma.items())]


def serie_mensal(linhas: list[dict], ref: date, anteriores: list[dict]) -> list[dict]:
    """Acrescenta (ou substitui) o retrato do mês corrente na série de contratos vigentes."""
    mes = ref.strftime("%Y-%m")
    soma = defaultdict(lambda: [0, 0.0])
    for l in linhas:
        soma[(l["codigo_ug"], l["uf"], l["categoria"], l["eh_empenho"])][0] += 1
        soma[(l["codigo_ug"], l["uf"], l["categoria"], l["eh_empenho"])][1] += float(l["valor_global"] or 0)
    atuais = [{"mes_referencia": mes, "codigo_ug": ug, "uf": uf, "categoria": cat, "eh_empenho": emp,
               "qtde_contratos": q, "valor_global": round(v, 2)}
              for (ug, uf, cat, emp), (q, v) in sorted(soma.items())]
    return [l for l in anteriores if l.get("mes_referencia") != mes] + atuais


def coletar(contexto: dict) -> list[Saida]:
    ref = hoje()
    # nome e UF da UG vêm do cadastro de UASGs: nos contratos a API às vezes traz o nome de outra
    # unidade (ex.: nomeOrgao "SUPERINT RS" num contrato da UG de Santa Catarina)
    cadastro_ug = {u["codigo_uasg"]: u for u in contexto.get("uasgs", [])}
    # todos os órgãos SIASG do Ibama: Superintendências estão migrando para códigos próprios
    # (MT = 91343, RJ = 59457); o 20701 sempre entra
    orgaos = sorted({ORGAO_SIASG} | {int(o["codigo_orgao"]) for o in contexto.get("orgaos", [])
                                     if str(o.get("codigo_orgao", "")).isdigit()})
    brutos = []
    for orgao in orgaos:
        brutos += buscar_compras(f"{COMPRAS}/modulo-contratos/1.2_consultarContratos_FimVigencia",
                                 {"codigoOrgao": orgao, "dataVigenciaFinalMin": ref.isoformat(),
                                  "dataVigenciaFinalMax": VIGENCIA_MAXIMA},
                                 divisor=dividir_por_data("dataVigenciaFinalMin", "dataVigenciaFinalMax"))
    vistos, linhas = set(), []
    for c in brutos:
        t = transformar(c, cadastro_ug, ref)
        if t and t["id_contrato"] not in vistos:
            vistos.add(t["id_contrato"])
            linhas.append(t)
    linhas.sort(key=lambda x: (x["vigencia_fim"], x["codigo_ug"], x["numero_contrato"]))
    return [
        Saida("contratos/contratos_vigentes.csv", linhas, COLUNAS, minimo_linhas=100,
              referencia=ref.isoformat()),
        Saida(f"historico/contratos_vigentes_{ref.strftime('%Y%m')}.csv", agregar_mes(linhas, ref), COLUNAS_HIST,
              minimo_linhas=1, tolerancia_queda=None, referencia=ref.isoformat()),
        Saida(ARQ_SERIE, serie_mensal(linhas, ref, ler_csv(Path(contexto["dir_dados"]) / ARQ_SERIE)
                                      if contexto.get("dir_dados") else []),
              # o retrato do mês corrente é refeito todo dia e pode encolher quando um contrato vence (de 141 para 139
              # linhas em 25/12/2026); os meses fechados são mantidos por construção
              COLUNAS_SERIE, minimo_linhas=1, tolerancia_queda=0.7, referencia=ref.isoformat()),
    ]
