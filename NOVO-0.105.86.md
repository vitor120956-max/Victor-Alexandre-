# JARVIS Android 0.105.86 — capturar o fechamento inesperado, sobreviver a ele e não tratar prateleira de canal como música

## O que o relatório de 15:05 mostrou

- `300 no 7`: **abriu sozinho** (`busca_envio_observado` #230 → `resultados_visiveis_1` → `toque_aceito`). Ponto positivo confirmado pela usuária.
- `7 dos casados` (segundo teste): apareceu de novo o diálogo **“Limpar cache para JARVIS?”**. A usuária tocou em **Cancelar** e, depois disso, o JARVIS **parou de escutar e de aceitar ordens**.
- O próprio relatório explica a paralisia: **“Acessibilidade habilitada: não”** e **“Serviço de Acessibilidade conectado: não”**; “Serviço de escuta em execução: não”, estado “Falando”. O processo do JARVIS morreu no fechamento e o serviço de Acessibilidade foi desligado pelo sistema; sem ele o JARVIS não controla app nenhum.
- O relatório também expôs títulos errados na lista: `["Canais de collab", "Acessar o canal LEGENDA FUNK"]` — prateleira de canais entrou como se fossem faixas.

## Mudanças nesta candidata

1. **O fechamento agora fica registrado no próprio app:** novo `JarvisCrashGuard` instala um handler de exceção não tratada na Activity e nos dois serviços e grava `files/voice-diagnostics/last-crash.txt` com versão, thread, exceção, causa, até 14 frames e uma classificação (memória, recursão, nó reciclado, estado inválido, permissão). O relatório passa a trazer a seção **“Último fechamento inesperado registrado”** — sem logcat, sem fala e sem tela.
2. **Falha interna não derruba mais o serviço:** `selecionarResultadoDaBusca` e `verificarResultadoTocado` ganharam envoltórios com `catch (Throwable)`; qualquer exceção vira evento `falha_interna_recuperada_*` e resposta falada honesta, em vez de fechar o app.
3. **Prateleiras e ações não são faixas:** `MediaResultChoice.isNavigationOrShelfLabel` rejeita `Canais de collab`, `Acessar o canal …`, `Ver todos`, `Reproduzir tudo`, `Shorts`, `Curtir`, `Compartilhar`, `Inscrever-se`, `Comentários` etc. Duplicatas do mesmo título (o mesmo card em nós diferentes ao subir a árvore) são removidas antes de ordenar a lista.
4. Preservados todos os gates anteriores: lista dinâmica por estrutura, ordinais sobre a lista viva sem reenviar busca, teclado/sugestões fora, sem coordenadas, `Pausar` ou áudio novo como confirmação, e abertura da página do vídeo sem afirmar áudio.

## Como sair da paralisia (importante)

1. Abra o app JARVIS novamente e inicie a escuta (o serviço foi encerrado junto com o processo).
2. Reative a Acessibilidade: **Configurações → Acessibilidade → JARVIS → ativar** (o relatório atual mostra “não”).
3. **Não** use “Limpar cache”.

## Validação local

- `npm run test:web`: 712/712.
- `npm run build:embutido`: ok, `versao.json` em `0.105.86`.
- Contratos Android: **47/47**, incluindo `test_fechamento_inesperado_fica_registrado_para_diagnostico_sem_logcat`, `test_falha_interna_da_media_nao_derruba_o_servico` e `test_prateleiras_de_canal_nao_viram_faixas_da_lista`.
- JUnit: novo `rejectsChannelShelvesAndPlayerActionsAsSongTitles`.
- CI [52777423943](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52777423943): `Build debug APK` + simulador instrumentado Android 14, head `e725521`.
- Release assinada [android-v0.105.86-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.86-auto-update), versionCode 105086, workflow [52778225898](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52778225898), com assinatura, continuidade de certificado e `android-latest` validados. Full 51.544.931 bytes; BankSafe 51.544.059 bytes.

## Limite honesto

O `JarvisCrashGuard` **registra** a causa do próximo fechamento; ele não prova a causa do fechamento de 15:05, porque nada foi capturado antes desta versão. Se o app fechar de novo, o relatório já virá com a exceção e a pilha — é isso que permite corrigir a raiz em vez de adivinhar. Continua valendo: só declarar corrigido após reteste físico de duas músicas sem fechamento e com a faixa abrindo sozinha.
