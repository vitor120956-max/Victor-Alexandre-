# Google Drive como armazenamento central do JARVIS

## Decisão e estado

O objetivo pedido é permitir que o JARVIS gerencie **as três contas Google** autorizadas: organizar também a conta pessoal (imagens, documentos e arquivos por categoria/período), usar as duas outras para dados próprios do JARVIS e encontrar duplicados. Memória, históricos, anexos e backups devem ficar na nuvem quando possível, com cache local pequeno. Esta página descreve a integração planejada; **o acesso do conector Google Drive nesta conversa ainda não conecta o APK nem o JARVIS do PC à API do Drive**.

A pasta `JARVIS-DADOS/` e as subpastas foram criadas inicialmente na conta pessoal conectada à conversa. A captura mostrou 14,71 GB de 15 GB usados; movi a pasta vazia para a lixeira do Drive (reversível). Nenhum arquivo, conversa ou segredo foi movido/enviado. O app JARVIS ainda não autenticou nenhuma conta Google.

Implementado no backend e na tela Configurações: cofre local cifrado para refresh tokens, OAuth Authorization Code + PKCE, inventário por conta, prévia conjunta somente leitura de até três contas com comparação de duplicados binários exatos por MD5/tamanho/MIME e proposta de classificação por tipo/data de envio, leitura limitada, propostas de movimentação e lixeira com confirmação de uso único. Foi acrescentado também um fluxo de cópia server-side entre duas contas conectadas: escolhe-se explicitamente arquivo, conta e pasta destino; o plano revê nomes, conta/pasta, MIME, tamanho e MD5 disponíveis; a execução exige confirmação e pede ao Google Drive criar a cópia pela API. A origem é mantida. A conta destino precisa ter acesso prévio ao arquivo; o JARVIS não compartilha nem transfere propriedade automaticamente. Há também cópia manual do blob do cofre já cifrado e backup dos dados da aplicação cifrados no cliente (AES-256-GCM/PBKDF2), em dois arquivos de nome fixo dentro de uma pasta Drive escolhida pelo usuário. No Android autônomo, o seletor Storage Access Framework deixa o usuário escolher a conta e a pasta pai; uma ação explícita cria ou reutiliza `JARVIS-SYNC-TEST` dentro dela. Também é possível vincular uma pasta existente. A ponte nativa guarda a permissão SAF, não recebe tokens e só lê/escreve os dois arquivos cifrados dentro da pasta de sync. No PC, a ação explícita cria ou reutiliza a pasta `JARVIS-SYNC-TEST` na raiz do Meu Drive da conta OAuth selecionada; depois, o inventário permite selecioná-la. Se a pasta foi criada no Android, o PC pode localizá-la pelo inventário; ambos precisam apontar para o mesmo ID/pasta. A cópia dos dados substitui a cópia remota ao enviar e substitui o estado local ao restaurar; não é sync contínua, não mescla conflitos e tem limite de 5 MiB por backup. Testes sintéticos passaram; não há teste real de sincronização no aparelho/conta. O Android ainda não oferece acesso ao cofre OAuth como identidade utilizável, nem leitura/organização geral do Drive.

## Pré-requisito para OAuth local

No Google Cloud Console, crie/selecione um projeto, habilite Google Drive API e configure a tela de consentimento. Registre um cliente OAuth **Web application** e cadastre exatamente `http://127.0.0.1:8000/api/drive/oauth/callback` como redirect autorizado. Em modo de teste, inclua as três contas como test users. Para evitar copiar segredos, a tela Configurações do JARVIS importa o JSON baixado do Google Cloud: o arquivo é enviado apenas à API local em loopback, validado e guardado no perfil local do usuário (Windows: `%LOCALAPPDATA%\JARVIS`), fora da pasta do projeto que pode estar em pendrive ou sincronizada. Os valores nunca retornam ao navegador. Como alternativa manual para instalações administradas, as variáveis estão em `.env.example`. Nunca envie o JSON ou segredos ao chat/Git.

