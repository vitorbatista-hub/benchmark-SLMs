"""Converte o Tucano 2 (Qwen3 + tokenizador BPE estilo SentencePiece) para GGUF com o convert_hf_to_gguf do llama.cpp.

O Tucano 2 não publica GGUF, e o conversor do Qwen3 assume tokenizador byte-level (GPT-2), o que falha aqui. Este
script troca o set_vocab por um que grava o vocabulário como SPM ("llama"), com nota = -posição da junção BPE que
forma o token (é assim que o BPE do SentencePiece decide a ordem das junções), byte_fallback via tokens <0xNN> e sem
espaço inicial (prepend_scheme=never). A fidelidade é conferida por 10a_comparar_tokenizacao.py.

Antes de converter: confere que a revisão do repositório no Hugging Face é a fixada em REVISAO e baixa os arquivos de
tokenizador, inclusive o chat_template.jinja, que o modo --remote não baixa (sem ele o GGUF sai sem template de chat).

Roda com o Python do ambiente de conversão do llama.cpp (LLAMA_CPP, padrão ~/llama.cpp). Os argumentos são os do
convert_hf_to_gguf.py, com o repositório no lugar do diretório do modelo. Quem chama é 10a_converter_tucano2.sh.

  python 10a_converter_tucano2.py --remote Polygl0t/Tucano2-qwen-3.7B-Instruct --outtype f16 --outfile x.gguf
"""
import json
import os
import sys
from pathlib import Path

REPO = "Polygl0t/Tucano2-qwen-3.7B-Instruct"
REVISAO = "95727a44113a9507bba860cf7427aa327fc331ec"
LLAMA_CPP_COMMIT = "7a7142b20f012d06e9a351e3ab0bc9b6553b9475"
ARQUIVOS_TOKENIZADOR = ["LICENSE", "*.json", "*.md", "*.txt", "chat_template.jinja"]


def baixar_tokenizador():
    """Baixa config e tokenizador da revisão fixada (cache do HF) e devolve o diretório local."""
    from huggingface_hub import HfApi, snapshot_download

    atual = HfApi().model_info(REPO).sha
    if atual != REVISAO:
        raise SystemExit(f"{REPO} está na revisão {atual}, e o protocolo fixou {REVISAO}: confira as mudanças antes de "
                         "atualizar REVISAO (o --remote do conversor lê os pesos da revisão mais recente)")
    pasta = Path(snapshot_download(REPO, revision=REVISAO, allow_patterns=ARQUIVOS_TOKENIZADOR))
    if not (pasta / "chat_template.jinja").exists():
        raise SystemExit(f"chat_template.jinja não encontrado em {pasta}")
    return pasta


def set_vocab_tucano(self):
    import gguf

    tj = json.loads((Path(self.dir_model) / "tokenizer.json").read_text(encoding="utf-8"))
    modelo = tj["model"]
    assert modelo["type"] == "BPE" and modelo.get("byte_fallback"), "tokenizador inesperado"
    assert tj["pre_tokenizer"]["type"] == "Metaspace" and tj["pre_tokenizer"].get("prepend_scheme") == "never"

    rank: dict[str, int] = {}
    for i, m in enumerate(modelo["merges"]):
        a, b = m.split(" ", 1) if isinstance(m, str) else m
        rank.setdefault(a + b, i)

    n_vocab = self.hparams["vocab_size"]
    tokens = [f"[PAD{i}]" for i in range(n_vocab)]
    scores = [0.0] * n_vocab
    tipos = [gguf.TokenType.UNUSED] * n_vocab

    for texto, i in modelo["vocab"].items():
        tokens[i] = texto
        if texto in rank:
            scores[i] = -float(rank[texto])
        if i == 0 and texto == modelo.get("unk_token"):
            tipos[i] = gguf.TokenType.UNKNOWN
        elif texto.startswith("<0x") and len(texto) == 6 and texto.endswith(">"):
            tipos[i] = gguf.TokenType.BYTE
        else:
            tipos[i] = gguf.TokenType.NORMAL

    for t in tj["added_tokens"]:
        i = t["id"]
        tokens[i] = t["content"]
        scores[i] = 0.0
        if i == 0:
            tipos[i] = gguf.TokenType.UNKNOWN
        else:
            tipos[i] = gguf.TokenType.CONTROL if t.get("special") else gguf.TokenType.USER_DEFINED

    self.gguf_writer.add_tokenizer_model("llama")
    self.gguf_writer.add_tokenizer_pre("default")
    self.gguf_writer.add_token_list(tokens)
    self.gguf_writer.add_token_scores(scores)
    self.gguf_writer.add_token_types(tipos)
    self.gguf_writer.add_add_space_prefix(False)

    especiais = gguf.SpecialVocab(self.dir_model, n_vocab=len(tokens))
    especiais.add_to_gguf(self.gguf_writer)


def main():
    llama = Path(os.environ.get("LLAMA_CPP", Path.home() / "llama.cpp")).expanduser()
    sys.path.insert(0, str(llama))
    sys.path.insert(0, str(llama / "gguf-py"))
    import convert_hf_to_gguf as conv
    from conversion import qwen

    baixar_tokenizador()
    qwen.Qwen3Model.set_vocab = set_vocab_tucano
    conv.main()


if __name__ == "__main__":
    main()
