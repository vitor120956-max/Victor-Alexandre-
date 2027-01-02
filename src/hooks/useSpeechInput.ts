import { useCallback, useEffect, useRef, useState } from 'react';
import { registrarFalhaDeVoz } from '../lib/api';
import {
  erroReconhecedorEhOcupado,
  erroReconhecedorEhRecuperavel,
  ouvirEventosDeVozAndroid,
  parcialPodePedirConfirmacaoDeApp,
  parcialPodeResponderConfirmacaoApp,
  parcialPodeExecutarComandoMidia,
  ponteDeVozAndroid,
  reconhecimentoAndroidDisponivel,
  resolverTranscricaoNativa,
  type EventoDeVozAndroid,
  type PonteDeVozAndroid,
} from '../lib/vozAndroid';
import {
  definirGravarComMicrofone,
  deveAtivarGravacao,
  garantirMicrofonePreferido,
  gravarComMicrofoneEscolhido,
  listarMicrofonesDoNavegador,
  medirMicrofone,
  microfonePreferido,
  type AnalisadorDeAudio,
  type MedicaoDoMicrofone,
} from '../lib/medirMicrofone';
import { comecarAGravar, type GravadorAtivo } from '../lib/gravarAudio';
import { transcreverPcmWhisper } from '../lib/transcricaoWhisper';
import { liberarMicrofone, novoNomeDeMicrofone, pedirMicrofone } from '../lib/microfone';
import { juntarPassos, limparMarcacao, mereceLeituraDoAparelho, pareceCelular, relatorioDaFalha, type RelatorioDaFalha } from '../lib/vozDiagnostico';
import { registrarEvento } from '../lib/vozAgenteDiagnostico';

interface RecognitionResultLike {
  isFinal: boolean;
  0: { transcript: string };
}

interface RecognitionEventLike {
  results: {
    length: number;
    [index: number]: RecognitionResultLike;
  };
}

interface RecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: RecognitionEventLike) => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onstart?: (() => void) | null;
  onaudiostart?: (() => void) | null;
  onspeechstart?: (() => void) | null;
  start: () => void;
  abort: () => void;
}

type RecognitionConstructor = new () => RecognitionLike;

function recognitionConstructor(): RecognitionConstructor | undefined {
  if (typeof window === 'undefined') return undefined;
  const target = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return target.SpeechRecognition ?? target.webkitSpeechRecognition;
}

const MAX_TENTATIVAS = 3;
const REINICIO_MS = 450;
const SEM_EVENTO_MS = 15_000;
const PAUSA_ANTES_DE_MEDIR_MS = 600;
const DURACAO_DA_MEDICAO_MS = 2500;
// O dono pede para medir de novo: ele precisa de tempo para começar a falar.
const DURACAO_DA_MEDICAO_MANUAL_MS = 3500;

const dormir = (ms: number) => new Promise<void>((resolve) => {
  setTimeout(resolve, ms);
});

/**
 * 0.103.1 — o botão de voz que nunca mais volta em silêncio.
 *
 * Até a 0.103.0, quando o reconhecedor do navegador encerrava a sessão sem
 * texto, o botão voltava para "Como posso ajudar?" e não dizia nada: o dono
 * tocava, falava, e nada acontecia. Era o sintoma de "o áudio do celular não
 * funciona" — sem causa, sem medida, sem saída.
 *
 * O que muda aqui:
 *
 * - **Toda falha vira um relatório que fica na tela** (`relatorio`), com a
 *   causa e o que fazer. Nada de aviso que some em 4 segundos.
 * - **A falha é medida.** Depois de uma sessão sem texto, o JARVIS abre o
 *   microfone e mede o sinal por 2,5 s (`medirMicrofone`): silêncio, som fraco
 *   ou som normal são coisas diferentes, e só a medição separa "o dono não
 *   falou" de "o microfone do aparelho está mudo".
 * - **O Android não derruba a sessão na primeira pausa.** Ele encerra a escuta
 *   depois de uns 3 s de silêncio; a tentativa recomeça sozinha, até três
 *   vezes, sem pedir outro toque.
 * - **Texto que só veio como provisório é aproveitado** quando a sessão
 *   termina sem resultado final.
 * - **Reconhecedor que não devolve nenhum evento** (acontece no Android) é
 *   percebido por um relógio de 15 s, em vez de o botão ficar ouvindo para
 *   sempre.
 * - **Um microfone, um dono por vez** (`lib/microfone`): o botão do meio, o
 *   microfone da conversa e a escuta contínua não podem abrir dois
 *   reconhecedores juntos — no Android o segundo fica sem áudio.
 * - **O aparelho é lido, não o dono.** Quando a causa é do áudio do aparelho,
 *   o JARVIS pede ao servidor a leitura do `dumpsys audio` (só leitura).
 */
