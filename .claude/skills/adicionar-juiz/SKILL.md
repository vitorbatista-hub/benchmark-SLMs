---
name: adicionar-juiz
description: Use quando o usuário quiser adicionar, trocar ou remover um modelo (juiz) na etapa multijuiz do protocolo_saeb, ex.: "adiciona o modelo X", "testa o Y como juiz", "coloca mais um juiz brasileiro", "tira o Z da comparação". Leva o juiz novo por todo o pipeline (config, preparo do modelo, rodada, análise, PROTOCOLO.md, selo e memória), sem edição à mão de dados.
---

# Adicionar juiz à etapa multijuiz

A lista de juízes tem **uma fonte só**: `protocolo_saeb/config/juizes_multijuiz.json`. O `10_rodar_juizes.sh`, o
`11b_tabelas_protocolo.py` (tabelas do §10 do `PROTOCOLO.md`), os testes e a skill `verificar-pendencias` leem dali.
Leia o §10 do `PROTOCOLO.md` antes de começar.

## 1. Conferir o modelo antes de mexer em qualquer coisa

Levante e confirme com o usuário só o que não der para descobrir:
- **Nome no Ollama**: modelo da biblioteca (`gemma3:4b`) ou GGUF do Hugging Face (`hf.co/<org>/<repo>-GGUF:Q4_K_M`).
  Procure o GGUF Q4_K_M; se não houver, veja a seção 3.
- **Grupo**: `generico` ou `brasileiro` (treinado ou ajustado para PT-BR).
- **Par**: o modelo base que ele divide com um juiz do outro grupo (`gemma3`, `qwen3.5`, `qwen3`), ou `null`. A análise
  principal é por grupo; o par é um desdobramento, então juiz sem par é válido.
- **Família** do modelo base (para o viés de família: o gerador é Qwen).

Recuse ou pare para perguntar se:
- é o gerador (Qwen3-4B + LoRA) ou deriva dele;
- só roda por API ou nuvem: as questões não saem da máquina (memória `sem-envio-externo`);
- o porte destoa dos outros (~4B). O usuário rejeitou misturar 7B com 4B: um porte diferente vira outra camada de
  juízes, com config e análise próprias, e isso é decisão dele;
- o disco não comporta o modelo: há ~14 GB livres e só um modelo baixado por vez.

## 2. Registrar no config

Acrescente uma entrada em `config/juizes_multijuiz.json` com `rotulo` (curto, sem `|`), `modelo`, `grupo`, `par`,
`familia` e `preparo` (`null` se `ollama pull` funciona). Para **remover** um juiz, tire a entrada do config e pergunte
ao usuário o que fazer com as linhas dele já gravadas em `multijuiz.jsonl`: não as apague por conta própria.

Rode `make test` (em `protocolo_saeb/`): os testes validam o config e conferem se o alvo de `preparo` existe.

## 3. Modelo sem GGUF pronto

Siga o caso do Tucano 2 como modelo: um script numerado `scripts/10a_converter_<nome>.{py,sh}`, com revisão do Hugging
Face e commit do llama.cpp fixados, mais uma conferência de tokenização contra o original antes de converter os pesos
(`10a_comparar_tokenizacao.py`). Depois, um alvo `<nome>-gguf` no Makefile, posto como `preparo` no config, e um
parágrafo no §10 do `PROTOCOLO.md`. Nada de arquivo em pasta temporária nem passo manual fora do pipeline (memória
`registrar-no-protocolo`). O `10_rodar_juizes.sh` chama o `preparo` sozinho quando o modelo não está no Ollama.

## 4. Rodar

Confira antes que nenhuma rodada está em execução e que o Ollama está sem modelos (`ollama list`). Rode em segundo plano:

```bash
cd protocolo_saeb && make multijuiz JUIZES=<rótulo>
```

O alvo usa `nohup` e `systemd-inhibit` e grava o log em `logs/multijuiz.log`. As sondas rodam primeiro. Leia o
resultado delas no log e avise o usuário se o juiz falhar, mas a rodada continua: falhar nas sondas é um resultado. São
~1 h por juiz. Acompanhe pelo log ou pela skill `verificar-pendencias`, sem ficar consultando em intervalos curtos.

## 5. Depois da rodada

1. Confira que o rótulo chegou a 480/480 (`verificar-pendencias`) e que o modelo foi removido do Ollama.
2. `make analisar-multijuiz`: refaz `resultados/multijuiz.{md,json}` e as tabelas de juízes e sondas do §10.
3. Revise **à mão** o texto do §10 em volta das tabelas, porque ele não é gerado: a interpretação das sondas (quem não
   discrimina), o parágrafo de viés de família, a contagem de juízes Qwen e as limitações. Se o juiz não tiver par,
   diga isso.
4. Rode `make test` de novo.
5. Atualize a memória do projeto (`deepeval-juizes-4b.md`): juiz, data, resultado das sondas, decisões.
6. O selo (`make congelar`) só vem depois do commit e com o aval do usuário. Não faça commit sem pedido.

## Responder

Diga em poucas linhas: o que foi registrado, se a rodada está correndo (e a previsão de término) ou já terminou, o
resultado das sondas e o que ainda depende do usuário (commit, selo, decisões em aberto).
