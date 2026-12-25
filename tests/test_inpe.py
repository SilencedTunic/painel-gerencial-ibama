"""Testes das fontes do INPE (focos de calor, DETER e PRODES), sem rede."""

import re
import zipfile
from datetime import date

import pytest

from coletores import areas, comum, deter, focos, prodes, terrabrasilis


# ------------------------------------------------------------------ focos
def test_uf_de_todos_os_estados_com_acento():
    nomes = {"ACRE", "ALAGOAS", "AMAPÁ", "AMAZONAS", "BAHIA", "CEARÁ", "DISTRITO FEDERAL", "ESPÍRITO SANTO", "GOIÁS",
             "MARANHÃO", "MATO GROSSO", "MATO GROSSO DO SUL", "MINAS GERAIS", "PARÁ", "PARAÍBA", "PARANÁ",
             "PERNAMBUCO", "PIAUÍ", "RIO DE JANEIRO", "RIO GRANDE DO NORTE", "RIO GRANDE DO SUL", "RONDÔNIA",
             "RORAIMA", "SANTA CATARINA", "SERGIPE", "SÃO PAULO", "TOCANTINS"}
    siglas = {focos.uf(n) for n in nomes}
    assert siglas == set(areas.UFS)
    assert focos.uf("MATO GROSSO DO SUL") == "MS" and focos.uf("PARÁ") == "PA" and focos.uf("PARAÍBA") == "PB"


def test_mensal_so_conta_o_satelite_de_referencia(tmp_path):
    arq = tmp_path / "m.csv"
    arq.write_text("id,lat,lon,data_hora_gmt,satelite,municipio,estado,pais,bioma\n"
                   "1,0,0,2026-09-01 00:00:00,AQUA_M-T,X,PARÁ,Brasil,Amazônia\n"
                   "2,0,0,2026-09-02 00:00:00,GOES-19,X,PARÁ,Brasil,Amazônia\n"
                   "3,0,0,2026-09-03 00:00:00,AQUA_M-T,X,GOIÁS,Brasil,Cerrado\n"
                   "4,0,0,2026-09-03 00:00:00,AQUA_M-T,X,PARÁ,Brasil,Amazônia\n", encoding="utf-8")
    soma, sem_uf = focos.contar(arq, "mensal")
    assert soma == {("2026-09", "PA", "Amazônia"): 2, ("2026-09", "GO", "Cerrado"): 1}
    assert not sem_uf


def test_anual_em_zip(tmp_path):
    zp = tmp_path / "a.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("tmp/focos_br_ref_2025.csv", "id_bdq,foco_id,lat,lon,data_pas,pais,estado,municipio,bioma\n"
                   "1,a,0,0,2025-01-02 17:04:00,Brasil,BAHIA,X,Caatinga\n"
                   "2,b,0,0,2025-02-02 17:04:00,Brasil,ESTADO NOVO,X,\n")
    soma, sem_uf = focos.contar(zp, "anual")
    assert soma[("2025-01", "BA", "Caatinga")] == 1
    assert soma[("2025-02", focos.SEM_INFORMACAO, focos.SEM_INFORMACAO)] == 1
    assert sem_uf == {"ESTADO NOVO": 1}


def test_plano_de_coleta():
    ref = date(2026, 12, 23)
    anos, meses = focos.plano(True, ref, [])
    assert anos == list(range(2003, 2026)) and meses == [(2026, m) for m in range(1, 13)]
    # diário: o ano que fechou já está no anual; ano corrente completo: só o mês corrente e o anterior
    ant = [{"mes_ref": f"2025-{m:02d}", "arquivo": "anual"} for m in range(1, 13)]
    ant += [{"mes_ref": f"2026-{m:02d}", "arquivo": "mensal"} for m in range(1, 13)]
    assert focos.plano(False, ref, ant) == ([], [(2026, 11), (2026, 12)])
    # em janeiro, o ano que fechou ainda vem dos mensais: tenta o anual
    jan = date(2027, 1, 5)
    anos, meses = focos.plano(False, jan, ant)
    assert anos == [2026] and meses == [(2026, 12), (2027, 1)]