A tela de Configurações cria um cofre cifrado com senha e inicia login Google separado por slot: `pessoal`, `jarvis_memoria` e `jarvis_arquivos`. Cada email Google só pode ser vinculado uma vez; os três slots exigem identidades distintas. O consentimento pede o escopo amplo `drive` (conteúdo e gestão de arquivos), além de email e OpenID; o callback usa POST com state + PKCE, é limitado ao loopback e o código não entra na URL de retorno. O refresh token é cifrado localmente e nunca devolvido à interface. A análise conjunta lê somente metadados em até três contas conectadas, sugere categorias por `createdTime` e cruza duplicados binários por MD5/tamanho/MIME; Google Docs/Sheets/Slides sem hash não são declarados únicos nem duplicados. A prévia conjunta não altera arquivos. Movimentações individuais na mesma conta ainda exigem proposta e confirmação; cópia entre contas exige destino escolhido, acesso prévio da conta destino à origem, revisão explícita e confirmação. É uma cópia via API, não uma mudança de proprietário nem um movimento: a origem continua na conta original. A lixeira é reversível e não há exclusão permanente. Para cópias entre dispositivos, o backup da aplicação é cifrado no navegador com frase-senha própria, e o arquivo OAuth é copiado já cifrado; nenhuma das duas operações é automática.

Operações que alteram arquivos só ocorrem após proposta e confirmação explícitas; o fluxo entre contas cria cópia e mantém a origem, enquanto mover dentro da mesma conta altera a pasta do item. Lotes de duplicados têm revisão final e enviam itens apenas à lixeira. Nenhuma operação real de cópia entre contas foi feita ou validada com conta Google nesta implementação; os testes usam mocks. O APK sem servidor ainda não faz OAuth Drive nativo.

## Regra de arquitetura

A integração de dados deve usar a **API do Google Drive**, com autorização explícita e escopo mínimo — não colocar o estado operacional inteiro em uma pasta espelhada pelo Google Drive para computador. O sincronizador de arquivos pode gerar muitas gravações e carga de CPU/disco para arquivos de histórico atualizados a cada resposta; `docs/GOOGLE-DRIVE.md` continua válido para biblioteca/repositórios grandes e para o fluxo de Drive para computador já existente.

Drive será o armazenamento em nuvem dos dados selecionados. Ainda será necessário um cache local pequeno para abrir o app, manter uma fila offline e permitir uso sem conexão; nenhum sistema pode operar offline sem armazenar localmente ao menos os dados necessários. Cache com limite, sincronização em lotes, limpeza de anexos e estado visível evitam crescimento sem controle.

## Classificação e destinos

As três contas terão autorização independente, nome amigável configurável no JARVIS e status de sync separado. A conta pessoal pode ser organizada a pedido; as outras duas ficam destinadas aos dados do JARVIS. Não replicar automaticamente todos os dados entre as três, especialmente porque há pouco espaço livre.

| Conteúdo | Destino principal proposto | Regras |
|---|---|---|
| Fotos, documentos e arquivos da conta pessoal | Conta pessoal, organizados por tipo e período | Planejar/mostrar pastas e quantidades antes de mover; manter origem identificável e desfazer via histórico do Drive quando possível |
| Notas/memória do usuário | Uma das duas contas JARVIS, `Memoria/` | formato estruturado, IDs estáveis, versão e exclusão sincronizada; cache mínimo no Android/PC |
| Histórico, processos e fatos de sessão | Conta JARVIS escolhida, `Historico/` | sincronização por lotes/segmentos, sem regravar arquivo inteiro a cada resposta; retenção/exportação a definir |
| Anexos e documentos grandes | Conta JARVIS escolhida, por categoria | abrir/baixar sob demanda, cache limitado; não enviar automaticamente tudo que o app acessa |
| Backups | Preferencialmente na segunda conta JARVIS | snapshots compactados/verificados e rotação; não duplicar todos os arquivos se faltar cota |
| Chaves/tokens | somente blob cifrado em `Cofre-Cifrado/` numa conta JARVIS | cifragem no cliente antes do upload; chave de desbloqueio separada do Drive; segredos não entram em conversa, notas, logs ou Git |
| Código-fonte e histórico de desenvolvimento | GitHub é o repositório operacional atual | commits/PRs permanecem no GitHub; publicar snapshots/releases no Drive como cópia adicional se pedido |
| OAuth/refresh tokens do próprio Drive | armazenamento seguro local do sistema/Keystore/DPAPI | nunca no Drive em claro, no bundle Android, no `.env` versionado, em logs ou no prompt |

