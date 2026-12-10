#!/usr/bin/env python3
"""Levantamento das pendências do projeto, só leitura (não altera nada).

Uso: python3 .claude/skills/verificar-pendencias/pendencias.py   (de qualquer pasta do repositório)
Seções: rodada de juízes, sondas de sanidade, processos e modelos no Ollama, disco,
integridade dos arquivos congelados, git e TODOs no código.
"""
import hashlib
import json
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
PS = RAIZ / "protocolo_saeb"
AUTO = PS / "dados/avaliacao_auto"


def ler_jsonl(p):
    if not p.exists():
        return []
    linhas = []
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip():
            try:
                linhas.append(json.loads(l))
            except json.JSONDecodeError:
                pass
    return linhas


def rodar(cmd, cwd=RAIZ):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=30)
        return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


def titulo(t):
    print(f"\n## {t}")


def juizes_esperados():
    cfg = PS / "config/juizes_multijuiz.json"
    if not cfg.exists():
        return []
    return [(j["rotulo"], j["modelo"]) for j in json.loads(cfg.read_text(encoding="utf-8"))["juizes"]]


def rodada_juizes():
    titulo("Rodada multijuiz (G-Eval das 80 questões)")
    n_itens = len(ler_jsonl(PS / "dados/geracoes/questoes_80.jsonl"))
    criterios = json.loads((PS / "config/criterios.json").read_text(encoding="utf-8"))
    criterios = criterios.get("criterios", criterios) if isinstance(criterios, dict) else criterios
    esperado = n_itens * len(criterios)
    linhas = ler_jsonl(AUTO / "multijuiz.jsonl")
    pares = defaultdict(set)
    versoes = defaultdict(set)
    for r in linhas:
        pares[r["rotulo"]].add((r["item_id"], r["criterio"]))
        versoes[r["rotulo"]].add(r.get("versao"))
    san = defaultdict(list)
    for r in ler_jsonl(AUTO / "multijuiz_sanidade.jsonl"):
        san[r["rotulo"]].append(r.get("passou"))
    print(f"Esperado por juiz: {n_itens} questões × {len(criterios)} critérios = {esperado} pares")
    rotulos = [r for r, _ in juizes_esperados()] or sorted(pares)
    for rot in rotulos + sorted(set(pares) - set(rotulos)):
        feitos = len(pares.get(rot, ()))
        s = san.get(rot)
        sonda = f"sondas {sum(map(bool, s))}/{len(s)}" if s else "sondas não rodadas"
        estado = "COMPLETO" if feitos >= esperado else ("PARCIAL" if feitos else "PENDENTE")
        extra = f" | versões {sorted(map(str, versoes[rot]))}" if len(versoes[rot]) > 1 else ""
        print(f"- {rot:14} {feitos:4}/{esperado} {estado:9} | {sonda}{extra}")
    if not (PS / "resultados/multijuiz.md").exists():
        print("- resultados/multijuiz.md ainda não existe (rodar 11_analisar_multijuiz.py)")
    elif linhas and (AUTO / "multijuiz.jsonl").stat().st_mtime > (PS / "resultados/multijuiz.md").stat().st_mtime:
        print("- resultados/multijuiz.md está DESATUALIZADO em relação a multijuiz.jsonl")
    if (PS / "scripts/11b_tabelas_protocolo.py").exists() and (PS / ".venv/bin/python").exists():
        conferido = rodar([str(PS / ".venv/bin/python"), "11b_tabelas_protocolo.py", "--conferir"], cwd=PS / "scripts")
        for l in (conferido or "").splitlines():
            if "DESATUALIZADO" in l or l.startswith("AVISO"):
                print(f"- {l}")
    log = PS / "logs/multijuiz.log"
    if log.exists():
        cauda = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()][-3:]
        print("Últimas linhas do log:")
        for l in cauda:
            print(f"    {l[:160]}")


def processos_e_ollama():
    titulo("Processos e Ollama")
    ps = rodar(["pgrep", "-af", "10_deepeval_multijuiz|10_rodar_juizes|03_geval|ollama pull"]) or ""
    ps = [l for l in ps.splitlines() if "pgrep" not in l]
    print("- Em execução:" if ps else "- Nenhuma rodada de avaliação em execução.")
    for l in ps:
        print(f"    {l[:160]}")
    lista = rodar(["ollama", "list"])
    if lista is None:
        print("- Ollama não respondeu (serviço parado?).")
    else:
        modelos = lista.splitlines()[1:]
        print(f"- Modelos baixados no Ollama: {len(modelos)}")
        for m in modelos:
            print(f"    {m}")
        if len(modelos) > 1 and not ps:
            print("  ATENÇÃO: regra do projeto é um modelo por vez; há modelos sobrando.")
    livre = shutil.disk_usage(RAIZ).free / 1e9
    print(f"- Disco livre: {livre:.1f} GB" + ("  (BAIXO)" if livre < 6 else ""))


def congelados():
    titulo("Arquivos congelados (config/CONGELADO.json)")
    p = PS / "config/CONGELADO.json"
    if not p.exists():
        print("- CONGELADO.json não existe.")
        return
    man = json.loads(p.read_text(encoding="utf-8"))
    divergentes, faltando = [], []
    for rel, h in man.get("arquivos", {}).items():
        f = PS / rel
        if not f.exists():
            faltando.append(rel)
        elif hashlib.sha256(f.read_bytes()).hexdigest() != h:
            divergentes.append(rel)
    total = len(man.get("arquivos", {}))
    print(f"- {total - len(divergentes) - len(faltando)}/{total} arquivos batem com o selo "
          f"(congelado em {man.get('congelado_em')}).")
    for rel in divergentes:
        print(f"    ALTERADO: {rel}")
    for rel in faltando:
        print(f"    FALTANDO: {rel}")


def git():
    titulo("Git")
    st = rodar(["git", "status", "--porcelain"])
    if st is None:
        print("- git indisponível.")
        return
    linhas = st.splitlines()
    c = Counter("novo" if l.startswith("??") else "modificado" for l in linhas)
    print(f"- {len(linhas)} arquivos fora de commit ({dict(c)})" if linhas else "- Árvore limpa.")
    for l in linhas[:30]:
        print(f"    {l}")
    sem_push = rodar(["git", "log", "--oneline", "@{u}..HEAD"])
    if sem_push:
        print(f"- Commits sem push: {len(sem_push.splitlines())}")


def todos():
    titulo("TODO / FIXME no código")
    achados = rodar(["git", "grep", "-nIE", r"\b(TODO|FIXME|XXX|PENDENTE)\b", "--",
                     "*.py", "*.sh", "*.md", "Makefile", ":!.claude/skills/verificar-pendencias/*"])
    print("\n".join(f"    {l[:160]}" for l in achados.splitlines()[:30]) if achados else "- Nenhum.")


if __name__ == "__main__":
    print(f"# Pendências — {RAIZ.name}")
    for secao in (rodada_juizes, processos_e_ollama, congelados, git, todos):
        try:
            secao()
        except Exception as e:  # uma seção quebrada não impede as outras
            print(f"- erro nesta seção: {e!r}")
