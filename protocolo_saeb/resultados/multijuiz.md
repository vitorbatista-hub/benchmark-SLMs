# G-Eval com vários juízes (80 questões)

Aprovado = nota ≥ 4. Referência: gpt-oss-20b (juiz do protocolo, de outro porte).

## Juízes

| Juiz | Camada | Grupo | Par | Sondas | Pares avaliados | s/chamada |
|---|---|---|---|---|---|---|
| gaia-4b | 4b | brasileiro | gemma3 | 2/4 | 480 | 6.2 |
| gemma3-4b | 4b | generico | gemma3 | 3/4 | 480 | 7.4 |
| tucano2-3.7b | 4b | brasileiro | qwen3 | 2/4 | 480 | 3.6 |
| qwen3-4b | 4b | generico | qwen3 | 2/4 | 480 | 7.5 |
| s5-nano | 4b | brasileiro | qwen3.5 | 2/4 | 480 | 10.3 |
| qwen3.5-4b | 4b | generico | qwen3.5 | 3/4 | 480 | 10.1 |
| amadeus-7b | 7b | brasileiro | — | 3/4 | 480 | 11.2 |
| compassverifier-3b | 4b | generico | — | 3/4 | 480 | 3.7 |
| nemotron3-nano-4b | 4b | generico | — | 2/4 | 480 | 6.1 |
| gpt-oss-20b | referência | referencia | — | — | 480 | — |

## Taxa de aprovação por critério

| Juiz | resolucao_correta | gabarito_coerente | resposta_unica | dados_suficientes | aderencia_ano_habilidade | intencao_uso |
|---|---|---|---|---|---|---|
| gaia-4b | 76% | 85% | 54% | 98% | 95% | 88% |
| gemma3-4b | 59% | 70% | 44% | 75% | 90% | 75% |
| tucano2-3.7b | 56% | 59% | 50% | 85% | 86% | 56% |
| qwen3-4b | 62% | 72% | 66% | 74% | 81% | 66% |
| s5-nano | 70% | 71% | 71% | 84% | 75% | 69% |
| qwen3.5-4b | 64% | 72% | 69% | 38% | 60% | 66% |
| amadeus-7b | 39% | 65% | 5% | 60% | 78% | 81% |
| compassverifier-3b | 49% | 72% | 79% | 72% | 61% | 76% |
| nemotron3-nano-4b | 78% | 71% | 61% | 64% | 57% | 78% |
| gpt-oss-20b | 71% | 75% | 69% | 89% | 88% | 65% |

## AC1 de cada juiz com a referência

| Juiz | resolucao_correta | gabarito_coerente | resposta_unica | dados_suficientes | aderencia_ano_habilidade | intencao_uso |
|---|---|---|---|---|---|---|
| gaia-4b | 0.755 | 0.816 | 0.334 | 0.9 | 0.881 | 0.647 |
| gemma3-4b | 0.725 | 0.875 | 0.409 | 0.698 | 0.813 | 0.784 |
| tucano2-3.7b | 0.582 | 0.663 | 0.541 | 0.789 | 0.757 | 0.689 |
| qwen3-4b | 0.798 | 0.918 | 0.866 | 0.676 | 0.745 | 0.795 |
| s5-nano | 0.722 | 0.938 | 0.957 | 0.803 | 0.712 | 0.888 |
| qwen3.5-4b | 0.822 | 0.918 | 0.912 | -0.052 | 0.51 | 0.841 |
| amadeus-7b | 0.208 | 0.784 | -0.333 | 0.495 | 0.684 | 0.65 |
| compassverifier-3b | 0.375 | 0.796 | 0.755 | 0.691 | 0.495 | 0.808 |
| nemotron3-nano-4b | 0.859 | 0.897 | 0.679 | 0.569 | 0.501 | 0.661 |

AC1 entre os juízes de cada camada (camadas não são comparadas entre si):

- 4b (gaia-4b, gemma3-4b, tucano2-3.7b, qwen3-4b, s5-nano, qwen3.5-4b, compassverifier-3b, nemotron3-nano-4b): resolucao_correta 0.682, gabarito_coerente 0.801, resposta_unica 0.481, dados_suficientes 0.547, aderencia_ano_habilidade 0.601, intencao_uso 0.72
- 7b (amadeus-7b): só um juiz, sem AC1 entre juízes

## Par gemma3: gemma3-4b × gaia-4b

| Critério | AC1 entre o par | Aprovação (brasileiro − genérico) | IC 95% | p (Holm) |
|---|---|---|---|---|
| resolucao_correta | 0.688 | +18 p.p. | [10, 26] | 0.0 |
| gabarito_coerente | 0.77 | +15 p.p. | [8, 22] | 0.0 |
| resposta_unica | 0.101 | +10 p.p. | [-4, 25] | 0.29 |
| dados_suficientes | 0.705 | +22 p.p. | [14, 31] | 0.0 |
| aderencia_ano_habilidade | 0.913 | +5 p.p. | [0, 11] | 0.29 |
| intencao_uso | 0.748 | +12 p.p. | [4, 21] | 0.018 |

## Par qwen3: qwen3-4b × tucano2-3.7b

| Critério | AC1 entre o par | Aprovação (brasileiro − genérico) | IC 95% | p (Holm) |
|---|---|---|---|---|
| resolucao_correta | 0.734 | -6 p.p. | [-15, 1] | 0.32 |
| gabarito_coerente | 0.704 | -14 p.p. | [-22, -6] | 0.005 |
| resposta_unica | 0.537 | -16 p.p. | [-28, -6] | 0.0 |
| dados_suficientes | 0.647 | +11 p.p. | [1, 21] | 0.12 |
| aderencia_ano_habilidade | 0.794 | +5 p.p. | [-4, 12] | 0.32 |
| intencao_uso | 0.714 | -10 p.p. | [-19, -1] | 0.12 |

## Par qwen3.5: qwen3.5-4b × s5-nano

| Critério | AC1 entre o par | Aprovação (brasileiro − genérico) | IC 95% | p (Holm) |
|---|---|---|---|---|
| resolucao_correta | 0.888 | +6 p.p. | [1, 12] | 0.04 |
| gabarito_coerente | 0.937 | -1 p.p. | [-5, 2] | 1.0 |
| resposta_unica | 0.871 | +2 p.p. | [-4, 9] | 1.0 |
| dados_suficientes | 0.115 | +46 p.p. | [36, 56] | 0.0 |
| aderencia_ano_habilidade | 0.555 | +15 p.p. | [5, 25] | 0.04 |
| intencao_uso | 0.911 | +2 p.p. | [-2, 8] | 1.0 |
