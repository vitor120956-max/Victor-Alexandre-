# Android 0.105.72 — ordinal atualiza com a lista visível após rolagem

## Comportamento solicitado

- O vídeo de referência do usuário mostra que o JARVIS deve seguir os resultados na tela, abrir exatamente o item escolhido e confirmar qual título começou.
- No reteste, ao rolar para ver mais variações, o JARVIS dizia que a lista estava desatualizada e recusava a ação, mesmo após o usuário escolher uma opção.

## Correção

- A escolha ordinal explícita não é mais rejeitada só porque a lista visível mudou depois da pergunta. O JARVIS relê os resultados acessíveis que correspondem à mesma busca e aplica o ordinal à ordem atualmente visível.
- Não limita o ordinal ao tamanho da lista antiga; opções recém-expostas pela rolagem são consideradas. O índice ainda é conferido na lista atual e, se não houver candidato atual para esse número, nenhum resultado é clicado.
- A pergunta enumera os títulos acessíveis na ordem em que foram encontrados. Após o clique, a confirmação diz qual título foi aberto; sucesso continua condicionado a o player expor Pausar e a busca/sugestões desaparecerem.
- O ordinal “segunda opção” já era convertido corretamente para índice 1. A gravação atual não permite comprovar a causa do relato de abertura da primeira; o título enumerado/confirmado torna essa divergência verificável no reteste. Não houve teste físico desta versão antes da publicação.

## Validação

- Build embutido: 1.753 módulos, 119 chunks e 180 arquivos (`web-dist`); maior JS 492.777 bytes, abaixo do limite de 500.000.
- Web: 665 testes em 33 arquivos passaram.
- Contratos Android/inventário direcionados: 36 passaram. A suíte Python completa excedeu o limite local de 10 minutos, com execuções parciais e falhas sem diagnóstico final; não é reportada como aprovada.
- Android CI/JUnit [52419136939](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52419136939) passou testes unitários e builds Full/BankSafe. O sandbox local não tem Java instalado.

## Publicação e teste físico

- Release assinada [android-v0.105.72-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.72-auto-update), versionCode `105072`, publicada pelo workflow [52419425746](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52419425746), que validou identidade/versão, continuidade do certificado e canal `android-latest`. APK Full 51.495.907 bytes; BankSafe 51.494.579 bytes; manifesto 244 bytes.
- O usuário autorizou a publicação no canal estável e fará o teste físico por esse canal; não enviar nem recomendar APK debug/“JARVIS (teste)”. Reteste físico pendente.
