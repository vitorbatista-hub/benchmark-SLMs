---
name: verificar-pendencias
description: Use quando o usuário perguntar o que está pendente, o que falta fazer, em que pé está o trabalho, como está a rodada dos juízes, ou ao retomar o projeto numa sessão nova ("onde paramos?", "o que falta?", "status"). Levanta tarefas pendentes do benchmark-SLMs a partir da memória, dos dados de avaliação, do Ollama, do git e do código.
---

# Verificar pendências

Objetivo: dizer ao usuário, em poucas linhas, **o que está pendente, o que está rodando e qual é o próximo passo**. Esta skill só lê: não roda avaliações, não baixa ou remove modelos, não faz commit.

## 1. Coletar o estado

Rode o levantamento automático (só leitura, só biblioteca padrão):

```bash
python3 .claude/skills/verificar-pendencias/pendencias.py
```

Ele mostra:
- **Rodada multijuiz**: pares (questão × critério) feitos por juiz em `dados/avaliacao_auto/multijuiz.jsonl` contra o esperado (80 × 6 = 480), resultado das sondas de sanidade, se `resultados/multijuiz.md` está desatualizado e o fim de `logs/multijuiz.log`.
- **Processos e Ollama**: rodadas em execução, modelos baixados (a regra é um por vez) e disco livre.
- **Congelados**: arquivos cujo sha256 não bate mais com `config/CONGELADO.json`.
- **Git**: arquivos fora de commit e commits sem push.
- **TODO/FIXME** no código versionado.

## 2. Somar o que o script não vê

- **Memória do projeto**: leia `MEMORY.md` e os arquivos citados nele. Seções como "NEXT TASK", "Open decision" e "Status" listam tarefas pedidas pelo usuário e decisões que só ele pode tomar. Compare com o estado real: uma tarefa pode já ter sido feita (ex.: o arquivo que ela criaria já existe).
- **Tarefas da sessão**: se houver tarefas em segundo plano ou agendadas nesta sessão, inclua o estado delas.
- Se uma rodada está em execução, estime o término pelo ritmo do log (pares por minuto) e diga a hora aproximada.

## 3. Responder

Em português, curto, nesta ordem:
1. **Rodando agora**: o que está em execução e previsão de término.
2. **Pendente**: lista priorizada, cada item com o comando ou a ação que o resolve (ex.: `cd protocolo_saeb/scripts && ./10_rodar_juizes.sh tucano2-3.7b`).
3. **Precisa de decisão do usuário**: decisões em aberto da memória.
4. **Alertas**: arquivo congelado alterado, juiz que falhou nas sondas, mistura de versões, modelos sobrando no Ollama, disco baixo.

Não liste o que está em ordem, a não ser em uma linha de resumo. Não proponha commit: lembre apenas que há arquivos fora de commit, se houver.

## 4. Atualizar a memória

Se o levantamento mostrar que o status gravado na memória ficou velho (juiz concluído, tarefa feita), atualize o arquivo de memória correspondente com a data de hoje.
