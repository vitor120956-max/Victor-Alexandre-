# JARVIS 0.105.45 — corrige a fonte de atualização do PC

## Problema observado

No Windows, em instalação ZIP sem `.git`, o usuário recebeu a versão remota 0.105.16 (83 arquivos/34,4 MB); 64 downloads individuais falharam com 404 em uma branch temporária antiga, incluindo um arquivo `google_drive/...zip`. O atualizador então iniciou um fallback pelo ZIP dessa mesma fonte, extraiu 894 arquivos e começou a copiar 854 sobre `D:\JARVIS`; o usuário cancelou em 4/854. Não há confirmação de quais arquivos locais foram substituídos, então essa instalação deve ser conferida/reparada antes de considerá-la consistente.

## Mudanças implementadas

- `server/atualizacao.py`: base padrão, API de conteúdo e codeload agora usam a branch estável `main`; URL antiga padrão gravada em `.env` migra para `main`, enquanto URL customizada de fork segue respeitada.
- O comparador de versões bloqueia manifesto semver mais antigo antes de calcular arquivos para baixar. `atualizar.bat` trata esse caso com código de saída próprio, para e não tenta o ZIP regressivo.
- `atualizar.bat`, `atualizar-baixar.ps1` e `consertar-arquivos.bat` usam `main`. A cópia por ZIP informa corretamente que `.bat`/`.ps1` são preservados e não se atualizam automaticamente durante a própria execução.
- README, guia de pendrive, `.env.example` e Palácio foram atualizados; testes cobrem `main`, migração da URL, proteção contra downgrade, CLI e scripts Windows.

## Validação, PR e publicação

- `.venv/bin/python -m pytest server/tests -q`: suíte Python completa chegou a 100% e terminou com exit 0; skips opcionais previstos e avisos de depreciação Starlette/Pillow.
- `server/tests/test_atualizacao.py` e `server/tests/test_atualizador.py`: testes focados do update passaram, incluindo versão antiga, URLs e CLI; um teste de parser PowerShell foi pulado por depender do parser opcional.
- `npm run test:web`: 664 testes em 33 arquivos passaram. `npm run build:embutido`: 179 arquivos, 2,20 MB; maior chunk 495.712 bytes. `npm audit --omit=dev`: zero vulnerabilidades.
- Manifesto (1.109 arquivos), inventário de skills e `git -c core.whitespace=cr-at-eol diff --check` passaram.
- CI Android, PR/merge e workflow assinado serão acrescentados após confirmação. Não declarar 0.105.45 publicada até confirmar a release e o canal `android-latest` via GitHub.

## Recuperação única da instalação ZIP antiga

O atualizador em uma cópia antiga ainda pode conter a referência obsoleta e não consegue atualizar seus próprios `.bat`/`.ps1`. Depois que a 0.105.45 estiver publicada, fechar JARVIS e seus processos de atualização; baixar o ZIP de `main`, extrair em pasta temporária e copiar a árvore por cima da instalação, preservando `.env`, `storage`, `.venv`, `node_modules` e `.git`. Depois rodar `conferir-versao.bat`/`consertar-arquivos.bat` e iniciar JARVIS. O usuário ainda precisa realizar essa recuperação e confirmar o estado no PC; a publicação não altera a máquina remotamente.