def test_conferencia_com_a_estatistica_do_inpe():
    linhas = [{"mes_ref": "2026-10", "focos": "3"}, {"mes_ref": "2026-10", "focos": 2}, {"mes_ref": "2026-11", "focos": 7},
              {"mes_ref": "2026-12", "focos": 1}]
    oficial = [{"ano": 2026, "meses": {"10": 5, "11": 7, "12": 40}}]
    assert focos.comparar_com_oficial(linhas, oficial) == "2 meses iguais à estatística do INPE"   # o mês aberto não conta
    oficial[0]["meses"]["11"] = 9
    aviso = focos.comparar_com_oficial(linhas, oficial)
    assert aviso.startswith("aviso: 1 mês") and "2026-11 (7 contra 9)" in aviso


# ------------------------------------------------------------------ DETER
def test_deter_agrega_com_rotulos():
    brutas = [
        {"classname": "DESMATAMENTO_CR", "view_date": "2026-12-11", "areamunkm": "1.5", "areauckm": "0.5", "uf": "PA"},
        {"classname": "DESMATAMENTO_CR", "view_date": "2026-12-01", "areamunkm": "0.5", "areauckm": "", "uf": "PA"},
        {"classname": "MINERACAO", "view_date": "2026-11-01", "areamunkm": "2", "areauckm": "0", "uf": "pa"},
        {"classname": "NOVA_CLASSE", "view_date": "2026-11-01", "areamunkm": "1", "areauckm": "0", "uf": ""},
    ]
    linhas, sem_rotulo = deter.agregar(brutas, "Amazônia Legal")
    dez = next(l for l in linhas if l["mes_ref"] == "2026-12")
    assert dez["alertas"] == 2 and dez["area_km2"] == 2.0 and dez["area_uc_km2"] == 0.5
    assert dez["classe"] == "Desmatamento com solo exposto" and dez["grupo"] == "Desmatamento"
    mineracao = next(l for l in linhas if l["classe"] == "Mineração")
    assert mineracao["uf"] == "PA" and mineracao["grupo"] == "Desmatamento"
    assert sem_rotulo == {"NOVA_CLASSE": 1}
    nova = next(l for l in linhas if l["classe"] == "NOVA_CLASSE")
    assert nova["uf"] == deter.SEM_INFORMACAO and nova["grupo"] == "Degradação e outros"


# ------------------------------------------------------------------ TerraBrasilis
class Resposta:
    def __init__(self, texto):
        self.texto, self.status_code, self.encoding = texto, 200, "utf-8"

    @property
    def text(self):
        return self.texto

    def iter_lines(self, decode_unicode=True):
        return iter(self.texto.splitlines())

    def close(self):
        pass


def test_blocos_de_fid_conferem_contagem_e_dividem(monkeypatch):
    # fid repetido: 3 feições com fid 0 e 1 (acima do limite de 2 por pedido) e 1 com fid 2
    feicoes = [(0, "a"), (1, "b"), (1, "c"), (2, "d")]
    cab = "FID,fid,geom,state,year,area_km\n"

    def no_bloco(filtro):
        de, ate = (int(x) for x in re.findall(r"\d+", filtro))
        return [(f, i) for f, i in feicoes if de <= f < ate]

    monkeypatch.setattr(terrabrasilis, "PAGINA", 2)
    monkeypatch.setattr(terrabrasilis, "contar", lambda ws, camada, filtro=None: len(no_bloco(filtro)))
    monkeypatch.setattr(terrabrasilis, "_get", lambda ws, params, stream=False: Resposta(
        cab + "".join(f'{i},{f},"MULTIPOLYGON (((1 2, 3 4)))",RS,2020,1\n' for f, i in no_bloco(params["CQL_FILTER"]))))
    linhas = list(terrabrasilis.baixar_por_fid("p", "c", ["state", "year", "area_km"], total=4))
    assert sorted(l["FID"] for l in linhas) == ["a", "b", "c", "d"]
    assert "geom" not in linhas[0]
    with pytest.raises(comum.DivisaoIncompleta):   # 20 blocos vazios depois do último fid
        list(terrabrasilis.baixar_por_fid("p", "c", ["state", "year", "area_km"], total=5))


