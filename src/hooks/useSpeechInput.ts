import { useCallback, useEffect, useRef, useState } from 'react';
import { registrarFalhaDeVoz } from '../lib/api';
import {
  erroReconhecedorEhOcupado,
  erroReconhecedorEhRecuperavel,
  parcialCandidatoAposFalhaNativa,
  parcialPodePedirConfirmacaoDeApp,
  parcialPodeRecuperarBuscaDeMusica,
  parcialPodeResponderConfirmacaoApp,
  ouvirEventosDeVozAndroid,
  ponteDeVozAndroid,
  reconhecimentoAndroidDisponivel,
  resolverTranscricaoNativa,
  type EventoDeVozAndroid,
  type PonteDeVozAndroid,
} from '../lib/vozAndroid';
import { medirMicrofone, type AnalisadorDeAudio, type MedicaoDoMicrofone } from '../lib/medirMicrofone';
import { liberarMicrofone, novoNomeDeMicrofone, pedirMicrofone } from '../lib/microfone';
import { juntarPassos, limparMarcacao, mereceLeituraDoAparelho, relatorioDaFalha, type RelatorioDaFalha } from '../lib/vozDiagnostico';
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
 * - **Parciais nunca viram comandos.** Sem callback final válido, o serviço
 *   preserva o estado diagnóstico e prepara outra tentativa sem executar ações.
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
  const finalTextRef = useRef('');
  const interimRef = useRef('');
  const onFinalRef = useRef<((text: string) => void) | undefined>(undefined);
  const onSpeechDetectedRef = useRef<(() => void) | undefined>(undefined);
  const speechDetectedForAttemptRef = useRef(false);
  const tentativasRef = useRef(0);
  const ouvindoRef = useRef(false);
  const encerradoRef = useRef(true);
  const reagendarRef = useRef(false);
  const falhaRef = useRef('');
  const perdidoRef = useRef(false);
  const nativeActiveRef = useRef(false);
  const nativeTerminalEventHandledRef = useRef(false);
  const mediaPartialCandidateRef = useRef('');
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
    if (supported && seguro && !modoNativo) {
      // O serviço de voz do Android precisa de um instante para soltar o microfone.
      await dormir(PAUSA_ANTES_DE_MEDIR_MS);
      if (!montadoRef.current || perdidoRef.current) {
        soltar();
        return;
      }
      medicao = await medirMicrofone({
        duracaoMs,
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
    relatorioRef.current = novo;
    setRelatorio(novo);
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
      ...novo,
      passos: juntarPassos(novo.passos, leitura.passos),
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

  const iniciarVozNativa = useCallback((
    onFinal?: (text: string) => void,
    conversaGerenciadaPeloServico = false,
    permitirRecuperacaoMusical = false,
  ) => {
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
    nativeTerminalEventHandledRef.current = false;
    mediaPartialCandidateRef.current = '';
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
      const textoFinal = resolverTranscricaoNativa(textoBruto, finalTextRef.current, interimRef.current);
      // `resolverTranscricaoNativa` descarta o provisório por segurança. Só
      // reexpomos esse texto depois de erro recuperável para os gates allowlisted
      // abaixo; sem erro, parcial nunca chega ao callback nem ao chat.
      const texto = textoFinal || (mensagemDeErro
        ? parcialCandidatoAposFalhaNativa(interimRef.current, codigoDeErro)
        : '');
      const erroRecuperavel = Boolean(mensagemDeErro) && erroReconhecedorEhRecuperavel(codigoDeErro);
      const encerrarLigacaoNativa = () => {
        limparSessaoNativa();
        marcarOuvindo(false);
        setNivelAoVivo(0);
        soltar();
      };

      // Na conversa com app externo, falhas não promovem parciais para texto
      // final. Há apenas duas rotas allowlisted: confirmação segura de abertura
      // e busca musical explícita/completa após no-match; nos demais casos o
      // listener fica no serviço para o próximo retry.
      if (conversaGerenciadaPeloServico && erroRecuperavel) {
        const pedidoMusicalParcial = mediaPartialCandidateRef.current;
        if (permitirRecuperacaoMusical
            && parcialPodeRecuperarBuscaDeMusica(pedidoMusicalParcial, codigoDeErro)) {
          encerrarLigacaoNativa();
          setTranscript(pedidoMusicalParcial);
          setError('');
          setNativeStatus('Entendi o pedido para procurar a música; vou tentar a busca agora.');
          trace('web_callback', 'pedido_musical_parcial_recuperado');
          onFinalRef.current?.(pedidoMusicalParcial);
          return;
        }
        const pedidoAllowlisted = parcialPodePedirConfirmacaoDeApp(texto, codigoDeErro);
        const confirmacaoAllowlisted = parcialPodeResponderConfirmacaoApp(texto, codigoDeErro);
        if (pedidoAllowlisted || confirmacaoAllowlisted) {
          // Recuperação parcial estritamente limitada ao diálogo de abertura:
          // pedido cria pergunta; resposta curta confirma. O bridge ainda exige
          // essa confirmação explícita antes de abrir o pacote Android.
          encerrarLigacaoNativa();
          setTranscript(texto);
          setError('');
          setNativeStatus(pedidoAllowlisted
            ? 'Pedido parcial de abertura reconhecido; aguardando confirmação explícita.'
            : 'Resposta afirmativa parcial reconhecida durante confirmação de abertura.');
          trace('web_callback', pedidoAllowlisted ? 'pedido_abertura_recuperado' : 'confirmacao_recuperada_parcial');
          onFinalRef.current?.(texto);
          return;
        }
        if (texto) setTranscript(texto);
        trace('web_callback', texto ? 'parcial_preservado_sem_envio' : 'falha_sem_transcricao');
        setError('');
        setNativeStatus(texto
          ? 'O ASR trouxe apenas um parcial; não enviei como comando. Mantendo a conversa e aguardando a próxima tentativa CAMCORDER.'
          : 'O ASR não fechou uma transcrição nesta tentativa; o serviço CAMCORDER está preparando outra.');
        finalTextRef.current = '';
        interimRef.current = '';
        return;
      }
      encerrarLigacaoNativa();

      if (texto) {
        finalTextRef.current = texto;
        interimRef.current = texto;
        setTranscript(texto);
        setError('');
        if (mensagemDeErro) {
          const recuperavel = erroReconhecedorEhRecuperavel(codigoDeErro);
          const ocupado = erroReconhecedorEhOcupado(codigoDeErro);
          const pedidoAllowlisted = parcialPodePedirConfirmacaoDeApp(texto, codigoDeErro);
          const confirmacaoAllowlisted = parcialPodeResponderConfirmacaoApp(texto, codigoDeErro);
          if (pedidoAllowlisted || confirmacaoAllowlisted) {
            setError('');
            setNativeStatus(pedidoAllowlisted
              ? 'Pedido parcial de abertura reconhecido; aguardando sua confirmação antes de abrir o app.'
              : 'Resposta afirmativa parcial reconhecida durante confirmação de abertura.');
            trace('web_callback', pedidoAllowlisted ? 'pedido_abertura_recuperado' : 'confirmacao_recuperada_parcial');
            onFinalRef.current?.(texto);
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
        nativeTerminalEventHandledRef.current = false;
        mediaPartialCandidateRef.current = '';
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
        if (permitirRecuperacaoMusical
            && parcialPodeRecuperarBuscaDeMusica(interimRef.current, 'no-match')) {
          mediaPartialCandidateRef.current = interimRef.current;
        }
        setTranscript(interimRef.current);
        if (interimRef.current && !speechDetectedForAttemptRef.current) {
          speechDetectedForAttemptRef.current = true;
          onSpeechDetectedRef.current?.();
        }
        return;
      }
      if (evento.tipo === 'resultado' || evento.tipo === 'parado' || evento.tipo === 'erro') {
        if (nativeTerminalEventHandledRef.current) {
          trace('web_event', `terminal_duplicado_ignorado_${evento.tipo}`);
          return;
        }
        nativeTerminalEventHandledRef.current = true;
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
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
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
      // Fim da sessão sem resultado final não promove o parcial a comando.
      const texto = finalTextRef.current.trim();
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

  const stop = useCallback(() => {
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
    const texto = finalTextRef.current.trim();
    encerradoRef.current = true;
    reagendarRef.current = false;
    microfoneAcessivelRef.current = undefined;
    abortar();
    soltar();
    marcarOuvindo(false);
    // Tocar de novo com texto na tela é "pronto, pode enviar" — o que a 0.103.0
    // já fazia ao pedir o resultado final ao reconhecedor.
    if (texto) onFinalRef.current?.(texto);
  }, [abortar, cancelarSessaoNativa, marcarOuvindo, soltar]);

  const start = useCallback((
    onFinal?: (text: string) => void,
    onSpeechDetected?: () => void,
    conversaGerenciadaPeloServico = false,
    permitirRecuperacaoMusical = false,
  ): boolean => {
    // Durante o teste do microfone não dá para abrir o reconhecedor: no Android
    // os dois disputam o mesmo microfone.
    if (ouvindoRef.current || medindoRef.current || nativeActiveRef.current) return false;
    onSpeechDetectedRef.current = onSpeechDetected;
    speechDetectedForAttemptRef.current = false;
    perdidoRef.current = false;
    tentativasRef.current = 1;
    if (modoNativo) {
      iniciarVozNativa(onFinal, conversaGerenciadaPeloServico, permitirRecuperacaoMusical);
      return nativeReady;
    }
    if (!supported) {
      iniciarTentativa(onFinal); // mantém a mensagem diagnóstica do botão manual
      return false;
    }
    iniciarTentativa(onFinal);
    return true;
  }, [iniciarTentativa, iniciarVozNativa, modoNativo, nativeReady, supported]);

  /** Cancels a session silently, discarding callbacks and any stale status. */
  const cancel = useCallback(() => {
    encerradoRef.current = true;
    reagendarRef.current = false;
    falhaRef.current = '';
    finalTextRef.current = '';
    interimRef.current = '';
    onFinalRef.current = undefined;
    onSpeechDetectedRef.current = undefined;
    speechDetectedForAttemptRef.current = false;
    perdidoRef.current = false;
    microfoneAcessivelRef.current = undefined;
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
