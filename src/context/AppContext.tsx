import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { evaluateExpression, formatCalculation } from '../lib/calculator';
import { autorizacaoParaConfirmar, pendenciaDeConfirmacao, respostaAfirmaConfirmacao, respostaConfirmacaoAberturaApp, respostaConfirmacaoEnvioWhatsApp } from '../lib/confirmacao';
import { helpText, parseCommand } from '../lib/jarvisEngine';
import { conferirDia, contagemPara, resumoDeAmanha, resumoDoDia } from '../lib/calendario';
import { ApiError, ensinarAgente, esquecerAgente, executePythonSkill, getAIStatus, getBackendHealth, listPythonSkills, listarLembretes, listarSkillsLocais, pesquisarAgente, registrarFalhaDeVoz, requestCalendario,
  requestJogos,
  requestJogosWeb,
  requestJogoAnalisar, requestAgenteLocal, requestCancelarAgenteLocal, requestAIChat, requestPesquisa, requestTempo, lerDiagnosticoGoogleCloud } from '../lib/api';
import { dividirParaFalar } from '../lib/fala';
import { ehComandoDeMudo } from '../lib/palavraDeAtivacao';
import {
  comandoParaTocarSugestao,
  detectarPedidoDeRecomendacao,
  escolherIntroducao,
  extrairSugestaoDaIA,
  montarFraseSugestao,
  respostaDeConfirmacaoDaSugestao,
  type SugestaoMusical,
} from '../lib/recomendacaoMidia';
import { juntarPassos, limparMarcacao } from '../lib/vozDiagnostico';
import { registrarEvento, registrarPedido } from '../lib/vozAgenteDiagnostico';
import { falarCom, mereceLeituraDoAparelho as mereceLeituraDaVoz, relatorioDaVoz, type RelatorioDaVoz } from '../lib/vozSaida';
import { ponteDeVozAndroid, ouvirEventosDeVozAndroid, podeIniciarComandoDeMidiaNaConversa } from '../lib/vozAndroid';
import { transcreverPcmWhisper } from '../lib/transcricaoWhisper';
import { detectarPedidoAbrirAppAndroid, ehPedidoDeAbrirAppAndroid, ehPerguntaDePresencaJarvis, extrairFalaDirigidaAoJarvis, nomeDoAppAndroid, PRAZO_DE_CONFIRMACAO_DE_APP_MS, type AppAndroidPermitido } from '../lib/comandoAndroid';
import { rotuloDoPedido, type Etapa } from '../lib/progresso';
import type { AIStatus, JogoLista, PythonSkill, SkillExecution } from '../lib/api';
import { montarRespostaAgente, respostaVeioDeSkill } from '../lib/agenteResposta';
import { formatPythonChatResult } from '../lib/skillResults';
import { createId, downloadJSON, formatDuration, formatTime, normalizeText, todayISO } from '../lib/utils';
import { incluirMemoriaProjeto } from '../data/memoriaProjeto';
import {
  defaultPreferences,
  initialFocus,
  seedActivities,
  seedAutomations,
  seedMessages,
  seedNotes,
  seedTasks,
} from '../data/seed';
import type {
  Activity,
  Automation,
  AutomationAction,
  AutomationSchedule,
  ChatMessage,
  FocusState,
  MemoryNote,
  Preferences,
  Priority,
  Task,
  WorkspaceBackup,
} from '../types';

export interface Toast {
  id: string;
  title: string;
  description?: string;
  tone: 'success' | 'info' | 'warning';
}

export interface NewTask {
  title: string;
  project: string;
  priority: Priority;
  dueDate: string;
}

export interface NewAutomation {
  name: string;
  description: string;
  action: AutomationAction;
  schedule: AutomationSchedule;
}

export type FaseConversaAndroid =
  | 'destinatario'
  | 'localizando-destinatario'
  | 'mensagem'
  | 'preparando-rascunho'
  | 'confirmacao-envio'
  | 'enviando'
  | 'midia'
  | 'executando-midia'
  | 'apos-envio';

export interface ConversaAppAndroid {
  id: string;
  app: AppAndroidPermitido;
  fase: FaseConversaAndroid;
  contato?: string;
  texto?: string;
  requestId?: string;
  servicoMicrofoneSolicitado: boolean;
}

interface AppContextValue {
  tasks: Task[];
  notes: MemoryNote[];
  automations: Automation[];
  messages: ChatMessage[];
  activities: Activity[];
  preferences: Preferences;
  focus: FocusState;
  toasts: Toast[];
  backendOnline: boolean;
  backendVersion: string | null;
  /** Tela servida: nome da pasta, versão carimbada e se é mais velha que o servidor. */
  interfaceServida: { pasta: string; versao: string | null; velha: boolean };
  modoDono: boolean;
  pythonSkills: PythonSkill[];
  aiStatus: AIStatus;
  processing: 'ai' | 'python' | null;
  etapa: Etapa | null;
  cancelarProcessamento: () => void;
  refreshBackend: () => Promise<boolean>;
  executeSkill: (skillId: string, parameters: Record<string, unknown>, options?: { dryRun?: boolean; confirmed?: boolean }) => Promise<SkillExecution>;
  taskModalOpen: boolean;
  openTaskModal: () => void;
  closeTaskModal: () => void;
  addTask: (input: NewTask) => Task;
  toggleTask: (id: string) => void;
  deleteTask: (id: string) => void;
  addNote: (content: string, tag?: string) => void;
  deleteNote: (id: string) => void;
  hostToken: string;
  sendMessage: (text: string) => void;
  pendingAndroidApp: AppAndroidPermitido | null;
  pendingAndroidClarification: boolean;
  pendingAndroidExpiresAt: number | null;
  conversaAppAndroid: ConversaAppAndroid | null;
  responderConversaAppAndroid: (texto: string) => void;
  interromperFala: () => void;
  encerrarConversaAppAndroid: () => void;
  androidActionBusy: boolean;
  accessibilitySettingsVisible: boolean;
  confirmarAppAndroid: () => void;
  cancelarAppAndroid: () => void;
  responderConfirmacaoAppPorVoz: (texto: string) => void;
  abrirConfiguracoesAcessibilidade: () => void;
  /** Pedido que veio da voz (palavra de ativação): a resposta é falada em voz alta. */
  enviarPorVoz: (text: string) => void;
  /** O JARVIS está falando uma resposta agora. */
  falando: boolean;
  /** Mudo global: bloqueia novas falas até reativação explícita. */
  vozSilenciada: boolean;
  silenciarJarvis: () => void;
  reativarVoz: () => void;
  /** O que aconteceu quando a voz do JARVIS não saiu (0.105.0). */
  relatorioDeVoz: RelatorioDaVoz | null;
  /** Fala uma frase de teste, mesmo com "Responder por voz" desligado. */
  testarVoz: () => void;
  fecharRelatorioDeVoz: () => void;
  clearMessages: () => void;
  updatePreferences: (patch: Partial<Preferences>) => void;
  toggleAutomation: (id: string) => void;
  createAutomation: (input: NewAutomation) => void;
  deleteAutomation: (id: string) => void;
  runAutomation: (id: string) => void;
  startFocus: (minutes?: number) => void;
  pauseFocus: () => void;
  resumeFocus: () => void;
  stopFocus: () => void;
  exportBackup: () => void;
  resetWorkspace: () => void;
  dismissToast: (id: string) => void;
  pushToast: (title: string, description?: string, tone?: Toast['tone']) => void;
}

/**
 * Endereço que a pessoa abriu no navegador. Interface e API vêm da mesma porta
 * (`iniciar.py --porta 8001`, por exemplo), então fixar 8000 na mensagem daria
 * um endereço que não existe naquela execução.
 */
const enderecoDaApi = (): string =>
  typeof window !== 'undefined' && window.location?.host
    ? window.location.origin
    : 'http://127.0.0.1:8000';

const AppContext = createContext<AppContextValue | null>(null);

const esperarFimDaFala = async (estaFalando: () => boolean, maxMs = 6000): Promise<void> => {
  const limite = Date.now() + maxMs;
  while (estaFalando() && Date.now() < limite) {
    await new Promise((resolver) => setTimeout(resolver, 150));
  }
};

const initialAIStatus: AIStatus = { configured: false, provider: 'Não configurado', model: null, external: true };

const actionLabels: Record<AutomationAction, string> = {
  summary: 'Resumo do dia',
  focus: 'Sessão de foco',
  organize: 'Organizar prioridades',
  backup: 'Backup local',
};

