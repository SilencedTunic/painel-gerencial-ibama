---
name: publicar-painel
description: Passo a passo para publicar uma versão nova do Painel Gerencial do Ibama no Power BI, da geração à conferência no link público. Use quando Adriano pedir para publicar, republicar ou levar ao ar uma mudança do painel, ou quando uma alteração em powerbi/gerador estiver pronta para entrega.
---

# Publicar o painel

Rode da raiz do projeto. Claude faz tudo, menos o passo 5, que depende do login de Adriano. Cada publicação dá trabalho a ele:
antes de começar, veja em "Pendências", no `CLAUDE.md`, o que pode ir junto.

## 1. Gerar e validar

```
python powerbi/gerar_pbip.py --logo powerbi/PainelGerencialIbama.Report/StaticResources/RegisteredResources/logo_ibama.png
python powerbi/validar.py
powershell -ExecutionPolicy Bypass -File powerbi/validar_tmdl.ps1
python -m pytest -q tests
```

Qualquer falha interrompe a publicação. Coluna ou arquivo novo precisa estar antes no branch `dados`.

## 2. Auditar

Chame o agente `auditor-do-painel`, dizendo só o que mudou, sem defender a mudança. `NÃO PUBLICAR` interrompe: corrija e audite de
novo. Ressalva vai a Adriano antes do passo 5.

## 3. Abrir a cópia e atualizar

Copie `PainelGerencialIbama.pbip`, `.Report` e `.SemanticModel` para uma pasta nova,
`C:/Users/Ibama/painel_publicacao/AAAAMMDD_projeto/` (fora do OneDrive e do git). Não apague as anteriores. Com um só Power BI
Desktop aberto, abra a cópia e rode:

```
powershell -ExecutionPolicy Bypass -File powerbi/dax.ps1 -Atualizar
```

Se o Desktop pedir: credencial Anônima e privacidade Pública.

## 4. Conferir

```
git clone -q --depth 1 --branch dados https://github.com/SilencedTunic/painel-gerencial-ibama.git <pasta temporária>/dados
python powerbi/conferir.py <pasta temporária>/dados
```

O clone e a atualização do passo 3 têm de ser da mesma coleta. Página ou recorte novo entra em `conferir.py` antes de publicar.
Veja no Desktop cada página alterada: texto cortado, barra de rolagem, filtros e os dois botões de limpar.

## 5. Entregar a Adriano

Passe estes passos, com o Desktop já aberto na cópia:

1. Salvar como **.pbix** em `powerbi/`, com o nome exato `PRESIDENCIA_GABIN_publico_painel_gerencial_de_informacoes`.
2. Publicar no workspace `PRESIDENCIA_GABIN`, e não no "Meu workspace".
3. Confirmar a substituição. **Sem a pergunta de substituir, parar:** o nome não bateu, nasceria um segundo relatório e o link
   público não mudaria.

CSV novo no modelo: avisar que a fonte nova precisa de credencial no Service, senão a atualização agendada falha.

## 6. Conferir no ar

Até uma hora depois, abra o link público (`../LINKS.md`): todas as páginas sem erro, a mudança visível e os botões de limpar
funcionando. Só então diga que está no ar.

## 7. Registrar

Commit e push do gerador e dos arquivos gerados. O Desktop não deve ter salvo por cima do projeto: confira com `git status`. Tire
do backlog o que foi ao ar (`CLAUDE.md`, ficha do tema na Central e memória) e anote a versão no ar.
