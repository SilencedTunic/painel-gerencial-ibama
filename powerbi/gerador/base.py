"""Constantes e utilitários comuns ao modelo e ao relatório."""

from __future__ import annotations

import os
import uuid

NOME = "PainelGerencialIbama"
# PAINEL_URL_DADOS só para teste local (ex.: http://localhost:8765/); o projeto versionado usa sempre o branch dados
URL = os.environ.get("PAINEL_URL_DADOS", "https://raw.githubusercontent.com/SilencedTunic/painel-gerencial-ibama/dados/")
NS = uuid.UUID("6f1b2c1e-9a55-4f3e-9d0b-1b6e1d0a2026")

# paleta de trabalho da skill ibama-visual-identity (references/design-tokens.json)
NAVY, VERDE, AGUA, AGUA_TEXTO, TERRA = "#16316F", "#1DA838", "#0093DD", "#0076B1", "#9E441D"
AMARELO, AZUL_ACO = "#FBB901", "#387DC0"
PRETO, CINZA_ESCURO, CINZA_CLARO, BRANCO = "#1F1A17", "#595959", "#D9D9D9", "#FFFFFF"
# neutros do desenho executivo: fundo da página, borda dos cartões e tons claros da série
FUNDO, BORDA, NAVY_CLARO = "#F4F6FA", "#E3E8F0", "#8EA0C8"
# famílias de páginas (decisão de Adriano, 23/12/2026): gestão em Navy, atividade-fim em Verde. A cor da família
# só entra em preenchimento (faixa, marcador, série de gráfico), nunca em texto: verde em texto pequeno não tem
# contraste (regra da skill); a família também vem escrita (rótulo do grupo e do cabeçalho), não só na cor
FAMILIAS = {"gestao": (NAVY, "GESTÃO"), "fim": (VERDE, "ATIVIDADE-FIM"), "indicadores": (AGUA, "INDICADORES")}
FONTE = "Segoe UI"  # Rawline não existe no Power BI Service: substituta humanista sem serifa

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
V_VISUAL, V_PAGE, V_REPORT = "2.7.0", "2.0.0", "3.0.0"


def tag(*partes) -> str:
    return str(uuid.uuid5(NS, "/".join(partes)))


def q(nome: str) -> str:
    """Nome TMDL e DAX: entre aspas simples se tiver espaço, acento ou símbolo."""
    return nome if nome.isidentifier() and nome.isascii() else "'" + nome.replace("'", "''") + "'"


def lit(v) -> dict:
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def cor(hexa: str) -> dict:
    return {"solid": {"color": lit(hexa)}}


def ref_medida(nome: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "Medidas"}}, "Property": nome}}


def cor_medida(nome: str) -> dict:
    """Cor vinda de uma medida (formatação condicional pelo valor do campo)."""
    return {"solid": {"color": {"expr": ref_medida(nome)}}}


def texto_medida(nome: str) -> dict:
    return {"expr": ref_medida(nome)}


def medida(nome: str, rotulo: str | None = None) -> dict:
    p = {"field": ref_medida(nome), "queryRef": f"Medidas.{nome}", "nativeQueryRef": nome}
    if rotulo:
        p["displayName"] = rotulo
    return p


def coluna(tabela: str, nome: str, rotulo: str | None = None) -> dict:
    p = {"field": {"Column": {"Expression": {"SourceRef": {"Entity": tabela}}, "Property": nome}},
         "queryRef": f"{tabela}.{nome}", "nativeQueryRef": nome}
    if rotulo:
        p["displayName"] = rotulo
    return p
