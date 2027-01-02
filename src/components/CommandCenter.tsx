import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUpRight, AudioLines, CheckSquare2, Clock3, Mic, Sparkles } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { useSpeechInput } from '../hooks/useSpeechInput';
import { gravarComMicrofoneEscolhido } from '../lib/medirMicrofone';
import { BlocoDaChamadaDoMicrofone, RelatorioDeVoz, SeletorDeMicrofoneDoRelatorio } from './RelatorioDeVoz';
// O painel do agente de diagnóstico carrega sob demanda: mantém o chunk
// principal do PC abaixo do limite (ele não é usado em todo fluxo).
const AgenteDeDiagnosticoVoz = lazy(() =>
  import('./AgenteDeDiagnosticoVoz').then((m) => ({ default: m.AgenteDeDiagnosticoVoz })),
);
import { motivoDoNavegador } from '../lib/vozDiagnostico';
import { skills } from '../data/skills';
import { classNames } from '../lib/utils';
import { erroReconhecedorEhRecuperavel, temAplicativoAndroidNativo } from '../lib/vozAndroid';

export function CommandCenter() {
  const { sendMessage, enviarPorVoz, openTaskModal, startFocus, automations, pushToast, pythonSkills, backendOnline, falando, vozSilenciada, processing, pendingAndroidApp, androidActionBusy } = useApp();
  const voice = useSpeechInput();
  const navigate = useNavigate();
  const [orbCaptureAtiva, setOrbCaptureAtiva] = useState(false);
  const [paginaVisivel, setPaginaVisivel] = useState(() => typeof document === 'undefined' || document.visibilityState === 'visible');
  const retriesOcupadoRef = useRef(0);

  const enviarComandoReconhecido = useCallback((texto: string) => {
    retriesOcupadoRef.current = 0;
    // O botão representa a escuta contínua desejada. Cada comando fecha a
    // tentativa atual; a próxima começa após a resposta do JARVIS.
    enviarPorVoz(texto);
  }, [enviarPorVoz]);

  useEffect(() => {
    const atualizarVisibilidade = () => setPaginaVisivel(document.visibilityState === 'visible');
    document.addEventListener('visibilitychange', atualizarVisibilidade);
    atualizarVisibilidade();
    return () => document.removeEventListener('visibilitychange', atualizarVisibilidade);
  }, []);

  useEffect(() => {
    if (!vozSilenciada) return;
    setOrbCaptureAtiva(false);
    retriesOcupadoRef.current = 0;
    voice.cancel();
  }, [vozSilenciada, voice.cancel]);

  useEffect(() => {
    if (!voice.error) return;
    setOrbCaptureAtiva(false);
    retriesOcupadoRef.current = 0;
    pushToast('Comando de voz indisponível', voice.error, 'warning');
  }, [pushToast, voice.error]);

  useEffect(() => {
    if (vozSilenciada || !orbCaptureAtiva || !temAplicativoAndroidNativo() || voice.listening) return undefined;
    const silencio = voice.nativeStatus.startsWith('Nenhuma fala');
    const ocupado = voice.nativeStatus.startsWith('Reconhecedor ocupado');
    const codigo = voice.nativeStatus.match(/^Erro ([^:]+):/)?.[1] ?? '';
    const codigoRelatorio = voice.relatorio?.codigo ?? '';
    const recuperavel = erroReconhecedorEhRecuperavel(codigo || codigoRelatorio);
    if (!silencio && !ocupado && (!voice.error || !recuperavel)) return undefined;

    const atrasoMs = ocupado ? Math.min(1600, 600 * (2 ** retriesOcupadoRef.current++)) : 350;
    const retry = window.setTimeout(() => {
      if (!orbCaptureAtiva) return;
      if (!voice.start(enviarComandoReconhecido) && voice.error) setOrbCaptureAtiva(false);
    }, atrasoMs);
    return () => window.clearTimeout(retry);
  }, [enviarComandoReconhecido, orbCaptureAtiva, vozSilenciada, voice.error, voice.listening, voice.nativeStatus, voice.relatorio, voice.start]);

  // Após um comando final, mantenha o modo contínuo vivo e abra uma nova
  // tentativa depois da resposta falada/processamento. Pedido de confirmação de
  // app pertence ao ChatPanel; não abrir um segundo reconhecedor concorrente.
  useEffect(() => {
    if (vozSilenciada || !orbCaptureAtiva || !paginaVisivel || !temAplicativoAndroidNativo() || voice.listening || pendingAndroidApp || androidActionBusy || falando || processing) return undefined;
    if (voice.error || voice.nativeStatus.startsWith('Nenhuma fala') || voice.nativeStatus.startsWith('Reconhecedor ocupado')) return undefined;
    if (!voice.nativeStatus.startsWith('Fonte ')) return undefined;

    const restart = window.setTimeout(() => {
      if (!vozSilenciada && orbCaptureAtiva && paginaVisivel && !pendingAndroidApp && !androidActionBusy && !falando && !processing) {
        voice.start(enviarComandoReconhecido);
      }
    }, 900);
    return () => window.clearTimeout(restart);
  }, [androidActionBusy, enviarComandoReconhecido, falando, orbCaptureAtiva, paginaVisivel, pendingAndroidApp, processing, vozSilenciada, voice.error, voice.listening, voice.nativeStatus, voice.start]);

  const alternarOrb = () => {
    if (vozSilenciada) return;
    if (orbCaptureAtiva) {
      setOrbCaptureAtiva(false);
      retriesOcupadoRef.current = 0;
      if (voice.listening) voice.stop();
      else voice.cancel();
      return;
    }
    retriesOcupadoRef.current = 0;
    setOrbCaptureAtiva(true);
    if (!voice.start(enviarComandoReconhecido)) setOrbCaptureAtiva(false);
  };

  const orbOuvindo = (orbCaptureAtiva && !pendingAndroidApp && !androidActionBusy) || voice.listening;
  // 0.105.106 — no caminho gravar+transcrever, a cópia final é o texto do
  // Whisper: o segundo toque encerra e transcreve na hora.
  const gravandoLocal = voice.listening && gravarComMicrofoneEscolhido();
  const listeningCopy = voice.transcript || (voice.listening
    ? gravandoLocal
      ? 'Gravando com o microfone escolhido. Toque no orbe de novo quando terminar de falar — transcrevo aqui mesmo.'
      : 'Pode falar. Estou ouvindo...'
    : falando || processing
      ? 'Aguarde a resposta; vou continuar ouvindo depois.'
      : 'Preparando a próxima escuta...');
  const nivelAudio = Math.max(0, Math.min(1, voice.nivelAoVivo));
  const sinalAudioDetectado = nivelAudio >= 0.02;

  return (
    <section className={classNames('command-center', orbOuvindo && 'is-listening')}>
      <div className="console-grid" aria-hidden="true" />
      <header className="console-header">
        <span><i /> JARVIS / NÚCLEO 01</span>
        <button onClick={() => navigate('/conversa')}>ABRIR CANAL <ArrowUpRight size={13} /></button>
      </header>
      <div className="console-body">
        <div className="console-copy">
          <span className="eyebrow">ASSISTENTE PESSOAL</span>
          <h2>{orbOuvindo ? 'Estou ouvindo.' : 'Como posso ajudar?'}</h2>
          <p>{orbOuvindo ? listeningCopy : 'Fale ou escolha uma ação para começar.'}</p>
        </div>
        <button
          className="orb-button"
          onClick={alternarOrb}
          disabled={vozSilenciada}
          aria-label={vozSilenciada ? 'Comando de voz mutado; reative no controle de mudo da conversa' : orbOuvindo ? 'Parar reconhecimento de voz' : 'Ativar comando de voz'}
        >
          <span className="orb-halo" />
          <span className="orb-ring orb-ring-one"><i /></span>
          <span className="orb-ring orb-ring-two"><i /></span>
          <span className="orb-ring orb-ring-three" />
          <span className="orb-core">{orbOuvindo ? <AudioLines size={31} /> : <Mic size={29} />}</span>
        </button>
        <div className="console-readout">
          <div><span>SKILLS LOCAIS</span><strong>{String(skills.filter((skill) => skill.active).length + pythonSkills.length).padStart(2, '0')}</strong></div>
          <div><span>AUTOMAÇÕES</span><strong>{String(automations.filter((automation) => automation.enabled).length).padStart(2, '0')}</strong></div>
          <div><span>CONEXÃO</span><strong className="readout-local">{backendOnline ? 'API + LOCAL' : 'LOCAL'}</strong></div>
        </div>
      </div>
      {voice.nativeStatus && (
        <div className="voice-test" role="status">
          <strong>Captação nativa</strong>
          <span>{voice.nativeStatus}</span>
          {voice.listening && (
            <div className="native-live-meter">
              <span>{sinalAudioDetectado ? 'Atividade de áudio reportada pelo serviço offline; aguardando a transcrição.' : 'O serviço offline ainda não reporta fala; pode continuar falando perto do microfone.'}</span>
              <div
                className="voice-meter"
                role="meter"
                aria-label="Nível de áudio reportado pelo reconhecedor offline"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(nivelAudio * 100)}
              >
                {Array.from({ length: 16 }, (_, index) => (
                  <i key={index} className={index < Math.round(Math.sqrt(nivelAudio) * 16) ? 'on' : ''} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
      {voice.medindo && (
        <div className="voice-test" role="status">
          <strong>Testando o microfone…</strong>
          <span>Fale alguma coisa agora. A barra mostra o que o microfone entrega.</span>
          <div className="voice-meter" aria-hidden="true">
            {Array.from({ length: 16 }, (_, index) => (
              <i key={index} className={index < Math.round(Math.min(1, voice.nivelAoVivo) * 16) ? 'on' : ''} />
            ))}
          </div>
        </div>
      )}
      {!voice.medindo && voice.relatorio && (
        <div className="voice-report" role="alert">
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
      <RelatorioDeVoz classe="voice-report" />
      {voice.listening && sinalAudioDetectado && (
        <div className="voice-wave has-signal" aria-hidden="true">
          {Array.from({ length: 32 }, (_, index) => {
            const forma = 0.25 + Math.abs(Math.sin(index * 0.7)) * 0.75;
            return <i key={index} style={{ height: `${Math.max(2, Math.round(nivelAudio * 42 * forma))}px` }} />;
          })}
        </div>
      )}
      <Suspense fallback={null}>
        <AgenteDeDiagnosticoVoz />
      </Suspense>
      <footer className="console-actions">
        <button onClick={() => sendMessage('Resumo do dia')}><Sparkles size={15} /><span>Resumo do dia</span></button>
        <button onClick={openTaskModal}><CheckSquare2 size={15} /><span>Nova tarefa</span></button>
        <button onClick={() => startFocus(25)}><Clock3 size={15} /><span>Iniciar foco</span></button>
      </footer>
    </section>
  );
}
