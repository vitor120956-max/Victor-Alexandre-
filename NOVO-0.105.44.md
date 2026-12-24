# JARVIS 0.105.44 — scanner local de pacotes de skills

## Escopo da candidata

Esta candidata leva para a APK assinada a função `confianca.pacote`, já mesclada em `main` pelo PR #6. A interface Confiança tem a aba “Pacote local”; o usuário indica uma pasta a ser inspecionada e recebe achados, caminhos relativos e SHA-256.

## Mudanças funcionais incluídas

- Lê somente extensões textuais allowlisted, com limites de 100 arquivos, 200 KB por arquivo e 1 MB total.
- Não segue links simbólicos, não acessa rede, não modifica nem executa o conteúdo. Ignora diretórios comuns de dependências/cache e nomes frequentes de arquivos de credenciais; mascara padrões comuns de segredos no relatório.
- Relatório lexical com hash e achados: não é antivírus/certificação de segurança e não analisa execução, dependências ou comportamento em runtime.
- Implementação própria e restrita; nenhum programa/skill de terceiros foi instalado, executado ou copiado.

## Validação conhecida antes da publicação

- Implementação original (`5ec8523`): suíte Python completa, testes web 664/33, build embutido, manifesto/inventário e `git diff --check` passaram. Android Debug Full/BankSafe passou em [51520747743](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51520747743); documentação posterior passou no [51521201169](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51521201169).
- Candidata 0.105.44: `npm run test:web` passou (664 testes/33 arquivos); scanner + atualização passaram (144 testes); build TypeScript/embutido passou (179 arquivos, 2,20 MB; maior chunk 495.712 bytes); `npm audit --omit=dev` zero vulnerabilidades; manifesto (1.108 arquivos), inventário e `git diff --check` conferidos. A tentativa da suíte Python completa foi interrompida pelo limite de 420 s após chegar a 58%, sem resultado final; portanto não é registrada como sucesso nesta candidata.
- A autorização permanente para PR/merge/publicação e os critérios de registro foram anotados no [`Palácio de memória`](docs/PALACIO_DE_MEMORIA.md).
- CI Android Full/BankSafe Debug passou no [run 51599295024](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51599295024) para o commit `5c359f56723dbcfc266369486edf1996ed05fd26`. PR [#7](https://github.com/vitor120956-max/Victor-Alexandre-/pull/7) foi mesclado em `dd1f08b1731fd1fb9947ee039014853c576cc99e`.
- Publicação assinada passou no [run 51599767532](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51599767532): secrets disponíveis; Full e BankSafe compiladas; identidade/versão conferidas; continuidade do certificado estável confirmada; release e `android-latest` atualizados.
- **Publicada:** [JARVIS Android 0.105.44](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.44-auto-update), tag `android-v0.105.44-auto-update`, 2026-12-24. APK Full `jarvis-android.apk`, 34.908.903 bytes, SHA-256 informado pela API de assets do GitHub: `c8e303592e290da48f438c2f5af238ee8cc14a931fa8de16b98f8972521b4e12`. BankSafe `jarvis-android-banksafe.apk`, 34.908.755 bytes, SHA-256 `37612bc5acd31470ce390566e548a40c78402c64e06656d161dfb68c0463458c`. Manifesto de release/canal 244 bytes, SHA-256 `5b15c20b1ef93a393fc7c66aa445c58f31ed1e9f455983ebabd5e0a6f2ddc9a1` conforme metadados dos assets.
- O `gh release download` não conseguiu ler o manifesto via endpoint de assets (EOF); os metadados da API confirmam os assets publicados nos dois canais e seus digests, mas não foi possível verificar o conteúdo baixado do manifesto nesta sessão.

## Limites e teste físico

A APK publicada não instala sozinha; Android pode pedir confirmação no instalador. Esta função ainda não foi testada no aparelho. O usuário planeja retestar JARVIS com YouTube ReVanced aberto; esse teste continua pendente e não deve ser inferido de build ou publicação.
