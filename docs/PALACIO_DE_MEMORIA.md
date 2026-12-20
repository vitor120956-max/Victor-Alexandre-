# Palácio de memória do JARVIS

Registro operacional compartilhado: o agente que mantém este repositório lê este arquivo antes de mexer no código; o JARVIS também recebe a regra de voz como memória recuperável no app. Atualize este registro quando um teste real confirmar uma mudança ou quando uma decisão de escopo mudar. Não transforme hipótese em fato.

## Sala da voz — captura na tela inicial

### Fatos confirmados no repositório

- O botão verde da tela inicial usa `src/hooks/useSpeechInput.ts`; a interface e os estados de captura ficam em `src/components/CommandCenter.tsx`.
- O caminho Android nativo passa por `android/app/src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java`.
- O commit `47e51ce7da6d1490f043ea4628e237ca97c89bc5` mantém a captura visualmente ativa entre tentativas após silêncio, reconhecedor ocupado ou erro recuperável. O build Android desse commit passou no run [50646925532](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/50646925532).
- Build e testes aprovados comprovam compilação e testes automatizados, **não** comprovam que o aparelho esteja captando ou transcrevendo fala.
- No último relato conhecido, o usuário disse que o botão ainda não funcionava apesar de mostrar “Estou ouvindo”. Portanto, a falha funcional continua aberta até confirmação em aparelho real.

### Invariantes — não quebrar ao tentar corrigir

1. Não mostrar “Estou ouvindo” como prova de sinal do microfone ou de transcrição. Diferenciar estado da sessão, nível de áudio, texto parcial/final e espera de retry.
2. Não chamar `start` de novo enquanto a sessão nativa anterior ainda não tiver sido liberada de verdade. **350 ms é apenas uma heurística**, nunca prova de encerramento; usar o evento/acknowledgement de término real.
3. Retry após silêncio, ocupação ou erro recuperável deve parar imediatamente quando o usuário desliga a captura, navega para fora ou quando ocorre cancelamento/falha terminal. Verificar também tentativas já agendadas e eventos tardios da sessão anterior.
4. Não descartar uma transcrição parcial silenciosamente nem enviá-la como se fosse final. Manter a confirmação aberta conforme o fluxo existente.
5. Escopo desta correção: captura e diagnóstico da tela inicial. **Não alterar** envio de mensagem por voz, dupla confirmação nem edição de rascunho.
6. Não contornar a seleção de assistente do sistema nem listas/restrições Samsung.

### Checklist de diagnóstico antes de mudar o retry

- [ ] Seguir no código o `start` → callbacks nativos → `release/stop` → evento de sessão encerrada → próximo `start`; provar a ordem de término, não inferi-la pelo timeout.
- [ ] Verificar que silêncio, `busy`, erro recuperável, cancelamento, sucesso e erro terminal têm transições distintas e limpam timers/refs corretos.
- [ ] Confirmar que evento tardio de uma tentativa antiga não altera a tentativa atual nem agenda outro retry.
- [ ] Exercitar testes automatizados para silêncio/ocupação/cancelamento e confirmar que a captura não fica presa em “ouvindo”.
- [ ] Testar no aparelho: permissão, medidor de áudio, rota/dispositivo, texto parcial e final; registrar Android/modelo, resultado e log diagnóstico sem dados sensíveis.
- [ ] Só marcar a falha resolvida depois que o usuário confirmar a captação/transcrição no aparelho.

## Limites de memória do app

- Notas do usuário ficam em `localStorage` (`jarvis:notes:v1`); não são automaticamente compartilhadas entre navegador, instalação Android ou sessões do agente.
- A memória de projeto abaixo é adicionada uma única vez às notas existentes, sem substituir ou apagar notas do usuário. Pode ser removida pelo usuário depois da migração.
- Notas só são enviadas à IA externa se a opção existente de compartilhamento de contexto estiver habilitada. Não incluir segredos ou dados privados nesta memória.

## Como atualizar este palácio

Acrescente apenas fatos úteis em sessões futuras: problema observado, causa confirmada, correção/commit, validações e o que ainda falta. Se o aparelho confirmar que funciona, atualize o estado aberto acima e anote as condições do teste. Se uma regressão reaparecer, registre o sintoma e o teste que a impede — não apenas a aparência desejada.
