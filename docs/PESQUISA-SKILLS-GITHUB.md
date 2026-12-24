# Pesquisa de skills e melhorias no GitHub

## Escopo real da pesquisa

“Todo o GitHub” não é enumerável de forma completa: há milhões de repositórios, código não indexado e diretórios que mudam continuamente. Fiz uma triagem de descoberta pelo endpoint público de busca de repositórios do GitHub, ordenada por estrelas, com as primeiras páginas destas consultas:

1. `topic:agent-skills` — 40 resultados;
2. `awesome claude skills` — 30 resultados;
3. `agent skills assistant automation` — 30 resultados.

As páginas se sobrepõem. Isso é amostragem de repositórios e metadados/descrições, **não** varredura de cada arquivo de todo o GitHub. Não clonei, instalei nem executei projetos externos. Repositórios e contagens mudam; estrelas não provam qualidade, manutenção ou segurança.

## O que já estava coberto no JARVIS

A triagem encontrou vários candidatos conhecidos que já têm adaptações locais documentadas no README e no código: `anthropics/skills`, `addyosmani/agent-skills`, `DietrichGebert/ponytail`, `morluto/rea`, `Leonxlnx/taste-skill`, `paperclipai/paperclip`, `tt-a1i/archify`, `nexu-io/open-design` e `cathrynlavery/diagram-design`. Por isso não repliquei os mesmos fluxos nem importei grandes coleções de skills cegamente. O inventário local contém **386 skills Python** após esta melhoria; esse número descreve o registro ativo, não 386 integrações externas testadas.

## Lacuna escolhida e implementação

O JARVIS já tinha `confianca.risco`, mas a entrada era texto colado. Isso não alcançava scripts e arquivos de apoio de uma skill como conjunto. O projeto [`NVIDIA/SkillSpector`](https://github.com/NVIDIA/SkillSpector) (licença Apache-2.0 declarada nos metadados do repositório) anuncia scanner para repositórios, pastas, arquivos, URLs e arquivos compactados, além de fontes adicionais de dados de vulnerabilidade. O README confirma a capacidade de receber diretórios; não usei nem instalei o programa.

Implementei uma capacidade própria, menor e estritamente local:

- `confianca.pacote` aceita o caminho exato da pasta escolhido pelo usuário;
- varre recursivamente no máximo 100 arquivos e 1 MB total, com teto de 200 KB por arquivo;
- abre somente extensões textuais allowlisted, sem rede, execução, instalação ou gravação;
- não segue symlinks, exclui pastas de dependências/cache e ignora nomes de arquivos de credenciais comuns;
- devolve achados por caminho relativo, métricas e SHA-256 de cada arquivo analisado;
- mascara no relatório o valor de padrões comuns de chave/segredo;
- declara que detecção lexical não cobre malware, dependências, payload remoto nem comportamento em runtime.

A implementação está em `server/confianca.py`, registrada na API allowlisted, e disponível como nova aba **Pacote local** na página `/confianca`. O caminho só é lido no host em que o JARVIS executa; o usuário precisa indicar a pasta explicitamente. Não apontar para pastas pessoais inteiras ou incluir segredos deliberadamente.

## Candidatos não integrados nesta rodada

- [`mvanhorn/last30days-skill`](https://github.com/mvanhorn/last30days-skill) (MIT nos metadados consultados) descreve pesquisa social recente por múltiplas fontes. JARVIS já tem busca web e análise de legendas de vídeo; uma integração social mais ampla dependeria de fontes, conectores e permissões próprios. Mantive como possibilidade, sem enviar consultas a serviços externos.
- [`K-Dense-AI/scientific-agent-skills`](https://github.com/K-Dense-AI/scientific-agent-skills) (MIT nos metadados consultados) descreve 177 skills científicas e acesso a bases especializadas. JARVIS já possui módulo de Ciência e skills para desenho/estatística/reprodutibilidade; não importei centenas de instruções sem selecionar uma necessidade concreta nem revisar conteúdo/licenças dos componentes individuais.
- Índices com milhares de skills são fontes de descoberta, não uma allowlist de confiança. Skills de terceiros continuam sendo texto inerte; o importador do JARVIS não executa seus comandos.

## Validação e limites

- `server/tests/test_confianca.py`: testes do scanner, incluindo script curto, symlink, omissão de `.env`, mascaramento de segredo, caminho inválido e endpoint da API.
- Suíte Python completa `server/tests` passou; `npm run test:web` passou com 664 testes em 33 arquivos; `npm run build:embutido` passou (179 arquivos/2,20 MB; chunk maior 495.712 bytes); manifesto e inventário foram conferidos e `git diff --check` passou.
- Android Debug CI passou no commit da implementação (`5ec8523`): [run 51520747743](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51520747743). A alteração está no [PR #6](https://github.com/vitor120956-max/Victor-Alexandre-/pull/6), mesclado no commit `e242661d05f0576f0062480a474b7074a48f093d`, e foi publicada na APK assinada 0.105.44 pelo [run 51599767532](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51599767532). O teste físico segue pendente.
- Nenhuma ferramenta ou pacote externo foi instalado; nenhuma pasta do host do usuário foi escaneada; nenhuma skill externa foi executada; nenhuma API de IA foi chamada.
- A descoberta cobre páginas de busca de repositórios com consultas amplas, mas não é auditoria exaustiva do GitHub nem recomendação de instalar os projetos citados.