export function useSpeechInput() {
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [error, setError] = useState('');
  const [relatorio, setRelatorio] = useState<RelatorioDaFalha | null>(null);
  const [medindo, setMedindo] = useState(false);
  const [nivelAoVivo, setNivelAoVivo] = useState(0);
  const [nativeStatus, setNativeStatus] = useState('');

  const recognitionRef = useRef<RecognitionLike | null>(null);
  const analisadorRef = useRef<AnalisadorDeAudio | null>(null);
  const gravadorRef = useRef<GravadorAtivo | null>(null);
  const gravadorTimerRef = useRef<number | null>(null);
  const transcrevendoRef = useRef(false);
  const finalTextRef = useRef('');
  const interimRef = useRef('');
  const onFinalRef = useRef<((text: string) => void) | undefined>(undefined);
  const onRecoverablePartialRef = useRef<((text: string) => void) | undefined>(undefined);
  const aceitarComandoMidiaParcialRef = useRef(false);
  const onSpeechDetectedRef = useRef<(() => void) | undefined>(undefined);
  const speechDetectedForAttemptRef = useRef(false);
  const tentativasRef = useRef(0);
  const ouvindoRef = useRef(false);
  const encerradoRef = useRef(true);
  const reagendarRef = useRef(false);
  const falhaRef = useRef('');
  const perdidoRef = useRef(false);
  const nativeActiveRef = useRef(false);
  const nativeBridgeRef = useRef<PonteDeVozAndroid | null>(null);
  const nativeRemoveListenerRef = useRef<(() => void) | null>(null);
  const timersRef = useRef<{ reinicio?: number; vigilancia?: number }>({});
  const nomeRef = useRef(novoNomeDeMicrofone('voz'));
  const montadoRef = useRef(true);
  const relatorioRef = useRef<RelatorioDaFalha | null>(null);
  const medindoRef = useRef(false);
  const microfoneAcessivelRef = useRef<boolean | undefined>(undefined);
  const nativeBridge = ponteDeVozAndroid();
  const modoNativo = nativeBridge !== null;
  const nativeReady = reconhecimentoAndroidDisponivel(nativeBridge);
  const supported = modoNativo ? nativeReady : typeof window !== 'undefined' && Boolean(recognitionConstructor());
  const seguro = typeof window !== 'undefined' ? window.isSecureContext !== false : true;

  const limparTimers = useCallback(() => {
    window.clearTimeout(timersRef.current.reinicio);
    window.clearTimeout(timersRef.current.vigilancia);
    timersRef.current = {};
  }, []);

  const abortar = useCallback(() => {
    const recognition = recognitionRef.current;
    recognitionRef.current = null;
    if (!recognition) return;
    recognition.onend = null;
    recognition.onresult = null;
    recognition.onerror = null;
    try {
      recognition.abort();
    } catch {
      // Já parado.
    }
  }, []);

  const soltar = useCallback(() => {
    limparTimers();
    recognitionRef.current = null;
    liberarMicrofone(nomeRef.current);
  }, [limparTimers]);

  const marcarOuvindo = useCallback((valor: boolean) => {
    ouvindoRef.current = valor;
    setListening(valor);
  }, []);

  const limparSessaoNativa = useCallback(() => {
    window.clearTimeout(timersRef.current.vigilancia);
    timersRef.current.vigilancia = undefined;
    nativeRemoveListenerRef.current?.();
    nativeRemoveListenerRef.current = null;
    nativeActiveRef.current = false;
    nativeBridgeRef.current = null;
  }, []);

  const cancelarSessaoNativa = useCallback(() => {
    const ponte = nativeBridgeRef.current;
    const estavaAtiva = nativeActiveRef.current;
    limparSessaoNativa();
    if (!estavaAtiva) return;
    try {
      if (ponte?.cancelar) ponte.cancelar();
      else ponte?.parar();
    } catch {
      // A Activity pode já ter sido encerrada.
    }
  }, [limparSessaoNativa]);

  // Outro dono tomou o microfone: sai do caminho, sem relatório e sem brigar.
  const perder = useCallback(() => {
    perdidoRef.current = true;
    encerradoRef.current = true;
    reagendarRef.current = false;
    cancelarSessaoNativa();
    abortar();
    limparTimers();
    try {
      analisadorRef.current?.parar();
    } catch {
      // Já solto.
    }
    analisadorRef.current = null;
    medindoRef.current = false;
    marcarOuvindo(false);
    setMedindo(false);
    setNivelAoVivo(0);
  }, [abortar, cancelarSessaoNativa, limparTimers, marcarOuvindo]);

  // Mede o microfone, classifica a falha e pergunta ao servidor o que ele leu
  // do aparelho. É o que `encerrarComFalha` e o "Testar de novo" usam — a
  // segunda medição é a que vale, porque na primeira o dono pode não ter
  // falado a tempo.
  const medirEClassificar = useCallback(async (codigo: string, duracaoMs = DURACAO_DA_MEDICAO_MS) => {
    if (medindoRef.current) return;
    medindoRef.current = true;
    setMedindo(true);
    setNivelAoVivo(0);
    perdidoRef.current = false;
    pedirMicrofone(nomeRef.current, perder);

    let medicao: MedicaoDoMicrofone | null = null;
    let deviceIdMedicao = '';
    if (supported && seguro && !modoNativo) {
      // O serviço de voz do Android precisa de um instante para soltar o microfone.
      await dormir(PAUSA_ANTES_DE_MEDIR_MS);
      if (!montadoRef.current || perdidoRef.current) {
        soltar();
        return;
      }
      // 0.105.106 — sem escolha salva, o JARVIS escolhe sozinho o microfone
      // de verdade da lista do navegador (nome de microfone, nunca loopback)
      // e mede nele: zero clique do dono em tela de configuração.
      if (!microfonePreferido() && typeof navigator !== 'undefined' && !pareceCelular(navigator.userAgent)) {
        garantirMicrofonePreferido(await listarMicrofonesDoNavegador());
      }
      deviceIdMedicao = microfonePreferido();
      medicao = await medirMicrofone({
        duracaoMs,
        // 0.105.105 — mede no microfone escolhido no seletor do relatório.
        deviceId: deviceIdMedicao || undefined,
        aoAbrir: (analisador) => {
          analisadorRef.current = analisador;
        },
        interromper: () => perdidoRef.current || !montadoRef.current,
        aoNivel: (_nivel, pico) => {
          if (montadoRef.current && !perdidoRef.current) setNivelAoVivo(pico);
        },
      });
      analisadorRef.current = null;
    }
    soltar();
    if (!montadoRef.current || perdidoRef.current) return;

    medindoRef.current = false;
    setMedindo(false);
    setNivelAoVivo(0);
    const novo = relatorioDaFalha({
      codigo,
      seguro,
      suportado: supported,
      medicao,
      microfoneAcessivel: microfoneAcessivelRef.current,
    });
    // 0.105.106 — o microfone escolhido entregou som na medição, mas quem
    // falhou foi o reconhecedor no padrão mudo do navegador: daqui em
    // diante o botão grava com ESTE microfone e transcreve local (Whisper),
    // sem o dono tocar em configuração nenhuma.
    const noCelularAqui = typeof navigator !== 'undefined' && pareceCelular(navigator.userAgent);
    const ativouGravacao = deveAtivarGravacao(medicao, deviceIdMedicao, noCelularAqui);
    if (ativouGravacao) definirGravarComMicrofone(true);
    const relatorioFinal: RelatorioDaFalha = ativouGravacao
      ? {
          ...novo,
          passos: juntarPassos(novo.passos, [
            'O microfone escolhido entregou som na medição. A partir de agora o botão de microfone grava com ele e transcreve aqui mesmo (Whisper local, sem internet) — toque no microfone e fale, sem configurar nada.',
          ]),
        }
      : novo;
    relatorioRef.current = relatorioFinal;
    setRelatorio(relatorioFinal);
    setError(novo.texto);

    if (!mereceLeituraDoAparelho(novo.causa)) return;
    const leitura = await registrarFalhaDeVoz({
      codigo: novo.codigo,
      causa: novo.causa,
      nivel: novo.nivel,
      pico: novo.pico,
      medido: novo.medido,
    });
    if (!montadoRef.current || perdidoRef.current || !leitura) return;
    const comAparelho: RelatorioDaFalha = {
      ...relatorioFinal,
      passos: juntarPassos(relatorioFinal.passos, leitura.passos),
      aparelho: {
        resumo: limparMarcacao(leitura.resumo),
        passos: leitura.passos.map(limparMarcacao),
        linhas: leitura.linhas,
      },
    };
    relatorioRef.current = comAparelho;
    setRelatorio(comAparelho);
  }, [modoNativo, perder, seguro, soltar, supported]);

  const encerrarComFalha = useCallback(async (codigo: string) => {
    if (encerradoRef.current) return;
    encerradoRef.current = true;
    reagendarRef.current = false;
    abortar();
    limparTimers();
    marcarOuvindo(false);
    setTranscript('');
    await medirEClassificar(codigo);
  }, [abortar, limparTimers, marcarOuvindo, medirEClassificar]);

  // 0.103.2 — o dono leu "ficou em silêncio" e não sabe se estava falando:
  // mede de novo, com tempo para começar.
  const medirDeNovo = useCallback(() => {
    const atual = relatorioRef.current;
    if (!atual || medindoRef.current) return;
    void medirEClassificar(atual.codigo, DURACAO_DA_MEDICAO_MANUAL_MS);
  }, [medirEClassificar]);

  const iniciarVozNativa = useCallback((onFinal?: (text: string) => void, conversaGerenciadaPeloServico = false) => {
    const trace = (stage: 'web_event' | 'web_callback', code: string) => {
      try { nativeBridge?.registrarDiagnosticoVozAndroid?.(stage, code); } catch { /* diagnóstico nunca bloqueia a fala */ }
    };
    if (!nativeBridge) return;
    if (!nativeReady) {
      setError(
        'Este JARVIS precisa do serviço de reconhecimento offline em português do aparelho. ' +
          'Não vou trocar silenciosamente para o reconhecimento do navegador ou da nuvem.',
      );
      setNativeStatus('CAMCORDER não iniciado: serviço offline indisponível.');
      return;
    }
    if (nativeActiveRef.current) return;

    encerradoRef.current = false;
    perdidoRef.current = false;
    finalTextRef.current = '';
    interimRef.current = '';
    onFinalRef.current = onFinal;
    setTranscript('');
    setError('');
    setNativeStatus('Abrindo CAMCORDER e reconhecedor offline…');
    relatorioRef.current = null;
    setRelatorio(null);
    pedirMicrofone(nomeRef.current, perder);
    nativeBridgeRef.current = nativeBridge;
    nativeActiveRef.current = true;

    const concluir = (textoBruto: string, mensagemDeErro = '', codigoDeErro = '') => {
      if (!nativeActiveRef.current) return;
      const texto = resolverTranscricaoNativa(textoBruto, finalTextRef.current, interimRef.current);
      const erroRecuperavel = Boolean(mensagemDeErro) && erroReconhecedorEhRecuperavel(codigoDeErro);
      const encerrarLigacaoNativa = () => {
        limparSessaoNativa();
        marcarOuvindo(false);
        setNivelAoVivo(0);
        soltar();
      };

      // Na conversa com um app externo, o foreground service é o único dono
      // dos retries CAMCORDER. Manter o listener evita um segundo start JS no
      // mesmo instante do retry nativo e não perde os eventos da próxima tentativa.
      if (conversaGerenciadaPeloServico && erroRecuperavel) {
        if (texto) {
          finalTextRef.current = texto;
          interimRef.current = texto;
          setTranscript(texto);
          const parcialSeguro = parcialPodePedirConfirmacaoDeApp(texto, codigoDeErro)
            || Boolean(onRecoverablePartialRef.current && parcialPodeResponderConfirmacaoApp(texto, codigoDeErro))
            || Boolean(aceitarComandoMidiaParcialRef.current && onRecoverablePartialRef.current
              && parcialPodeExecutarComandoMidia(texto, codigoDeErro));
          if (parcialSeguro) {
            encerrarLigacaoNativa();
            // O caminho existente abaixo aplica a allowlist e confirmações.
          } else {
            trace('web_callback', 'parcial_preservado_sem_envio');
            setError('');
            setNativeStatus('O ASR trouxe apenas um parcial; não enviei como comando. Mantendo a conversa e aguardando a próxima tentativa CAMCORDER.');
            finalTextRef.current = '';
            interimRef.current = '';
            return;
          }
        } else {
          trace('web_callback', 'falha_sem_transcricao');
          setError('');
          setNativeStatus('O ASR não fechou uma transcrição nesta tentativa; o serviço CAMCORDER está preparando outra.');
          return;
        }
      } else {
        encerrarLigacaoNativa();
      }

      if (texto) {
        finalTextRef.current = texto;
        interimRef.current = texto;
        setTranscript(texto);
        setError('');
        if (mensagemDeErro) {
          const parcialSeguro = parcialPodePedirConfirmacaoDeApp(texto, codigoDeErro);
          const recuperavel = erroReconhecedorEhRecuperavel(codigoDeErro);
          const ocupado = erroReconhecedorEhOcupado(codigoDeErro);
          if (parcialSeguro) {
            setError('');
            setNativeStatus('Pedido parcial de abertura reconhecido; aguardando sua confirmação antes de abrir o app.');
            // A allowlist do Android só cria um pedido de confirmação; não abre
            // o app até o usuário confirmar explicitamente.
            trace('web_callback', 'pedido_abertura_recuperado');
            onFinalRef.current?.(texto);
            return;
          }
          if (onRecoverablePartialRef.current && parcialPodeResponderConfirmacaoApp(texto, codigoDeErro)) {
            setError('');
            setNativeStatus('Resposta curta reconhecida em parcial; aplicando a confirmação explícita.');
            trace('web_callback', 'confirmacao_recuperada_parcial');
            onRecoverablePartialRef.current(texto);
            return;
          }
          if (aceitarComandoMidiaParcialRef.current && onRecoverablePartialRef.current
              && parcialPodeExecutarComandoMidia(texto, codigoDeErro)) {
            setError('');
            setNativeStatus('Comando de mídia explícito recuperado do parcial após silêncio/timeout; executando no app em foco.');
            trace('web_callback', 'comando_midia_recuperado_parcial');
            onRecoverablePartialRef.current(texto);
            return;
          }
          trace('web_callback', 'parcial_preservado_sem_envio');
          setError(recuperavel ? '' : mensagemDeErro);
          setNativeStatus(ocupado
            ? 'Reconhecedor ocupado; aguardando para tentar novamente…'
            : recuperavel
              ? 'Nenhuma fala finalizada; transcrição parcial preservada sem envio; preparando nova tentativa…'
              : `Transcrição parcial preservada; não enviada. ${mensagemDeErro}`);
          return;
        }
        trace('web_callback', mensagemDeErro ? 'resultado_recuperado' : 'resultado_final_entregue');
        onFinalRef.current?.(texto);
      } else {
        trace('web_callback', mensagemDeErro ? 'falha_sem_transcricao' : 'resultado_vazio');
        const recuperavel = !mensagemDeErro || erroReconhecedorEhRecuperavel(codigoDeErro);
        if (recuperavel) {
          setError('');
          setNativeStatus(erroReconhecedorEhOcupado(codigoDeErro)
            ? 'Reconhecedor ocupado; aguardando para tentar novamente…'
            : 'Nenhuma fala reconhecida; aguardando nova tentativa.');
        } else {
          setError(mensagemDeErro);
        }
      }
    };

    nativeRemoveListenerRef.current = ouvirEventosDeVozAndroid((evento: EventoDeVozAndroid) => {
      if (!nativeActiveRef.current) {
        trace('web_event', `ignorado_${evento.tipo}`);
        return;
      }
      trace('web_event', `recebido_${evento.tipo}`);
      if (evento.tipo === 'pronto') {
        if (conversaGerenciadaPeloServico) {
          finalTextRef.current = '';
          interimRef.current = '';
          setTranscript('');
        }
        const rota = evento.rota ? ` · rota reportada: ${evento.rota}` : '';
        const microfones = evento.microfones?.length ? ` · microfones: ${evento.microfones.join(', ')}` : '';
        const reconhecimento = evento.reconhecimento === 'dispositivo' ? 'offline no aparelho' : 'local solicitado';
        setNativeStatus(`Fonte ${evento.fontePedida || 'CAMCORDER'} solicitada · reconhecimento ${reconhecimento}${rota}${microfones}`);
        return;
      }
      if (evento.tipo === 'estado') {
        setNativeStatus(evento.mensagem);
        return;
      }
      if (evento.tipo === 'nivel') {
        setNivelAoVivo(Math.max(0, Math.min(1, evento.nivel)));
        return;
      }
      if (evento.tipo === 'parcial') {
        interimRef.current = evento.texto.trim();
        setTranscript(interimRef.current);
        if (interimRef.current && !speechDetectedForAttemptRef.current) {
          speechDetectedForAttemptRef.current = true;
          onSpeechDetectedRef.current?.();
        }
        return;
      }
      if (evento.tipo === 'resultado') {
        concluir(evento.texto);
        return;
      }
      if (evento.tipo === 'parado') {
        concluir(evento.texto || '');
        return;
      }
      if (evento.tipo === 'erro') {
        setNativeStatus(`Erro ${evento.codigo || 'captura'}: ${evento.mensagem || 'falha no reconhecimento local.'}`);
        concluir('', evento.mensagem || `Falha no reconhecimento local (${evento.codigo}).`, evento.codigo || '');
      }
    });

    marcarOuvindo(true);
    if (conversaGerenciadaPeloServico) {
      setNativeStatus('Listener conectado à conversa CAMCORDER; o serviço foreground controla a captura e os retries.');
      return;
    }
    try {
      nativeBridge.iniciar('pt-BR');
    } catch {
      concluir('', 'O Android não conseguiu iniciar a captura CAMCORDER.');
    }
  }, [limparSessaoNativa, marcarOuvindo, nativeBridge, nativeReady, perder, soltar]);

  const iniciarTentativa = useCallback(async (onFinal?: (text: string) => void) => {
    const Constructor = recognitionConstructor();
    if (!Constructor) {
      void encerrarComFalha('sem-suporte');
      return;
    }
    encerradoRef.current = false;
    falhaRef.current = '';
    reagendarRef.current = false;
    finalTextRef.current = '';
    interimRef.current = '';
    onFinalRef.current = onFinal;
    setTranscript('');
    setError('');
    relatorioRef.current = null;
    setRelatorio(null);
    pedirMicrofone(nomeRef.current, perder);

    // Pré-check `getUserMedia`: separa "o microfone foi negado" de "o
    // serviço de reconhecimento foi negado". O navegador pode ter a
    // permissão do microfone permitida e ainda negar o SpeechRecognition;
    // nesse caso o getUserMedia passa e a causa é o serviço, não o mic.
    microfoneAcessivelRef.current = undefined;
    if (seguro && typeof navigator !== 'undefined' && typeof navigator.mediaDevices?.getUserMedia === 'function') {
      try {
        const preferido = microfonePreferido();
        let stream: MediaStream;
        try {
          stream = await navigator.mediaDevices.getUserMedia(
            preferido ? { audio: { deviceId: { exact: preferido } } } : { audio: true },
          );
        } catch (erroPre) {
          // 0.105.105 — microfone escolhido sumiu (desplugado?): o padrão
          // do navegador vale pela tentativa, sem declarar negação.
          const nomePre = erroPre instanceof Error ? erroPre.name : '';
          if (!preferido || (nomePre !== 'OverconstrainedError' && nomePre !== 'NotFoundError')) throw erroPre;
          stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        }
        microfoneAcessivelRef.current = true;
        stream.getTracks().forEach((track) => track.stop());
      } catch {
        microfoneAcessivelRef.current = false;
      }
    } else {
      microfoneAcessivelRef.current = true;
    }
    if (microfoneAcessivelRef.current === false) {
      // Sem acesso ao microfone, o reconhecedor vai negar de novo: classifique
      // antes de tentar, para o relatório mostrar a causa real.
      void encerrarComFalha('microfone-negado-precheck');
      return;
    }

    const recognition = new Constructor();
    recognition.lang = 'pt-BR';
    recognition.continuous = false;
    recognition.interimResults = true;

    // Nenhum evento em 15 s: no Android o reconhecedor às vezes começa e não
    // devolve nada. Sem este relógio, o botão ficaria "ouvindo" para sempre.
    const armar = () => {
      window.clearTimeout(timersRef.current.vigilancia);
      timersRef.current.vigilancia = window.setTimeout(() => {
        if (encerradoRef.current) return;
        if (reagendarRef.current) {
          reagendarRef.current = false;
          timersRef.current.reinicio = window.setTimeout(() => {
            if (!encerradoRef.current) iniciarTentativa(onFinalRef.current);
          }, REINICIO_MS);
          return;
        }
        void encerrarComFalha('sem-resposta');
      }, SEM_EVENTO_MS);
    };

    recognition.onresult = (event) => {
      armar();
      let texto = '';
      let final = '';
      for (let index = 0; index < event.results.length; index += 1) {
        const resultado = event.results[index];
        texto += resultado[0].transcript;
        if (resultado.isFinal) final += resultado[0].transcript;
      }
      interimRef.current = texto.trim();
      if (final.trim()) finalTextRef.current = final.trim();
      if (texto.trim() && !speechDetectedForAttemptRef.current) {
        speechDetectedForAttemptRef.current = true;
        onSpeechDetectedRef.current?.();
      }
      setTranscript(texto.trim());
      // Agente de diagnóstico: o navegador reconheceu texto (parcial ou final).
      registrarEvento('reconhecimento', 'useSpeechInput.recognition.onresult', final.trim() ? 'ok' : 'aguardando', {
        detalhe: final.trim() ? 'texto final reconhecido' : 'só texto provisório',
        texto: texto.trim(),
        origem: 'falado',
      });
    };
    recognition.onaudiostart = () => armar();
    recognition.onspeechstart = () => armar();

    const reagendar = () => {
      reagendarRef.current = false;
      limparTimers();
      timersRef.current.reinicio = window.setTimeout(() => {
        if (!encerradoRef.current) iniciarTentativa(onFinalRef.current);
      }, REINICIO_MS);
    };

    // O Android encerra a sessão a cada pausa de uns 3 s. Sem isto, o dono
    // toca, respira e a escuta já acabou — e o botão voltava em silêncio.
    const pedirNovaTentativa = () => {
      if (tentativasRef.current >= MAX_TENTATIVAS) return false;
      tentativasRef.current += 1;
      reagendarRef.current = true;
      return true;
    };

    recognition.onerror = (event) => {
      if (encerradoRef.current) return;
      const codigo = event.error;
      // `aborted` é o próprio JARVIS parando (o dono tocou de novo, outro
      // tomou o microfone): não é falha.
      if (codigo === 'aborted') return;
      armar();
      if (codigo === 'no-speech' && pedirNovaTentativa()) return;
      falhaRef.current = codigo;
      registrarEvento('falha', 'useSpeechInput.recognition.onerror', 'falhou', {
        detalhe: `reconhecedor do navegador encerrou com "${codigo}"`,
        origem: 'falado',
      });
      void encerrarComFalha(codigo);
    };

    recognition.onend = () => {
      if (encerradoRef.current || falhaRef.current) return;
      // Sem resultado final, o texto provisório ainda vale: é o que o dono
      // disse e o reconhecedor não teve tempo de fechar.
      const texto = finalTextRef.current.trim() || interimRef.current.trim();
      if (!texto && reagendarRef.current) {
        reagendar();
        return;
      }
      if (texto) {
        encerradoRef.current = true;
        abortar();
        soltar();
        marcarOuvindo(false);
        onFinalRef.current?.(texto);
        registrarEvento('envio', 'useSpeechInput.recognition.onend', 'ok', {
          detalhe: 'texto final entregue ao callback',
          texto,
          origem: 'falado',
        });
        return;
      }
      if (pedirNovaTentativa()) {
        reagendar();
        return;
      }
      void encerrarComFalha('fim');
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
      marcarOuvindo(true);
      armar();
      // Agente de diagnóstico: a tentativa de reconhecimento começou.
      registrarEvento('ativacao', 'useSpeechInput.iniciarTentativa', 'ok', {
        detalhe: 'Web Speech API do navegador iniciada (pt-BR)',
      });
    } catch {
      registrarEvento('ativacao', 'useSpeechInput.iniciarTentativa', 'falhou', {
        detalhe: 'o navegador não iniciou o reconhecimento',
      });
      void encerrarComFalha('sem-resposta');
    }
  }, [abortar, encerrarComFalha, limparTimers, marcarOuvindo, perder, soltar]);

  const descartarGravacao = useCallback(() => {
    if (gravadorTimerRef.current) {
      window.clearTimeout(gravadorTimerRef.current);
      gravadorTimerRef.current = null;
    }
    try {
      gravadorRef.current?.pararSemEntregar();
    } catch {
      // Já parado.
    }
    gravadorRef.current = null;
    if (montadoRef.current) {
      marcarOuvindo(false);
      setNivelAoVivo(0);
    }
  }, [marcarOuvindo]);

  const finalizarGravacao = useCallback(async () => {
    const gravador = gravadorRef.current;
    if (!gravador) return;
    gravadorRef.current = null;
    if (gravadorTimerRef.current) {
      window.clearTimeout(gravadorTimerRef.current);
      gravadorTimerRef.current = null;
    }
    let pcm: Uint8Array;
    try {
      pcm = await gravador.parar();
    } catch {
      soltar();
      marcarOuvindo(false);
      setNivelAoVivo(0);
      setError('Não consegui terminar a gravação do microfone.');
      return;
    }
    soltar();
    marcarOuvindo(false);
    setNivelAoVivo(0);
    if (!montadoRef.current || perdidoRef.current) return;
    transcrevendoRef.current = true;
    let texto = '';
    try {
      texto = await transcreverPcmWhisper(pcm, (mensagem) => {
        if (montadoRef.current) setError(mensagem);
      });
    } catch {
      transcrevendoRef.current = false;
      if (montadoRef.current) setError('Não consegui transcrever o que foi gravado.');
      return;
    }
    transcrevendoRef.current = false;
    if (!montadoRef.current || perdidoRef.current) return;
    setError('');
    const limpo = texto.trim();
    if (!limpo) {
      void encerrarComFalha('fim');
      return;
    }
    encerradoRef.current = true;
    onFinalRef.current?.(limpo);
    registrarEvento('envio', 'useSpeechInput.finalizarGravacao', 'ok', {
      detalhe: 'áudio do microfone escolhido transcrito localmente e entregue',
      texto: limpo,
      origem: 'falado',
    });
  }, [encerrarComFalha, marcarOuvindo, soltar]);

  const iniciarGravacao = useCallback(
    async (onFinal?: (text: string) => void) => {
      if (transcrevendoRef.current) return;
      onFinalRef.current = onFinal;
      perdidoRef.current = false;
      tentativasRef.current = 1;
      encerradoRef.current = false;
      pedirMicrofone(nomeRef.current, descartarGravacao);
      setTranscript('');
      setError('');
      relatorioRef.current = null;
      setRelatorio(null);
      try {
        const gravador = await comecarAGravar({
          deviceId: microfonePreferido() || undefined,
          aoNivel: (pico) => {
            if (montadoRef.current && !perdidoRef.current) setNivelAoVivo(pico);
          },
        });
        if (!montadoRef.current || perdidoRef.current || encerradoRef.current) {
          gravador.pararSemEntregar();
          return;
        }
        gravadorRef.current = gravador;
        marcarOuvindo(true);
        registrarEvento('ativacao', 'useSpeechInput.iniciarGravacao', 'ok', {
          detalhe: 'gravação com o microfone escolhido (transcrição local)',
        });
        // Teto de segurança: ninguém fica gravando para sempre sem querer.
        gravadorTimerRef.current = window.setTimeout(() => {
          void finalizarGravacao();
        }, 60_000);
      } catch (erro) {
        // O microfone escolhido sumiu ou recusou: volta ao reconhecedor
        // nesta tentativa e desliga o caminho automático.
        definirGravarComMicrofone(false);
        soltar();
        marcarOuvindo(false);
        registrarEvento('ativacao', 'useSpeechInput.iniciarGravacao', 'falhou', {
          detalhe: `gravação com o microfone escolhido falhou (${erro instanceof Error ? erro.name : 'erro'})`,
        });
        iniciarTentativa(onFinal);
      }
    },
    [descartarGravacao, finalizarGravacao, iniciarTentativa, marcarOuvindo, soltar],
  );

  const stop = useCallback(() => {
    if (gravadorRef.current) {
      void finalizarGravacao();
      return;
    }
    if (nativeActiveRef.current) {
      try {
        nativeBridgeRef.current?.parar();
      } catch {
        cancelarSessaoNativa();
        soltar();
        marcarOuvindo(false);
        setError('O Android não conseguiu finalizar a captura local.');
      }
      return;
    }
    const texto = finalTextRef.current.trim() || interimRef.current.trim();
    encerradoRef.current = true;
    reagendarRef.current = false;
    microfoneAcessivelRef.current = undefined;
    abortar();
    soltar();
    marcarOuvindo(false);
    // Tocar de novo com texto na tela é "pronto, pode enviar" — o que a 0.103.0
    // já fazia ao pedir o resultado final ao reconhecedor.
    if (texto) onFinalRef.current?.(texto);
  }, [abortar, cancelarSessaoNativa, finalizarGravacao, marcarOuvindo, soltar]);

  // 0.105.106 — caminho automático quando o padrão do navegador está mudo
  // mas o microfone escolhido entrega som (medição acima): grava com ESTE
  // dispositivo e transcreve com o Whisper local. O `SpeechRecognition` não
  // escolhe dispositivo — por isso ele segue sendo o caminho quando não há
  // microfone escolhido provado.
  const start = useCallback((onFinal?: (text: string) => void, onRecoverablePartial?: (text: string) => void, onSpeechDetected?: () => void, aceitarComandoMidiaParcial = false, conversaGerenciadaPeloServico = false): boolean => {
    // Durante o teste do microfone não dá para abrir o reconhecedor: no Android
    // os dois disputam o mesmo microfone.
    if (ouvindoRef.current || medindoRef.current || nativeActiveRef.current) return false;
    onRecoverablePartialRef.current = onRecoverablePartial;
    aceitarComandoMidiaParcialRef.current = aceitarComandoMidiaParcial;
    onSpeechDetectedRef.current = onSpeechDetected;
    speechDetectedForAttemptRef.current = false;
    perdidoRef.current = false;
    tentativasRef.current = 1;
    if (modoNativo) {
      iniciarVozNativa(onFinal, conversaGerenciadaPeloServico);
      return nativeReady;
    }
    // 0.105.106 — padrão do navegador provado mudo e microfone escolhido
    // provado bom: grava nele e transcreve local, sem configuração manual.
    if (!modoNativo && gravarComMicrofoneEscolhido()) {
      void iniciarGravacao(onFinal);
      return true;
    }
    if (!supported) {
      iniciarTentativa(onFinal); // mantém a mensagem diagnóstica do botão manual
      return false;
    }
    iniciarTentativa(onFinal);
    return true;
  }, [iniciarGravacao, iniciarTentativa, iniciarVozNativa, modoNativo, nativeReady, supported]);

  /** Cancels a session silently, discarding callbacks and any stale status. */
  const cancel = useCallback(() => {
    encerradoRef.current = true;
    reagendarRef.current = false;
    falhaRef.current = '';
    finalTextRef.current = '';
    interimRef.current = '';
    onFinalRef.current = undefined;
    onRecoverablePartialRef.current = undefined;
    aceitarComandoMidiaParcialRef.current = false;
    onSpeechDetectedRef.current = undefined;
    speechDetectedForAttemptRef.current = false;
    perdidoRef.current = false;
    microfoneAcessivelRef.current = undefined;
    descartarGravacao();
    cancelarSessaoNativa();
    abortar();
    limparTimers();
    try {
      analisadorRef.current?.parar();
    } catch {
      // Já solto.
    }
    analisadorRef.current = null;
    medindoRef.current = false;
    soltar();
    marcarOuvindo(false);
    setMedindo(false);
    setNivelAoVivo(0);
    setTranscript('');
    setError('');
    setRelatorio(null);
    relatorioRef.current = null;
    setNativeStatus('');
  }, [abortar, cancelarSessaoNativa, limparTimers, marcarOuvindo, soltar]);

  const toggle = useCallback((onFinal?: (text: string) => void) => {
    if (ouvindoRef.current) {
      stop();
      return;
    }
    start(onFinal);
  }, [start, stop]);

  useEffect(() => {
    montadoRef.current = true;
    return () => {
      montadoRef.current = false;
      medindoRef.current = false;
      encerradoRef.current = true;
      descartarGravacao();
      cancelarSessaoNativa();
      abortar();
      soltar();
      try {
        analisadorRef.current?.parar();
      } catch {
        // Já solto.
      }
      analisadorRef.current = null;
    };
  }, [abortar, cancelarSessaoNativa, soltar]);

  return { supported, listening, transcript, error, relatorio, medindo, nivelAoVivo, nativeStatus, start, toggle, stop, cancel, medirDeNovo };
}
