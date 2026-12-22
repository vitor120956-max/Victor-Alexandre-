# Candidata 0.105.39 — corrigir variações e recuperar comandos de mídia fora do JARVIS

## Evidência no vídeo do Drive

Arquivo `Screen_Recording_20261222_012702_JARVIS.mp4` (41,928 s; 38.640.297 bytes). A tela mostra **JARVIS 0.105.37**. Em quadros do início, o reconhecedor exibe “entrar no YouTube revanced” e depois “ir para o”; só mais tarde aparece “Pedido parcial de abertura reconhecido; aguardando sua confirmação…”. Após a confirmação falada, o YouTube abre. A transcrição local experimental do áudio ficou ruidosa, mas indicou frases de entrar/ir/abrir o YouTube ReVanced e pedidos de música; a tela não mostra resposta do JARVIS aos pedidos posteriores com YouTube em primeiro plano. Isso comprova que a gravação foi feita numa versão anterior à 0.105.38 e não testa o patch abaixo.

## Alterações candidatas

- O parser de abertura do app passa a normalizar **entrar no**, **ir para/pra/pro/ao**, **acessar** e **iniciar** para o fluxo já existente. A mesma allowlist e a confirmação explícita antes de abrir continuam obrigatórias.
- O controle acessível de mídia aceita “botar música”, “colocar música”, “pôr música”, “tocar música”, “tocar uma música” e suas formas conjugadas sem argumento para abrir a categoria Música. Com argumento (ex.: “botar música sertaneja”), pesquisa o texto pedido, sem escolher ou tocar resultado por conta própria.
- Corrigida a perda de um pedido de mídia que o reconhecedor entrega apenas como parcial e encerra por timeout: só no estado de conversa **de mídia** e apenas em `capture-timeout`/`recognizer-timeout`, aceita uma lista restrita de comandos de mídia. Não aproveita áudio parcial de conversa do WhatsApp, confirmação de abertura ou escuta geral. O resultado passa para as mesmas verificações do serviço de Acessibilidade.
- `MediaRecorder.AudioSource.CAMCORDER` não foi alterado.

## Validação

- `npm run test:web`: 661 testes em 31 arquivos.
- Contratos Android + testes de interface embutida/web: 56 testes passaram.
- `npm run build:embutido`: 169 arquivos, 2,14 MB; maior chunk JS 494.845 bytes (<500.000).
- `npm audit`: zero vulnerabilidades; `git diff --check` passou.
- CI Android: build Full/BankSafe Debug e Release unsigned passou no run [50973588302](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50973588302).
- Publicação assinada passou no run [50974075363](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50974075363); identidade, versionCode e continuidade do certificado foram validados. Release pública [android-v0.105.39-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.39-auto-update) criada e manifesto do canal `android-latest` atualizado. APK Full: 34.820.979 bytes; BankSafe: 34.820.711 bytes.
- **Pendente apenas do lado do usuário:** instalar/receber a atualização no telefone e testar comandos ao vivo com outro app em primeiro plano. Não declarar a falha ao vivo resolvida até esse teste físico.

O foco principal permanece a voz ao vivo fora do app; a transcrição Whisper de arquivos é somente recurso auxiliar.