A presença da pasta `Cofre-Cifrado/` **não** significa que segredos já estejam protegidos para upload. O formato, a derivação/recuperação da chave e o desbloqueio em vários aparelhos precisam de testes criptográficos e decisão explícita antes de mover credenciais existentes.

## Sincronização e conflitos

1. Escolher a pasta pelo fluxo do seletor do Google/Drive ou validar a autorização de uma pasta explicitamente escolhida. Não buscar nem varrer o Drive inteiro.
2. Guardar um manifesto pequeno com IDs de arquivos, versão de schema, checksum, versão remota e horário da última sync. Não colocar conteúdo secreto nos metadados.
3. Salvar alterações locais em fila durável mínima; enviar em lotes quando a rede voltar. Idempotency keys e SHA-256 evitam uploads repetidos.
4. Usar revisões/ETags para detectar alteração concorrente. Nunca sobrescrever silenciosamente: manter cópia conflitante, explicar e pedir escolha quando houver duas edições.
5. Preferir um arquivo por segmento de histórico com tamanho limitado; compactar/rotacionar segmentos antigos. Não fazer upload de arquivo a cada mensagem.
6. Downloads sob demanda e cache LRU com limite de bytes/dias, botão de limpar cache e indicador do que está disponível offline.
7. Remoção ou desconexão deve explicar que apagar cache local não apaga a cópia do Drive, e vice-versa; remoções remotas precisam de confirmação.

## Organização pessoal e limpeza de duplicados

- Listar por tipo MIME e datas (`createdTime`/`modifiedTime`), com pastas planejadas por categoria e ano/mês; preservar a estrutura atual e mostrar antes/depois, contagem e espaço estimado.
- Primeira etapa é somente leitura e gera um plano. Mover arquivos só depois de aprovação explícita do plano; manter mapeamento de origem/destino e uma forma de desfazer.
- Decisão do dono: detectar **somente duplicados exatos**, usando hash do conteúdo (quando disponível), tamanho e tipo; não usar apenas nome ou data. Mesmo nome não prova duplicidade.
- Não incluir busca de fotos visualmente parecidas nem documentos com versões diferentes nesta limpeza; não apagar arquivos que apenas parecem semelhantes.
- Exibir grupos candidatos com nome, conta, caminho, tamanho, data e motivo da correspondência; preservar por padrão o original mais antigo/maior resolução, mas deixar o usuário escolher.
- Para excluir duplicados: selecionar as cópias específicas (máximo 1.000 por lote), mostrar a lista completa validada pelo Google e pedir uma confirmação final para aquele lote. O JARVIS bloqueia a seleção de todas as cópias de um grupo; a lixeira é reversível e não há exclusão permanente. Falhas parciais são discriminadas e exigem atualizar o inventário antes de tentar de novo.

## Segurança e consentimento

