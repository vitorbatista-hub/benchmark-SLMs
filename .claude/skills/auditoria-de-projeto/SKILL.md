---
name: "auditoria-de-projeto"
description: "Analisa a pasta de um projeto e aponta desorganização, arquivos incoerentes (com o porquê), lixo, arquivos desnecessários e o que melhorar, corrigir ou ajustar."
---

# Auditoria de Projeto

Objetivo: inspecionar o diretório de um projeto e entregar um relatório claro dizendo **o que está errado, por que está errado e o que fazer**. A skill **só analisa e recomenda**. Nunca apague, mova ou renomeie nada sem o usuário pedir explicitamente.

## 1. Entender o projeto antes de julgar

Antes de chamar algo de "incoerente", descubra o que o projeto é:

- Leia README, `package.json`, `requirements.txt`/`pyproject.toml`, `pom.xml`/`build.gradle`, `composer.json`, `Cargo.toml`, `go.mod`, `Dockerfile`, `docker-compose.yml`, `.gitignore`, etc.
- Identifique: linguagem(ns), framework(s), tipo (web, mobile, API, script, trabalho acadêmico, documentação), ferramenta de build e gerenciador de pacotes.
- Verifique se é um repositório git (`git status`, `git log --oneline -5`) — isso muda o que é "lixo versionado" versus "lixo local".
- Pergunte o propósito ao usuário **só** se não der para inferir e isso mudar o veredito.

## 2. Inventário

Comandos úteis (ignore `node_modules`, `.git`, `venv` etc. na listagem estrutural):

```bash
# Estrutura (3 níveis)
find . -maxdepth 3 -not -path '*/.git/*' -not -path '*/node_modules/*' -not -path '*/venv/*' -not -path '*/.venv/*' | sort

# Tamanho por pasta
du -sh ./* ./.[!.]* 2>/dev/null | sort -h

# Maiores arquivos
find . -type f -not -path '*/.git/*' -printf '%s %p\n' | sort -nr | head -20

# Contagem por extensão
find . -type f -not -path '*/.git/*' -not -path '*/node_modules/*' | sed -n 's/.*\.\([^./]*\)$/\1/p' | sort | uniq -c | sort -nr

# Arquivos e pastas vazios
find . -type f -empty -not -path '*/.git/*'
find . -type d -empty -not -path '*/.git/*'

# Duplicados por conteúdo
find . -type f -not -path '*/.git/*' -not -path '*/node_modules/*' -exec md5sum {} + | sort | uniq -w32 -dD

# Extensão que não bate com o conteúdo real
find . -type f -not -path '*/.git/*' -not -path '*/node_modules/*' -exec file --mime-type {} + | head -200
```

Se for git, também:

```bash
git ls-files | head -300              # o que está versionado
git status --ignored --short | head   # o que está ignorado
git ls-files -ci --exclude-standard   # versionado mas deveria ser ignorado
```

## 3. Checklist de análise

### 3.1 Lixo (pode ser apagado com segurança, quase sempre)
- Arquivos de sistema: `.DS_Store`, `Thumbs.db`, `desktop.ini`, `._*`
- Temporários/backup de editor: `*~`, `*.swp`, `*.swo`, `*.bak`, `*.tmp`, `*.orig`, `*.rej`, `~$*` (Office)
- Caches: `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.cache/`, `.parcel-cache/`, `.next/cache`
- Logs soltos: `*.log`, `npm-debug.log*`, `yarn-error.log`
- Arquivos e pastas vazios sem função (exceto `.gitkeep` intencional)
- Para cada item, diga **por que** é lixo (ex.: "gerado automaticamente pelo Python ao executar; é recriado sozinho").

### 3.2 Arquivos desnecessários (depende de contexto — confirmar com o usuário)
- Artefatos de build versionados: `dist/`, `build/`, `target/`, `out/`, `*.class`, `*.o`, `*.exe`
- Dependências versionadas: `node_modules/`, `venv/`, `vendor/` (quando há lockfile)
- Duplicados exatos (mesmo hash) e quase-duplicados por nome: `final.docx`, `final2.docx`, `final_AGORA_VAI.docx`, `copia de ...`, `(1)`
- Código morto: arquivos não importados/referenciados em lugar nenhum (verifique com `grep -r "nomeDoArquivo"`)
- Dependências declaradas e não usadas; configs de ferramentas que o projeto não usa (ex.: `.eslintrc` num projeto sem JS)
- Lockfiles conflitantes (`package-lock.json` + `yarn.lock` + `pnpm-lock.yaml` juntos)
- Binários grandes (zips, vídeos, datasets, PDFs pesados) que deveriam estar fora do repositório ou em Git LFS

