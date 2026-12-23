"""Testes do coletor de LAI, sem rede: um zip mínimo no layout do Fala.BR (UTF-16, ";")."""

import zipfile
from datetime import date

from coletores import lai

CAB = ("IdPedido;ProtocoloPedido;Esfera;UF;Municipio;OrgaoDestinatario;Situacao;DataRegistro;PrazoAtendimento;"
       "FoiProrrogado;FoiReencaminhado;FormaResposta;OrigemSolicitacao;IdSolicitante;AssuntoPedido;SubAssuntoPedido;"
       "Tag;DataResposta;Decisao;EspecificacaoDecisao;DetalhamentoDecisao;MotivoNegativaAcesso;PrazoRestricaoAcesso")
IBAMA = "IBAMA – Instituto Brasileiro do Meio Ambiente e dos Recursos Naturais Renováveis"


def linha(orgao, registro, prazo, resposta, decisao="Acesso Concedido", motivo="\x00"):
    campos = ["1", "2", "Federal", " ", " ", orgao, "Concluída", registro, prazo, "Não", "Não", "Pelo sistema",
              "Internet", "99", "Meio ambiente", " ", " ", resposta, decisao, " ", "texto livre", motivo, " "]
    return ";".join(campos)


def test_processa_so_o_ibama_com_prazo_e_faixa(tmp_path):
    zp = tmp_path / "p.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("20261222_Pedidos_csv_2025.csv", "\r\n".join([CAB,
            linha(IBAMA, "01/12/2025", "22/12/2025", "08/12/2025"),
            linha(IBAMA, "02/12/2025", "22/12/2025", "12/12/2025"),
            linha(IBAMA, "03/11/2025", "24/11/2025", "10/12/2025", "Acesso Negado", "motivo longo"),
            linha(IBAMA, "15/12/2025", "05/01/2026", ""),
            linha("ICMBio – Instituto Chico Mendes", "01/12/2025", "22/12/2025", "02/12/2025")]).encode("utf-16"))
        z.writestr("20261222_SolicitantesPedidos_csv_2025.csv", "x".encode("utf-16"))
    linhas, ref = lai.processar(zp, 2025)
    assert ref == "2026-12-22"
    assert sum(l["pedidos"] for l in linhas) == 4
    dez = [l for l in linhas if l["mes"] == "2025-12" and l["no_prazo"] == "Sim"]
    assert sum(l["pedidos"] for l in dez) == 2 and sum(l["dias_resposta"] for l in dez) == 17
    negado = next(l for l in linhas if l["decisao"] == "Acesso Negado")
    assert negado["no_prazo"] == "Não" and negado["faixa_resposta"] == "4. Mais de 30 dias"
    aberto = next(l for l in linhas if l["no_prazo"] == "Sem resposta")
    assert aberto["faixa_resposta"] == lai.SEM_RESPOSTA and aberto["dias_resposta"] == 0
    assert all("motivo" not in str(v) for l in linhas for v in l.values())
    assert all(l["ano"] == "2025" for l in linhas)


def test_faixas_e_anos():
    assert lai.faixa(0) == "1. Até 10 dias" and lai.faixa(10) == "1. Até 10 dias"
    assert lai.faixa(11) == "2. 11 a 20 dias" and lai.faixa(31) == "4. Mais de 30 dias"
    assert lai.anos_a_coletar(False, date(2026, 7, 1)) == [2025, 2026]
    assert lai.anos_a_coletar(True, date(2026, 7, 1))[0] == 2012
    assert lai.limpo("\x00") == lai.SEM_INFORMACAO and lai.limpo(" Sim ") == "Sim"
