# Android 0.105.71 — escolha automática autorizada e fluxo de playlist

## Sintoma e referência do usuário

- No reteste da 0.105.70, o usuário relatou lista musical visível, repetição inesperada da busca, resposta incorreta de que não havia lista e ausência de resposta a “pesquisar novamente”. Sem o diário daquela sessão, não atribuir a causa a uma etapa específica.
- O usuário enviou vídeo manual de 49,726 s: abrir YouTube, buscar “300 no 7”, entrar na página da playlist, tocar **Reproduzir tudo**, confirmar que o vídeo começou e observar a fila/Mix avançar.
- O usuário autorizou escolha automática somente quando pedir explicitamente uma música genérica, como **“tocar qualquer música”**. Para título/artista específico com vários resultados, o JARVIS continua perguntando a opção e aguardando ordinal falado.

## Alterações

- Frases explícitas de repetir busca reutilizam a consulta anterior em memória; se não houver consulta, JARVIS informa isso. Se a árvore de Acessibilidade não encontrar resultados, explica que não conseguiu identificá-los e não clica novamente no botão de busca.
- Para “qualquer música”, procura por música e tenta selecionar o primeiro resultado musical acessível. Se a página aberta apresentar um único botão semântico **Reproduzir tudo**, o JARVIS pode acioná-lo. Só confirma que reproduziu depois de observar o controle **Pausar**; clique aceito, por si só, não é confirmação.
- O caminho usa controles/rótulos acessíveis, não coordenadas. Ainda depende da árvore exposta pelo YouTube/ReVanced e precisa de validação física.

## Diagnóstico local opt-in

- Durante a sessão diagnóstica, guarda resultados ASR parciais/finais e títulos visíveis de resultados do YouTube. Também mantém até 1 MiB de PCM CAMCORDER privado por sessão (16 kHz, mono, 16-bit little-endian; aproximadamente 32,8 s no total), texto detalhado limitado a 300 registros/512 KiB e diário de eventos limitado a 300.
- Retenção declarada de até 24 h. **Copiar relatório** inclui falas e títulos. **Compartilhar diagnóstico** abre o seletor Android para o usuário decidir o destino de um ZIP com relatório e áudio se houver. Nada é enviado automaticamente. **Apagar diagnóstico** remove diário e arquivos locais/temporários.
- A captação de voz para ASR permanece CAMCORDER/offline; esta release não implementa identificação biométrica do falante. O usuário planeja essa etapa após validar fisicamente o fluxo de música. Não prometer rejeição perfeita de ruídos/imitadores.

## Validação, publicação e pendências

- Contratos Python direcionados: 34 passaram. Web: 665 testes/33 arquivos; build web passou.
- Android CI [52404153489](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52404153489) passou `testFullDebugUnitTest` e builds Full/BankSafe.
- Commit da implementação: `5e8a7ee`; PR [#56](https://github.com/vitor120956-max/Victor-Alexandre-/pull/56) continua aberta.
- Release assinada [android-v0.105.71-auto-update](https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/android-v0.105.71-auto-update), versionCode `105071`, Full 51.493.135 bytes e BankSafe 51.492.051 bytes. Publicação/continuidade do certificado/canal estável confirmados pelo workflow [52406619485](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/52406619485); manifesto `android-latest` atualizado.
- **Reteste físico relatado:** o usuário diz que em um momento o JARVIS foi bem, mas, ao pedir a segunda opção, acionou a primeira. Vídeo enviado: https://drive.google.com/file/d/1zBGXM5J9gdTwQ_rAbTpZcS4jSxUxaay5/view?usp=drivesdk. O relato não basta para determinar se o erro veio do reconhecimento ordinal, da lista/ordem atualizada ou do clique. Solicitar vídeo curto com lista visível, comando exato audível e resultado aberto; não mexer no seletor até localizar a divergência. O usuário testa no canal estável; não sugerir APK debug/“JARVIS (teste)” sem pedido explícito.