### 3.3 Arquivos incoerentes (explique sempre o porquê)
- **Local errado**: teste fora da pasta de testes, imagem dentro de `src/`, script SQL no meio de componentes, documentação espalhada.
- **Nomenclatura inconsistente**: mistura de `camelCase`, `snake_case`, `kebab-case`, `PascalCase` para o mesmo tipo de arquivo; mistura de idiomas (português/inglês) nos nomes; espaços, acentos ou caracteres especiais em nomes de arquivos de código.
- **Extensão errada**: conteúdo não corresponde à extensão (`file` mostra outro tipo), `.txt` que é JSON, `.js` com JSX/TypeScript.
- **Fora do escopo**: arquivo de outro projeto, trabalho de outra disciplina, arquivo pessoal.
- **Contradições de configuração**: versão de Node/Python diferente entre arquivos, porta diferente no `.env.example` e no `docker-compose`, README descrevendo comandos que não existem.
- **Segredos expostos**: `.env` versionado, chaves de API, senhas, tokens, `*.pem`, `id_rsa`, credenciais em código. Use, por exemplo:
  ```bash
  grep -rInE '(api[_-]?key|secret|password|senha|token)\s*[:=]' --exclude-dir={.git,node_modules,venv} . | head -30
  ```
  Marque como **crítico**. Não reproduza o segredo completo no relatório — mostre só o arquivo, a linha e os primeiros caracteres.

### 3.4 Organização geral e melhorias
- Estrutura segue a convenção do framework/linguagem? (ex.: `src/`, `tests/`, `docs/`, `public/`, `assets/`)
- Profundidade excessiva de pastas ou, ao contrário, tudo jogado na raiz
- Existe e está adequado: `README.md` (o que é, como instalar, como rodar), `.gitignore` coerente com a stack, `LICENSE` (se público), `.env.example` (se usa `.env`), lockfile, testes, `.editorconfig`/formatador/linter
- Arquivos gigantes que deveriam ser divididos; pastas com dezenas de arquivos sem subdivisão
- Para trabalhos acadêmicos/documentação: versões finais identificáveis, referências e anexos organizados, nada de rascunhos misturados com a entrega

## 4. Classificação

Cada achado recebe uma severidade:

- 🔴 **Crítico** — risco de segurança ou quebra (segredo exposto, config contraditória que impede rodar)
- 🟠 **Corrigir** — erro real de organização ou coerência (build versionado, arquivo no lugar errado, duplicado)
- 🟡 **Ajustar** — inconsistência ou má prática sem impacto imediato (nomenclatura, README fraco)
- 🟢 **Lixo** — pode apagar sem pensar duas vezes
- 💡 **Melhoria** — sugestão opcional

## 5. Formato do relatório

Entregue em português (salvo pedido contrário), nesta ordem:

1. **Resumo** (3–5 linhas): o que é o projeto, nota geral de organização (0–10) e os 3 problemas mais importantes.
2. **Tabela de achados**: `Severidade | Arquivo/Pasta | Problema | Por quê | Ação sugerida`. Ordene do crítico para a melhoria.
3. **Lixo detectado**: lista agrupada por tipo, com tamanho total recuperável.
4. **Estrutura sugerida** (só se a atual tiver problemas relevantes): árvore proposta.
5. **Comandos de limpeza** prontos para o usuário revisar e executar, em bloco de código. Prefira mover para `_to_delete/` em vez de `rm`, e inclua as linhas de `.gitignore` que estiverem faltando. Para coisas já versionadas, use `git rm --cached`.
6. **Próximos passos**: no máximo 3, em ordem de prioridade.

## Regras

- Não apague, mova nem edite nada sem pedido explícito. Ao executar uma limpeza pedida, liste antes exatamente o que será afetado.
- Todo achado precisa de um **porquê** concreto, não só "está errado".
- Não marque como incoerente algo que é convenção legítima da stack (ex.: `__init__.py` vazio, `.gitkeep`, `index.js` em toda pasta num projeto React).
- Em dúvida se algo é usado, diga que é dúvida e mostre como verificar, em vez de afirmar.
- Projetos grandes: analise primeiro a estrutura e os pontos críticos; não liste milhares de arquivos — agrupe por padrão.