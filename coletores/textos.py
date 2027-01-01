"""Nomes legíveis para o que as fontes publicam em caixa alta, sem acento ou abreviado.

Só a grafia muda: código, valor e classificação continuam os da origem. Texto que já tem minúsculas não é tocado, por
isso as funções podem rodar várias vezes sobre a mesma tabela.
"""
from __future__ import annotations

import re

ACENTOS = {}
for _p in """administração adução ações alimentação alienação alimentícia amazônia aplicação aquaviário aquisição assistência
atenção autorização auxílio avaliação bancários benefício benefícios biológicos capacitação combate competências
concessão conservação construção contribuição criação científico destinação difusos dívida distribuição ecológico
educação emergências emissões espécies especializado espeleológico estruturação execução exploração extinção
faunísticos fiscalização fundações fronteiriça gestão hidrográficas hídricos ilícitos implementação imóveis inclusão
incêndios indígenas indenização indenizações informação inscrição instituições intimação irrigação legislação louvação
manutenção médica móveis natalidade nutrição órgãos orçamento patrimônio pensões pensionistas pecuária permissão
polícia política pós potenciais preparação prevenção prevenções previdência preços prioritárias produção produções
promoção proteção públicas público públicos qualificação químicos realização recuperação recreação região regulação
remuneração representação requalificação reserva resíduos restituição restituições sanção saúde segurança serviço
serviços sócio socioambiental situação substâncias sustentável união autárquicas depósitos distância país próprio
próprios próprias judicial câmbio títulos líquida pré responsabilidade alimentar odontológica agrária agropecuária
inspeção ocupação participação participações subvenção renováveis áreas água ameaçadas primárias aluguéis
transferências convênio convênios amapá paraná piauí ceará goiás maranhão rondônia paraíba espírito são joão
antônio município municípios agência secretário bônus missão funções função técnica técnico licitações licitação
obrigatórios benfeitorias produtos única único aérea operação operações comunicação divulgação publicação articulação
integração cooperação informações manutenções modernização magistério aviação rodoviário ciência médico veterinário
agropecuário agrônomo biólogo capitão finanças básico agrário geógrafo geólogo químico economista combustíveis""".split():
    _s = _p.translate(str.maketrans("áàâãéêíóôõúçü", "aaaaeeioooucu"))
    if _s != _p:
        ACENTOS[_s] = _p
NOMES = {"amazonia": "Amazônia", "uniao": "União", "prevfogo": "Prevfogo", "ibama": "Ibama", "icmbio": "ICMBio", "pnma": "PNMA",
         "ii": "II", "adpf": "ADPF", "adpfs": "ADPFs", "cfem": "CFEM", "tcfa": "TCFA", "rfb": "RFB", "brasil": "Brasil",
         "sicaf": "Sicaf", "covid": "Covid"}