type BufferTranscricaoPcm = {
  streamId: string;
  arquivo: string;
  bytesEsperados: number;
  proximoOffset: number;
  blocos: Uint8Array[];
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [tasks, setTasks] = useLocalStorage<Task[]>('jarvis:tasks:v1', seedTasks);
  const [notes, setNotes] = useLocalStorage<MemoryNote[]>('jarvis:notes:v1', seedNotes);
  // Importa uma memória operacional uma única vez, preservando as notas já guardadas.
  useEffect(() => {
    const migrationKey = 'jarvis:migrations:project-memory-voice-v1';
    try {
      if (window.localStorage.getItem(migrationKey) === 'done') return;
      setNotes((current) => incluirMemoriaProjeto(current));
      window.localStorage.setItem(migrationKey, 'done');
    } catch {
      // Se o armazenamento estiver indisponível, o app continua sem bloquear.
    }
  }, [setNotes]);
  const [automations, setAutomations] = useLocalStorage<Automation[]>('jarvis:automations:v1', seedAutomations);
  const [messages, setMessages] = useLocalStorage<ChatMessage[]>('jarvis:messages:v1', () => seedMessages());
  const [activities, setActivities] = useLocalStorage<Activity[]>('jarvis:activities:v1', seedActivities);
  const [preferences, setPreferences] = useLocalStorage<Preferences>('jarvis:preferences:v1', defaultPreferences);
  const [focus, setFocus] = useLocalStorage<FocusState>('jarvis:focus:v1', initialFocus);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [taskModalOpen, setTaskModalOpen] = useState(false);
  const [backendOnline, setBackendOnline] = useState(false);
  const [backendVersion, setBackendVersion] = useState<string | null>(null);
  const [interfaceServida, setInterfaceServida] = useState({ pasta: 'ausente', versao: null as string | null, velha: false });
  const [modoDono, setModoDono] = useState(false);
  const lembretesMostrados = useRef<Set<string>>(new Set());
  const transcricaoPcmRef = useRef<BufferTranscricaoPcm | null>(null);
  const [pythonSkills, setPythonSkills] = useState<PythonSkill[]>([]);
  const [aiStatus, setAIStatus] = useState<AIStatus>(initialAIStatus);
  const [processing, setProcessing] = useState<'ai' | 'python' | null>(null);
  const [pendingAndroidApp, setPendingAndroidApp] = useState<AppAndroidPermitido | null>(null);
  const [pendingAndroidClarification, setPendingAndroidClarification] = useState(false);
  const [pendingAndroidExpiresAt, setPendingAndroidExpiresAt] = useState<number | null>(null);
  const [conversaAppAndroid, setConversaAppAndroid] = useState<ConversaAppAndroid | null>(null);
  const conversaAppAndroidRef = useRef<ConversaAppAndroid | null>(null);
  const definirConversaAppAndroid = useCallback((conversa: ConversaAppAndroid | null) => {
    conversaAppAndroidRef.current = conversa;
    setConversaAppAndroid(conversa);
  }, []);
  const [androidActionBusy, setAndroidActionBusy] = useState(false);
  const [accessibilitySettingsVisible, setAccessibilitySettingsVisible] = useState(false);
  const androidActionRequestRef = useRef<string | null>(null);
  // O que está rodando agora, desde quando e com que limite: é isso que a bolha
  // do chat mostra em vez de três pontinhos sem informação.
  const [etapa, setEtapa] = useState<Etapa | null>(null);
  // Um pedido por vez: guardar o controlador permite cancelar de verdade.
  const cancelamento = useRef<AbortController | null>(null);
  // Token de host fica só na memória desta aba: não é persistido e não entra no backup.
  const [hostToken, setHostToken] = useState('');
  // Último pedido que o agente não resolveu: é ele que a correção ensina.
  const ultimoFalho = useRef('');
  // Pedido que parou para pedir o "sim": a próxima fala pode ser só a autorização.
  const confirmacaoPendente = useRef<{ pedido: string } | null>(null);
  const interrupcaoDuranteLeituraRascunhoRef = useRef(false);
  const completionRef = useRef('');

  const dismissToast = useCallback((id: string) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const pushToast = useCallback((title: string, description?: string, tone: Toast['tone'] = 'success') => {
    const id = createId('toast');
    setToasts((current) => [...current.slice(-2), { id, title, description, tone }]);
    window.setTimeout(() => dismissToast(id), 4500);
  }, [dismissToast]);

  /**
   * Marca o começo de um pedido: liga a bolha, guarda o rótulo/limite e deixa um
   * controlador para cancelar. Sem isso a tela só tinha três pontinhos girando.
   */
  const iniciarPedido = useCallback((texto: string, limiteSegundos?: number, rotulo?: string) => {
    const deduzido = rotuloDoPedido(texto);
    cancelamento.current?.abort();
    cancelamento.current = new AbortController();
    setEtapa({
      rotulo: rotulo ?? deduzido.rotulo,
      limiteSegundos: limiteSegundos ?? deduzido.limiteSegundos,
      desde: Date.now(),
    });
    return cancelamento.current.signal;
  }, []);

  const cancelarProcessamento = useCallback(() => {
    // Ask the integrated Android runtime to stop in-flight Accessibility work
    // before aborting the chat HTTP wait. Desktop runtimes safely no-op.
    const pedidoEmCurso = cancelamento.current;
    cancelamento.current = null;
    setProcessing(null);
    setEtapa(null);
    const limite = new AbortController();
    const timer = window.setTimeout(() => limite.abort(), 1500);
    void requestCancelarAgenteLocal(limite.signal)
      .catch(() => undefined)
      .finally(() => {
        window.clearTimeout(timer);
        pedidoEmCurso?.abort();
      });
  }, []);

  // Quando o pedido termina (por qualquer caminho), a etapa some junto — assim
  // os ~15 `setProcessing(null)` que já existiam não precisam ser reescritos.
  useEffect(() => {
    if (!processing) setEtapa(null);
  }, [processing]);

  const logActivity = useCallback((title: string, detail: string, kind: Activity['kind']) => {
    const activity: Activity = {
      id: createId('activity'),
      title,
      detail,
      kind,
      timestamp: new Date().toISOString(),
    };
    setActivities((current) => [activity, ...current].slice(0, 50));
  }, [setActivities]);

  const desktopNotification = useCallback((title: string, body: string) => {
    if (!preferences.notifications || typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
    new Notification(title, { body });
  }, [preferences.notifications]);

  // 0.103.0 — a resposta falada vem em pedaços curtos. O `speechSynthesis` do
  // Chrome/Edge corta falas longas, e um pedaço que nunca termina deixaria o
  // microfone surdo para sempre (a escuta usa `falando` para não ouvir a
  // própria voz). Por isso cada pedaço tem um prazo de segurança.
  const falaIdRef = useRef(0);
  const pedidoPorVoz = useRef(false);
  const vozDoProximo = useRef(false);
  // Agente de diagnóstico: texto do último pedido (falado/digitado), para
  // associar a resposta que o JARVIS der a ele.
  const ultimoTextoDePedidoRef = useRef('');
  const [falando, setFalando] = useState(false);
  const falandoRef = useRef(falando);
  falandoRef.current = falando;
  const [vozSilenciada, setVozSilenciada] = useState(false);
  const testeNativoPendenteRef = useRef(false);

  // 0.105.0 — a voz que não sai vira relatório. A 0.103.0 já quebrava a
  // resposta em pedaços; o que faltava era saber quando o navegador não
  // começou a falar (nenhum `onstart` no prazo) e dizer isso ao dono, em vez
  // de o JARVIS ficar "falando" mudo. O servidor lê o volume de mídia do
  // aparelho — é por ele que a fala sai.
  const [relatorioDeVoz, setRelatorioDeVoz] = useState<RelatorioDaVoz | null>(null);

  const silenciarJarvis = useCallback(() => {
    setVozSilenciada(true);
    falaIdRef.current += 1;
    try { if (typeof speechSynthesis !== 'undefined') speechSynthesis.cancel(); } catch { /* já parado */ }
    const androidVoice = ponteDeVozAndroid();
    try {
      if (androidVoice?.silenciarTudo) androidVoice.silenciarTudo();
      else androidVoice?.pararFala?.();
    } catch { /* o controle nativo pode não estar disponível */ }
    setFalando(false);
  }, []);
  const interromperFala = useCallback(() => {
    if (falandoRef.current && conversaAppAndroidRef.current?.fase === 'confirmacao-envio') {
      interrupcaoDuranteLeituraRascunhoRef.current = true;
    }
    falaIdRef.current += 1;
    try { if (typeof speechSynthesis !== 'undefined') speechSynthesis.cancel(); } catch { /* já parado */ }
    try { ponteDeVozAndroid()?.pararFala?.(); } catch { /* TTS já interrompido */ }
    setFalando(false);
  }, []);
  const reativarVoz = useCallback(() => setVozSilenciada(false), []);

  const relatarFalhaDeVoz = useCallback((codigo: string, vozes: number) => {
    const novo = relatorioDaVoz({ codigo, vozes });
    setRelatorioDeVoz(novo);
    if (!mereceLeituraDaVoz(novo.causa)) return;
    void registrarFalhaDeVoz({ codigo: novo.codigo, causa: 'voz-muda', nivel: 0, pico: 0, medido: false })
      .then((leitura) => {
        if (!leitura) return;
        setRelatorioDeVoz((atual) => {
          // Uma falha mais nova já tomou o lugar desta.
          if (!atual || atual.codigo !== novo.codigo || atual.causa !== novo.causa) return atual;
          return {
            ...atual,
            passos: juntarPassos(atual.passos, leitura.passos),
            aparelho: {
              resumo: limparMarcacao(leitura.resumo),
              passos: leitura.passos.map(limparMarcacao),
              linhas: leitura.linhas,
            },
          };
        });
      });
  }, []);

  const falar = useCallback((text: string, teste = false) => {
    if (vozSilenciada || (!teste && !(preferences.voiceResponse || pedidoPorVoz.current))) return;
    const androidVoice = ponteDeVozAndroid();
    if (androidVoice?.falar && androidVoice.falaDisponivel) {
      let ready = false;
      try { ready = androidVoice.falaDisponivel(); } catch { ready = false; }
      if (!ready) {
        relatarFalhaDeVoz('native-tts-unavailable', 0);
        return;
      }
      try {
        if (androidVoice.falar(text, preferences.voiceRate)) {
          testeNativoPendenteRef.current = teste;
          setFalando(true);
          return;
        }
      } catch { /* reporte a falha nativa abaixo */ }
      testeNativoPendenteRef.current = false;
      setFalando(false);
      relatarFalhaDeVoz('native-tts-failed', 0);
      return;
    }
    if (typeof speechSynthesis === 'undefined' || typeof SpeechSynthesisUtterance === 'undefined') {
      relatarFalhaDeVoz('sem-suporte', 0);
      return;
    }
    if (!dividirParaFalar(text).length) return;
    const id = (falaIdRef.current += 1);
    void falarCom(speechSynthesis, (pedaco) => new SpeechSynthesisUtterance(pedaco), text, {
      taxa: preferences.voiceRate,
      ativo: () => falaIdRef.current === id,
      aoEstado: setFalando,
    }).then((resultado) => {
      if (falaIdRef.current !== id) return;
      if (resultado.falha) {
        relatarFalhaDeVoz(resultado.falha, resultado.vozes);
        return;
      }
      if (!resultado.terminou) return;
      // A voz saiu: um relatório de falha antigo não tem mais o que dizer.
      setRelatorioDeVoz(null);
      if (teste) pushToast('A voz funcionou', 'O JARVIS falou no aparelho.', 'success');
    });
  }, [preferences.voiceRate, preferences.voiceResponse, pushToast, relatarFalhaDeVoz, vozSilenciada]);

  useEffect(() => ouvirEventosDeVozAndroid((evento) => {
    if (evento.tipo !== 'fala') return;
    if (evento.estado === 'iniciada') {
      setFalando(true);
      return;
    }
    setFalando(false);
    if (evento.estado === 'erro') {
      testeNativoPendenteRef.current = false;
      relatarFalhaDeVoz(evento.codigo || 'native-tts-failed', 0);
      return;
    }
    setRelatorioDeVoz(null);
    if (testeNativoPendenteRef.current) pushToast('A voz funcionou', 'O JARVIS falou no aparelho.', 'success');
    testeNativoPendenteRef.current = false;
  }), [pushToast, relatarFalhaDeVoz]);

  const speak = useCallback((text: string) => falar(text), [falar]);

  const testarVoz = useCallback(() => {
    falar(`Olá, ${preferences.name}. Este é um teste de voz do JARVIS.`, true);
  }, [falar, preferences.name]);

  const fecharRelatorioDeVoz = useCallback(() => setRelatorioDeVoz(null), []);

  const appendJarvisMessage = useCallback((content: string, source: 'local' | 'python' | 'ai' | 'tempo' | 'calendario' | 'jogo' = 'local', falarAlto = true) => {
    const message: ChatMessage = {
      id: createId('message'),
      role: 'jarvis',
      content,
      source,
      timestamp: new Date().toISOString(),
    };
    setMessages((current) => [...current, message].slice(-120));
    // Agente de diagnóstico: o JARVIS respondeu ao último pedido.
    const textoDoPedido = ultimoTextoDePedidoRef.current;
    registrarEvento('resposta', 'AppContext.appendJarvisMessage', 'ok', {
      detalhe: `resposta do JARVIS (${source}) entregue`,
      texto: textoDoPedido,
    });
    if (textoDoPedido) ultimoTextoDePedidoRef.current = '';
    // 0.105.90 — resultado de mídia confirmado não é narrado: quem confirma é o
    // áudio tocando, não a voz do JARVIS.
    if (falarAlto) speak(content);
  }, [setMessages, speak]);

  useEffect(() => ouvirEventosDeVozAndroid((evento) => {
    if (evento.tipo === 'transcricao-midia-pcm-inicio') {
      if (evento.bytes <= 0 || evento.bytes > 5_760_000 || evento.taxaAmostragem !== 16000) {
        transcricaoPcmRef.current = null;
        pushToast('Áudio fora do limite', 'O PCM informado excede os três minutos ou não está em 16 kHz.', 'warning');
        return;
      }
      transcricaoPcmRef.current = {
        streamId: evento.streamId,
        arquivo: evento.arquivo,
        bytesEsperados: evento.bytes,
        proximoOffset: 0,
        blocos: [],
      };
      return;
    }
    if (evento.tipo === 'transcricao-midia-pcm-bloco') {
      const stream = transcricaoPcmRef.current;
      if (!stream || stream.streamId !== evento.streamId || evento.offset !== stream.proximoOffset) return;
      try {
        const binario = window.atob(evento.dadosBase64);
        if (!binario.length || stream.proximoOffset + binario.length > stream.bytesEsperados) throw new Error('Bloco PCM excede o total anunciado.');
        const bytes = new Uint8Array(binario.length);
        for (let index = 0; index < binario.length; index += 1) bytes[index] = binario.charCodeAt(index);
        stream.blocos.push(bytes);
        stream.proximoOffset += bytes.length;
      } catch (error) {
        transcricaoPcmRef.current = null;
        pushToast('Áudio incompleto', error instanceof Error ? error.message : 'Não consegui montar os blocos PCM.', 'warning');
      }
      return;
    }
    if (evento.tipo === 'transcricao-midia-pcm-cancelar') {
      const stream = transcricaoPcmRef.current;
      if (stream?.streamId === evento.streamId) {
        stream.blocos.forEach((bloco) => bloco.fill(0));
        transcricaoPcmRef.current = null;
      }
      return;
    }
    if (evento.tipo === 'transcricao-midia-pcm-fim') {
      const stream = transcricaoPcmRef.current;
      if (!stream || stream.streamId !== evento.streamId) return;
      transcricaoPcmRef.current = null;
      if (stream.proximoOffset !== stream.bytesEsperados) {
        stream.blocos.forEach((bloco) => bloco.fill(0));
        pushToast('Áudio incompleto', 'O JARVIS recebeu somente uma parte do PCM; nenhuma transcrição parcial foi aceita.', 'warning');
        return;
      }
      const pcm = new Uint8Array(stream.bytesEsperados);
      let offset = 0;
      for (const bloco of stream.blocos) {
        pcm.set(bloco, offset);
        offset += bloco.length;
        bloco.fill(0);
      }
      let ultimoStatus = '';
      void transcreverPcmWhisper(pcm, (mensagem) => {
        if (mensagem !== ultimoStatus) {
          ultimoStatus = mensagem;
          pushToast('Transcrição Whisper local', mensagem, 'info');
        }
      }).then((texto) => {
        pcm.fill(0);
        if (!texto) {
          pushToast('Transcrição vazia', 'O Whisper local não encontrou fala reconhecível no arquivo.', 'warning');
          return;
        }
        const message: ChatMessage = {
          id: createId('message'),
          role: 'jarvis',
          content: `Transcrição de ${stream.arquivo.trim() || 'gravação'}:\\n\\n${texto}`,
          source: 'local',
          timestamp: new Date().toISOString(),
        };
        setMessages((current) => [...current, message].slice(-120));
      }).catch((error: unknown) => {
        pcm.fill(0);
        pushToast('Falha na transcrição local', error instanceof Error ? error.message : 'Não consegui executar o Whisper offline.', 'warning');
      });
      return;
    }
    if (evento.tipo === 'transcricao-midia-status') {
      pushToast('Transcrição local', evento.mensagem, 'info');
      return;
    }
    if (evento.tipo === 'transcricao-midia-erro') {
      pushToast('Não consegui transcrever o arquivo', evento.mensagem, 'warning');
      return;
    }
    if (evento.tipo !== 'transcricao-midia') return;
    const nome = evento.arquivo.trim() || 'gravação';
    const texto = evento.texto.trim();
    if (!texto) {
      pushToast('Transcrição vazia', 'O reconhecimento offline não encontrou fala clara no arquivo.', 'warning');
      return;
    }
    const message: ChatMessage = {
      id: createId('message'),
      role: 'jarvis',
      content: `Transcrição de ${nome}:\n\n${texto}`,
      source: 'local',
      timestamp: new Date().toISOString(),
    };
    setMessages((current) => [...current, message].slice(-120));
  }), [pushToast, setMessages]);

  useEffect(() => ouvirEventosDeVozAndroid((evento) => {
    if (evento.tipo !== 'wake-command') return;
    cancelarProcessamento();
    interromperFala();
    if (evento.comando === 'presente') {
      pedidoPorVoz.current = true;
      appendJarvisMessage('Estou, senhor. Às suas ordens.');
    } else if (evento.comando === 'parar') {
      const message: ChatMessage = {
        id: createId('message'),
        role: 'jarvis',
        content: 'Parei a fala. Continuo ouvindo; pode dizer o que precisa.',
        source: 'local',
        timestamp: new Date().toISOString(),
      };
      setMessages((current) => [...current, message].slice(-120));
    }
  }), [appendJarvisMessage, cancelarProcessamento, interromperFala, setMessages]);

  useEffect(() => ouvirEventosDeVozAndroid((evento) => {
    if (evento.tipo === 'verificacao-app') {
      if (evento.requestId !== androidActionRequestRef.current) return;
      androidActionRequestRef.current = null;
      setAndroidActionBusy(false);
      if (evento.permitido) {
        setAccessibilitySettingsVisible(false);
        setPendingAndroidClarification(false);
        setPendingAndroidExpiresAt(Date.now() + PRAZO_DE_CONFIRMACAO_DE_APP_MS);
        setPendingAndroidApp(evento.app);
        appendJarvisMessage(`Posso abrir o ${nomeDoAppAndroid(evento.app)}?`);
      } else {
        setPendingAndroidApp(null);
        setPendingAndroidClarification(false);
        setPendingAndroidExpiresAt(null);
        setAccessibilitySettingsVisible(true);
        appendJarvisMessage('A Acessibilidade do JARVIS está desligada ou desconectada. Nada foi executado. Use o botão para abrir as Configurações.');
      }
      return;
    }
    if (evento.tipo !== 'acao-app' || evento.requestId !== androidActionRequestRef.current) return;
    androidActionRequestRef.current = null;
    setAndroidActionBusy(false);
    const nome = nomeDoAppAndroid(evento.app);
    setAccessibilitySettingsVisible(evento.resultado === 'acessibilidade-desligada');
    if (evento.resultado === 'aberto') {
      const conversa: ConversaAppAndroid = {
        id: createId('conversa-app'),
        app: evento.app,
        fase: evento.app === 'whatsapp' ? 'destinatario' : 'midia',
        servicoMicrofoneSolicitado: Boolean(evento.conversaSolicitada),
      };
      definirConversaAppAndroid(conversa);
      const pergunta = evento.app === 'whatsapp'
        ? 'WhatsApp aberto, senhor. Para quem deseja mandar mensagem hoje?'
        : `${nome} aberto, senhor. Qual música ou vídeo deseja ouvir agora?`;
      pedidoPorVoz.current = true;
      appendJarvisMessage(pergunta);
      return;
    }
    if (evento.resultado === 'nao-encontrado') {
      appendJarvisMessage(`Não encontrei ${nome} instalado; nada foi aberto.`);
      return;
    }
    if (evento.resultado === 'acessibilidade-desligada') {
      appendJarvisMessage('A Acessibilidade do JARVIS está desligada. Toque para ativar nas Configurações; nada foi executado.');
      return;
    }
    appendJarvisMessage(`Não consegui abrir ${nome}: ${evento.mensagem || 'falha no Android'}. Nada foi executado.`);
  }), [appendJarvisMessage, definirConversaAppAndroid]);

  useEffect(() => ouvirEventosDeVozAndroid((evento) => {
    if (evento.tipo !== 'conversa-encerrada') return;
    if (!conversaAppAndroidRef.current) return;
    definirConversaAppAndroid(null);
    try { ponteDeVozAndroid()?.encerrarConversaApp?.(); } catch { /* encerra na UI; a notificação também tem controle de parada */ }
  }), [definirConversaAppAndroid]);

  useEffect(() => ouvirEventosDeVozAndroid((evento) => {
    if (evento.tipo === 'interacao-app-iniciada') {
      const atual = conversaAppAndroidRef.current;
      if (!atual || !podeIniciarComandoDeMidiaNaConversa(atual.fase, atual.requestId, evento.requestId)) return;
      pedidoPorVoz.current = true;
      definirConversaAppAndroid({ ...atual, fase: 'executando-midia', requestId: evento.requestId });
      appendJarvisMessage(evento.mensagem, 'local', false);
      return;
    }
    if (evento.tipo !== 'interacao-app') return;
    const atual = conversaAppAndroidRef.current;
    if (!atual || atual.requestId !== evento.requestId) return;
    // Cada interação contextual nasceu de uma fala; a resposta em voz alta
    // não depende da preferência global de TTS ou da última conversa do chat.
    pedidoPorVoz.current = true;
    try { ponteDeVozAndroid()?.registrarDiagnosticoVozAndroid?.('acao_app', `resultado_${evento.acao}_${evento.ok ? 'ok' : 'falha'}`); } catch { /* diagnóstico local opcional */ }
    const limpa = { ...atual, requestId: undefined };
    if (evento.acao === 'selecionar-contato') {
      if (evento.ok) {
        definirConversaAppAndroid({ ...limpa, fase: 'mensagem', contato: evento.contato || atual.contato });
        appendJarvisMessage(`Encontrei ${evento.contato || atual.contato}, senhor. Qual mensagem deseja enviar?`);
      } else {
        definirConversaAppAndroid({ ...limpa, fase: 'destinatario' });
        appendJarvisMessage(evento.mensagem || `Não localizei ${atual.contato} com segurança. Diga o nome como aparece no WhatsApp ou encerre a conversa; não selecionei outro contato.`);
      }
      return;
    }
    if (evento.acao === 'preparar-mensagem') {
      if (evento.ok) {
        const texto = evento.texto || atual.texto || '';
        definirConversaAppAndroid({ ...limpa, fase: 'confirmacao-envio', texto });
        appendJarvisMessage(`Rascunho para ${atual.contato}: “${texto}”. Deseja enviar? Diga “sim” para enviar ou “não” para cancelar.`);
      } else {
        definirConversaAppAndroid({ ...limpa, fase: 'mensagem' });
        appendJarvisMessage(evento.mensagem || 'Não consegui preparar o rascunho. Nada foi enviado. Diga novamente a mensagem ou encerre a conversa.');
      }
      return;
    }
    if (evento.acao === 'enviar-mensagem') {
      if (evento.ok) {
        definirConversaAppAndroid({ ...limpa, fase: 'apos-envio' });
        appendJarvisMessage(`Mensagem enviada para ${atual.contato}. Deseja fazer mais alguma coisa?`);
      } else {
        definirConversaAppAndroid({ ...limpa, fase: 'confirmacao-envio' });
        appendJarvisMessage(evento.mensagem || 'Não consegui confirmar o envio; não tentarei novamente automaticamente. Confira o WhatsApp antes de pedir outra tentativa.');
      }
      return;
    }
    if (evento.acao === 'comando-midia') {
      definirConversaAppAndroid({ ...limpa, fase: 'midia' });
      const acessibilidadeOff = !evento.ok && Boolean(evento.mensagem?.includes('Acessibilidade do JARVIS'));
      if (acessibilidadeOff) setAccessibilitySettingsVisible(true);
      // Sucesso confirmado fica em silêncio: a própria música é a resposta.
      // Só falamos quando algo falhou ou ficou sem confirmação.
      const silencioso = evento.ok && evento.confirmado !== false;
      appendJarvisMessage(
        evento.mensagem || 'Entendido, senhor. Quer ouvir ou assistir a mais alguma coisa?',
        'local',
        !silencioso,
      );
    }
  }), [appendJarvisMessage, definirConversaAppAndroid]);

  useEffect(() => {
    if (!pendingAndroidApp || pendingAndroidExpiresAt === null) return undefined;
    const expirar = () => {
      setPendingAndroidApp(null);
      setPendingAndroidClarification(false);
      setPendingAndroidExpiresAt(null);
      appendJarvisMessage('A confirmação expirou. Não abri nada.');
    };
    const restante = pendingAndroidExpiresAt - Date.now();
    if (restante <= 0) {
      expirar();
      return undefined;
    }
    const expiracao = window.setTimeout(expirar, restante);
    return () => window.clearTimeout(expiracao);
  }, [appendJarvisMessage, pendingAndroidApp, pendingAndroidExpiresAt]);

  const refreshBackend = useCallback(async () => {
    // A saúde manda: se /api/health responde, a API está de pé. Antes, um erro
    // só em /api/ai/status (ou no catálogo) marcava a API inteira como offline e
    // o chat recusava tudo, inclusive as skills.
    let health: Awaited<ReturnType<typeof getBackendHealth>> | null = null;
    try {
      health = await getBackendHealth();
    } catch {
      health = null;
    }
    if (!health?.ok) {
      setBackendOnline(false);
      setBackendVersion(null);
      setInterfaceServida({ pasta: 'ausente', versao: null, velha: false });
      setModoDono(false);
      setPythonSkills([]);
      setAIStatus(initialAIStatus);
      return false;
    }
    setBackendOnline(true);
    setBackendVersion(health.version);
    setInterfaceServida({
      pasta: health.interface ?? 'ausente',
      versao: health.interfaceVersao ?? null,
      velha: Boolean(health.interfaceVelha),
    });
    setModoDono(Boolean(health.confiarLocal));
    const [catalog, ai] = await Promise.allSettled([listPythonSkills(), getAIStatus()]);
    setPythonSkills(catalog.status === 'fulfilled' ? catalog.value : []);
    setAIStatus(ai.status === 'fulfilled' ? ai.value : initialAIStatus);
    return true;
  }, []);

  useEffect(() => {
    let cancelado = false;
    let timer = 0;
    // Com a API de pé, confere a cada 30 s. Caída, tenta a cada 3 s: assim a
    // tela volta sozinha no instante em que a API sobe, sem recarregar a página.
    const ciclo = async () => {
      const online = await refreshBackend();
      if (cancelado) return;
      timer = window.setTimeout(() => void ciclo(), online ? 30000 : 3000);
    };
    void ciclo();
    return () => {
      cancelado = true;
      window.clearTimeout(timer);
    };
  }, [refreshBackend]);

  // Lembretes da agenda: consulta sem gravar nada. O que já foi mostrado fica
  // na memória desta aba (chave id|quando|tipo), então o mesmo compromisso não
  // avisa duas vezes — e reiniciar a API não duplica o aviso.
  useEffect(() => {
    if (!backendOnline) return;
    let cancelado = false;
    const conferir = async () => {
      try {
        const resposta = await listarLembretes(30);
        if (cancelado || !resposta.ok) return;
        for (const lembrete of resposta.lembretes) {
          const chave = `${lembrete.id}|${lembrete.quando}|${lembrete.tipo}`;
          if (lembretesMostrados.current.has(chave)) continue;
          lembretesMostrados.current.add(chave);
          const quando = lembrete.tipo === 'atrasado'
            ? `atrasado há ${lembrete.minutos} min`
            : lembrete.minutos <= 0 ? 'agora' : `em ${lembrete.minutos} min`;
          pushToast(
            lembrete.tipo === 'atrasado' ? 'Compromisso atrasado' : 'Compromisso chegando',
            `${lembrete.titulo} — ${lembrete.texto} (${quando})`,
            lembrete.tipo === 'atrasado' ? 'warning' : 'success',
          );
          appendJarvisMessage(
            `Lembrete: ${lembrete.titulo} — ${lembrete.texto} (${quando}).`,
            'python',
          );
          if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
            try {
              new Notification('JARVIS — agenda', { body: `${lembrete.titulo} — ${quando}` });
            } catch {
              // navegador sem permissão para notificação do sistema: o toast já avisou
            }
          }
        }
      } catch {
        // API fora do ar: silêncio; o próximo ciclo tenta de novo
      }
    };
    void conferir();
    const timer = window.setInterval(() => void conferir(), 45000);
    return () => {
      cancelado = true;
      window.clearInterval(timer);
    };
  }, [appendJarvisMessage, backendOnline, pushToast]);

  const executeSkill = useCallback(async (
    skillId: string,
    parameters: Record<string, unknown>,
    options: { dryRun?: boolean; confirmed?: boolean } = {},
  ): Promise<SkillExecution> => {
    const narrarProgressoGoogle = skillId === 'google.oauth_conectar' && !options.dryRun;
    let monitorAtivo = narrarProgressoGoogle;
    let ultimaEtapaNarrada = '';
    const pollController: { current: AbortController | null } = { current: null };
    const requisicao = executePythonSkill(skillId, parameters, {
      ...options,
      signal: cancelamento.current?.signal,
    });
    const monitor = (async () => {
      const frases: Record<string, string> = {
        'SESSION:STARTED': 'Diagnóstico Google iniciado.',
        'URL_OPEN:ACCEPTED': 'Navegador aberto.',
        'URL_OPEN:REJECTED': 'Falha ao abrir navegador.',
        'UI_READY:ACCEPTED': 'Acessibilidade acompanhando.',
        'ACTIVE_WINDOW:MISSING': 'Aguardando janela acessível.',
        'ACTIVE_WINDOW:NOT_DETECTED': 'Janela não reconhecida como navegador.',
        'ACTIVE_WINDOW:AVAILABLE': 'Navegador acessível.',
        'SIGN_IN:DETECTED': 'Google pediu login; faça manualmente. Não leio credenciais.',
        'CLOUD_PAGE:DETECTED': 'Cloud Console reconhecido.',
        'CLOUD_PAGE:NOT_DETECTED': 'Ainda não confirmei a página Cloud.',
        'CREATE_FORM:DETECTED': 'Formulário reconhecido.',
        'CREATE_FORM:NOT_DETECTED': 'Formulário esperado não reconhecido.',
        'ACCESSIBILITY_FIELD:UNIQUE': 'Campo Nome do projeto localizado.',
        'ACCESSIBILITY_FIELD:NONE': 'Campo não localizado; tentando OCR local.',
        'ACCESSIBILITY_FIELD:AMBIGUOUS': 'Alvos ambíguos; não escolhi nenhum.',
        'OCR_CAPTURE:STARTED': 'Capturando quadro temporário para OCR local.',
        'OCR_CAPTURE:FAILED': 'OCR sem captura; nenhum controle tocado.',
        'OCR_MATCH:UNIQUE': 'OCR encontrou um único campo.',
        'OCR_MATCH:NOT_MATCHED': 'OCR não confirmou campo seguro; sem digitar ou clicar.',
        'OCR_MATCH:AMBIGUOUS': 'OCR ambíguo; nenhum controle tocado.',
        'FIELD_GESTURE:CONFIRMED': 'Toque limitado ao campo identificado.',
        'FIELD_GESTURE:FAILED': 'Toque no campo não confirmado.',
        'SET_TEXT:ACCEPTED': 'Chrome aceitou o preenchimento; conferindo valor.',
        'SET_TEXT:REJECTED': 'Chrome recusou o preenchimento; sem clicar em Criar.',
        'READBACK:MATCHED': 'Nome confirmado no campo.',
        'READBACK:NOT_MATCHED': 'Nome não confirmado; sem clicar em Criar.',
        'CREATE_BUTTON:UNIQUE': 'Um botão Criar localizado.',
        'CREATE_BUTTON:NONE': 'Botão Criar seguro não localizado; sem clique.',
        'CREATE_BUTTON:AMBIGUOUS': 'Botões Criar ambíguos; sem clique.',
        'CREATE_CLICK:ACCEPTED': 'Clique confirmado; aguardando Google.',
        'CREATE_CLICK:REJECTED': 'Clique não confirmado; não vou repetir.',
        'PROJECT_ID:VISIBLE': 'Google exibiu o Project ID.',
        'PROJECT_ID:NOT_VISIBLE': 'Aguardando Project ID do Google.',
        'ERROR:FAILED': 'Fluxo parado; exibindo a etapa e o diagnóstico.',
        'TIMEOUT:FAILED': 'Prazo sem confirmação; confira o diagnóstico.',
        'CANCELLED:ACCEPTED': 'Diagnóstico cancelado; sem novas ações.',
      };
      while (monitorAtivo) {
        try {
          pollController.current = new AbortController();
          const snapshot = await lerDiagnosticoGoogleCloud(pollController.current.signal);
          const chave = `${snapshot.stage}:${snapshot.outcome}`;
          const frase = frases[chave];
          if (frase && chave !== ultimaEtapaNarrada) {
            ultimaEtapaNarrada = chave;
            appendJarvisMessage(frase, 'python');
          }
        } catch {
          // A tela não recebe detalhes do bridge se o endpoint local falhar.
        } finally {
          pollController.current = null;
        }
        if (monitorAtivo) await new Promise((resolve) => window.setTimeout(resolve, 850));
      }
    })();
    try {
      const response = await requisicao;
      if (response.ok) {
        logActivity('Skill Python executada', `${skillId}${options.dryRun ? ' · simulação' : ''}`, 'system');
      } else {
        logActivity('Skill Python recusada', response.error?.message ?? skillId, 'system');
      }
      return response;
    } catch (error) {
      logActivity('Falha na API Python', error instanceof Error ? error.message : skillId, 'system');
      throw error;
    } finally {
      monitorAtivo = false;
      pollController.current?.abort();
      await monitor;
    }
  }, [appendJarvisMessage, logActivity]);

  const addTask = useCallback((input: NewTask): Task => {
    const task: Task = {
      id: createId('task'),
      title: input.title.trim(),
      project: input.project.trim() || 'Pessoal',
      priority: input.priority,
      dueDate: input.dueDate || todayISO(),
      completed: false,
      createdAt: new Date().toISOString(),
    };
    setTasks((current) => [task, ...current]);
    logActivity('Tarefa criada', task.title, 'task');
    return task;
  }, [logActivity, setTasks]);

  const toggleTask = useCallback((id: string) => {
    setTasks((current) => current.map((task) => {
      if (task.id !== id) return task;
      const completed = !task.completed;
      return { ...task, completed, completedAt: completed ? new Date().toISOString() : undefined };
    }));
  }, [setTasks]);

  const deleteTask = useCallback((id: string) => {
    const task = tasks.find((item) => item.id === id);
    setTasks((current) => current.filter((item) => item.id !== id));
    if (task) {
      logActivity('Tarefa removida', task.title, 'task');
      pushToast('Tarefa removida', task.title, 'info');
    }
  }, [logActivity, pushToast, setTasks, tasks]);

  const addNote = useCallback((content: string, tag = 'Anotação') => {
    const clean = content.trim();
    if (!clean) return;
    setNotes((current) => [{
      id: createId('note'),
      content: clean,
      tag: tag.trim() || 'Anotação',
      createdAt: new Date().toISOString(),
    }, ...current]);
    logActivity('Memória adicionada', clean.slice(0, 90), 'memory');
  }, [logActivity, setNotes]);

  const deleteNote = useCallback((id: string) => {
    setNotes((current) => current.filter((note) => note.id !== id));
    pushToast('Nota removida da memória', undefined, 'info');
  }, [pushToast, setNotes]);

  const clearMessages = useCallback(() => {
    confirmacaoPendente.current = null;
    setPendingAndroidApp(null);
    setPendingAndroidClarification(false);
    setPendingAndroidExpiresAt(null);
    setMessages([{
      id: createId('message'),
      role: 'jarvis',
      content: 'Conversa limpa. Suas tarefas e memórias continuam preservadas. O que vamos fazer agora?',
      timestamp: new Date().toISOString(),
    }]);
  }, [setMessages]);

  const startFocus = useCallback((minutes = 25) => {
    const safeMinutes = Math.min(180, Math.max(1, Math.round(minutes)));
    setFocus((current) => ({
      status: 'running',
      duration: safeMinutes * 60,
      remaining: safeMinutes * 60,
      elapsedToday: current.sessionDate === todayISO() ? current.elapsedToday : 0,
      sessionDate: todayISO(),
      lastTick: Date.now(),
      completedAt: undefined,
    }));
    logActivity('Foco iniciado', `Ciclo de ${safeMinutes} minutos`, 'focus');
    pushToast('Sessão de foco iniciada', `${safeMinutes} minutos. Você pode pausar quando precisar.`);
  }, [logActivity, pushToast, setFocus]);

  const pauseFocus = useCallback(() => {
    setFocus((current) => {
      if (current.status !== 'running') return current;
      const now = Date.now();
      const elapsed = Math.max(0, Math.floor((now - (current.lastTick ?? now)) / 1000));
      return {
        ...current,
        status: 'paused',
        remaining: Math.max(0, current.remaining - elapsed),
        elapsedToday: current.elapsedToday + elapsed,
        lastTick: undefined,
      };
    });
  }, [setFocus]);

  const resumeFocus = useCallback(() => {
    setFocus((current) => current.status === 'paused'
      ? { ...current, status: 'running', lastTick: Date.now() }
      : current);
  }, [setFocus]);

  const stopFocus = useCallback(() => {
    setFocus((current) => {
      if (current.status === 'running' && current.lastTick) {
        const elapsed = Math.max(0, Math.floor((Date.now() - current.lastTick) / 1000));
        current = { ...current, elapsedToday: current.elapsedToday + elapsed };
      }
      return {
        ...current,
        status: 'idle',
        remaining: current.duration,
        lastTick: undefined,
        completedAt: undefined,
      };
    });
    logActivity('Foco encerrado', 'O cronômetro foi reiniciado', 'focus');
  }, [logActivity, setFocus]);

  const buildSummary = useCallback(() => {
    const pending = tasks.filter((task) => !task.completed);
    const high = pending.filter((task) => task.priority === 'alta').length;
    const next = pending.slice(0, 3).map((task) => `• ${task.title}`).join('\n');
    return [
      `Você tem ${pending.length} ${pending.length === 1 ? 'tarefa pendente' : 'tarefas pendentes'}, sendo ${high} de alta prioridade.`,
      next ? `Próximas ações:\n${next}` : 'Nenhuma tarefa aberta. Bom momento para planejar o próximo passo.',
      `Tempo em foco hoje: ${formatDuration(focus.elapsedToday)}. Memórias guardadas: ${notes.length}.`,
    ].join('\n\n');
  }, [focus.elapsedToday, notes.length, tasks]);

  const exportBackup = useCallback(() => {
    const backup: WorkspaceBackup = {
      version: 1,
      exportedAt: new Date().toISOString(),
      tasks,
      notes,
      automations,
      messages,
      preferences,
    };
    downloadJSON(`jarvis-backup-${todayISO()}.json`, backup);
    logActivity('Backup exportado', 'Arquivo JSON gerado neste dispositivo', 'system');
    pushToast('Backup preparado', 'O download do arquivo JSON foi solicitado.');
  }, [automations, logActivity, messages, notes, preferences, pushToast, tasks]);

  const runAutomation = useCallback((id: string) => {
    const automation = automations.find((item) => item.id === id);
    if (!automation) {
      pushToast('Automação não encontrada', undefined, 'warning');
      return;
    }

    setAutomations((current) => current.map((item) => item.id === id
      ? { ...item, lastRun: new Date().toISOString() }
      : item));

    if (automation.action === 'summary') {
      setMessages((current) => [...current, {
        id: createId('message'),
        role: 'jarvis',
        content: buildSummary(),
        timestamp: new Date().toISOString(),
      }]);
      pushToast('Resumo do dia atualizado', 'O resultado também está disponível na conversa.');
    } else if (automation.action === 'organize') {
      const weight = { alta: 0, media: 1, baixa: 2 } as const;
      setTasks((current) => [...current].sort((a, b) => {
        if (a.completed !== b.completed) return a.completed ? 1 : -1;
        return weight[a.priority] - weight[b.priority] || a.dueDate.localeCompare(b.dueDate);
      }));
      pushToast('Prioridades organizadas', 'Tarefas abertas foram ordenadas sem excluir nada.');
    } else if (automation.action === 'focus') {
      startFocus(25);
    } else {
      exportBackup();
    }

    logActivity('Automação executada', automation.name, 'automation');
    desktopNotification('JARVIS · Automação', `${automation.name} foi executada.`);
  }, [automations, buildSummary, desktopNotification, exportBackup, logActivity, pushToast, setAutomations, setMessages, setTasks, startFocus]);

  const responderComIA = useCallback((texto: string) => {
    iniciarPedido(texto, 120, 'Consultando a IA externa');
    setProcessing('ai');
    const history = messages.slice(-12).map((message) => ({ role: message.role, content: message.content }));
    const context = preferences.shareContextWithAI ? {
      tasks: tasks.slice(0, 20).map((task) => ({ title: task.title, priority: task.priority, dueDate: task.dueDate, completed: task.completed })),
      notes: notes.slice(0, 20).map((note) => ({ content: note.content, tag: note.tag })),
    } : undefined;
    void requestAIChat({ message: texto, history, context })
      .then((response) => appendJarvisMessage(response.content, 'ai'))
      .catch((error: unknown) => {
        appendJarvisMessage(`Não consegui concluir pela IA externa: ${error instanceof Error ? error.message : 'falha desconhecida'}\n\nOs comandos locais continuam disponíveis; diga “ajuda” para ver exemplos.`);
        // Se a falha foi cota, o aviso do topo precisa saber agora — não só no
        // próximo ciclo de 30 s.
        void refreshBackend();
      })
      .finally(() => setProcessing(null));
  }, [appendJarvisMessage, iniciarPedido, messages, notes, preferences.shareContextWithAI, refreshBackend, tasks]);

  const cancelarAppAndroid = useCallback(() => {
    if (!pendingAndroidApp) return;
    const nome = nomeDoAppAndroid(pendingAndroidApp);
    setPendingAndroidApp(null);
    setPendingAndroidClarification(false);
    setPendingAndroidExpiresAt(null);
    appendJarvisMessage(`Cancelado. Não abri ${nome}.`);
  }, [appendJarvisMessage, pendingAndroidApp]);

  const confirmarAppAndroid = useCallback(() => {
    const app = pendingAndroidApp;
    if (!app || androidActionBusy) return;
    const nome = nomeDoAppAndroid(app);
    const ponte = ponteDeVozAndroid();
    setPendingAndroidApp(null);
    setPendingAndroidClarification(false);
    setPendingAndroidExpiresAt(null);
    setMessages((current) => [...current, {
      id: createId('message'), role: 'user' as const, content: 'Sim', timestamp: new Date().toISOString(),
    }].slice(-120));
    if (!ponte?.abrirAppAndroid) {
      appendJarvisMessage('Não consigo abrir apps Android nesta interface. Nada foi executado.');
      return;
    }
    const requestId = createId('android-action');
    androidActionRequestRef.current = requestId;
    setAndroidActionBusy(true);
    appendJarvisMessage(`Certo, senhor. Abrindo o ${nome}.`);
    try {
      ponte.abrirAppAndroid(app, requestId);
    } catch {
      androidActionRequestRef.current = null;
      setAndroidActionBusy(false);
      appendJarvisMessage('Não consegui solicitar a abertura do app. Nada foi executado.');
    }
  }, [androidActionBusy, appendJarvisMessage, pendingAndroidApp, setMessages]);

  const abrirConfiguracoesAcessibilidade = useCallback(() => {
    const ponte = ponteDeVozAndroid();
    if (ponte?.abrirConfiguracoesAcessibilidade) {
      ponte.abrirConfiguracoesAcessibilidade();
      return;
    }
    appendJarvisMessage('Não consigo abrir as configurações do Android nesta interface. Nada foi executado.');
  }, [appendJarvisMessage]);

  const enviarRecusaDeAppAndroid = useCallback(() => {
    if (!pendingAndroidApp) return;
    const nome = nomeDoAppAndroid(pendingAndroidApp);
    setMessages((current) => [...current, {
      id: createId('message'), role: 'user' as const, content: 'Não', timestamp: new Date().toISOString(),
    }].slice(-120));
    setPendingAndroidApp(null);
    setPendingAndroidClarification(false);
    setPendingAndroidExpiresAt(null);
    appendJarvisMessage(`Entendido. Não abri ${nome}.`);
  }, [appendJarvisMessage, pendingAndroidApp, setMessages]);

  const sendMessage = useCallback((rawText: string) => {
    const text = rawText.trim();
    if (!text) return;
    // Agente de diagnóstico: registra o pedido na ordem em que chegou. A
    // origem é "falado" quando veio da voz (enviarPorVoz) e "digitado"
    // quando veio do campo de texto.
    const veioPorVoz = Boolean(vozDoProximo.current) || Boolean(pedidoPorVoz.current);
    registrarPedido(text, veioPorVoz ? 'falado' : 'digitado');
    registrarEvento('envio', veioPorVoz ? 'AppContext.enviarPorVoz' : 'AppContext.sendMessage', 'ok', {
      detalhe: veioPorVoz ? 'pedido falado enviado' : 'pedido digitado enviado',
      texto: text,
      origem: veioPorVoz ? 'falado' : 'digitado',
    });
    setAccessibilitySettingsVisible(false);
    if (pendingAndroidApp) {
      const resposta = respostaConfirmacaoAberturaApp(text);
      if (resposta === 'confirmar') {
        confirmarAppAndroid();
        return;
      }
      if (resposta === 'cancelar') {
        enviarRecusaDeAppAndroid();
        return;
      }
      // Um novo enunciado que não é “sim/não” substitui o pedido pendente e
      // segue como comando novo. Assim não engolimos a segunda ordem do usuário.
      setPendingAndroidApp(null);
      setPendingAndroidClarification(false);
      setPendingAndroidExpiresAt(null);
    }
    // Entrada pelo microfone ou pela palavra de ativação responde em voz alta;
    // texto digitado continua seguindo a preferência "Responder por voz".
    pedidoPorVoz.current = vozDoProximo.current;
    vozDoProximo.current = false;
    const pendente = confirmacaoPendente.current;
    if (pendente && respostaAfirmaConfirmacao(text)) {
      confirmacaoPendente.current = null;
      setMessages((current) => [
        ...current,
        { id: createId('message'), role: 'user' as const, content: text, timestamp: new Date().toISOString() },
      ].slice(-120));
      const sinal = iniciarPedido(pendente.pedido);
      setProcessing('python');
      // O texto da confirmação ("sim, pode") NÃO é token (bug da 0.74.0).
      void requestAgenteLocal(pendente.pedido, autorizacaoParaConfirmar(modoDono, hostToken), true, sinal)
        .then((resultado) => {
          setProcessing(null);
          appendJarvisMessage(montarRespostaAgente(resultado), 'python');
        })
        .catch((error: unknown) => {
          setProcessing(null);
          appendJarvisMessage(
            error instanceof ApiError && error.code === 'CANCELADO'
              ? 'Pedido cancelado. Solicitei também a parada de qualquer automação Google Android ativa; confira a tela antes de repetir. Ações já concluídas não são desfeitas.'
              : `Não consegui confirmar: ${error instanceof Error ? error.message : 'falha desconhecida'}.`,
          );
        });
      return;
    }
    if (!pendente && respostaConfirmacaoAberturaApp(text) === 'confirmar') {
      appendJarvisMessage('Não há nada para confirmar.');
      return;
    }
    if (pendente) {
      confirmacaoPendente.current = null;
      setMessages((current) => [...current, {
        id: createId('message'), role: 'user' as const, content: text, timestamp: new Date().toISOString(),
      }].slice(-120));
      appendJarvisMessage(respostaConfirmacaoAberturaApp(text) === 'cancelar'
        ? 'Cancelado. Nenhuma ação foi executada.'
        : 'Não confirmei a ação pendente. Nada foi executado.');
      return;
    }
    if (processing) {
      pushToast('Aguarde a resposta atual', 'Uma skill ou a IA externa ainda está processando.', 'info');
      return;
    }
    const pedidoAbrirAppAndroid = ehPedidoDeAbrirAppAndroid(text);
    const abrirAppAndroid = detectarPedidoAbrirAppAndroid(text);
    const ponteAndroid = pedidoAbrirAppAndroid ? ponteDeVozAndroid() : null;
    const ambienteAndroid = Boolean(ponteAndroid)
      || (typeof navigator !== 'undefined' && /android/i.test(navigator.userAgent));
    const intent = parseCommand(text);

    if (intent.type === 'clear') {
      clearMessages();
      return;
    }

    const userMessage: ChatMessage = {
      id: createId('message'),
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    };
    setMessages((current) => [...current, userMessage].slice(-120));
    // Agente de diagnóstico: o pedido entrou no processamento (skill/IA).
    ultimoTextoDePedidoRef.current = text;
    registrarEvento('processamento', 'AppContext.sendMessage.processamento', 'ok', {
      detalhe: 'pedido encaminhado para skill/IA',
      texto: text,
      origem: veioPorVoz ? 'falado' : 'digitado',
    });

    if (ambienteAndroid && pedidoAbrirAppAndroid) {
      confirmacaoPendente.current = null;
      setAccessibilitySettingsVisible(false);
      if (!abrirAppAndroid) {
        setPendingAndroidClarification(true);
        setPendingAndroidExpiresAt(Date.now() + PRAZO_DE_CONFIRMACAO_DE_APP_MS);
        setPendingAndroidApp('youtube-revanced');
        appendJarvisMessage('Você quis dizer YouTube ReVanced?');
        return;
      }
      if (!ponteAndroid?.abrirAppAndroid) {
        appendJarvisMessage('Não consigo abrir apps Android nesta interface. Nada foi executado.');
        return;
      }
      setPendingAndroidClarification(false);
      setPendingAndroidExpiresAt(Date.now() + PRAZO_DE_CONFIRMACAO_DE_APP_MS);
      setPendingAndroidApp(abrirAppAndroid);
      appendJarvisMessage(`Posso abrir o ${nomeDoAppAndroid(abrirAppAndroid)}?`);
      return;
    }

    if (intent.type === 'unknown') {
      if (backendOnline && aiStatus.configured && preferences.aiEnabled) {
        // 0.79.0 — com o cérebro ligado, a skill vem ANTES do modelo.
        // Antes, a IA respondia qualquer frase desconhecida e as skills nunca
        // eram consultadas justamente quando havia modelo. Agora a primeira
        // passada é a mesma do modo sem IA (só skill: sem web, sem criar skill
        // local); se nenhuma servir, o modelo responde.
        const sinalSkill = iniciarPedido(text);
        setProcessing('python');
        void requestAgenteLocal(text, hostToken, false, sinalSkill, true)
          .then((resultado) => {
            confirmacaoPendente.current = pendenciaDeConfirmacao(resultado.acao, text);
            if (respostaVeioDeSkill(resultado)) {
              setProcessing(null);
              appendJarvisMessage(montarRespostaAgente(resultado), 'python');
              return;
            }
            responderComIA(text);
          })
          .catch(() => {
            // A passada de skill falhou (API velha, timeout): o modelo continua
            // sendo o caminho, e o erro do agente não aparece para o usuário.
            responderComIA(text);
          });
      } else if (backendOnline) {
        // Sem IA configurada quem responde é o agente local: ele procura a
        // skill, preenche os campos, cria skill de receita ou busca na web.
        const sinal = iniciarPedido(text);
        setProcessing('python');
        void requestAgenteLocal(text, hostToken, false, sinal)
          .then((resultado) => {
            setProcessing(null);
            if (resultado.acao === 'nada' || resultado.acao === 'sugerir') {
              ultimoFalho.current = text;
            }
            confirmacaoPendente.current = pendenciaDeConfirmacao(resultado.acao, text);
            if (resultado.resposta.trim()) {
              const dica = resultado.acao === 'nada' || resultado.acao === 'sugerir'
                ? '\n\nSe eu errei, diga “não é essa, é a skill <id>” para eu aprender, ou “procure na web sobre isso”.'
                : '';
              appendJarvisMessage(montarRespostaAgente(resultado) + dica, 'python');
            } else {
              appendJarvisMessage('Não achei skill, receita nem web para este pedido. Diga “ajuda” para ver os comandos que funcionam sem modelo.');
            }
          })
          .catch((error: unknown) => {
            setProcessing(null);
            if (error instanceof ApiError && error.code === 'CANCELADO') {
              appendJarvisMessage('Pedido cancelado. Solicitei também a parada de qualquer automação Google Android ativa; confira a tela antes de repetir. Ações já concluídas não são desfeitas.');
              return;
            }
            appendJarvisMessage(`O agente local não conseguiu responder: ${error instanceof Error ? error.message : 'falha desconhecida'}\n\nDiga “ajuda” para ver os comandos que funcionam sem modelo.`);
          });
      } else {
        const reason = !backendOnline
          ? `A API Python não respondeu em ${enderecoDaApi()} — nada foi executado.\n\nPara subir, nesta ordem:\n  cd /d D:\\JARVIS\n  .venv\\Scripts\\python iniciar.py\n\nQuando ela voltar, esta tela reconecta sozinha em até 3 segundos: basta repetir o pedido.`
          : !aiStatus.configured
            ? 'A API Python está online, mas a IA externa ainda não foi configurada no servidor.'
            : 'A IA externa está desativada nas suas configurações.';
        appendJarvisMessage(`${reason} Posso continuar com tarefas, notas, cálculos, foco, automações, legislação, documentos, engenharia, planos persistentes, análise reversa, produtividade, pesquisa e skills Python. Diga “ajuda” para ver exemplos.`);
      }
      return;
    }

    if (intent.type === 'calendario:feriados') {
      // 0.91.37 — feriado móvel não é chute: Carnaval, Sexta-feira Santa e
      // Corpus Christi saem da Páscoa calculada, no servidor. Sem a API, o dia
      // de hoje ainda é respondido aqui, para a pessoa não ficar sem nada.
      if (!backendOnline) {
        appendJarvisMessage(
          `A API Python não respondeu em ${enderecoDaApi()}, e é ela quem calcula os feriados.\n\n${resumoDoDia()}\n\nPara os feriados, suba o servidor:\n  cd /d D:\\JARVIS\n  .venv\\Scripts\\python iniciar.py`,
        );
        return;
      }
      setProcessing('python');
      void requestCalendario({ nome: intent.nome, ano: intent.ano, ...(intent.proximo ? { limite: 1 } : {}) })
        .then((resposta) => appendJarvisMessage(resposta.texto, 'calendario'))
        .catch((error: unknown) => {
          appendJarvisMessage(
            `Não consegui consultar o calendário: ${error instanceof Error ? error.message : 'falha desconhecida'}\n\n${resumoDoDia()}`,
          );
        })
        .finally(() => setProcessing(null));
      return;
    }

    if (intent.type === 'jogo:iphone') {
      // 0.91.39 — “quero testar no meu iphone”. A resposta começa pelo fato que
      // evita uma tarde perdida: **APK não roda em iPhone**. O iOS só executa
      // app assinado pela Apple; o caminho de graça é o mesmo jogo em WebGL no
      // Safari. O texto abaixo é o passo a passo, e a lista sai do servidor.
      const primeiro = [
        'APK não roda em iPhone — e não é limitação minha: o iOS só executa app assinado pela Apple.',
        '',
        'O caminho de graça, sem Mac e sem conta de desenvolvedor: o MESMO jogo exportado em WebGL/HTML5 abre no Safari do iPhone.',
        '',
        '1. No motor, gere o export web:',
        '   • Unity: File → Build Settings → WebGL → Build (é a pasta com index.html)',
        '   • Godot: Projeto → Exportar → Web (HTML5)',
        '2. Arraste essa pasta em cima do testar-no-iphone.bat.',
        '3. Ele mostra um endereço tipo http://192.168.0.10:8099/ — abra no Safari do iPhone, no mesmo Wi-Fi.',
        '',
        'Se o iPhone não abrir: marque “Redes particulares” no aviso do firewall do Windows, e evite Wi-Fi de visitante.',
        '',
        'Para ficar como APP no iPhone (ícone na tela de início, sem App Store e sem custo):',
        '  1. abra o endereço no Safari;',
        '  2. toque em Compartilhar (o quadrado com a seta para cima);',
        '  3. escolha “Adicionar à Tela de Início”.',
        '  Vira um ícone com o jogo, e abre em tela cheia — sem a barra do Safari.',
        '',
        'O que você NÃO precisa: Mac, Xcode, conta Apple Developer (US$ 99/ano) ou publicar na App Store.',
        'O que não dá sem isso: instalar o APK no iPhone, ou ter um .ipa de verdade',
        '(o iOS só executa app assinado pela Apple — nem o Windows nem eu assinamos por você).',
      ].join('\n');
      if (!backendOnline) {
        appendJarvisMessage(`${primeiro}\n\n(A lista de exports precisa da API Python no ar — suba com iniciar-jarvis.bat.)`);
        return;
      }
      setProcessing('python');
      void requestJogosWeb()
        .then((lista) => {
          if (!lista.jogos.length) {
            appendJarvisMessage(`${primeiro}\n\nAinda não tem nenhum export guardado (pasta: ${lista.pasta}).`);
            return;
          }
          const linhas = lista.jogos
            .map((jogo) => `• ${jogo.nome} (${jogo.arquivos} arquivos, ${(jogo.bytes / 1e6).toFixed(1)} MB)${jogo.temIndex ? '' : ' — sem index.html, não abre'}`)
            .join('\n');
          appendJarvisMessage(
            `${primeiro}\n\nJá tenho estes exports guardados:\n${linhas}\n\n`
            + `Para servir um deles:\n  .venv\\Scripts\\python testar-no-iphone.py --servir ${lista.jogos[0].nome}`,
          );
        })
        .catch((error: unknown) => {
          appendJarvisMessage(`${primeiro}\n\n(Não consegui listar os exports: ${error instanceof Error ? error.message : 'falha desconhecida'})`);
        })
        .finally(() => setProcessing(null));
      return;
    }

    if (intent.type === 'jogo:analisar') {
      // 0.91.38 — o pedido é “analisa meu jogo” e a resposta sai do APK, não do
      // modelo: manifesto, motor, ABIs, tamanho e assinatura. Sem arquivo dito
      // na frase, ele mostra o que já está na pasta de jogos em vez de chutar um
      // nome. Nada é descompactado, nada sai da máquina.
      if (!backendOnline) {
        appendJarvisMessage(
          `A API Python não respondeu em ${enderecoDaApi()}, e é ela quem lê o APK.\n\n`
          + 'Para enviar o jogo, arraste o APK em cima do analisar-jogo.bat.\n\n'
          + 'Para analisar depois, suba o servidor:\n  cd /d D:\\JARVIS\n  .venv\\Scripts\\python iniciar.py',
        );
        return;
      }
      setProcessing('python');
      const arquivo = intent.arquivo?.trim() ?? '';
      // 0.91.41 — cada APK mora na própria pasta. O chat diz qual é qual e
      // analisa pela pasta, para dois APKs de teste não se confundirem.
      const etiqueta = (item: { nome: string; parte?: string }) =>
        item.parte ? `${item.parte}/${item.nome}` : item.nome;
      const analisar = (nome: string) =>
        requestJogoAnalisar(nome)
          .then((relatorio) => {
            appendJarvisMessage(relatorio.texto ?? `Analisei “${nome}”, mas o relatório veio sem texto.`, 'jogo');
            return true;
          })
          .catch((error: unknown) => {
            appendJarvisMessage(
              `Não consegui analisar “${nome}”: ${error instanceof Error ? error.message : 'falha desconhecida'}\n\n`
              + 'Se o arquivo não está na pasta de jogos, arraste o APK em cima do analisar-jogo.bat — ele copia para lá e já mostra o relatório.',
            );
            return false;
          });
      const listarPartes = (lista: JogoLista) =>
        lista.partes.length
          ? lista.partes.map((parte) => `• ${parte.nome}/ — ${parte.apks[0]}${parte.analisado ? ' (já analisado)' : ''}`).join('\n')
          : lista.jogos.map((item) => `• ${etiqueta(item)}`).join('\n');
      void (intent.todos && !arquivo
        ? // “analisar os dois jogos”: um relatório por pasta, na ordem. Se um
          // falhar, o outro ainda é analisado.
          requestJogos()
            .then(async (lista) => {
              const alvos = lista.partes.length
                ? lista.partes.map((parte) => `${parte.nome}/${parte.apks[0]}`)
                : lista.jogos.map((item) => etiqueta(item));
              if (!alvos.length) {
                appendJarvisMessage(
                  `Ainda não tem nenhum APK na pasta de jogos (${lista.pasta}).\n\n`
                  + 'Arraste os APKs em cima do analisar-jogo.bat — pode arrastar dois de uma vez.',
                );
                return;
              }
              appendJarvisMessage(
                `Vou analisar ${alvos.length} ${alvos.length === 1 ? 'pacote' : 'pacotes'}, um de cada vez `
                + '(cada um tem a pasta dele):\n'
                + alvos.map((nome, indice) => `${indice + 1}. ${nome}`).join('\n'),
              );
              for (const nome of alvos) {
                await analisar(nome);
              }
            })
            .catch((error: unknown) => {
              appendJarvisMessage(
                `Não consegui listar os jogos: ${error instanceof Error ? error.message : 'falha desconhecida'}`,
              );
            })
        : arquivo
          ? analisar(arquivo)
          : requestJogos()
              .then((lista) => {
                if (!lista.jogos.length) {
                  appendJarvisMessage(
                    `Ainda não tem nenhum APK na pasta de jogos (${lista.pasta}).\n\n`
                    + 'Arraste o APK do seu jogo em cima do analisar-jogo.bat: ele copia o arquivo para cá e mostra o relatório na hora.\n\n'
                    + 'Depois, volte aqui e diga “analisar jogo <pasta>/<arquivo>.apk”.',
                  );
                  return;
                }
                if (lista.jogos.length === 1) {
                  return analisar(etiqueta(lista.jogos[0]));
                }
                appendJarvisMessage(
                  `Tenho ${lista.jogos.length} pacotes, cada um na pasta dele:\n${listarPartes(lista)}\n\n`
                  + 'Diga “analisar jogo <pasta>/<arquivo>.apk” para um, ou “analisar os dois jogos” para todos.',
                );
              })
              .catch((error: unknown) => {
                appendJarvisMessage(
                  `Não consegui listar os jogos: ${error instanceof Error ? error.message : 'falha desconhecida'}`,
                );
              }))
        .finally(() => setProcessing(null));
      return;
    }

    if (intent.type === 'tempo:previsao') {
      // 0.91.36 — “vai chover hoje?” não é pergunta para o modelo: ele não vê o
      // tempo e podia inventar uma temperatura plausível. A resposta vem do
      // serviço de previsão, cronometrada pela fonte e com a hora da leitura.
      if (!backendOnline) {
        appendJarvisMessage(`A API Python não respondeu em ${enderecoDaApi()}, e é ela quem consulta a previsão.\n\nSuba o servidor:\n  cd /d D:\\JARVIS\n  .venv\\Scripts\\python iniciar.py`);
        return;
      }
      setProcessing('python');
      void requestTempo(intent.cidade, intent.quando)
        .then((resposta) => appendJarvisMessage(resposta.texto, 'tempo'))
        .catch((error: unknown) => {
          appendJarvisMessage(
            `Não consegui a previsão do tempo: ${error instanceof Error ? error.message : 'falha desconhecida'}\n\nNada foi inventado — sem a fonte, eu prefiro dizer que não sei a dar um número errado.`,
          );
          void refreshBackend();
        })
        .finally(() => setProcessing(null));
      return;
    }

    if (intent.type === 'ai:testar') {
      // 0.91.34 — o dono perguntou “funcionou?” olhando um “oi” respondido na
      // tela. Aquele texto é a skill local de saudação: não passa pelo modelo e
      // não prova nada sobre ele. Aqui a prova é um pedido de verdade,
      // cronometrado, com o nome de quem respondeu.
      if (!backendOnline) {
        appendJarvisMessage(`A API Python não respondeu em ${enderecoDaApi()}, então não há como falar com o modelo.\n\nSuba o servidor:\n  cd /d D:\\JARVIS\n  .venv\\Scripts\\python iniciar.py`);
        return;
      }
      if (!aiStatus.configured || !preferences.aiEnabled) {
        appendJarvisMessage(
          !aiStatus.configured
            ? 'A IA externa não está configurada no servidor: chave vazia ou .env não lido.\n\nPara conferir sem abrir o JARVIS:\n  .venv\\Scripts\\python conferir-ia.py --testar'
            : 'A IA externa está desativada nas suas configurações. Ligue em Configurações → Modelos de IA e diga “testar ia” de novo.',
        );
        return;
      }
      const inicioDoTeste = typeof performance !== 'undefined' ? performance.now() : Date.now();
      setProcessing('ai');
      void requestAIChat({ message: 'Responda apenas: ok', history: [] })
        .then((response) => {
          const fim = typeof performance !== 'undefined' ? performance.now() : Date.now();
          const ms = Math.round(fim - inicioDoTeste);
          appendJarvisMessage(
            `A IA externa respondeu em ${ms} ms (provedor ${response.provider || aiStatus.provider}).\n\nO modelo disse: “${response.content.trim()}”\n\nEsta mensagem veio do modelo. Já “oi”, “que horas são” e os comandos são respostas locais: não gastam nada.`,
            'ai',
          );
        })
        .catch((error: unknown) => {
          appendJarvisMessage(
            `A IA externa NÃO respondeu: ${error instanceof Error ? error.message : 'falha desconhecida'}\n\nPara ver o motivo exato e escolher outro modelo:\n  .venv\\Scripts\\python conferir-ia.py --corrigir`,
          );
          void refreshBackend();
        })
        .finally(() => setProcessing(null));
      return;
    }

    if (
      intent.type === 'python:analyze' || intent.type === 'python:status'
      || intent.type === 'legal:search' || intent.type === 'legal:article' || intent.type === 'legal:sources'
      || intent.type === 'document:list' || intent.type === 'document:read' || intent.type === 'files:organize'
      || intent.type === 'engineering:review' || intent.type === 'engineering:webvitals'
      || intent.type === 'planning:list' || intent.type === 'planning:resume' || intent.type === 'planning:gate'
      || intent.type === 'reverse:inspect' || intent.type === 'reverse:strings' || intent.type === 'reverse:entropy'
      || intent.type === 'reverse:analyze' || intent.type === 'reverse:compare'
      || intent.type === 'lean:review' || intent.type === 'lean:audit' || intent.type === 'lean:debt'
      || intent.type === 'meeting:analyze' || intent.type === 'changelog:generate' || intent.type === 'random:pick'
    ) {
      if (!backendOnline) {
        appendJarvisMessage(`A skill Python não está acessível porque a API não respondeu em ${enderecoDaApi()}.\n\nSuba o servidor:\n  cd /d D:\\JARVIS\n  .venv\\Scripts\\python iniciar.py\n\nA tela reconecta sozinha em até 3 segundos depois que ele subir.`);
        return;
      }
      let skillId = 'system.status';
      let parameters: Record<string, unknown> = {};
      switch (intent.type) {
        case 'python:analyze': skillId = 'text.analyze'; parameters = { text: intent.text }; break;
        case 'legal:search': skillId = 'legal.search'; parameters = { query: intent.query, documentId: intent.documentId, limit: 6 }; break;
        case 'legal:article': skillId = 'legal.article'; parameters = { documentId: intent.documentId, article: intent.article }; break;
        case 'legal:sources': skillId = 'legal.sources'; break;
        case 'document:list': skillId = 'files.list'; break;
        case 'document:read': skillId = 'document.read'; parameters = { path: intent.path }; break;
        case 'files:organize': skillId = 'files.organize'; parameters = { path: '' }; break;
        case 'engineering:review': skillId = 'engineering.review'; parameters = { code: intent.code, language: intent.language, changedLines: 0 }; break;
        case 'engineering:webvitals': skillId = 'engineering.webvitals'; parameters = { lcpMs: intent.lcpMs, inpMs: intent.inpMs, cls: intent.cls, source: 'lab', sampleSize: 0 }; break;
        case 'planning:list': skillId = 'planning.list'; break;
        case 'planning:resume': skillId = 'planning.resume'; parameters = { planId: intent.planId }; break;
        case 'planning:gate': skillId = 'planning.gate'; parameters = { planId: intent.planId }; break;
        case 'reverse:inspect': skillId = 'reverse.inspect'; parameters = { path: intent.path }; break;
        case 'reverse:strings': skillId = 'reverse.strings'; parameters = { path: intent.path }; break;
        case 'reverse:entropy': skillId = 'reverse.entropy'; parameters = { path: intent.path }; break;
        case 'reverse:analyze': skillId = 'reverse.javascript'; parameters = { path: intent.path, source: '', includeNodeModules: false, maxFiles: 500 }; break;
        case 'reverse:compare': skillId = 'reverse.compare'; parameters = { left: intent.left, right: intent.right }; break;
        case 'lean:review': skillId = 'lean.review'; parameters = { diff: intent.diff, mode: 'full', notes: '' }; break;
        case 'lean:audit': skillId = 'lean.audit'; parameters = { path: intent.path, mode: 'full', maxFiles: 400 }; break;
        case 'lean:debt': skillId = 'lean.debt'; parameters = { path: intent.path, code: '', marker: 'shortcut', includeLegacy: true }; break;
        case 'meeting:analyze': skillId = 'meeting.analyze'; parameters = { transcript: intent.transcript }; break;
        case 'changelog:generate': skillId = 'changelog.generate'; parameters = { commits: intent.commits, version: intent.version }; break;
        case 'random:pick': skillId = 'random.pick'; parameters = { entries: intent.entries, count: intent.count }; break;
        default: skillId = 'system.status';
      }
      const skillPedida = pythonSkills.find((skill) => skill.id === skillId);
      iniciarPedido(text, skillPedida?.timeoutSeconds, skillPedida ? `Executando ${skillPedida.name}` : undefined);
      setProcessing('python');
      void executeSkill(skillId, parameters, intent.type === 'files:organize' ? { dryRun: true } : undefined)
        .then((response) => {
          if (response.ok && response.result) appendJarvisMessage(formatPythonChatResult(skillId, response.result), 'python');
          else appendJarvisMessage(`A skill Python recusou o pedido: ${response.error?.message ?? 'erro desconhecido'}`);
        })
        .catch((error: unknown) => appendJarvisMessage(`Não consegui executar a skill Python: ${error instanceof Error ? error.message : 'falha desconhecida'}`))
        .finally(() => setProcessing(null));
      return;
    }

    let reply = '';

    switch (intent.type) {
      case 'help':
        reply = helpText;
        break;
      case 'document:workspace':
        reply = backendOnline
          ? 'Abra a página Documentos para criar DOCX, XLSX, PPTX ou PDF. A interface valida uma simulação e só grava depois da sua confirmação; uploads e downloads também ficam lá.'
          : 'A página Documentos precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nenhum arquivo foi criado.';
        break;
      case 'engineering:workspace':
        reply = backendOnline
          ? 'Abra a página Engenharia para usar especificação, plano vertical, matriz de testes, revisão estática, STRIDE, Web Vitals, ADR e gate de release. Para revisar código pelo chat, informe a linguagem: “revisar código python: <trecho>”. Nenhum workflow executa deploy.'
          : 'Os workflows de Engenharia precisam da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nenhum código foi analisado ou enviado à IA.';
        break;
      case 'planning:workspace':
        reply = backendOnline
          ? 'Abra a página Planos para criar ou atualizar um plano persistente. Toda gravação passa por simulação e confirmação. Para recuperar sem escolher ambiguidades, use “retomar plano ID”; para listar os IDs, use “listar planos”.'
          : 'Os planos persistentes precisam da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nenhum arquivo foi criado ou lido.';
        break;
      case 'reverse:workspace':
        reply = backendOnline
          ? 'Abra a página Reversa para enviar um artefato e executar inspeção, layout, strings, entropia, análise JavaScript/Electron ou comparação. Tudo é estático: parsers próprios em Python, sem shell, rede, MCP ou execução do alvo. Pelo chat, use “inspecionar artefato app/main.js”, “strings de app.asar”, “entropia de firmware.bin”, “analisar javascript app” ou “comparar artefatos a.bin e b.bin”.'
          : 'A análise reversa precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nenhum artefato foi lido, executado ou enviado à IA.';
        break;
      case 'lean:workspace':
        reply = backendOnline
          ? 'Abra a página Enxuto para aplicar a escada, revisar um diff, levantar dívida de atalhos ou auditar uma árvore de código. Tudo é estático e nada é executado. Pelo chat, use “revisar mudança: <diff>”, “auditar código app” ou “dívida de atalhos em app”. O código analisado fica na área da página Reversa.'
          : 'A engenharia enxuta precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi analisado ou enviado à IA.';
        break;
      case 'agency:workspace':
        reply = backendOnline
          ? 'Abra a página Agentes para revisar a equipe declarada, o quadro, o orçamento, a parada de trabalho e as permissões. A análise é estática: nada é executado, agendado ou conectado a um agente real. O watchdog calcula uma impressão digital da subárvore parada e suprime a revisão quando o hash não muda.'
          : 'O governo de agentes precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi analisado.';
        break;
      case 'studio:workspace':
        reply = backendOnline
          ? 'Abra a página Estúdio para revisar um pacote de design: manifesto, DESIGN.md e tokens.css, contraste WCAG, crítica em cinco dimensões e o linter anti-clichê do HTML. Nada é compilado, renderizado ou publicado, e nenhum daemon ou plugin do upstream é instalado.'
          : 'O estúdio de design precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi analisado.';
        break;
      case 'diagram:workspace':
        reply = backendOnline
          ? 'Abra a página Diagramas para escolher o tipo pelo pedido, validar o IR em JSON, medir o layout, gerar HTML autocontido com SVG e conferir o contrato de entrega em gates. Tudo é estático: nenhum CLI, template, plugin ou captura do upstream é usado.'
          : 'Os diagramas precisam da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi desenhado.';
        break;
      case 'browser:workspace':
        reply = backendOnline
          ? 'Abra a página Navegador para ler o snapshot, resolver o alvo, montar o roteiro de rodadas, checar o plano, ler os recibos e classificar os limites. Tudo é estático: nada de app, binário ou skill do upstream; nenhum navegador é aberto.'
          : 'O navegador assistido precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi analisado.';
        break;
      case 'office:workspace':
        reply = backendOnline
          ? 'Abra a página Escritório para montar o comando `gws`, planejar receitas, ler páginas, dividir lotes, comparar escopos e triar erros. Tudo é estático: o CLI não é instalado, nenhuma credencial é lida e nada é enviado ao Google.'
          : 'O escritório assistido precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi calculado.';
        break;
      case 'career:workspace':
        reply = backendOnline
          ? 'Abra a página Carreira para triar a vaga com nota 1–5 e evidência declarada, checar o ATS, auditar bullets, rascunhar a carta, planejar a entrevista e ler o funil. Tudo é estático: nada de portal, candidatura, PDF ou plugin do upstream.'
          : 'A triagem de carreira precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi analisado.';
        break;
      case 'estacao:workspace':
        reply = backendOnline
          ? 'Abra a página Estação para rodar comandos de verdade no diretório dela, decidir a fila de aprovação, auditar a execução e a recuperação após queda, checar a agenda e higienizar notas e skills. O executor é local; a VM e o navegador do upstream não existem aqui.'
          : 'A estação do agente precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi calculado.';
        break;
      case 'taste:workspace':
        reply = backendOnline
          ? 'Abra a página Direção para sortear três direções, auditar o argumento e o deck de copy, varrer as regras caseiras, confrontar o registro datado de tells e fechar a nota com tetos. Tudo é estático: nenhum script Node, navegador ou plugin do upstream é executado.'
          : 'A direção de arte precisa da API Python online. Suba a API com .venv\Scripts\python iniciar.py; nada foi analisado.';
        break;
      case 'greeting':
        // 0.91.34 — o “oi” não passa pelo modelo. Dizer isso na resposta evita
        // a pergunta “funcionou?” depois de uma saudação bonita.
        reply = `Olá, ${preferences.name}. Estou por aqui. Você pode me pedir uma tarefa, uma anotação, um cálculo ou dizer “ajuda”.\n\n(Essa resposta é local, sem IA. Para saber se a IA externa responde de verdade, diga “testar ia”.)`;
        break;
      case 'thanks':
        reply = 'Por nada. Pode contar comigo para o próximo passo.';
        break;
      case 'identity':
        reply = 'Sou o JARVIS deste núcleo pessoal. Uso skills locais, Python e, quando configurada, uma IA externa. Cada resposta identifica sua origem e ações externas dependem do seu comando.';
        break;
      case 'time':
        reply = `Agora são ${new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}.`;
        break;
      case 'date':
        // 0.91.37 — dia da semana, contagem até o sábado e conferência do
        // palpite (“hoje é quinta?”): conta local, sem API e sem modelo.
        if (intent.conferir) reply = conferirDia(intent.conferir);
        else if (intent.alvo) reply = contagemPara(intent.alvo);
        else if (intent.amanha) reply = resumoDeAmanha();
        else reply = resumoDoDia();
        break;
      case 'status': {
        const pending = tasks.filter((task) => !task.completed).length;
        const runningAutomations = automations.filter((automation) => automation.enabled).length;
        reply = `Núcleo operacional. ${pending} tarefas pendentes, ${notes.length} memórias, ${runningAutomations} automações ativas e foco em ${formatTime(focus.remaining)}. API Python ${backendOnline ? `online com ${pythonSkills.length} skills` : 'offline'}; IA externa ${aiStatus.configured && preferences.aiEnabled ? `configurada via ${aiStatus.provider}` : 'não ativa'}.`;
        break;
      }
      case 'calculate':
        try {
          reply = `${intent.expression} = ${formatCalculation(evaluateExpression(intent.expression))}`;
        } catch (error) {
          reply = `Não consegui calcular: ${error instanceof Error ? error.message : 'expressão inválida'}`;
        }
        break;
      case 'task:add':
        addTask({ title: intent.title, project: 'JARVIS', priority: intent.priority, dueDate: intent.dueDate });
        reply = `Tarefa criada: “${intent.title}”. Prioridade ${intent.priority}${intent.dueDate === todayISO() ? ', para hoje' : ', para amanhã'}.`;
        pushToast('Tarefa criada pelo JARVIS', intent.title);
        break;
      case 'task:list': {
        const pending = tasks.filter((task) => !task.completed);
        reply = pending.length
          ? `Encontrei ${pending.length} ${pending.length === 1 ? 'tarefa pendente' : 'tarefas pendentes'}:\n${pending.slice(0, 6).map((task) => `• ${task.title} (${task.priority})`).join('\n')}`
          : 'Sua lista está em dia. Não há tarefas pendentes.';
        break;
      }
      case 'task:complete': {
        const query = normalizeText(intent.query);
        const task = tasks.find((item) => !item.completed && normalizeText(item.title).includes(query));
        if (task) {
          toggleTask(task.id);
          reply = `Concluí “${task.title}”. Uma coisa a menos na sua lista.`;
          pushToast('Tarefa concluída', task.title);
        } else {
          reply = `Não encontrei uma tarefa pendente com “${intent.query}”. Diga “mostrar tarefas” para conferir os títulos.`;
        }
        break;
      }
      case 'note:add':
        addNote(intent.content, 'Via conversa');
        reply = 'Anotei na sua memória local. Você pode encontrar essa nota na seção Memória.';
        pushToast('Memória atualizada', intent.content.slice(0, 80));
        break;
      case 'note:list':
        reply = notes.length
          ? `Estas são suas notas mais recentes:\n${notes.slice(0, 4).map((note) => `• ${note.content}`).join('\n')}`
          : 'Sua memória está vazia. Diga “anotar” seguido do que você quer guardar.';
        break;
      case 'focus:start':
        startFocus(intent.minutes);
        reply = `Sessão de ${intent.minutes} minutos iniciada. Vou acompanhar o tempo no painel; diga “pausar foco” se precisar.`;
        break;
      case 'focus:pause':
        if (focus.status === 'running') {
          pauseFocus();
          reply = 'Foco pausado. O tempo restante está preservado; diga “retomar foco” para continuar.';
        } else reply = 'Não há uma sessão de foco em andamento para pausar.';
        break;
      case 'focus:resume':
        if (focus.status === 'paused') {
          resumeFocus();
          reply = `Foco retomado com ${formatTime(focus.remaining)} restantes.`;
        } else reply = 'Não há uma sessão pausada. Diga “iniciar foco de 25 minutos” para começar.';
        break;
      case 'focus:stop':
        stopFocus();
        reply = 'Sessão encerrada e cronômetro reiniciado. O tempo já realizado continua no total de hoje.';
        break;
      case 'focus:status':
        reply = focus.status === 'idle'
          ? `Nenhuma sessão ativa. Hoje você acumulou ${formatDuration(focus.elapsedToday)} de foco.`
          : `O foco está ${focus.status === 'running' ? 'em andamento' : focus.status === 'paused' ? 'pausado' : 'concluído'}, com ${formatTime(focus.remaining)} restantes. Total de hoje: ${formatDuration(focus.elapsedToday)}.`;
        break;
      case 'host:token': {
        setHostToken(intent.token);
        reply = 'Token de host guardado apenas nesta aba. Ele não é salvo no navegador nem no backup. Ele só é exigido para baixar, importar, instalar e executar — pesquisar na web não pede mais token.';
        break;
      }
      case 'pesquisa:responder': {
        // Buscar e ler página não pede token desde a 0.49.0: quem grava é que pede.
        setProcessing('python');
        void requestPesquisa(intent.pergunta, hostToken ?? '', intent.fonte)
          .then(({ result }) => {
            const fontes = result.fontes
              .map((fonte, indice) => `${indice + 1}. ${fonte.fonte ? `[${fonte.fonte}] ` : ''}${fonte.titulo || fonte.url} — ${fonte.url}${fonte.lida ? ' (lida)' : ''}`)
              .join('\n');
            if (result.modo === 'ia' && result.resposta) {
              appendJarvisMessage([result.resposta, '', 'Fontes:', fontes].join('\n'), 'ai');
            } else {
              const cabeca = `Encontrei ${result.fontes.length} fonte(s), mas a IA não está configurada para redigir. O texto abaixo é o que foi lido da página, sem resumo:`;
              const trecho = result.trecho ? `\n\n“${result.trecho.slice(0, 900)}…”` : '';
              appendJarvisMessage([cabeca, '', fontes, trecho].join('\n'), 'python');
            }
            if (result.avisos.length) appendJarvisMessage(`Avisos: ${result.avisos.join(' · ')}`);
          })
          .catch((error: unknown) => {
            const detalhe = error instanceof Error ? error.message : 'falha desconhecida';
            appendJarvisMessage(`Não consegui pesquisar: ${detalhe}`);
          })
          .finally(() => setProcessing(null));
        return;
      }
      case 'agente:skills': {
        if (!backendOnline) {
          reply = 'A API Python está offline, então não consigo listar as skills locais.';
          break;
        }
        setProcessing('python');
        void listarSkillsLocais()
          .then((dados) => {
            if (!dados.locais.length) {
              const exemplos = dados.receitas.slice(0, 6).map((receita) => `“${receita.exemplo}”`).join(', ');
              appendJarvisMessage(
                `Ainda não criei nenhuma skill local. Consigo montar ${dados.receitas.length} receitas prontas. Experimente: ${exemplos}.`,
                'python',
              );
              return;
            }
            const linhas = dados.locais.map((skill) => `- ${skill.nome} (${skill.id}) — ${skill.descricao}`).join('\n');
            appendJarvisMessage(`Skills locais já criadas:\n${linhas}`, 'python');
          })
          .catch((error: unknown) => {
            appendJarvisMessage(`Não consegui listar as skills locais: ${error instanceof Error ? error.message : 'falha desconhecida'}`);
          })
          .finally(() => setProcessing(null));
        return;
      }
      case 'agente:executar': {
        if (!backendOnline) {
          reply = 'A API Python está offline, então o agente local não pode procurar nas skills.';
          break;
        }
        setProcessing('python');
        void requestAgenteLocal(intent.pedido, hostToken)
          .then((resultado) => {
            confirmacaoPendente.current = pendenciaDeConfirmacao(resultado.acao, intent.pedido);
            appendJarvisMessage(montarRespostaAgente(resultado), 'python');
          })
          .catch((error: unknown) => {
            appendJarvisMessage(`O agente local não conseguiu responder: ${error instanceof Error ? error.message : 'falha desconhecida'}`);
          })
          .finally(() => setProcessing(null));
        return;
      }
      case 'agente:corrigir': {
        const pedidoFalho = ultimoFalho.current;
        if (!pedidoFalho) {
          reply = 'Ainda não tenho um pedido para corrigir. Faça o pedido primeiro; depois diga “não é essa, é a skill …”.';
          break;
        }
        if (!backendOnline) {
          reply = 'A API Python está offline, então não consigo guardar a correlação agora.';
          break;
        }
        setProcessing('python');
        void ensinarAgente(pedidoFalho, intent.alvo)
          .then((registro) => {
            ultimoFalho.current = '';
            appendJarvisMessage(`Aprendi: quando você pedir “${registro.pedido}”, uso ${registro.skill_id}.`, 'python');
          })
          .catch((error: unknown) => {
            appendJarvisMessage(`Não consegui ensinar: ${error instanceof Error ? error.message : 'falha desconhecida'}`);
          })
          .finally(() => setProcessing(null));
        return;
      }
      case 'agente:pesquisar': {
        const pedidoFalho = ultimoFalho.current;
        if (!pedidoFalho) {
          reply = 'Não tenho um pedido pendente. Diga o que devo procurar, por exemplo “procure na web: quem inventou o pão” — ou use “pesquisar e responder …”.';
          break;
        }
        setProcessing('python');
        void pesquisarAgente(pedidoFalho, hostToken ?? '')
          .then((resultado) => {
            if (resultado.acao === 'web') {
              ultimoFalho.current = '';
              appendJarvisMessage(`${resultado.resposta}\n\nGuardei esta resposta: o mesmo pedido passa a responder da memória.`, 'python');
            } else {
              appendJarvisMessage(resultado.resposta || 'A busca não trouxe nada.', 'python');
            }
          })
          .catch((error: unknown) => {
            appendJarvisMessage(`A busca falhou: ${error instanceof Error ? error.message : 'falha desconhecida'}`);
          })
          .finally(() => setProcessing(null));
        return;
      }
      case 'agente:esquecer': {
        if (!backendOnline) {
          reply = 'A API Python está offline, então não consigo esquecer nada agora.';
          break;
        }
        setProcessing('python');
        void esquecerAgente(intent.pedido)
          .then((removidos) => {
            appendJarvisMessage(
              removidos
                ? `Esqueci ${removidos} registro(s) de “${intent.pedido}”.`
                : `Não tinha nada guardado para “${intent.pedido}”.`,
              'python',
            );
          })
          .catch((error: unknown) => {
            appendJarvisMessage(`Não consegui esquecer: ${error instanceof Error ? error.message : 'falha desconhecida'}`);
          })
          .finally(() => setProcessing(null));
        return;
      }
      case 'web:search': {
        const url = `https://www.google.com/search?q=${encodeURIComponent(intent.query)}`;
        const opened = window.open(url, '_blank');
        if (opened) opened.opener = null;
        reply = opened
          ? `Abri uma pesquisa por “${intent.query}” em uma nova aba.`
          : 'O navegador bloqueou a nova aba. Libere pop-ups para este site e tente novamente.';
        break;
      }
      case 'web:open': {
        const destinoNormalizado = normalizeText(intent.destination);
        const ehAppPermitido = destinoNormalizado === 'youtube' || destinoNormalizado === 'whatsapp';
        const estaNoAndroid = Boolean(ponteDeVozAndroid())
          || (typeof navigator !== 'undefined' && /android/i.test(navigator.userAgent));
        if (ehAppPermitido && estaNoAndroid) {
          reply = `Não abri uma aba para ${intent.destination}. Peça “abrir ${intent.destination}” e confirme a ação do aplicativo.`;
          break;
        }
        const opened = window.open(intent.url, '_blank');
        if (opened) opened.opener = null;
        reply = opened
          ? `${intent.destination} aberto em uma nova aba.`
          : `O navegador bloqueou a abertura do ${intent.destination}. Libere pop-ups e tente novamente.`;
        break;
      }
      case 'automation:summary':
        reply = buildSummary();
        logActivity('Resumo solicitado', 'Gerado por comando na conversa', 'automation');
        break;
      case 'automation:organize': {
        const weight = { alta: 0, media: 1, baixa: 2 } as const;
        setTasks((current) => [...current].sort((a, b) => Number(a.completed) - Number(b.completed)
          || weight[a.priority] - weight[b.priority]
          || a.dueDate.localeCompare(b.dueDate)));
        reply = 'Organizei as tarefas: pendentes primeiro, depois por prioridade e prazo. Nada foi excluído.';
        logActivity('Prioridades organizadas', 'Ação solicitada na conversa', 'automation');
        break;
      }
      case 'automation:backup':
        exportBackup();
        reply = 'Preparei o backup local em JSON. Ele contém tarefas, notas, automações, conversas e preferências.';
        break;
      case 'voice:toggle': {
        const enable = /^(?:ativar|ligar)/i.test(normalizeText(text));
        setPreferences((current) => ({ ...current, voiceResponse: enable }));
        reply = enable ? 'Respostas por voz ativadas.' : 'Respostas por voz desativadas. Continuarei respondendo por texto.';
        break;
      }
      default:
        reply = 'Não consegui direcionar esse pedido. Diga “ajuda” para ver os comandos disponíveis.';
        break;
    }

    appendJarvisMessage(reply);
  }, [addNote, addTask, aiStatus.configured, aiStatus.provider, appendJarvisMessage, automations, backendOnline, buildSummary, cancelarAppAndroid, clearMessages, confirmarAppAndroid, detectarPedidoAbrirAppAndroid, ehPedidoDeAbrirAppAndroid, enviarRecusaDeAppAndroid, executeSkill, exportBackup, focus, hostToken, modoDono, logActivity, messages, notes, pendingAndroidApp, pauseFocus, preferences.aiEnabled, preferences.name, preferences.shareContextWithAI, processing, pushToast, pythonSkills, iniciarPedido, refreshBackend, responderComIA, resumeFocus, setPreferences, setTasks, startFocus, stopFocus, tasks, toggleTask]);

  // Sugestão musical aguardando “sim/não” dentro da conversa do YouTube.
  const sugestaoPendenteRef = useRef<SugestaoMusical | null>(null);

  const pedirRecomendacaoDeMusica = useCallback(() => {
    appendJarvisMessage('Procurando recomendações para hoje, senhor…');
    const agora = new Date();
    const diaSemana = agora.toLocaleDateString('pt-BR', { weekday: 'long' });
    void (async () => {
      let temperaturaC: number | null = null;
      try {
        const previsao = await requestTempo('', 'hoje');
        temperaturaC = previsao?.result?.agora?.temperatura ?? null;
      } catch {
        temperaturaC = null;
      }
      const pedido = [
        'Sugira UMA música para ouvir agora no YouTube, considerando o gosto brasileiro (funk, sertanejo, pagode, pop) e o que está em alta.',
        `Contexto: ${agora.getHours()} horas, ${diaSemana}${temperaturaC === null ? '' : `, ${Math.round(temperaturaC)} graus`}.`,
        'Responda APENAS com JSON: {"musica":"...","artista":"...","genero":"..."} sem explicação.',
      ].join(' ');
      try {
        // A abertura (“Procurando recomendações…”) não pode ser cortada pela
        // sugestão: o TTS nativo usa fila com descarte, então esperamos a fala.
        await esperarFimDaFala(() => falandoRef.current);
        const resposta = await requestAIChat({ message: pedido, history: [] });
        await esperarFimDaFala(() => falandoRef.current);
        const sugestao = extrairSugestaoDaIA(resposta?.content ?? '');
        if (!sugestao) throw new Error('sem_sugestao');
        sugestaoPendenteRef.current = sugestao;
        const introducao = escolherIntroducao({ hora: agora.getHours(), diaSemana, temperaturaC });
        appendJarvisMessage(montarFraseSugestao(introducao, sugestao), 'ai');
      } catch {
        sugestaoPendenteRef.current = null;
        appendJarvisMessage('IA fora do ar. Então o que deseja ouvir hoje, senhor?');
      }
    })();
  }, [appendJarvisMessage]);

  const responderConversaAppAndroid = useCallback((rawText: string) => {
    const texto = rawText.trim();
    const conversa = conversaAppAndroidRef.current;
    if (!texto || !conversa || conversa.requestId) return;
    try { ponteDeVozAndroid()?.registrarDiagnosticoVozAndroid?.('conversa', `entrada_${conversa.fase}`); } catch { /* diagnóstico não pode interromper o comando */ }
    const comandoLimpo = normalizeText(texto).replace(/^(?:(?:ei|oi|jarvis|assistente|chat)[,\s:-]+)+/, '').trim();
    const falaDirigida = extrairFalaDirigidaAoJarvis(texto);
    const perguntaDePresenca = ehPerguntaDePresencaJarvis(texto)
      || Boolean(falaDirigida && ehPerguntaDePresencaJarvis(falaDirigida));
    const encerrarConversa = /^(?:parar|encerrar|sair|finalizar) (?:a )?conversa(?: com o jarvis)?$/.test(comandoLimpo)
      || /^(?:voltar|fechar) (?:ao|para o) jarvis$/.test(comandoLimpo);
    if (falaDirigida && !perguntaDePresenca && !ehComandoDeMudo(comandoLimpo) && !encerrarConversa) {
      // sendMessage registra a pergunta no histórico; não duplica a transcrição bruta.
      vozDoProximo.current = true;
      sendMessage(falaDirigida);
      return;
    }
    pedidoPorVoz.current = true;
    vozDoProximo.current = false;
    setMessages((current) => [...current, {
      id: createId('message'), role: 'user' as const, content: texto, timestamp: new Date().toISOString(),
    }].slice(-120));

    if (ehComandoDeMudo(comandoLimpo)) {
      definirConversaAppAndroid(null);
      try { ponteDeVozAndroid()?.encerrarConversaApp?.(); } catch { /* o mudo também interrompe a sessão local */ }
      silenciarJarvis();
      return;
    }
    if (encerrarConversa) {
      definirConversaAppAndroid(null);
      try { ponteDeVozAndroid()?.encerrarConversaApp?.(); } catch { /* a resposta ainda pode ser falada */ }
      appendJarvisMessage('Entendido, senhor. Encerrei a conversa por voz; não farei novas ações.');
      return;
    }
    if (perguntaDePresenca) {
      appendJarvisMessage('Estou, senhor. Às suas ordens.');
      return;
    }

    const bridge = ponteDeVozAndroid();
    const iniciarAcao = (
      fase: FaseConversaAndroid,
      acao: string,
      progresso: string,
      chamar: (requestId: string) => void,
      proximo: Partial<ConversaAppAndroid>,
    ) => {
      const requestId = createId('interacao-app');
      try { bridge?.registrarDiagnosticoVozAndroid?.('acao_app', `solicitada_${fase}`); } catch { /* diagnóstico local opcional */ }
      definirConversaAppAndroid({ ...conversa, ...proximo, fase, requestId });
      appendJarvisMessage(progresso);
      try { chamar(requestId); } catch {
        definirConversaAppAndroid({ ...conversa, ...proximo, fase });
        appendJarvisMessage(`Não consegui concluir ${acao}. Não executei nenhuma ação adicional; tente novamente ou encerre a conversa.`);
      }
    };

    if (conversa.fase === 'destinatario') {
      const contato = texto.slice(0, 120).trim();
      if (!contato) {
        appendJarvisMessage('Não ouvi o nome do contato, senhor. Para quem deseja mandar mensagem?');
        return;
      }
      if (!bridge?.selecionarContatoWhatsApp) {
        appendJarvisMessage('Não consigo localizar contatos automaticamente nesta interface. Não selecionei ninguém nem preparei uma mensagem.');
        return;
      }
      iniciarAcao('localizando-destinatario', 'localizar o contato', `Certo, senhor. Vou localizar ${contato} no WhatsApp.`,
        (requestId) => bridge.selecionarContatoWhatsApp?.(contato, requestId), { contato });
      return;
    }

    if (conversa.fase === 'mensagem') {
      if (texto.length > 1500) {
        appendJarvisMessage('A mensagem passou do limite seguro. Diga uma versão mais curta; nada foi preparado nem enviado.');
        return;
      }
      if (!bridge?.prepararMensagemWhatsApp) {
        appendJarvisMessage('Não consigo preparar o rascunho nesta interface. Nada foi enviado.');
        return;
      }
      iniciarAcao('preparando-rascunho', 'preparar o rascunho', 'Certo, senhor. Vou preparar o rascunho para você revisar.',
        (requestId) => bridge.prepararMensagemWhatsApp?.(texto, requestId), { texto });
      return;
    }

    if (conversa.fase === 'confirmacao-envio') {
      const respostaEnvio = respostaConfirmacaoEnvioWhatsApp(texto);
      const confirmaEnvio = respostaEnvio === 'confirmar';
      const cancelaEnvio = respostaEnvio === 'cancelar';
      if (confirmaEnvio && interrupcaoDuranteLeituraRascunhoRef.current) {
        interrupcaoDuranteLeituraRascunhoRef.current = false;
        appendJarvisMessage(`Não enviei, senhor: você interrompeu a leitura do rascunho. Vou relê-lo completo para revisão: “${conversa.texto || ''}”. Depois que a leitura terminar, diga “sim” para enviar ou “não” para cancelar.`);
        return;
      }
      interrupcaoDuranteLeituraRascunhoRef.current = false;
      if (cancelaEnvio) {
        try { bridge?.cancelarEnvioWhatsApp?.(conversa.requestId || ''); } catch { /* o rascunho continua sem envio */ }
        definirConversaAppAndroid({ ...conversa, fase: 'mensagem', requestId: undefined });
        appendJarvisMessage('Entendido, senhor. Não enviei a mensagem. O rascunho continua no campo do WhatsApp; apague-o manualmente antes de pedir outro texto, para eu não substituir nada sem conferir.');
        return;
      }
      if (!confirmaEnvio) {
        appendJarvisMessage('Para eu não enviar por engano, diga “sim” para enviar ou “não” para cancelar.');
        return;
      }
      if (!bridge?.confirmarEnvioWhatsApp) {
        appendJarvisMessage('Não consigo confirmar o envio nesta interface. A mensagem continua sem ser enviada.');
        return;
      }
      iniciarAcao('enviando', 'enviar a mensagem', `Confirmado, senhor. Vou enviar a mensagem para ${conversa.contato}.`,
        (requestId) => bridge.confirmarEnvioWhatsApp?.(requestId), {});
      return;
    }

    if (conversa.fase === 'apos-envio') {
      definirConversaAppAndroid({ ...conversa, fase: 'destinatario', contato: undefined, texto: undefined });
      appendJarvisMessage('Claro, senhor. Para quem deseja mandar a próxima mensagem?');
      return;
    }

    if (conversa.fase === 'midia' && sugestaoPendenteRef.current) {
      const escolha = respostaDeConfirmacaoDaSugestao(texto);
      const sugerida = sugestaoPendenteRef.current;
      if (escolha === 'sim') {
        sugestaoPendenteRef.current = null;
        if (!bridge?.executarComandoMedia) {
          appendJarvisMessage('Não consigo controlar o YouTube por voz nesta interface, senhor.');
          return;
        }
        iniciarAcao('executando-midia', 'executar a sugestão', 'Certo, senhor. Vou procurar a sugestão agora.',
          (requestId) => bridge.executarComandoMedia?.(comandoParaTocarSugestao(sugerida), requestId), {});
        return;
      }
      if (escolha === 'nao') {
        sugestaoPendenteRef.current = null;
        appendJarvisMessage('Então o que deseja ouvir hoje, senhor?');
        return;
      }
      // Outra ordem no lugar de sim/não: descarta a sugestão e segue o pedido novo.
      sugestaoPendenteRef.current = null;
    }

    if (conversa.fase === 'midia' && detectarPedidoDeRecomendacao(texto)) {
      pedirRecomendacaoDeMusica();
      return;
    }

    if (conversa.fase === 'midia') {
      if (!bridge?.executarComandoMedia) {
        appendJarvisMessage(`Ouvi “${texto}”, senhor, mas não consigo controlar esse app por voz nesta interface.`);
        return;
      }
      iniciarAcao('executando-midia', 'executar o pedido de mídia', 'Entendido, senhor. Vou procurar isso agora.',
        (requestId) => bridge.executarComandoMedia?.(texto, requestId), {});
      return;
    }

    if (conversa.fase === 'executando-midia') {
      appendJarvisMessage('Ainda estou cuidando do pedido anterior. Aguarde só um instante, senhor.');
    }
  }, [appendJarvisMessage, definirConversaAppAndroid, pedirRecomendacaoDeMusica, sendMessage, setMessages, silenciarJarvis]);

  const encerrarConversaAppAndroid = useCallback(() => {
    definirConversaAppAndroid(null);
    try { ponteDeVozAndroid()?.encerrarConversaApp?.(); } catch { /* a notificação ainda permite encerrar */ }
  }, [definirConversaAppAndroid]);

  const responderConfirmacaoAppPorVoz = useCallback((texto: string) => {
    if (!pendingAndroidApp) return;
    const resposta = respostaConfirmacaoAberturaApp(texto);
    if (resposta === 'confirmar') {
      confirmarAppAndroid();
      return;
    }
    if (resposta === 'cancelar') {
      enviarRecusaDeAppAndroid();
      return;
    }
    // Não interprete uma nova ordem como uma confirmação inválida. O sendMessage
    // encerra a confirmação anterior e processa o enunciado normalmente.
    vozDoProximo.current = true;
    sendMessage(texto);
  }, [confirmarAppAndroid, enviarRecusaDeAppAndroid, pendingAndroidApp, sendMessage]);

  // O pedido veio de um fluxo de voz (microfone ou palavra de ativação): fale a resposta.
  const enviarPorVoz = useCallback((rawText: string) => {
    vozDoProximo.current = true;
    sendMessage(rawText);
  }, [sendMessage]);

  const updatePreferences = useCallback((patch: Partial<Preferences>) => {
    if (patch.notifications && typeof Notification !== 'undefined' && Notification.permission !== 'granted') {
      if (Notification.permission === 'denied') {
        pushToast('Notificações bloqueadas', 'Libere a permissão nas configurações do navegador.', 'warning');
        patch = { ...patch, notifications: false };
      } else {
        Notification.requestPermission().then((permission) => {
          if (permission === 'granted') {
            setPreferences((current) => ({ ...current, notifications: true }));
            pushToast('Notificações ativadas');
          } else {
            setPreferences((current) => ({ ...current, notifications: false }));
          }
        });
      }
    }
    setPreferences((current) => ({ ...current, ...patch }));
  }, [pushToast, setPreferences]);

  const toggleAutomation = useCallback((id: string) => {
    setAutomations((current) => current.map((automation) => automation.id === id
      ? { ...automation, enabled: !automation.enabled }
      : automation));
  }, [setAutomations]);

  const createAutomation = useCallback((input: NewAutomation) => {
    const automation: Automation = {
      id: createId('automation'),
      name: input.name.trim(),
      description: input.description.trim() || `${actionLabels[input.action]} sob demanda.`,
      action: input.action,
      schedule: input.schedule,
      enabled: input.schedule.frequency !== 'manual',
      custom: true,
    };
    setAutomations((current) => [...current, automation]);
    logActivity('Automação criada', automation.name, 'automation');
    pushToast('Automação criada', automation.name);
  }, [logActivity, pushToast, setAutomations]);

  const deleteAutomation = useCallback((id: string) => {
    const automation = automations.find((item) => item.id === id);
    if (!automation?.custom) return;
    setAutomations((current) => current.filter((item) => item.id !== id));
    pushToast('Automação personalizada removida', automation.name, 'info');
  }, [automations, pushToast, setAutomations]);

  const resetWorkspace = useCallback(() => {
    setTasks(seedTasks());
    setNotes(seedNotes());
    setAutomations(seedAutomations());
    setMessages(seedMessages(defaultPreferences.name));
    setActivities(seedActivities());
    setPreferences(defaultPreferences);
    setFocus(initialFocus());
    pushToast('Núcleo restaurado', 'Os dados de exemplo foram recriados.', 'info');
  }, [pushToast, setActivities, setAutomations, setFocus, setMessages, setNotes, setPreferences, setTasks]);

  useEffect(() => {
    setPreferences((current) => current.aiEnabled === undefined || current.shareContextWithAI === undefined
      ? { ...defaultPreferences, ...current }
      : current);
  }, [setPreferences]);

  useEffect(() => {
    document.documentElement.dataset.accent = preferences.accent;
    document.documentElement.classList.toggle('reduce-motion', preferences.reduceMotion);
  }, [preferences.accent, preferences.reduceMotion]);

  useEffect(() => {
    if (focus.sessionDate !== todayISO()) {
      setFocus((current) => ({ ...current, elapsedToday: 0, sessionDate: todayISO() }));
    }
  }, [focus.sessionDate, setFocus]);

  useEffect(() => {
    if (focus.status !== 'running') return;
    const timer = window.setInterval(() => {
      setFocus((current) => {
        if (current.status !== 'running') return current;
        const now = Date.now();
        const elapsed = Math.max(1, Math.floor((now - (current.lastTick ?? now)) / 1000));
        const remaining = Math.max(0, current.remaining - elapsed);
        const sameDay = current.sessionDate === todayISO();
        return {
          ...current,
          status: remaining === 0 ? 'completed' : 'running',
          remaining,
          elapsedToday: (sameDay ? current.elapsedToday : 0) + elapsed,
          sessionDate: todayISO(),
          lastTick: remaining === 0 ? undefined : now,
          completedAt: remaining === 0 ? new Date().toISOString() : undefined,
        };
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [focus.status, setFocus]);

  useEffect(() => {
    if (focus.status !== 'completed' || !focus.completedAt || completionRef.current === focus.completedAt) return;
    completionRef.current = focus.completedAt;
    pushToast('Sessão de foco concluída', 'Respire, alongue-se e escolha o próximo passo.');
    logActivity('Foco concluído', `${Math.round(focus.duration / 60)} minutos realizados`, 'focus');
    desktopNotification('JARVIS · Foco concluído', 'Sua sessão terminou. Hora de fazer uma pausa.');
  }, [desktopNotification, focus.completedAt, focus.duration, focus.status, logActivity, pushToast]);

  const automationsRef = useRef(automations);
  const runAutomationRef = useRef(runAutomation);
  useEffect(() => { automationsRef.current = automations; }, [automations]);
  useEffect(() => { runAutomationRef.current = runAutomation; }, [runAutomation]);

  useEffect(() => {
    const checkSchedule = () => {
      const now = new Date();
      const currentTime = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
      automationsRef.current.forEach((automation) => {
        if (!automation.enabled || automation.schedule.frequency === 'manual') return;
        if (automation.schedule.time !== currentTime) return;
        if (automation.schedule.frequency === 'weekly' && automation.schedule.weekday !== now.getDay()) return;
        if (automation.lastRun?.slice(0, 10) === todayISO()) return;
        runAutomationRef.current(automation.id);
      });
    };
    checkSchedule();
    const timer = window.setInterval(checkSchedule, 30000);
    return () => window.clearInterval(timer);
  }, []);

  const value: AppContextValue = {
    tasks,
    notes,
    automations,
    messages,
    activities,
    preferences,
    focus,
    toasts,
    backendOnline,
    backendVersion,
    interfaceServida,
    modoDono,
    pythonSkills,
    aiStatus,
    processing,
    etapa,
    cancelarProcessamento,
    refreshBackend,
    executeSkill,
    taskModalOpen,
    openTaskModal: () => setTaskModalOpen(true),
    closeTaskModal: () => setTaskModalOpen(false),
    addTask,
    toggleTask,
    deleteTask,
    addNote,
    deleteNote,
    hostToken,
    sendMessage,
    pendingAndroidApp,
    pendingAndroidClarification,
    pendingAndroidExpiresAt,
    conversaAppAndroid,
    responderConversaAppAndroid,
    interromperFala,
    encerrarConversaAppAndroid,
    androidActionBusy,
    accessibilitySettingsVisible,
    confirmarAppAndroid,
    cancelarAppAndroid: enviarRecusaDeAppAndroid,
    responderConfirmacaoAppPorVoz,
    abrirConfiguracoesAcessibilidade,
    enviarPorVoz,
    falando,
    vozSilenciada,
    silenciarJarvis,
    reativarVoz,
    relatorioDeVoz,
    testarVoz,
    fecharRelatorioDeVoz,
    clearMessages,
    updatePreferences,
    toggleAutomation,
    createAutomation,
    deleteAutomation,
    runAutomation,
    startFocus,
    pauseFocus,
    resumeFocus,
    stopFocus,
    exportBackup,
    resetWorkspace,
    dismissToast,
    pushToast,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp deve ser usado dentro de AppProvider.');
  return context;
}
