---
name: "correcao-de-projeto"
description: "Corrige os problemas encontrados pela auditoria de projeto: limpa lixo, remove desnecessários, reorganiza, ajusta incoerências e aplica melhorias com segurança."
---

# Correção de Projeto

Complemento da skill **auditoria-de-projeto**. Ela encontra os problemas; esta skill **resolve**. O princípio central é: **nada se perde, nada quebra, tudo é reversível e o usuário sabe exatamente o que mudou.**

## 0. Ponto de partida

- Se já existe um relatório da auditoria nesta conversa, use-o como lista de tarefas.
- Se não existe, rode antes a análise da skill **auditoria-de-projeto** (ou, se ela não estiver disponível, faça um inventário rápido: estrutura, lixo, duplicados, segredos, `.gitignore`). Não corrija às cegas.
- Se o usuário pediu para corrigir só parte ("só o lixo", "só os críticos"), respeite o escopo.

## 1. Rede de segurança (sempre, antes de qualquer mudança)

1. **Estado inicial**: verifique se o projeto funciona *antes* de mexer — rode build/testes/execução se existirem (`npm test`, `npm run build`, `pytest`, `mvn test`, `python main.py`...). Anote o resultado. Se já estava quebrado, avise; assim ninguém culpa a correção depois.
2. **Ponto de volta**:
   - Com git: confirme que não há alterações pendentes (`git status`). Se houver, pergunte se pode fazer commit delas antes. Depois crie um branch: `git switch -c limpeza/auditoria-AAAA-MM-DD`.
   - Sem git: crie uma cópia compactada fora da pasta: `tar -czf ../backup-<projeto>-AAAA-MM-DD.tar.gz --exclude=node_modules --exclude=venv .`
3. **Pasta de quarentena**: em vez de apagar, mova para `_to_delete/` na raiz do projeto, preservando o caminho original (`_to_delete/src/utils/old.js`). Adicione `_to_delete/` ao `.gitignore`.

## 2. Plano antes de executar

Apresente ao usuário um plano agrupado em lotes, com o que cada um faz e o risco:

| Lote | O que faz | Risco | Precisa confirmar? |
|---|---|---|---|
| 🟢 Lixo | caches, temp, `.DS_Store`, logs | nenhum | não, só informar |
| 🔴 Críticos | segredos, configs que quebram | alto | **sim** |
| 🟠 Corrigir | builds/deps versionados, duplicados, arquivos fora do lugar | médio | **sim** |
| 🟡 Ajustar | nomes, README, `.gitignore`, configs | baixo/médio | sim, se renomear/mover |
| 💡 Melhorias | testes, linter, `.editorconfig`, estrutura nova | variável | **sim**, uma a uma |

O lote 🟢 pode ser executado direto. Os demais esperam aprovação (pode ser "aprova tudo"). Se o usuário disse que não vai acompanhar, execute só 🟢 e 🟡 sem renomeações, e deixe o resto como plano pronto.

## 3. Como resolver cada tipo de problema

### 🟢 Lixo
```bash
mkdir -p _to_delete
# mover preservando caminho (exemplo para __pycache__ e .DS_Store)
find . \( -name '__pycache__' -o -name '.DS_Store' -o -name 'Thumbs.db' -o -name '*.pyc' -o -name '*~' -o -name '*.swp' \) \
  -not -path './_to_delete/*' -not -path './.git/*' -print0 |
  while IFS= read -r -d '' f; do mkdir -p "_to_delete/$(dirname "$f")"; mv "$f" "_to_delete/$f"; done
```
Depois adicione os padrões ao `.gitignore` para não voltarem.

### 🔴 Segredos expostos
1. **Primeiro avise que o segredo deve ser considerado vazado** e precisa ser trocado (revogar a chave/senha no serviço de origem). Remover do código não basta se já foi para o git/GitHub. Esse passo é do usuário; liste quais serviços.
2. Mova os valores para `.env` (não versionado) e troque no código por leitura de variável de ambiente (`process.env.X`, `os.getenv("X")`, etc.).
3. Crie `.env.example` com as chaves e valores falsos.
4. Adicione `.env` ao `.gitignore` e tire do índice: `git rm --cached .env`.
5. Se o segredo está no histórico do git, explique a opção de reescrever o histórico (`git filter-repo` ou BFG), mas **não execute sem pedido explícito**: reescreve commits e exige force push. Trocar o segredo resolve o risco de qualquer forma.

