#!/usr/bin/env bash
# Publica o instantâneo do painel (painel_publico/, de 12b_exportar_painel.py) na branch gh-pages e liga o
# GitHub Pages nela. Não toca na main nem na árvore de trabalho: usa um worktree temporário, removido no fim.
# ATENÇÃO: o Pages é público. O instantâneo traz o texto das questões e as justificativas dos juízes.
set -euo pipefail

RAIZ_PROTO="$(cd "$(dirname "$0")/.." && pwd)"
ORIGEM="$RAIZ_PROTO/painel_publico"
REPO="$(git -C "$RAIZ_PROTO" rev-parse --show-toplevel)"
BRANCH=gh-pages

[ -f "$ORIGEM/index.html" ] && [ -f "$ORIGEM/dados.json" ] || { echo "rode antes: make painel-estatico" >&2; exit 1; }

WT="$(mktemp -d)"
trap 'git -C "$REPO" worktree remove --force "$WT" 2>/dev/null || true; rm -rf "$WT"' EXIT

if git -C "$REPO" ls-remote --exit-code --heads origin "$BRANCH" >/dev/null; then
  git -C "$REPO" fetch -q origin "$BRANCH"
  git -C "$REPO" worktree add -q -B "$BRANCH" "$WT" "origin/$BRANCH"
else
  git -C "$REPO" worktree add -q --detach "$WT"
  git -C "$WT" checkout -q --orphan "$BRANCH"
  git -C "$WT" rm -rq --cached . >/dev/null
fi

# A branch só contém o instantâneo.
find "$WT" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp "$ORIGEM/index.html" "$ORIGEM/dados.json" "$ORIGEM/.nojekyll" "$WT/"

git -C "$WT" add -A
if git -C "$WT" diff --cached --quiet; then
  echo "instantâneo igual ao publicado; nada a enviar"
else
  git -C "$WT" commit -q -m "docs: publish multi-judge dashboard snapshot ($(date '+%Y-%m-%d %H:%M'))"
  git -C "$WT" push -q origin "$BRANCH"
  echo "enviado para origin/$BRANCH"
fi

# Liga o Pages na branch, se ainda não estiver ligado.
NOME="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
if ! gh api "repos/$NOME/pages" >/dev/null 2>&1; then
  gh api -X POST "repos/$NOME/pages" -f "source[branch]=$BRANCH" -f "source[path]=/" >/dev/null
  echo "GitHub Pages ligado em $BRANCH"
fi
echo "endereço: $(gh api "repos/$NOME/pages" -q .html_url)  (pode levar alguns minutos para atualizar)"