def test_erro_em_xml_vira_erro_fonte(monkeypatch):
    monkeypatch.setattr(terrabrasilis, "ESPERAS", ())
    monkeypatch.setattr(terrabrasilis, "_get", lambda ws, params, stream=False: Resposta(
        '<?xml version="1.0"?><ows:ExceptionReport><ows:ExceptionText>Can handle 5 attributes only'
        '</ows:ExceptionText></ows:ExceptionReport>'))
    with pytest.raises(comum.ErroFonte, match="Can handle 5 attributes"):
        terrabrasilis._csv("p", "c", ["state"], {"startIndex": 0})


def test_deter_inteira_confere_linhas_com_fid_repetido(monkeypatch):
    texto = "FID,classname,view_date\nd.1_hist,X,2020-01-01\nd.1_curr,X,2026-01-01\nd.1_curr,Y,2026-01-02\n"
    monkeypatch.setattr(terrabrasilis, "contar", lambda ws, camada: 3)
    monkeypatch.setattr(terrabrasilis, "_get", lambda ws, params, stream=False: Resposta(texto))
    assert len(terrabrasilis.baixar_inteira("d", "c", ["classname", "view_date"])) == 3
    monkeypatch.setattr(terrabrasilis, "contar", lambda ws, camada: 4)
    with pytest.raises(comum.DivisaoIncompleta):
        terrabrasilis.baixar_inteira("d", "c", ["classname", "view_date"])


# ------------------------------------------------------------------ PRODES
def test_prodes_so_desmatamento_e_uf_por_sigla_ou_nome():
    feicoes = [{"state": "MARANHÃO", "main_class": "DESMATAMENTO", "year": "2019", "area_km": "0.5"},
               {"state": "MA", "main_class": "desmatamento", "year": "2019", "area_km": "1.5"},
               {"state": "PB", "main_class": "RESERVATORIO", "year": "2004", "area_km": "2.7"},
               {"state": "XX", "main_class": "DESMATAMENTO", "year": "2020", "area_km": "1"}]
    linhas, outras, sem_uf = prodes.agregar(feicoes, "Cerrado")
    ma = next(l for l in linhas if l["uf"] == "MA")
    assert ma["area_km2"] == 2.0 and ma["poligonos"] == 2 and ma["data_ref"] == "2019-07-31"
    assert outras == {"RESERVATORIO": 1} and sem_uf == {"XX": 1}


def test_prodes_so_baixa_o_bioma_que_mudou(tmp_path, monkeypatch):
    arq = tmp_path / prodes.ARQ
    contagens = {ws: 10 for ws, _ in prodes.BIOMAS}
    linhas_ant = [{"ano_prodes": 2024, "data_ref": "2024-07-31", "bioma": b, "uf": "MT", "area_km2": 1,
                   "poligonos": 1, "feicoes_camada": 10} for _, b in prodes.BIOMAS]
    comum.gravar_csv(arq, linhas_ant, prodes.COLUNAS)
    contagens["prodes-pantanal-nb"] = 12
    baixados = []

    def baixar(ws, camada, campos, total):
        baixados.append(ws)
        return iter([{"FID": "x", "state": "MS", "main_class": "DESMATAMENTO", "year": "2025", "area_km": "3"}])

    monkeypatch.setattr(prodes.terrabrasilis, "contar", lambda ws, camada: contagens[ws])
    monkeypatch.setattr(prodes.terrabrasilis, "baixar_por_fid", baixar)
    saida = prodes.coletar({"dir_dados": str(tmp_path)})[0]
    assert baixados == ["prodes-pantanal-nb"]
    pantanal = [l for l in saida.linhas if l["bioma"] == "Pantanal"]
    assert len(pantanal) == 1 and pantanal[0]["ano_prodes"] == 2025 and pantanal[0]["feicoes_camada"] == 12
    assert len(saida.linhas) == 6
