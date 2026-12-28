# Android 0.105.65 — envio IME, primeira opção e próximas escolhas de mídia

## Relato físico 0.105.64 e limites da evidência

O usuário confirma que pediu a faixa “Arraso”; o texto apareceu na barra de pesquisa do YouTube ReVanced, mas não foi submetido, então nenhum resultado apareceu. Em seguida, autorizou o JARVIS a escolher a primeira opção acessível e, se ele disser “pula” ou “troca”, tentar a próxima opção da mesma pesquisa; para um gênero como funk, escolher a primeira opção correspondente.

O diário `73031f14` indica API 36, permissão concedida, Acessibilidade habilitada/conectada, CAMCORDER com 355 intervalos PCM, pico de sessão 73%, zeros 0; Android não informou a rota e listou 0 microfones ativos. T18/T19/T20 tiveram fala detectada, parciais e resultado final vazio/no-match; T19 atingiu parcial de 41 caracteres. T21 foi encerrada por `target_app_changed` e `chat_end`, com parada explícita aceita; serviço desligado no fim. Nenhum destes dados prova o texto reconhecido ou a rota física.

O resumo automático atribui a falha ao ASR antes do roteamento porque não encontra final utilizável. A observação do usuário confirma que o texto chegou à barra, mas a janela retida continha 300 eventos (#1720–2019) e não mostra eventos de busca/envio. As tentativas e parciais repetidos podem ter eliminado eventos antigos de busca do buffer; portanto, não inferir se a string submetida era correta nem se o JARVIS clicou no botão. Causa provável do “texto na caixa, sem busca” pelo código: depois de ACTION_SET_TEXT, a versão anterior só tentava botão Busca/Pesquisar/Search acessível e não acionava a ação de teclado IME_ENTER.

## Mudanças candidatas

- Após preencher o único campo de busca semântico, tentar `ACTION_IME_ENTER` se o botão de busca acessível único não aceitar o clique. O diário registra aceitação/recusa e envio sem gravar texto.
- Nas buscas que retornam vários resultados acessíveis correspondentes, selecionar a primeira opção em ordem visual, conforme pedido explícito do usuário. Ordenar por posição vertical e manter até quatro resultados acessíveis para escolher a próxima.
- Guardar a consulta apenas em memória durante a conversa. “Pula”, “pular”, “pule”, “troca”, “trocar” ou “troque” refaz a mesma busca e solicita a próxima opção acessível. Sem resultado/sem árvore acessível, não inventar faixa nem clicar em controles genéricos; avisar que não conseguiu avançar.
- Aceitar consultas por artista (“coloque uma música do J Vila” → pesquisar “J Vila”, incluindo variação de espaço Jvila) e gênero (“toque funk” → pesquisar funk), escolhendo a primeira opção acessível que corresponda à pesquisa. Busca específica por título segue correspondência semântica; primeira opção é escolhida entre as correspondências visíveis.
- Limitar registros repetidos de níveis, parciais e dispatch WebView a uma amostra por estágio/código a cada 1,5 s por tentativa, para o limite de 300 eventos não apagar tão cedo as transições de busca/ação. Métricas PCM por tentativa/sessão permanecem agregadas.
- Classificador não volta a dizer “antes do roteamento” se há pedido de Acessibilidade no diário, mesmo com final ASR vazio.

## Privacidade e restrições

CAMCORDER permanece obrigatório. Nenhum áudio, fala/transcrição, termo, título, tela ou conteúdo de resultado é guardado pelo diário; consulta de busca vive só em memória até terminar a conversa. A seleção automática agora é explicitamente autorizada para a primeira opção acessível; “pula/troca” passa à próxima da mesma busca. O aplicativo pode não expor os resultados à Acessibilidade; nesse caso o JARVIS deve parar sem clicar às cegas. A escolha de primeira opção não garante que seja a gravação desejada nem que playback começou; a interface deve relatar se o controle Pausar foi visto.

## Status da entrega

- Versão publicada: **0.105.65**, versionCode `105065`.
- Local: build embutido passou (1.753 módulos, 118 chunks, 179 arquivos/2,21 MB; JS maior 499.295 bytes); `npm run test:web` passou 665 testes/33 arquivos; Python focado passou 37 testes (32 contratos Android + 5 regras); manifesto 1.140 arquivos conferido; `git diff --check` limpo.
- O primeiro build Android CI falhou porque `ACTION_IME_ENTER` foi referenciado como constante direta inexistente. Corrigido para `AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId()`. O build Android [52345147362](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52345147362) passou depois da correção.
- PR [#44](https://github.com/vitor120956-max/Victor-Alexandre-/pull/44) mesclado em `37f9e65a61a99388072a2b7ec7d07d6166b06bdd`. Workflow assinado [52345729880](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52345729880) passou segredos, build, identidade, certificado, release e canal estável.
- APK Full 51.446.399 bytes; BankSafe 51.445.179 bytes; manifesto 244 bytes. Release [android-v0.105.65-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.65-auto-update); `android-latest` atualizado. Não baixei APK para calcular SHA local.
- Reteste físico da 0.105.65: **pendente**. Build e publicação não provam o envio pela ação IME nem a seleção/playback no telefone.

## Reteste físico agora que a publicação está disponível

Atualize pelo aviso normal do JARVIS (sem ADB, pareamento, APK debug ou instalação manual) e confira 0.105.65 no relatório. Ative o diagnóstico opt-in. Com ReVanced em foco, diga “coloque uma música do J Vila” ou “toque funk”; observe se o campo recebe texto, a busca é enviada, a primeira opção acessível é selecionada e o player confirma Pausar. Se quiser a próxima opção da mesma busca, diga “pula” ou “troca” e veja se o JARVIS reenvia a busca. Se não achar resultado acessível, ele deve parar sem toque genérico. Clique não basta para confirmar reprodução. Copie o relatório pelo botão do app; não grave nem transcreva áudio. Informe a rota só se o Android a mostrar; encerre a conversa no final.
