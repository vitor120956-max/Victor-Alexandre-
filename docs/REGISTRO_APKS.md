# Registro de implementações dos APKs

O workflow Android anexa `APK_CHANGELOG.md` **dentro de cada ZIP de artefatos**. O mapa compara o commit da build com o commit do último APK aprovado, resume os commits e registra as linhas no código-fonte que entrou no pacote. Bundles `web-dist/` são gerados e têm hashes; para localizar a implementação, use as linhas da fonte `src/` indicadas no relatório.

## Histórico de builds relevantes para voz e memória

| Commit | Run / artefato | Implementação observada |
|---|---|---|
| `3409a7392937b138e5aee56ef779812c92522adf` | [run 50644463204](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50644463204) · [ZIP 17373213527](https://api.github.com/repos/vitor120956-max/Victor-Alexandre-/actions/artifacts/17373213527/zip) | A liberação do `AudioRecord`/reconhecedor antecede a emissão do erro ou resultado, para não pedir retry antes da limpeza local. Ver `android/app/src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java` linhas 545–546 e 597–603 nesse commit; `src/hooks/useSpeechInput.ts` linhas 324–343 e 379–390 trata erros recuperáveis/parciais. O evento de liberação local não prova, por si só, que o serviço Android externo terminou de responder. |
| `eed0a7a26801001cfa81ec09d9203065330ff612` | [run 50645774794](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50645774794) · [ZIP 17373738713](https://api.github.com/repos/vitor120956-max/Victor-Alexandre-/actions/artifacts/17373738713/zip) | Medidor de nível de áudio nativo em `src/components/CommandCenter.tsx` linhas 21–22 e 54–75. Isso é instrumentação: não corrige reconhecimento nem comprova rota física. |
| `47e51ce7da6d1490f043ea4628e237ca97c89bc5` | [run 50646925532](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50646925532) · [ZIP 17374108080](https://api.github.com/repos/vitor120956-max/Victor-Alexandre-/actions/artifacts/17374108080/zip) | A tela inicial deixou de apenas chamar `voice.toggle`: adicionou estado de captura e timer de retry em `src/components/CommandCenter.tsx` linhas 16–65, conectou o botão nas linhas 77–89 e o medidor nas linhas 97–119. `src/hooks/useSpeechInput.ts` linha 332 alterou preservação de texto parcial. O comportamento no aparelho permaneceu não confirmado. |
| `26e9f8ac6a887a92e4746c3c79ca1dac6c6ebbca` | [run 50647529033](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50647529033) · [ZIP 17374417464](https://api.github.com/repos/vitor120956-max/Victor-Alexandre-/actions/artifacts/17374417464/zip) | Memória operacional do projeto adicionada sem substituir notas pessoais: `src/context/AppContext.tsx` linhas 156–166; regra em `src/data/memoriaProjeto.ts` linhas 4–15. Sem mudança no algoritmo de voz. |

## Rota de voz reconstruída pelas versões anteriores

- `0.103.1` documentou o reconhecimento do navegador e a medição pós-falha. O próprio changelog diz que não foi executado no Galaxy A34; não é evidência suficiente para afirmar que aquela rota funcionava no aparelho.
- `0.105.1` registra vídeos com texto parcial (“Boa noite, Jarvis”) antes do encerramento do reconhecedor. Isso é evidência de que algum texto chegava à UI, não comprova captura física correta nem conclusão/envio.
- A rota Android atual mantém a cadeia: `CommandCenter` → `useSpeechInput` → `NativeVoiceBridge` (`AudioRecord` CAMCORDER → PCM → reconhecedor local → eventos parcial/final/erro). A versão 0.105.24 acrescentou retry na camada da tela inicial; ela não substituiu essa cadeia nativa.
- Para perseguir o trajeto que já chegou a mostrar parcial, comparar primeiro as mudanças da tela inicial (`CommandCenter.tsx`) contra o caminho nativo (`useSpeechInput.ts` e `NativeVoiceBridge.java`). Não trocar para navegador/nuvem nem mudar a seleção de assistente sem decisão explícita.
- Não chamar o problema de resolvido até o teste no aparelho confirmar nível de entrada, transcrição final e comportamento após parar/reiniciar. A descrição de “Estou ouvindo” não serve como teste funcional.

## Publicação Android estável 0.105.24 — preparação

- `package.json` registra `0.105.24`; `android/app/build.gradle` deriva o `versionCode` pelos componentes numéricos e acrescenta `-auto-update` ao `versionName` de Release. A tag esperada é `android-v0.105.24-auto-update`; esta anotação não afirma que a release já foi publicada.
- `.github/workflows/release-android-apk.yml` foi preparado para publicação manual confirmada (`workflow_dispatch`, opção `PUBLICAR`), mantendo o caminho por tag. A rota manual lê `package.json`; antes de publicar verifica identidade/código/versão das duas APKs e compara a impressão SHA-256 do certificado de assinatura com a APK estável apontada pelo manifesto `android-latest`.
- A publicação depende dos secrets existentes `ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD`; não foram revelados nem alterados. No run 50654530870 a checagem dos secrets e a compilação Release assinada passaram; a validação de pacote/versão também passou para as duas APKs.
- O run 50654530870 falhou em `Verify signing continuity with the current stable APK`, antes de criar o manifesto ou fazer upload. A obtenção dos logs detalhados falhou com EOF no endpoint de logs; a causa exata (download/extração de assinatura/digest divergente) não está confirmada. Nenhuma APK, manifesto ou release nova foi publicada.
- O workflow foi atualizado para emitir o tag e os digests públicos do certificado no resumo de execução e declarar explicitamente falha de download. Só prosseguir depois de identificar a causa; não contornar divergência de certificado com chave diferente.

## Próximas builds

O artefato contém `APK_CHANGELOG.md`, que registra SHA do APK, SHA base, commits, arquivos e faixas de linhas do código-alvo. Se a build apenas refizer o mesmo SHA, o relatório dirá isso. O mapa não inclui segredos e não faz commit de logs privados.
