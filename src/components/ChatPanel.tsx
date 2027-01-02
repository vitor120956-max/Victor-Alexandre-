import { useEffect, useRef, useState } from 'react';
import { ArrowUp, Ear, Expand, Mic, Sparkles, Trash2, Volume2, VolumeX } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { useEscutaContinua } from '../hooks/useEscutaContinua';
import { useSpeechInput } from '../hooks/useSpeechInput';
import { BlocoDaChamadaDoMicrofone, RelatorioDeVoz, SeletorDeMicrofoneDoRelatorio } from './RelatorioDeVoz';
import { motivoDoNavegador } from '../lib/vozDiagnostico';
import { gravarComMicrofoneEscolhido } from '../lib/medirMicrofone';
import { useNow } from '../hooks/useNow';
import { avisoDaSituacao, formatarDecorrido, situacao } from '../lib/progresso';
import { classNames } from '../lib/utils';
import { erroReconhecedorEhRecuperavel, ouvirEventosDeVozAndroid, ponteDeVozAndroid, temAplicativoAndroidNativo } from '../lib/vozAndroid';
import { PRAZO_DE_CONFIRMACAO_DE_APP_MS } from '../lib/comandoAndroid';
import { prepararTextoCompartilhado } from '../lib/compartilhamentoPagina';

let ultimoAvisoEtapaDoisMs = 0;

const prazoDeConfirmacaoAtivo = (prazo: number | null): boolean =>
  prazo !== null && Date.now() < prazo;