- OAuth pelo provedor Google, sem solicitar senha/token no chat. O app recebe permissões só após consentimento do dono e deve permitir revogar/desconectar.
- Usar menor escopo viável (preferir acesso aos arquivos criados/abertos pelo app; se a seleção de uma pasta preexistente exigir outro escopo, justificar e expor esse limite).
- Não tornar arquivos públicos nem alterar compartilhamento automaticamente. Herdar permissões da pasta selecionada e mostrar a conta/pasta ativa.
- Históricos podem conter dados pessoais ou credenciais coladas sem querer: aplicar redação de segredos antes de sincronizar e permitir apagar/exportar.
- Backup de cofre cifrado pode ir ao Drive; senha/chave de recuperação não pode acompanhar o arquivo nem ser salva no mesmo Drive.
- Testar revogação, conta errada, aparelho perdido, conta sem rede, quota cheia, sync parcial e restauração antes de usar como fonte principal.

## Etapas de implementação

1. Mapear os formatos reais atuais de memória, conversa, configurações e backup; medir tamanhos e dados sensíveis.
2. **Implementado, aguardando configuração local:** OAuth por PKCE, até 20 slots e cofre cifrado de refresh tokens; escopo `drive` para leitura e gestão. Configurar o cliente no Google Cloud e autorizar contas em cada aparelho que suportar OAuth.
3. **Implementado e testado com mocks, sem conta real:** inventário individual e análise somente leitura de até três contas ao mesmo tempo; cria grupos de duplicados binários exatos por MD5/tamanho/MIME e sugere pastas por tipo e `createdTime`. Google Docs/Sheets/Slides sem hash são explicitamente não verificados; nenhum arquivo é alterado nesta etapa.
4. **Implementado e coberto por testes sintéticos:** seleção de arquivo/pasta e confirmação da movimentação na mesma conta; cópia entre contas com destino selecionado, acesso prévio validado, revisão/confirmação de uso único e cópia server-side via Google Drive API. A cópia mantém o original; não transfere propriedade. Ainda sem cópia em lote, relatório durável nem histórico para desfazer. Nenhuma conta real foi usada para validar.
5. **Implementado parcialmente:** grupos de duplicados exatos podem ser selecionados em sequência, com lote de até 1.000 cópias, revisão da lista completa e confirmação explícita; o JARVIS preserva pelo menos uma cópia de cada grupo. A lixeira é reversível e exclusão permanente não existe.
6. **Pendente:** sync contínua/merge de memória, histórico segmentado, anexos sob demanda, cache/offline e resolução de conflitos.
7. **Implementado como cópia manual:** backup/restauração do estado principal do workspace cifrado no navegador e do blob cifrado do cofre; sem rotação, fila offline ou negociação de conflitos.
8. **Implementado no código, ainda sem teste físico:** o APK Android pode selecionar uma pasta via SAF e trocar os mesmos arquivos cifrados manualmente. Ainda faltam instalar/buildar a prévia, conectar a mesma conta/pasta em PC e celular e validar envio/restauração reais. OAuth direto para operações gerais de Drive continua restrito ao backend do PC.

## Critérios para migrar dados

- O app informa exatamente conta, pasta, bytes e categorias antes de sincronizar pela primeira vez; o inventário das três contas é separado.
- Organização pessoal começa com prévia somente leitura; mover ou enviar arquivos exige aprovação com resumo de origem/destino e tem caminho de desfazer.
- Duplicados exatos são comparados por conteúdo; arquivos parecidos ficam fora do escopo. Só itens explicitamente selecionados vão para a lixeira após confirmação final; exclusão permanente não é padrão.
- Nenhuma migração remove a origem local até validar contagem, tamanho, checksum e leitura de volta no Drive; a remoção exige aprovação separada.
- O app funciona offline com o cache declarado, mantém fila sem perda e resolve conflitos sem sobrescrita silenciosa.
- O teste de armazenamento demonstra limite do cache e restauração do Drive em outro aparelho autorizado.
- Testes varrem requests, respostas, console, logs, backups e histórico para garantir que segredos em claro e tokens OAuth não foram enviados.
- A UI nunca diz “sincronizado” quando há itens pendentes, erro de permissão ou upload parcial.