UFS = set("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split())
LIGACAO = {"a", "à", "ao", "aos", "as", "às", "o", "os", "e", "de", "da", "do", "das", "dos", "em", "na", "no", "nas", "nos",
           "para", "por", "com", "sobre"}
SIGLAS_ORGAO = {"IAP": "IAP", "IEF": "IEF", "SEMAD": "Semad", "URFBIO": "URFBio", "SUPRAM": "Supram"}

# receitas do Portal: abreviações do SIAFI por extenso, sem o sufixo da parcela (que tem coluna própria)
SUFIXO_PARCELA = re.compile(r"\s*-\s*(PRINC(IPAL)?\.?|MUL\.? ?JUR\.?|D[IÍ]V\.? ?AT(IVA)?\.?|MULTAS E JUROS)(?=\s*(-|$))")
RECEITAS = [   # (trecho da origem, nome por extenso); vale o primeiro que casar
    ("TAXA DE CONTROLE E FISC", "Taxa de controle e fiscalização ambiental"),
    ("TX.CONTROLE E FISC.AMB", "Taxa de controle e fiscalização ambiental"),
    ("TX.CONTR.E FISC.PESCA", "Taxa de controle e fiscalização da pesca e aquicultura"),
    ("TAXA DE SERVICOS DE PESCA", "Taxa de serviços de pesca e aquicultura"),
    ("TAXAS INSPE", "Taxas de inspeção, controle e fiscalização"),
    ("MULTAS ADMINIST", "Multas administrativas por danos ambientais"),
    ("MULTAS PREV", "Multas previstas em legislação específica"),
    ("MULTAS DECORRENTES DE SENTENCAS", "Multas decorrentes de sentenças judiciais"),
    ("MULTAS E JUROS PREVISTOS EM CONTRATOS", "Multas e juros previstos em contratos"),
    ("MULT.J.MORA", "Multa e juros de mora da exploração de recursos minerais"),
    ("BENS,DIR.VAL.PERD", "Bens, direitos e valores perdidos por infração"),
    ("ALIEN.BENS E MERC", "Alienação de bens e mercadorias apreendidos"),
    ("ALIEN.DE BENS E MERC", "Alienação de bens e mercadorias apreendidos"),
    ("REC. DE ALIENACAO DE BENS APREENDIDOS", "Alienação de bens e mercadorias apreendidos"),
    ("COMPENS.FIN", "Compensação financeira pela exploração de recursos minerais"),
    ("EXPLORACAO DE RECURSOS MINERAIS", "Exploração de recursos minerais"),
    ("REC.DIVIDA ATIVA EXPLORACAO RECURSOS MINERAIS", "Exploração de recursos minerais"),
    ("INDENIZ", "Indenização por danos ao patrimônio público"),
    ("INSCR.EM CONCURSOS", "Inscrição em concursos e processos seletivos"),
    ("SERV.ADMIN", "Serviços administrativos e comerciais gerais"),
    ("SERV.DE REGIST", "Serviços de registro, certificação e fiscalização"),
    ("OUTRAS REC.N.ARREC", "Outras receitas não arrecadadas pela RFB"),
    ("REMUNERACAO DE DEP.BANC", "Remuneração de depósitos bancários"),
    ("REST.DESPESAS EXERC", "Restituição de despesas de exercícios anteriores"),
    ("RESTIT.DE DESPESAS", "Restituição de despesas de exercícios anteriores"),
    ("RESTIT.DESP.PRIMARIAS", "Restituição de despesas primárias de exercícios anteriores"),
    ("RECUPERACAO DE DESPESAS", "Restituição de despesas de exercícios anteriores"),
    ("RESTIT.BENEF", "Restituição de benefícios não desembolsados"),
    ("RESTITUICOES DE BENEFICIOS", "Restituição de benefícios não desembolsados"),
    ("TITULOS DE RESPONS", "Títulos de responsabilidade do Tesouro Nacional"),
    ("TRANSF.INST.PRIV", "Transferências de instituições privadas para órgãos da União"),
    ("TRANSF.REC.ORG.UNIAO", "Transferências de convênios com instituições privadas"),
    ("DIVIDENDOS", "Dividendos"),
]


def _palavra(p: str, inicio: bool) -> str:
    m = p.lower()
    if m in NOMES:
        return NOMES[m]
    m = ACENTOS.get(m, m)
    return m[:1].upper() + m[1:] if inicio else m


def _todo_maiusculo(texto: str) -> bool:
    return bool(texto) and texto == texto.upper() and texto != texto.lower()


def legivel(texto: str) -> str:
    """'PREVENCAO E CONTROLE DE INCENDIOS' -> 'Prevenção e controle de incêndios'."""
    if not _todo_maiusculo(texto):   # até 01/01/2027 a preposição saía "pará": o que já foi publicado se conserta aqui
        return re.sub(r"\bpará\b", "para", texto or "")
    visto = False

    def troca(m):
        nonlocal visto
        r = _palavra(m.group(), not visto)
        visto = True
        return r
    t = re.sub(r"[^\W\d_]+", troca, " ".join(texto.split()))
    t = re.sub(r"\bpre-", "pré-", t).replace("Amazônia legal", "Amazônia Legal").replace("Apoio a criação", "Apoio à criação")
    t = re.sub(r"\blei n\. ", "Lei nº ", t)
    t = re.sub(r"\b(superintendência do|estado do) para\b", r"\1 Pará", t, flags=re.I)   # "para" sozinho é a preposição
    return re.sub(r"\brelacionada a proteção", "relacionada à proteção", t)


def receita(texto: str) -> str:
    """'TAXA DE CONTROLE E FISC.AMBIENTAL-PRINCIPAL' -> 'Taxa de controle e fiscalização ambiental'."""
    if not _todo_maiusculo(texto):
        return texto
    intra = " (entre órgãos)" if texto.rstrip().endswith("-INTRA") else ""
    base = re.sub(r"-INTRA$", "", texto.strip())
    for trecho, nome in RECEITAS:
        if base.startswith(trecho):
            return nome + intra
    base = SUFIXO_PARCELA.sub("", base).replace("RECEITAS-PRIMARIAS", "RECEITAS PRIMARIAS")
    return legivel(base) + intra


def orgao(texto: str) -> str:
    """'INSTITUTO DE MEIO AMBIENTE DO ACRE' -> 'Instituto de Meio Ambiente do Acre'."""
    texto = re.sub(r"\s*/\s*", "/", " ".join((texto or "").split()))
    texto = re.sub(r"([/-] ?)([A-Z][a-z])$", lambda m: m.group(1) + (m.group(2).upper() if m.group(2).upper() in UFS
                                                                       else m.group(2)), texto)   # "Semace/Ce" -> "/CE"
    texto = re.sub(r"\b(ief|urfbio)\b", lambda m: SIGLAS_ORGAO[m.group().upper()], texto, flags=re.I)
    if not _todo_maiusculo(re.sub(r"URFBio", "", texto)):
        return texto

    def troca(m):
        p = m.group()
        if p in SIGLAS_ORGAO:
            return SIGLAS_ORGAO[p]
        if p in UFS and re.search(r"[/-]\s?$", texto[:m.start()]):
            return p
        if p in UFS and m.end() == len(texto):   # "... RECURSOS NATURAIS DO MA"
            return p
        if p == "PARA" and re.search(r"\bDO $", texto[:m.start()]):   # o estado; sem "do", é a preposição
            return "Pará"
        baixo = ACENTOS.get(p.lower(), p.lower())
        return baixo if baixo in LIGACAO and m.start() else baixo[:1].upper() + baixo[1:]
    return re.sub(r"[^\W\d_]+", troca, texto)


def frase(texto: str) -> str:
    """'Acesso Parcialmente Concedido' -> 'Acesso parcialmente concedido'."""
    return texto[:1] + texto[1:].lower() if texto else texto