export function ChatPanel({ full = false }: { full?: boolean }) {
  const { messages, sendMessage, enviarPorVoz, falando, vozSilenciada, silenciarJarvis, reativarVoz, clearMessages, pushToast, processing, etapa, cancelarProcessamento, backendOnline, aiStatus, preferences, pendingAndroidApp, pendingAndroidClarification, pendingAndroidExpiresAt, conversaAppAndroid, responderConversaAppAndroid, interromperFala, androidActionBusy, accessibilitySettingsVisible, confirmarAppAndroid, cancelarAppAndroid, responderConfirmacaoAppPorVoz, abrirConfiguracoesAcessibilidade } = useApp();
  // O relógio só corre enquanto há pedido: parado, não consome render.
  const agora = useNow(processing ? 1000 : 60_000);
  const [input, setInput] = useState('');
  const [compartilhamentoPendente, setCompartilhamentoPendente] = useState('');
  const messageEndRef = useRef<HTMLDivElement>(null);
  const busyRetriesRef = useRef(0);
  const [confirmationSeconds, setConfirmationSeconds] = useState(10);
  const voice = useSpeechInput();
  // Captura da conversa contextual é separada da voz manual/da confirmação do
  // app: cancelamentos de uma trilha não podem derrubar o microfone da outra.
  const conversationVoice = useSpeechInput();
  // 0.103.0 — chamar o JARVIS pelo nome, como um assistente: a escuta fica
  // ligada, o dono diz "Jarvis" e o pedido vai para a conversa.
  const escuta = useEscutaContinua({
    aoComando: enviarPorVoz,
    falando,
    ocupado: Boolean(processing),
    aoSilenciar: silenciarJarvis,
  });
  const navigate = useNavigate();

  useEffect(() => {
    messageEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, processing]);

  useEffect(() => {
    const receber = (conteudo: string) => {
      const texto = prepararTextoCompartilhado(conteudo);
      if (!texto) return;
      setCompartilhamentoPendente(texto);
      pushToast('Texto recebido do navegador', 'Revise e escolha se deseja colocá-lo no rascunho.', 'info');
    };
    const ponte = ponteDeVozAndroid();
    try {
      const pendente = ponte?.consumirCompartilhamentoPendente?.();
      if (pendente) receber(pendente);
    } catch { /* compartilhamento nativo indisponível nesta sessão */ }
    const parar = ouvirEventosDeVozAndroid((evento) => {
      if (evento.tipo !== 'compartilhamento-pagina') return;
      try { ponte?.consumirCompartilhamentoPendente?.(); } catch { /* o evento ainda traz o texto */ }
      receber(evento.texto);
    });
    return parar;
  }, [pushToast]);

  useEffect(() => {
    if (voice.transcript && (voice.listening || voice.nativeStatus.includes('transcrição parcial preservada'))) {
      setInput(voice.transcript);
    }
  }, [voice.listening, voice.nativeStatus, voice.transcript]);

  useEffect(() => {
    if (voice.error) pushToast('Não foi possível usar o microfone', voice.error, 'warning');
  }, [pushToast, voice.error]);

  useEffect(() => {
    if (escuta.erro) pushToast('Não foi possível ligar a escuta', escuta.erro, 'warning');
  }, [escuta.erro, pushToast]);

  // A janela começa junto da pergunta no chat e usa um único prazo absoluto.
  // Falar o texto da pergunta ou reiniciar o reconhecedor nunca acrescenta tempo.
  useEffect(() => {
    if (!pendingAndroidApp || pendingAndroidExpiresAt === null) {
      busyRetriesRef.current = 0;
      setConfirmationSeconds(10);
      return undefined;
    }
    const expiresAt = pendingAndroidExpiresAt;
    busyRetriesRef.current = 0;
    const atualizar = () => setConfirmationSeconds(Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)));
    atualizar();
    const countdown = window.setInterval(atualizar, 200);
    return () => window.clearInterval(countdown);
  }, [pendingAndroidApp, pendingAndroidExpiresAt]);

  // A captura espera o TTS da pergunta, mas continua vinculada ao mesmo prazo.
  // Ao confirmar, cancelar, expirar ou falar a resposta do JARVIS, cancela sem
  // callback e limpa todos os estados de captação.
  useEffect(() => {
    if (!pendingAndroidApp || !temAplicativoAndroidNativo()) return undefined;
    if (vozSilenciada || falando || !prazoDeConfirmacaoAtivo(pendingAndroidExpiresAt)) {
      voice.cancel();
      return undefined;
    }
    const expiresAt = pendingAndroidExpiresAt;
    const startTimer = window.setTimeout(() => {
      if (vozSilenciada || !prazoDeConfirmacaoAtivo(expiresAt)) return;
      const responder = (texto: string) => {
        if (vozSilenciada || !prazoDeConfirmacaoAtivo(expiresAt)) return;
        setInput('');
        responderConfirmacaoAppPorVoz(texto);
      };
      // Só resgata parciais que sejam uma resposta explícita curta; outros
      // parciais seguem sem envio, como antes.
      voice.start(responder, responder);
    }, 0);
    return () => {
      window.clearTimeout(startTimer);
      voice.cancel();
    };
  }, [falando, pendingAndroidApp, pendingAndroidExpiresAt, responderConfirmacaoAppPorVoz, vozSilenciada, voice.cancel, voice.start]);

  // Pausa/silêncio e ERROR_RECOGNIZER_BUSY são recuperáveis sem exibir erro.
  // Busy usa backoff; todo início e callback usa a mesma borda exclusiva do prazo.
  useEffect(() => {
    if (!pendingAndroidApp || !temAplicativoAndroidNativo() || vozSilenciada || falando
        || pendingAndroidExpiresAt === null
        || !prazoDeConfirmacaoAtivo(pendingAndroidExpiresAt)) return undefined;
    const expiresAt = pendingAndroidExpiresAt;
    const silencio = voice.nativeStatus.startsWith('Nenhuma fala');
    const ocupado = voice.nativeStatus.startsWith('Reconhecedor ocupado');
    const codigo = voice.nativeStatus.match(/^Erro ([^:]+):/)?.[1] ?? '';
    const codigoRelatorio = voice.relatorio?.codigo ?? '';
    const recuperavel = erroReconhecedorEhRecuperavel(codigo || codigoRelatorio);
    if (!silencio && !ocupado && (!voice.error || !recuperavel)) return undefined;

    const atrasoMs = ocupado ? Math.min(1600, 600 * (2 ** busyRetriesRef.current++)) : 350;
    const retry = window.setTimeout(() => {
      if (vozSilenciada || !prazoDeConfirmacaoAtivo(expiresAt)) return;
      const responder = (texto: string) => {
        if (vozSilenciada || !prazoDeConfirmacaoAtivo(expiresAt)) return;
        setInput('');
        responderConfirmacaoAppPorVoz(texto);
      };
      voice.start(responder, responder);
    }, atrasoMs);
    return () => window.clearTimeout(retry);
  }, [falando, pendingAndroidApp, pendingAndroidExpiresAt, responderConfirmacaoAppPorVoz, vozSilenciada, voice.error, voice.nativeStatus, voice.relatorio, voice.start]);

  // Depois de confirmar a abertura, o modo de conversa fica em turnos naturais:
  // o JARVIS fala, ouve uma fala inteira e só então processa/responde. A sessão
  // não expira por silêncio; o usuário encerra por comando ou pelo controle de mudo.
  // Esta trilha usa um hook próprio: o hook de confirmação/voz manual não pode
  // chamar cancel() sobre a captura da conversa (nem ser cancelado por ela).
  useEffect(() => {
    if (!conversaAppAndroid) {
      conversationVoice.cancel();
      return undefined;
    }
    // Do not start a fresh recognition attempt while the assistant is speaking.
    // Native TTS also pauses the foreground capture service, including restarts.
    if (falando || conversationVoice.listening) return undefined;
    if (conversaAppAndroid.requestId || vozSilenciada
        || processing || androidActionBusy || pendingAndroidApp || !temAplicativoAndroidNativo()) {
      conversationVoice.cancel();
      return undefined;
    }
    const iniciar = window.setTimeout(() => {
      if (vozSilenciada || processing || androidActionBusy || pendingAndroidApp) return;
      const responder = (texto: string) => {
        setInput('');
        responderConversaAppAndroid(texto);
      };
      conversationVoice.start(responder, responder, interromperFala, conversaAppAndroid.fase === 'midia', true);
    }, 450);
    return () => window.clearTimeout(iniciar);
  }, [androidActionBusy, conversaAppAndroid?.fase, conversaAppAndroid?.id, conversaAppAndroid?.requestId, conversationVoice.cancel, conversationVoice.listening, conversationVoice.start, falando, interromperFala, pendingAndroidApp, processing, responderConversaAppAndroid, vozSilenciada]);

  // Silêncio e BUSY são estados recuperáveis, não fim da conversa. Reabre a
  // captura indefinidamente enquanto o diálogo continua ativo e não há TTS.
  useEffect(() => {
    if (!conversaAppAndroid || conversaAppAndroid.requestId || vozSilenciada || falando
        || processing || androidActionBusy || pendingAndroidApp || conversationVoice.listening
        || !temAplicativoAndroidNativo()) return undefined;
    const silencio = conversationVoice.nativeStatus.startsWith('Nenhuma fala');
    const ocupado = conversationVoice.nativeStatus.startsWith('Reconhecedor ocupado');
    const codigo = conversationVoice.nativeStatus.match(/^Erro ([^:]+):/)?.[1] ?? '';
    const codigoRelatorio = conversationVoice.relatorio?.codigo ?? '';
    const recuperavel = erroReconhecedorEhRecuperavel(codigo || codigoRelatorio);
    if (!silencio && !ocupado && (!conversationVoice.error || !recuperavel)) return undefined;
    const atrasoMs = ocupado ? Math.min(4000, 500 * (2 ** Math.min(busyRetriesRef.current++, 3))) : 350;
    const retry = window.setTimeout(() => {
      if (!vozSilenciada && !falando && !processing && !androidActionBusy) {
        const responder = (texto: string) => {
          setInput('');
          responderConversaAppAndroid(texto);
        };
        conversationVoice.start(responder, responder, interromperFala, conversaAppAndroid.fase === 'midia', true);
      }
    }, atrasoMs);
    return () => window.clearTimeout(retry);
  }, [androidActionBusy, conversaAppAndroid?.fase, conversaAppAndroid?.id, conversaAppAndroid?.requestId, conversationVoice.error, conversationVoice.listening, conversationVoice.nativeStatus, conversationVoice.relatorio, conversationVoice.start, falando, interromperFala, pendingAndroidApp, processing, responderConversaAppAndroid, vozSilenciada]);

  const submit = () => {
    const value = input.trim();
    if (!value || processing) return;
    sendMessage(value);
    setInput('');
  };

  // 0.99.12 — avisar antes, não depois do erro: em `http://` numa rede o
  // microfone não existe, e o dono não tem como saber isso sem bater na parede.
  const semMicrofoneAqui =
    !temAplicativoAndroidNativo() && typeof window !== 'undefined' && window.isSecureContext === false;

  const startVoice = () => {
    if (semMicrofoneAqui) {
      pushToast(
        'Microfone indisponível neste endereço',
        'O navegador só libera o microfone em conexão segura (ou em localhost). ' +
          'Este endereço é `http://` numa rede. Abra o JARVIS pelo túnel: Máquina → ' +
          '“Abrir no celular (com voz)” → `http://localhost:8000`. Ali a voz funciona.',
        'warning',
      );
      return;
    }
    if (escuta.ativa) escuta.desligar();
    voice.toggle((text) => {
      setInput('');
      enviarPorVoz(text);
    });
  };

  const alternarMudo = () => {
    if (vozSilenciada) {
      reativarVoz();
      return;
    }
    escuta.desligar();
    voice.cancel();
    silenciarJarvis();
  };

  const alternarEscuta = () => {
    if (temAplicativoAndroidNativo()) {
      const agora = Date.now();
      if (agora - ultimoAvisoEtapaDoisMs > 2000) {
        ultimoAvisoEtapaDoisMs = agora;
        pushToast(
          'Palavra de ativação ainda indisponível (Etapa 2)',
          'A Etapa 1 é separada: abra Seg. → Diagnóstico local → Escuta contínua para ligar/desligar o serviço e conferir a notificação “JARVIS — Ouvindo”.',
          'info',
        );
      }
      return;
    }
    if (escuta.ativa) {
      escuta.desligar();
      return;
    }
    if (semMicrofoneAqui) {
      pushToast(
        'Microfone indisponível neste endereço',
        'O navegador só libera o microfone em conexão segura (ou em localhost). ' +
          'Este endereço é `http://` numa rede. Abra o JARVIS pelo túnel: Máquina → ' +
          '“Abrir no celular (com voz)” → `http://localhost:8000`. Ali a voz funciona.',
        'warning',
      );
      return;
    }
    if (voice.listening) voice.stop();
    escuta.toggle();
  };

  return (
    <section className={classNames('chat-panel', full && 'chat-panel-full')}>
      <header className="chat-header">
        <div className="chat-identity">
          <span className="assistant-avatar"><Sparkles size={17} /></span>
          <div><strong>Conversa</strong><span><i /> {!backendOnline ? 'Modo navegador' : aiStatus.configured && preferences.aiEnabled ? `${aiStatus.provider}${aiStatus.local ? ' (offline)' : ''}${(aiStatus.keys ?? 0) > 1 ? ` · ${aiStatus.keys} chaves` : ''} + skills` : 'Skills locais + Python'}</span></div>
        </div>
        {full ? (
          <button className="icon-button" onClick={clearMessages} disabled={Boolean(processing)} aria-label="Limpar conversa" title="Limpar conversa"><Trash2 size={17} /></button>
        ) : (
          <button className="icon-button" onClick={() => navigate('/conversa')} aria-label="Expandir conversa"><Expand size={16} /></button>
        )}
      </header>

      <div className="chat-messages" aria-live="polite">
        {messages.map((message) => (
          <div className={`message message-${message.role}`} key={message.id}>
            {message.role === 'jarvis' && <span className="message-avatar"><Sparkles size={13} /></span>}
            <div className="message-wrap">
              <div className="message-bubble">
                {message.content}
                {message.content.includes('/api/google-cloud/diagnostico/relatorio') && <a className="copy-result" href="/api/google-cloud/diagnostico/relatorio" target="_blank" rel="noreferrer">Abrir relatório local completo</a>}
              </div>
              <time>{new Date(message.timestamp).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}{message.source === 'ai' ? ' · IA EXTERNA' : message.source === 'python' ? ' · SKILL PYTHON' : message.source === 'tempo' ? ' · PREVISÃO (Open-Meteo)' : message.source === 'calendario' ? ' · CALENDÁRIO (PC)' : message.source === 'jogo' ? ' · ANÁLISE DO JOGO (PC)' : ''}</time>
            </div>
          </div>
        ))}
        {pendingAndroidApp && (
          <div className="chat-action-confirmation" role="group" aria-label="Confirmar abertura de aplicativo">
            <span>{pendingAndroidClarification
              ? `Você quis dizer YouTube ReVanced? Responda “sim”, “pode”, “pd”, “pod”, “pode sim”, “ok” ou “isso” em até ${PRAZO_DE_CONFIRMACAO_DE_APP_MS / 1000} segundos; “não” ou “cancelar” recusa.`
              : `Posso abrir o ${pendingAndroidApp === 'youtube-revanced' ? 'YouTube ReVanced' : pendingAndroidApp === 'youtube' ? 'YouTube' : 'WhatsApp'}? Responda “sim”, “pode”, “pd”, “pod”, “pode sim”, “ok” ou “isso” em até ${PRAZO_DE_CONFIRMACAO_DE_APP_MS / 1000} segundos; “não” ou “cancelar” recusa.`}</span>
            <div className="chat-voice-test" role="status" aria-live="polite">
              <strong>{vozSilenciada
                ? 'Mudo ativado — microfone pausado'
                : temAplicativoAndroidNativo()
                  ? voice.error
                  ? 'Falha na captura'
                  : voice.nativeStatus.includes('Aguardando a permissão')
                    ? 'Aguardando permissão de microfone'
                    : voice.nativeStatus.startsWith('Fonte ')
                      ? 'Ouvindo pelo microfone do Android'
                      : voice.listening
                        ? 'Iniciando reconhecimento local'
                        : 'Preparando microfone Android'
                : 'Escuta automática indisponível nesta interface'}</strong>
              {' · '}{confirmationSeconds}s
              {voice.nativeStatus && <span> · {voice.nativeStatus}</span>}
              {voice.error && <span> · {voice.error}</span>}
              {temAplicativoAndroidNativo() && voice.listening && <span> · nível {Math.round(voice.nivelAoVivo * 100)}%</span>}
              {!temAplicativoAndroidNativo() && <span> · toque no microfone para responder</span>}
            </div>
            <button type="button" className="button button-primary" onClick={confirmarAppAndroid} disabled={androidActionBusy}>Sim</button>
            <button type="button" className="button button-secondary" onClick={cancelarAppAndroid} disabled={androidActionBusy}>Não</button>
          </div>
        )}
        {accessibilitySettingsVisible && (
          <div className="chat-action-confirmation" role="group" aria-label="Acessibilidade desligada">
            <span>Nada foi executado. Ative o serviço do JARVIS para permitir esta ação.</span>
            <button type="button" className="button button-primary" onClick={abrirConfiguracoesAcessibilidade}>Abrir Configurações de Acessibilidade</button>
          </div>
        )}
        {androidActionBusy && <div className="chat-voice-test" role="status">Conferindo a Acessibilidade do Android antes de abrir o app…</div>}
        {processing && (
          <div className="message message-jarvis processing-message">
            <span className="message-avatar"><Sparkles size={13} /></span>
            <div className="typing-bubble">
              <i /><i /><i />
              <div className="typing-texto">
                <span className="typing-rotulo">{etapa?.rotulo ?? (processing === 'ai' ? 'Consultando a IA externa...' : 'Executando skill Python...')}</span>
                {etapa && (
                  <span className={`typing-tempo typing-${situacao(agora.getTime() - etapa.desde, etapa.limiteSegundos)}`}>
                    {formatarDecorrido(agora.getTime() - etapa.desde)} de {etapa.limiteSegundos}s
                  </span>
                )}
                {etapa && (
                  <span className="typing-aviso">{avisoDaSituacao(agora.getTime() - etapa.desde, etapa.limiteSegundos)}</span>
                )}
              </div>
              <button type="button" className="typing-cancelar" onClick={cancelarProcessamento} title="Interromper a espera e solicitar a parada da automação Android ativa">
                Cancelar
              </button>
            </div>
          </div>
        )}
        <div ref={messageEndRef} />
      </div>

      <div className="chat-bottom">
        <div className="suggestion-row">
          <button onClick={() => sendMessage('Resumo do dia')}>Resumo do dia</button>
          <button onClick={() => sendMessage('O que você pode fazer?')}>Explorar comandos</button>
          {temAplicativoAndroidNativo() && (
            <button
              type="button"
              title="Na primeira vez, o JARVIS baixa e verifica o modelo Whisper (~76 MiB) e carrega o runtime. O áudio é transcrito no aparelho e não é enviado."
              onClick={() => ponteDeVozAndroid()?.transcreverMidia?.()}
            >
              Transcrever MP4 offline
            </button>
          )}
          {temAplicativoAndroidNativo() && (
            <>
              <button
                type="button"
                title="Opt-in: por até 24 horas salva localmente falas reconhecidas (parciais e finais), títulos de resultados de mídia e até 1 MiB de áudio PCM CAMCORDER, além dos eventos técnicos. Conteúdo sensível; nada é enviado automaticamente. Apague quando terminar."
                onClick={() => {
                  const iniciou = ponteDeVozAndroid()?.iniciarDiagnosticoVozAndroid?.() ?? false;
                  pushToast(iniciou ? 'Diagnóstico local iniciado' : 'Não consegui iniciar o diagnóstico', iniciou
                    ? 'Diagnóstico opt-in ativo por até 24 horas: falas reconhecidas, títulos de mídia e até 1 MiB de áudio PCM ficam no armazenamento privado deste aparelho. Copiar relatório inclui texto; Compartilhar diagnóstico abre o seletor Android com o ZIP e o áudio, somente se você escolher um destino. Apague tudo quando terminar.'
                    : 'Esta ação está disponível somente no app Android do JARVIS.', iniciou ? 'success' : 'warning');
                }}
              >
                Iniciar diagnóstico
              </button>
              <button
                type="button"
                title="Copia relatório técnico com transcrições reconhecidas e títulos de mídia. O áudio PCM fica apenas em arquivo privado local e não é anexado automaticamente; revise antes de enviar."
                onClick={() => {
                  const copiou = ponteDeVozAndroid()?.copiarDiagnosticoVozAndroid?.() ?? false;
                  if (!copiou) pushToast('Relatório indisponível', 'Abra esta conversa no app Android do JARVIS.', 'warning');
                }}
              >
                Copiar relatório
              </button>
              <button
                type="button"
                title="Abre o seletor Android para você escolher se deseja compartilhar um ZIP com relatório, falas reconhecidas, títulos de mídia e o áudio PCM local. Nada é enviado até você escolher um destino."
                onClick={() => {
                  const abriu = ponteDeVozAndroid()?.compartilharDiagnosticoVozAndroid?.() ?? false;
                  if (!abriu) pushToast('Arquivo de diagnóstico indisponível', 'Inicie o diagnóstico no app Android e tente novamente.', 'warning');
                }}
              >
                Compartilhar diagnóstico
              </button>
              <button
                type="button"
                title="Apaga imediatamente o relatório local deste aparelho e o ZIP temporário de compartilhamento."
                onClick={() => {
                  ponteDeVozAndroid()?.apagarDiagnosticoVozAndroid?.();
                  pushToast('Diagnóstico apagado', 'O relatório, as falas, títulos, áudio e arquivos temporários foram removidos deste aparelho.', 'success');
                }}
              >
                Apagar diagnóstico
              </button>
            </>
          )}
        </div>
        {escuta.ativa && (
          <div className={classNames('escuta-status', escuta.estado === 'ouvindo' && 'ouvindo')} role="status">
            <Ear size={13} />
            <span>
              {escuta.estado === 'ouvindo'
                ? 'Ouvindo o comando… pode falar.'
                : 'Diga “Jarvis” para chamar. A resposta vem em voz alta.'}
            </span>
          </div>
        )}
        {voice.nativeStatus && (voice.listening || pendingAndroidApp) && (
          <div className="chat-voice-test" role="status"><strong>Captação nativa:</strong> {voice.nativeStatus}</div>
        )}
        {conversaAppAndroid && (conversationVoice.nativeStatus || conversationVoice.error) && (
          <div className="chat-voice-test" role="status">
            <strong>Conversa por voz:</strong> {conversationVoice.error || conversationVoice.nativeStatus}
          </div>
        )}
        {voice.medindo && (
          <div className="chat-voice-test" role="status">Testando o microfone… fale alguma coisa.</div>
        )}
        {!voice.medindo && voice.relatorio && (
          <div className="chat-voice-report" role="alert">
            <strong>{voice.relatorio.titulo}</strong>
            <p>{voice.relatorio.texto}</p>
            <ul>
              {voice.relatorio.passos.map((passo, indice) => <li key={indice}>{passo}</li>)}
            </ul>
            {voice.relatorio.aparelho && (
              <div className="voice-report-device">
                <p><b>No aparelho:</b> {voice.relatorio.aparelho.resumo}</p>
                {voice.relatorio.aparelho.linhas.length > 0 && (
                  <>
                    <p className="voice-report-lines-title">O que o aparelho respondeu:</p>
                    <ul className="voice-report-lines">
                      {voice.relatorio.aparelho.linhas.map((linha, indice) => <li key={indice}>{linha}</li>)}
                    </ul>
                  </>
                )}
              </div>
            )}
            <BlocoDaChamadaDoMicrofone causa={voice.relatorio.causa} />
            <SeletorDeMicrofoneDoRelatorio />
            <div className="voice-report-foot">
              <span>O navegador encerrou com: {motivoDoNavegador(voice.relatorio.codigo)}.</span>
              <button type="button" onClick={voice.medirDeNovo}>Testar de novo</button>
            </div>
          </div>
        )}
        <RelatorioDeVoz classe="chat-voice-report" />
        {compartilhamentoPendente && (
          <section className="chat-page-share" aria-label="Conteúdo compartilhado aguardando revisão">
            <strong>Texto compartilhado — ainda não enviado</strong>
            <p>{compartilhamentoPendente}</p>
            <div>
              <button type="button" onClick={() => {
                const atual = input.trim();
                const separador = atual ? '\n\n' : '';
                if (atual.length + separador.length + compartilhamentoPendente.length > 1000) {
                  pushToast('Rascunho cheio', 'Apague ou encurte o texto atual antes de inserir a página.', 'warning');
                  return;
                }
                setInput(`${atual}${separador}${compartilhamentoPendente}`);
                setCompartilhamentoPendente('');
              }}>Colocar no rascunho</button>
              <button type="button" className="secondary" onClick={() => setCompartilhamentoPendente('')}>Descartar</button>
            </div>
          </section>
        )}
        <div className={classNames('chat-composer', (voice.listening || conversationVoice.listening || escuta.estado === 'ouvindo') && 'is-listening')}>
          <textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                submit();
              }
            }}
            placeholder={voice.listening || conversationVoice.listening ? 'Ouvindo...' : 'Digite um comando ou pergunta...'}
            rows={1}
            maxLength={1000}
            aria-label="Mensagem para o JARVIS"
          />
          <button className={classNames('mic-button', (voice.listening || conversationVoice.listening) && 'active')} onClick={startVoice} disabled={vozSilenciada || Boolean(conversaAppAndroid)} aria-label={vozSilenciada ? 'Comandos de voz mutados' : conversaAppAndroid ? 'Comandos de voz da conversa ativos' : voice.listening ? gravarComMicrofoneEscolhido() ? 'Parar de gravar e transcrever' : 'Parar de ouvir' : 'Falar com o JARVIS'} title={vozSilenciada ? 'Reative o JARVIS no botão de mudo para usar a voz' : conversaAppAndroid ? 'A conversa com o app está ouvindo por voz' : 'Comando por voz'}>
            <Mic size={17} />
          </button>
          <button
            className={classNames('mic-button', escuta.ativa && 'active')}
            onClick={alternarEscuta}
            disabled={vozSilenciada}
            aria-label={vozSilenciada ? 'Escuta mutada' : escuta.ativa ? 'Parar a escuta' : temAplicativoAndroidNativo() ? 'Palavra de ativação (Etapa 2, ainda indisponível)' : 'Chamar o JARVIS pelo nome'}
            aria-pressed={escuta.ativa}
            title={escuta.ativa ? 'Escuta ligada: diga “Jarvis”' : temAplicativoAndroidNativo() ? 'Etapa 2 ainda indisponível; controle a escuta da Etapa 1 no menu Seg.' : 'Chamar o JARVIS pelo nome (diga “Jarvis”)'}
          >
            <Ear size={17} />
          </button>
          <button
            className={classNames('mic-button', vozSilenciada && 'active')}
            onClick={alternarMudo}
            aria-label={vozSilenciada ? 'Reativar a voz do JARVIS' : 'Mutar: parar escuta e fala'}
            aria-pressed={vozSilenciada}
            title={vozSilenciada ? 'Mudo ativado: toque para reativar a fala. A escuta não será reiniciada.' : 'Mutar: interromper agora a escuta e a fala do JARVIS'}
          >
            {vozSilenciada ? <VolumeX size={17} /> : <Volume2 size={17} />}
          </button>
          <button className="send-button" onClick={submit} disabled={!input.trim() || Boolean(processing)} aria-label="Enviar mensagem"><ArrowUp size={18} /></button>
        </div>
        <div className="composer-hint"><span>Enter para enviar</span><span>•</span><span>Shift + Enter para nova linha</span></div>
      </div>
    </section>
  );
}
