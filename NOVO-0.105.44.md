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
- Versão 0.105.44 incrementada para preparar a publicação assinada; CI desta candidata, merge, assinatura e publicação ainda serão registrados depois de executados. Não considerar publicada até existir confirmação do workflow e dos assets.

## Limites e teste físico

A APK publicada não instala sozinha; Android pode pedir confirmação no instalador. Esta função ainda não foi testada no aparelho. O usuário planeja retestar JARVIS com YouTube ReVanced aberto; esse teste continua pendente e não deve ser inferido de build ou publicação.