### 🟠 Builds e dependências versionados
- `git rm -r --cached dist/ build/ node_modules/` (os arquivos ficam no disco, só saem do git) + linhas no `.gitignore`.
- Confira que existe lockfile e que o README explica como reinstalar (`npm install`, `pip install -r requirements.txt`).
- Lockfiles conflitantes: pergunte qual gerenciador o usuário usa e mova os outros para `_to_delete/`.

### 🟠 Duplicados
- Exatos (mesmo hash): mantenha o que está no local correto e/ou é referenciado; mova o outro para `_to_delete/`.
- Versões (`final`, `final2`, `final_AGORA_VAI`): **mostre a data e o tamanho de cada um e pergunte qual é o oficial**. Nunca adivinhe. Sugira renomear o escolhido para um nome limpo.

### 🟠 Arquivos fora do lugar / renomeações
Mover ou renomear arquivo de código **quebra importações**. Para cada um:
1. Encontre todas as referências: `grep -rn "nome-antigo" --exclude-dir={.git,node_modules,venv,_to_delete} .`
2. Mova com `git mv` (preserva histórico) ou `mv` se não houver git.
3. Atualize cada referência (imports, caminhos em configs, HTML, CSS, README, scripts de build).
4. Faça em lotes pequenos e verifique o build entre eles.

Padronize nomes conforme a convenção da linguagem (ex.: `snake_case` em Python, `PascalCase` para componentes React, `kebab-case` para arquivos web estáticos). Remova espaços e acentos de nomes de arquivos de código.

### 🟠 Código morto
Só mova para `_to_delete/` se o `grep` não achar nenhuma referência **e** o arquivo não for ponto de entrada (main, rota, script chamado por configuração, arquivo carregado por convenção do framework). Na dúvida, liste para o usuário decidir.

### 🟡 Extensão errada
Renomeie para a extensão correta e atualize referências, como acima. Se o conteúdo estiver corrompido ou vazio, informe em vez de renomear.

### 🟡 Configurações contraditórias
Descubra qual valor é o realmente usado (o que roda hoje) e alinhe os demais a ele. Se não der para saber, pergunte.

### 🟡 `.gitignore`
Acrescente as entradas faltantes da stack sem apagar as existentes. Agrupe por seção com comentários (`# Python`, `# Node`, `# SO`, `# IDE`, `# Ambiente`).

### 🟡 README
Se faltar ou estiver fraco, escreva/complete com: o que é o projeto, tecnologias, como instalar, como rodar, estrutura de pastas e (se houver) como testar. Use só informações verificadas no próprio projeto; não invente comandos.

### 💡 Melhorias
Aplique uma de cada vez e só as aprovadas: `.editorconfig`, formatador/linter básico, estrutura de testes inicial, `LICENSE`, `.env.example`. Não reformate o código inteiro sem pedido; isso gera um diff gigante e esconde as mudanças reais.

## 4. Verificação depois de cada lote

- Rode de novo o mesmo build/testes/execução do passo 1 e compare com o estado inicial.
- Se algo quebrou: desfaça o último lote (`git restore`/`git checkout -- .` ou devolva de `_to_delete/`), investigue e tente de novo menor.
- Com git, faça um commit por lote com mensagem clara: `chore: remove arquivos de cache e temporários`, `fix: remove .env do versionamento`, `refactor: move testes para tests/`. Commits só se o usuário quiser; nunca dê push sem pedido.

## 5. Relatório final

1. **Feito**: tabela `Problema | O que foi feito | Arquivos afetados`.
2. **Pendente / precisa de você**: segredos a trocar, decisões sobre duplicados, melhorias não aprovadas.
3. **Verificação**: resultado do build/testes antes × depois.
4. **Quarentena**: quantos arquivos e quanto espaço estão em `_to_delete/`, e o comando para apagar de vez quando o usuário conferir: `rm -rf _to_delete/`.
5. **Como desfazer**: o branch criado ou o arquivo de backup.

Se a skill **auditoria-de-projeto** estiver disponível, sugira rodar uma nova auditoria para confirmar que a nota subiu.

## Regras

- Nunca use `rm` direto em arquivos do usuário; sempre `_to_delete/`. A exclusão definitiva é decisão dele.
- Nunca reescreva histórico git, dê force push ou push sem pedido explícito.
- Nunca mova/renomeie código sem atualizar as referências e verificar o build.
- Nunca escolha sozinho entre versões de um mesmo documento.
- Uma mudança por motivo: não misture "limpeza" com "refatoração de lógica". Esta skill organiza; não reescreve funcionalidades.
- Se uma correção exige decisão de negócio ou de conteúdo (ex.: qual texto do TCC fica), pergunte.