#!/usr/bin/env bash
# Roda 10_deepeval_multijuiz.py para cada juiz de config/juizes_multijuiz.json, um por vez: baixa no Ollama (ou cria
# pelo alvo `preparo` do Makefile, quando o modelo não pode ser baixado), avalia as 80 questões e remove o modelo para
# liberar disco (o script retoma, então rodar de novo só completa o que faltou).
#   ./10_rodar_juizes.sh                   # todos os juízes do config
#   ./10_rodar_juizes.sh s5-nano gaia-4b   # só esses rótulos
# Para manter os modelos baixados: MANTER=1 ./10_rodar_juizes.sh
# Rodadas de medição de tempo e tokens (grava em multijuiz_rodadas.jsonl): RODADAS=5 ./10_rodar_juizes.sh
set -uo pipefail
cd "$(dirname "$0")"
PY=../.venv/bin/python

# rótulo | modelo no Ollama | grupo | par | preparo (vazio se dá para baixar)
mapfile -t JUIZES < <($PY - <<'EOF'
import json
for j in json.load(open("../config/juizes_multijuiz.json", encoding="utf-8"))["juizes"]:
    print("|".join([j["rotulo"], j["modelo"], j["grupo"], j["par"] or "", j.get("preparo") or ""]))
EOF
)
[ ${#JUIZES[@]} -gt 0 ] || { echo "!!! nenhum juiz em config/juizes_multijuiz.json"; exit 1; }

for pedido in "$@"; do
  printf '%s\n' "${JUIZES[@]}" | grep -q "^$pedido|" || echo "!!! rótulo $pedido não está em config/juizes_multijuiz.json"
done

for linha in "${JUIZES[@]}"; do
  IFS='|' read -r rotulo modelo grupo par preparo <<< "$linha"
  if [ $# -gt 0 ] && [[ ! " $* " == *" $rotulo "* ]]; then continue; fi
  echo "=== $(date '+%F %T') $rotulo ($modelo)"
  if ! ollama show "$modelo" >/dev/null 2>&1; then
    if [ -n "$preparo" ]; then
      make -C .. "$preparo" || { echo "!!! make $preparo falhou, pulando $rotulo"; continue; }
    else
      ollama pull "$modelo" || { echo "!!! não consegui baixar $modelo, pulando"; continue; }
    fi
  fi
  if [ -n "${RODADAS:-}" ]; then
    for n in $(seq 1 "$RODADAS"); do
      echo "--- rodada $n/$RODADAS"
      $PY 10_deepeval_multijuiz.py --juiz-modelo "$modelo" --rotulo "$rotulo" --grupo "$grupo" ${par:+--par "$par"} --rodada "$n"
    done
  else
    $PY 10_deepeval_multijuiz.py --juiz-modelo "$modelo" --rotulo "$rotulo" --grupo "$grupo" ${par:+--par "$par"}
  fi
  [ "${MANTER:-0}" = "1" ] || ollama rm "$modelo"
done
echo "=== $(date '+%F %T') fim"
