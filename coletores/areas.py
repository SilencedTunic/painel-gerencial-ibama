"""Área (unidade de 1º nível do Siorg: diretorias, Superintendências, Gabinete etc.) de UASGs e de unidades do SIAPE.

O painel filtra tudo por área. Cada fonte chega com uma identificação diferente da unidade, então a área é
deduzida, e por isso é aproximada fora das páginas de pessoas e estrutura (aviso na página "Sobre os dados"):

- UASG (contratos, licitações, PCA, execução, viagens): o código Siorg do cadastro de UASGs, quando cai numa
  unidade abaixo do 1º nível; senão, o tipo e a UF (Superintendência, gerência ou escritório no PA vira
  Supes-PA). Unidade central vira "Sede": as diretorias não têm UASG própria.
- Unidade do SIAPE (pessoas): o nome chega abreviado ("COORD. DE LIC. AMB. DE PROD. DE PETR E GA"). Regras,
  nesta ordem: correção manual (config/uorg_area.csv); brigada ou Prevfogo vira Dipro (o Prevfogo é da
  Dipro; a UF da brigada mostra onde ela atua); UF no fim do nome ou "SUP. DO IBAMA NO <estado>" vira a
  Superintendência; nome igual ao do Siorg; e, por fim, casamento por prefixo palavra a palavra ("LIC" casa
  "LICENCIAMENTO"), aceito só se todas as unidades candidatas forem da mesma área.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

SEDE = "Sede"
NAO_IDENTIFICADA = "Não identificada"
ANTIGA_ICMBIO = "Unidade antiga (hoje no ICMBio)"
PRESIDENCIA = "IBAMA"  # o próprio Ibama no Siorg: Presidência e unidades ligadas direto a ela

UFS = {"AC": "ACRE", "AL": "ALAGOAS", "AM": "AMAZONAS", "AP": "AMAPA", "BA": "BAHIA", "CE": "CEARA",
       "DF": "DISTRITO FEDERAL", "ES": "ESPIRITO SANTO", "GO": "GOIAS", "MA": "MARANHAO", "MG": "MINAS GERAIS",
       "MS": "MATO GROSSO DO SUL", "MT": "MATO GROSSO", "PA": "PARA", "PB": "PARAIBA", "PE": "PERNAMBUCO",
       "PI": "PIAUI", "PR": "PARANA", "RJ": "RIO DE JANEIRO", "RN": "RIO GRANDE DO NORTE",
       "RO": "RONDONIA", "RR": "RORAIMA", "RS": "RIO GRANDE DO SUL", "SC": "SANTA CATARINA", "SE": "SERGIPE",
       "SP": "SAO PAULO", "TO": "TOCANTINS"}
# nomes compostos primeiro, para "MATO GROSSO DO SUL" não virar "MATO GROSSO"
ESTADOS = sorted(((nome, uf) for uf, nome in UFS.items()), key=lambda x: -len(x[0]))
PARADA = {"DE", "DA", "DO", "DAS", "DOS", "E", "EM", "NO", "NA", "NOS", "NAS", "A", "O", "AO", "PARA"}
ABREVIACOES = {"CG": ["COORDENACAO", "GERAL"], "SUP": ["SUPERINTENDENCIA"]}
TIPOS_REGIONAIS = ("superintend", "gerência", "gerencia", "escritório", "escritorio", "regional", "posto",
                   "base", "núcleo", "nucleo", "unidade técnica", "unidade tecnica")
ARQ_CORRECOES = Path(__file__).resolve().parent.parent / "config" / "uorg_area.csv"
ARQ_BRIGADAS = ARQ_CORRECOES.with_name("brigada_uf.csv")


def norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", t).split())


def palavras(texto: str) -> list[str]:
    saida = []
    for p in norm(texto).split():
        if p in PARADA:
            continue
        saida += ABREVIACOES.get(p, [p])
    return saida


def _subsequencia_por_prefixo(curtas: list[str], longas: list[str]) -> bool:
    i = 0
    for p in longas:
        if i < len(curtas) and p.startswith(curtas[i]):
            i += 1
    return i == len(curtas)


def uf_do_nome(nome: str) -> str:
    """UF no fim do nome ("DIVISAO DE PROTECAO AMBIENTAL-CE", "BRIGADA PORTO VELHO-RO") ou nome do estado
    depois de "SUP" ("SUP. DO IBAMA NO PARA")."""
    n = norm(nome)
    m = re.search(r"(?:^| )([A-Z]{2})$", n)
    if m and m.group(1) in UFS:
        return m.group(1)
    if n.startswith("SUP ") or " SUPERINTENDENCIA " in f" {n} ":
        for estado, uf in ESTADOS:
            if n.endswith(" " + estado):
                return uf
    return ""


def e_brigada(nome: str) -> bool:
    """Unidade do SIAPE que é brigada de incêndio. O nome muda ao longo dos anos: "BRIGADA PORTO VELHO-RO",
    "PREVFOGO-HUMAITA/AM", "PREVFOG-BRIG MUN CAMPO NOVO PARECIS/MT", "PREFO-BRIG PORTO VELHO PRONTO EMPREGO/RO".
    Só pelo termo "BRIGADA", 1.848 dos 2.376 brigadistas de 10/2025 ficavam de fora (visto em 24/12/2026)."""
    n = norm(nome)
    return "BRIGADA" in n or "PREVFOG" in n or "PREFO BRIG" in n


def carregar_brigadas(caminho: Path = ARQ_BRIGADAS) -> dict[str, tuple[str, str]]:
    """config/brigada_uf.csv: {nome no SIAPE, normalizado: (UF, município)}, montado com a lista do IBGE. Junta as
    grafias da mesma brigada ("PREVFOGO-CARCERES/MT" e "BRIGADA CACERES-MT") e dá UF a quem não a tem no nome."""
    if not caminho.exists():
        return {}
    with caminho.open(encoding="utf-8", newline="") as f:
        return {norm(l["nome_uorg"]): (l["uf"].strip(), l["municipio"].strip())
                for l in csv.DictReader(f) if l.get("nome_uorg")}


# prefixos das unidades de brigada, já normalizados ("PREVFOGO MUNICIPIO DE", "PREVFOG BRIG MUN", "BRIGADA EM")
_PREFIXO_BRIGADA = re.compile(r"^(?:(?:PREVFOGO?|PREFO|BRIGADAS?|BRIG|MUN[A-Z]{0,2}CIPIO|MUNICIPAL|MUNIC|MUN|EM|DE)\b ?)+")


def municipio_da_brigada(nome: str) -> str:
    """Nome curto da brigada quando ela não está no config: sem o prefixo e sem a UF, em maiúsculas e minúsculas."""
    n = norm(nome)
    if uf_do_nome(nome):
        n = n[:-3]
    curto = _PREFIXO_BRIGADA.sub("", n).strip() or n
    return " ".join(p.lower() if p in PARADA else p.capitalize() for p in curto.split())


def carregar_correcoes(caminho: Path = ARQ_CORRECOES) -> dict[str, str]:
    """config/uorg_area.csv: nome_uorg (como no SIAPE) e area_sigla. O nome é comparado já normalizado."""
    if not caminho.exists():
        return {}
    with caminho.open(encoding="utf-8", newline="") as f:
        return {norm(l["nome_uorg"]): l["area_sigla"].strip() for l in csv.DictReader(f) if l.get("nome_uorg")}


class Areas:
    def __init__(self, unidades_siorg: list[dict], correcoes: dict[str, str] | None = None):
        self.por_codigo = {str(u["codigo"]).lstrip("0"): u for u in unidades_siorg}
        self.nivel1 = {u["sigla_nivel1"]: u["nome_nivel1"] for u in unidades_siorg if u.get("sigla_nivel1")}
        self.por_nome = defaultdict(set)
        self.candidatas = []
        for u in unidades_siorg:
            self.por_nome[norm(u["nome"])].add(u["sigla_nivel1"])
            if str(u.get("nivel")) != "0":
                self.candidatas.append((palavras(u["nome"]), u["sigla_nivel1"]))
        self.correcoes = correcoes if correcoes is not None else carregar_correcoes()
        self._cache: dict[str, tuple[str, str]] = {}

    def supes(self, uf: str) -> str:
        return f"Supes-{uf}" if f"Supes-{uf}" in self.nivel1 else ""

    # ---- UASG -------------------------------------------------------------------------------------------
    def de_uasg(self, uasg: dict) -> str:
        tipo = (uasg.get("tipo_unidade") or "").lower()
        if "icmbio" in tipo:
            return ANTIGA_ICMBIO
        if str(uasg.get("codigo_uasg")) == "193099" or tipo.startswith("sede"):
            return SEDE
        unidade = self.por_codigo.get(str(uasg.get("codigo_siorg") or "").lstrip("0"))
        if unidade and unidade.get("sigla_nivel1") and unidade["sigla_nivel1"] != PRESIDENCIA:
            return unidade["sigla_nivel1"]
        uf = (uasg.get("uf") or "").strip().upper()
        if any(t in tipo for t in TIPOS_REGIONAIS) and self.supes(uf):
            return self.supes(uf)
        return SEDE if uf == "DF" or not self.supes(uf) else self.supes(uf)

    # ---- unidade do SIAPE -------------------------------------------------------------------------------
    def de_uorg(self, nome: str) -> tuple[str, str]:
        """Devolve (área, regra usada)."""
        if nome not in self._cache:
            self._cache[nome] = self._de_uorg(nome)
        return self._cache[nome]

    def _de_uorg(self, nome: str) -> tuple[str, str]:
        n = norm(nome)
        if not n or n in {"SIGILOSO", "INVALIDO", "SEM INFORMACAO"}:
            return NAO_IDENTIFICADA, "sem unidade"
        if n in self.correcoes:
            return self.correcoes[n], "correção manual"
        if e_brigada(nome):
            return ("Dipro" if "Dipro" in self.nivel1 else NAO_IDENTIFICADA), "brigada"
        uf = uf_do_nome(nome)
        if uf and self.supes(uf):
            return self.supes(uf), "UF no nome"
        exatas = self.por_nome.get(n, set()) - {PRESIDENCIA}
        if len(exatas) == 1:
            return next(iter(exatas)), "nome"
        curtas = [p for p in palavras(nome) if p not in UFS]
        if curtas:
            areas = {sg for longas, sg in self.candidatas if _subsequencia_por_prefixo(curtas, longas)} - {PRESIDENCIA}
            if len(areas) == 1:
                return areas.pop(), "prefixo"
            if areas:
                return NAO_IDENTIFICADA, "ambígua"
        return NAO_IDENTIFICADA, "sem par"
