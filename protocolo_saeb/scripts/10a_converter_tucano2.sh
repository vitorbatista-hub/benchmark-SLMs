#!/usr/bin/env bash
# Gera o juiz tucano2-3.7b no Ollama: Tucano 2 3.7B Instruct (Hugging Face) -> GGUF f16 -> Q4_K_M -> `ollama create`.
# O Tucano 2 não publica GGUF e o conversor padrão do llama.cpp falha no tokenizador dele: veja 10a_converter_tucano2.py.
#
# Passos:
#   1. llama.cpp no commit fixado (LLAMA_CPP, padrão ~/llama.cpp): clona e compila llama-quantize e llama-tokenize se
#      faltar; cria o ambiente de conversão (.venv-conv) se faltar.
#   2. Converte só o vocabulário e confere a tokenização contra o original (10a_comparar_tokenizacao.py). Se diferir, para.
#   3. Converte os pesos lendo-os direto do Hugging Face (--remote, sem baixar os safetensors), quantiza para Q4_K_M,
#      apaga o f16, cria o modelo no Ollama e apaga o GGUF. O disco pico é de ~7,5 GB (f16) + ~2,5 GB (Q4_K_M).
#
#   ./10a_converter_tucano2.sh
set -euo pipefail
cd "$(dirname "$0")"
SCRIPTS=$PWD
LLAMA_CPP=$(realpath -m "${LLAMA_CPP:-$HOME/llama.cpp}")
export LLAMA_CPP
COMMIT=$(sed -n 's/^LLAMA_CPP_COMMIT = "\(.*\)"/\1/p' 10a_converter_tucano2.py)
REPO=$(sed -n 's/^REPO = "\(.*\)"/\1/p' 10a_converter_tucano2.py)
NOME_OLLAMA=tucano2-3.7b-instruct:q4_K_M
TRABALHO=$(mktemp -d "$HOME/tucano2-gguf.XXXXXX")
trap 'rm -rf "$TRABALHO"' EXIT
etapa() { echo "=== $(date '+%F %T') $*"; }

etapa "llama.cpp em $LLAMA_CPP (commit fixado ${COMMIT:0:7})"
if [ ! -d "$LLAMA_CPP" ]; then
  git clone https://github.com/ggml-org/llama.cpp "$LLAMA_CPP"
  git -C "$LLAMA_CPP" checkout --quiet "$COMMIT"
fi
ATUAL=$(git -C "$LLAMA_CPP" rev-parse HEAD)
if [ "$ATUAL" != "$COMMIT" ]; then
  echo "!!! $LLAMA_CPP está no commit $ATUAL; o protocolo fixou $COMMIT (git -C $LLAMA_CPP checkout $COMMIT)" >&2
  exit 1
fi
if [ ! -x "$LLAMA_CPP/build/bin/llama-quantize" ] || [ ! -x "$LLAMA_CPP/build/bin/llama-tokenize" ]; then
  # compiladores explícitos: um `cc` no PATH que não seja o gcc (ex.: um script do usuário) quebra o CMake
  cmake -S "$LLAMA_CPP" -B "$LLAMA_CPP/build" -DCMAKE_C_COMPILER=/usr/bin/gcc -DCMAKE_CXX_COMPILER=/usr/bin/g++
  cmake --build "$LLAMA_CPP/build" --config Release -j "$(nproc)" --target llama-quantize llama-tokenize
fi
PYCONV=$LLAMA_CPP/.venv-conv/bin/python
if [ ! -x "$PYCONV" ]; then
  python3 -m venv "$LLAMA_CPP/.venv-conv"
  "$PYCONV" -m pip install -q -r "$LLAMA_CPP/requirements/requirements-convert_hf_to_gguf.txt" transformers
fi

etapa "conferência da tokenização"
"$PYCONV" 10a_converter_tucano2.py --remote "$REPO" --vocab-only --outfile "$TRABALHO/vocab.gguf" 2>&1 | tail -2
"$PYCONV" 10a_comparar_tokenizacao.py --gguf "$TRABALHO/vocab.gguf" --llama-tokenize "$LLAMA_CPP/build/bin/llama-tokenize"

etapa "conversão f16"
"$PYCONV" 10a_converter_tucano2.py --remote "$REPO" --outtype f16 --outfile "$TRABALHO/f16.gguf" 2>&1 \
  | grep -vE "^INFO:hf-to-gguf:(blk|output|token_embd)"
df -h "$HOME" | tail -1

etapa "quantização Q4_K_M"
"$LLAMA_CPP/build/bin/llama-quantize" "$TRABALHO/f16.gguf" "$TRABALHO/q4_K_M.gguf" Q4_K_M 2>&1 | tail -4
rm "$TRABALHO/f16.gguf"
sha256sum "$TRABALHO/q4_K_M.gguf"

etapa "ollama create $NOME_OLLAMA"
echo "FROM $TRABALHO/q4_K_M.gguf" > "$TRABALHO/Modelfile"
ollama create "$NOME_OLLAMA" -f "$TRABALHO/Modelfile" 2>&1 | tail -2
etapa "OK: $NOME_OLLAMA (o GGUF intermediário foi apagado)"
