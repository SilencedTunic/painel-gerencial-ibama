"""Filtro visível tem de mudar o que a página mostra, ou o próprio visual avisa que não muda (sem rede)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "powerbi"))

import filtros  # noqa: E402


def test_nenhum_filtro_sem_efeito_e_sem_aviso():
    assert filtros.problemas() == []


def test_a_analise_reconhece_quem_responde_e_quem_nao():
    assert filtros.responde("Empenhado no ano", "UF") and filtros.responde("Empenhado no ano", "Área")
    assert not filtros.responde("Dotação atualizada", "UF")           # a dotação é do Ibama inteiro
    assert filtros.responde("Dotação atualizada", "Execução")          # mas segue ação e grupo de despesa
    assert not filtros.responde("Folha do mês", "UF")
    assert not filtros.responde("Contratos vigentes", filtros.CAL)     # retrato de hoje
    assert filtros.responde("Pessoas no Ibama", filtros.CAL)           # pela data de referência
    assert filtros.responde("Multas no FNMA (mês)", "Arrecadação")     # segue os filtros de grupo e parcela
    assert filtros.responde("Focos no ano", "Bioma") and not filtros.responde("Brigadistas em campo", "Bioma")


def test_toda_pagina_declara_os_seus_filtros():
    from gerador.visuais import FILTROS_DA_PAGINA, ORDEM_PAGINAS
    assert set(FILTROS_DA_PAGINA) == set(ORDEM_PAGINAS)
