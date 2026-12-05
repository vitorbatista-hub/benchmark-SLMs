"""Confere se o GGUF do Tucano 2 tokeniza igual ao tokenizador original (Hugging Face).

Compara, token a token, textos de teste (acentos, espaços, quebras de linha, emoji, números, tokens de chat) e as 80
questões finais. Sai com código 1 se algum texto diferir: nesse caso a conversão não serve como juiz.

Roda com o Python do ambiente de conversão do llama.cpp (precisa de transformers). Quem chama é 10a_converter_tucano2.sh.

  python 10a_comparar_tokenizacao.py --gguf tucano-vocab.gguf --llama-tokenize ~/llama.cpp/build/bin/llama-tokenize
"""
import argparse
import json
import subprocess
import sys
from importlib import import_module
from pathlib import Path

from comum import DADOS, ler_jsonl

conversor = import_module("10a_converter_tucano2")

TEXTOS = ["Olá, mundo!", "  dois espaços no início", "Ação, coração, pão — ã õ ç é ê à", "Emoji 🐦 e ℝ símbolo ∑",
          "linha1\nlinha2\n\n\tTab", "x² + 3x = 10; 1.234,56",
          "<|im_start|>user\nQuanto é 7×8?<|im_end|>\n<|im_start|>assistant\n"]


def tokens_gguf(llama_tokenize, gguf, texto):
    saida = subprocess.run([str(llama_tokenize), "-m", str(gguf), "--stdin", "--ids", "--log-disable"],
                           input=texto, capture_output=True, text=True, check=True).stdout
    return json.loads(saida.strip().splitlines()[-1])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gguf", required=True, type=Path, help="GGUF convertido (basta o --vocab-only)")
    ap.add_argument("--llama-tokenize", required=True, type=Path)
    a = ap.parse_args()

    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(conversor.baixar_tokenizador())
    textos = TEXTOS + [json.dumps(r, ensure_ascii=False) for r in ler_jsonl(DADOS / "geracoes" / "questoes_80.jsonl")]
    iguais = 0
    for t in textos:
        hf, ll = tok.encode(t, add_special_tokens=False), tokens_gguf(a.llama_tokenize, a.gguf, t)
        if hf == ll:
            iguais += 1
            continue
        i = next((k for k, (x, y) in enumerate(zip(hf, ll)) if x != y), min(len(hf), len(ll)))
        print(f"DIFERE {t[:60]!r}: HF {len(hf)} tokens, GGUF {len(ll)}; posição {i}: "
              f"{tok.convert_ids_to_tokens(hf[i:i + 4])} × {tok.convert_ids_to_tokens(ll[i:i + 4])}")
    print(f"tokenização idêntica em {iguais}/{len(textos)} textos")
    sys.exit(0 if iguais == len(textos) else 1)


if __name__ == "__main__":
    main()
