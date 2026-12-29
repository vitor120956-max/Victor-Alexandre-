import { detectarPedidoAbrirAppAndroid } from './comandoAndroid';
import { respostaConfirmacaoAberturaApp } from './confirmacao';
import { normalizeText } from './utils';

export const EVENTO_DE_VOZ_ANDROID = 'jarvis-native-voice';

export type EventoDeVozAndroid =
  | {
      tipo: 'pronto';
      fontePedida?: string;
      rota?: string;
      microfones?: string[];
      reconhecimento?: 'dispositivo' | string;
      taxaAmostragem?: number;
    }
  | { tipo: 'parcial'; texto: string }
  | { tipo: 'resultado'; texto: string }
  | { tipo: 'parado'; texto?: string }
  | { tipo: 'wake-command'; comando: 'ativar' | 'parar' | 'presente'; texto: string }
  | { tipo: 'estado'; mensagem: string }
  | { tipo: 'nivel'; nivel: number }
  | { tipo: 'fala'; estado: 'iniciada' | 'concluida' | 'erro'; codigo?: string; mensagem?: string }
  | { tipo: 'verificacao-app'; requestId: string; app: 'whatsapp' | 'youtube' | 'youtube-revanced'; permitido: boolean; mensagem?: string }
  | { tipo: 'acao-app'; requestId: string; app: 'whatsapp' | 'youtube' | 'youtube-revanced'; resultado: 'aberto' | 'nao-encontrado' | 'acessibilidade-desligada' | 'erro'; mensagem?: string; packageId?: string; conversaSolicitada?: boolean; controleTelaSolicitado?: boolean }
  | { tipo: 'interacao-app'; requestId: string; acao: 'selecionar-contato' | 'preparar-mensagem' | 'enviar-mensagem' | 'comando-midia' | 'encerrar-conversa'; ok: boolean; mensagem: string; contato?: string; texto?: string }
  | { tipo: 'conversa-encerrada'; mensagem: string }
  | { tipo: 'transcricao-midia'; arquivo: string; texto: string }
  | { tipo: 'transcricao-midia-pcm-inicio'; streamId: string; arquivo: string; bytes: number; taxaAmostragem: 16000 }
  | { tipo: 'transcricao-midia-pcm-bloco'; streamId: string; offset: number; dadosBase64: string }
  | { tipo: 'transcricao-midia-pcm-fim'; streamId: string }
  | { tipo: 'transcricao-midia-pcm-cancelar'; streamId: string }
  | { tipo: 'transcricao-midia-status'; mensagem: string }
  | { tipo: 'transcricao-midia-erro'; mensagem: string }
  | { tipo: 'compartilhamento-pagina'; texto: string }
  | { tipo: 'erro'; codigo: string; mensagem: string };

export interface PonteDeVozAndroid {
  /** True only when API 33+, the on-device service, and permission path are available. */
  disponivel: () => boolean;
  iniciar: (idioma: string) => void;
  parar: () => void;
  /** Cancel immediately and discard any partial result, unlike parar(). */
  cancelar?: () => void;
  falaDisponivel?: () => boolean;
  falar?: (texto: string, taxa: number) => boolean;
  pararFala?: () => void;
  /** Stop native speech, active command capture, and the foreground listening service. */
  silenciarTudo?: () => void;
  verificarAcessibilidadeAndroid?: (app: 'whatsapp' | 'youtube' | 'youtube-revanced', requestId: string) => void;
  abrirAppAndroid?: (app: 'whatsapp' | 'youtube' | 'youtube-revanced', requestId: string) => void;
  iniciarConversaApp?: (app: 'whatsapp' | 'youtube' | 'youtube-revanced') => boolean;
  encerrarConversaApp?: () => void;
  selecionarContatoWhatsApp?: (contato: string, requestId: string) => void;
  prepararMensagemWhatsApp?: (texto: string, requestId: string) => void;
  confirmarEnvioWhatsApp?: (requestId: string) => void;
  cancelarEnvioWhatsApp?: (requestId: string) => void;
  executarComandoMedia?: (texto: string, requestId: string) => void;
  abrirConfiguracoesAcessibilidade?: () => void;
  iniciarDiagnosticoVozAndroid?: () => boolean;
  copiarDiagnosticoVozAndroid?: () => boolean;
  compartilharDiagnosticoVozAndroid?: () => boolean;
  apagarDiagnosticoVozAndroid?: () => void;
  registrarDiagnosticoVozAndroid?: (stage: 'web_event' | 'web_callback' | 'conversa' | 'acao_app', code: string) => void;
  /** Opens Android's picker and transcribes a selected MP4 with on-device ASR. */
  transcreverMidia?: () => void;
  /** One-shot RAM-only text shared through Android's share sheet. */
  consumirCompartilhamentoPendente?: () => string;
}

declare global {
  interface Window {
    jarvisAndroidVoice?: PonteDeVozAndroid;
  }
}

/** The native wrapper's presence matters even if its offline engine is unavailable:
 * in that case we must not silently fall back to a browser/cloud recognizer.
 */
export function ponteDeVozAndroid(): PonteDeVozAndroid | null {
  if (typeof window === 'undefined') return null;
  const ponte = window.jarvisAndroidVoice;
  if (!ponte || typeof ponte.disponivel !== 'function' || typeof ponte.iniciar !== 'function' || typeof ponte.parar !== 'function') {
    return null;
  }
  return ponte;
}

export function temAplicativoAndroidNativo(): boolean {
  return ponteDeVozAndroid() !== null;
}

export function reconhecimentoAndroidDisponivel(ponte = ponteDeVozAndroid()): boolean {
  if (!ponte) return false;
  try {
    return ponte.disponivel();
  } catch {
    return false;
  }
}

/**
 * O reconhecedor do Android pode entregar uma transcrição parcial e encerrar
 * com erro antes do resultado final. Preserve o melhor texto que ele já deu.
 */
export function resolverTranscricaoNativa(
  resultadoDoEvento: string,
  resultadoFinalAnterior: string,
  transcricaoParcial: string,
): string {
  return [resultadoDoEvento, resultadoFinalAnterior, transcricaoParcial]
    .map((texto) => texto.trim())
    .find(Boolean) ?? '';
}

/** No-match/timeout codes mean silence, not a broken microphone or service. */
export function erroReconhecedorEhSilencio(codigo: string): boolean {
  return ['recognizer-6', 'recognizer-7', 'no-match', 'no-speech'].includes((codigo || '').trim().toLowerCase());
}

/** ERROR_RECOGNIZER_BUSY (8) can be retried after the previous session releases. */
export function erroReconhecedorEhOcupado(codigo: string): boolean {
  return (codigo || '').trim().toLowerCase() === 'recognizer-8';
}

export function erroReconhecedorEhRecuperavel(codigo: string): boolean {
  const normalizado = (codigo || '').trim().toLowerCase();
  return erroReconhecedorEhSilencio(normalizado)
    || erroReconhecedorEhOcupado(normalizado)
    || normalizado === 'capture-timeout'
    || normalizado === 'recognizer-timeout';
}

/**
 * Partial speech is normally never dispatched as a command. A narrow exception
 * is safe for the allowlisted Android app-opening flow: it can only ask for
 * explicit confirmation, and the app is not launched until that confirmation.
 */
export function parcialPodePedirConfirmacaoDeApp(texto: string, codigo: string): boolean {
  const normalizado = (codigo || '').trim().toLowerCase();
  return Boolean(texto.trim())
    && erroReconhecedorEhRecuperavel(normalizado)
    && !erroReconhecedorEhOcupado(normalizado)
    && detectarPedidoAbrirAppAndroid(texto) !== null;
}

/**
 * Durante uma confirmação pendente, um resultado parcial recuperável pode
 * concluir apenas uma resposta curta explícita. Nunca converte outro comando
 * ou fala ambígua em autorização para abrir o app.
 */
export function parcialPodeResponderConfirmacaoApp(texto: string, codigo: string): boolean {
  const normalizado = (codigo || '').trim().toLowerCase();
  return Boolean(texto.trim())
    && erroReconhecedorEhRecuperavel(normalizado)
    && !erroReconhecedorEhOcupado(normalizado)
    && respostaConfirmacaoAberturaApp(texto) !== null;
}

/**
 * Reaproveita uma frase de mídia somente quando o reconhecedor terminou sem
 * resultado final por silêncio/no-match ou timeout, e o parcial corresponde a
 * um comando explícito da allowlist. Nunca aceita BUSY nem fala genérica. A
 * chamada só é habilitada no modo de conversa de mídia.
 */
export function parcialPodeExecutarComandoMidia(texto: string, codigo: string): boolean {
  const erro = (codigo || '').trim().toLowerCase();
  const encerramentoRecuperavel = erroReconhecedorEhSilencio(erro)
    || ['capture-timeout', 'recognizer-timeout'].includes(erro);
  if (!texto.trim() || !encerramentoRecuperavel) return false;

  const comando = normalizeText(texto)
    .replace(/[^a-z0-9\s]/g, ' ').trim().replace(/\s+/g, ' ')
    .replace(/^(?:(?:ei|oi|jarvis|assistente|chat)\s+)+/, '')
    .trim();
  const ordinal = '(?:primeira|segunda|terceira|quarta|[1-4])';
  const verbosDeEscolha = '(?:selecione|selecionar|escolha|escolher|coloque|coloca|colocar|bota|bote|botar|poe|ponha)';
  const escolhaOrdinal = new RegExp(`^(?:${verbosDeEscolha} )?(?:a )?${ordinal}(?: opcao| resultado)?$|^(?:opcao|resultado) (?:numero )?${ordinal}$`).test(comando);
  const instrucaoDeEscolha = new RegExp(`^${verbosDeEscolha} `).test(comando)
    || /\b(?:opcao|resultado)\b/.test(comando);
  if (escolhaOrdinal && instrucaoDeEscolha) return true;
  const comandosSemArgumento = new Set([
    'abrir musica', 'ir para musica', 'mostrar musica', 'categoria musica', 'acessar musica',
    'botar musica', 'bota musica', 'botar uma musica', 'bota uma musica',
    'colocar musica', 'coloca musica', 'colocar uma musica', 'coloca uma musica',
    'poe musica', 'por musica', 'poe uma musica', 'por uma musica',
    'tocar musica', 'tocar uma musica', 'toca musica', 'toca uma musica', 'toque musica',
    'musica anterior', 'faixa anterior', 'voltar musica', 'voltar faixa', 'faixa passada',
    'proxima musica', 'proxima faixa', 'pular musica', 'pular faixa', 'faixa seguinte',
    'pausar', 'pause', 'pausar video', 'retomar', 'reproduzir', 'dar play', 'continuar video',
  ]);
  if (comandosSemArgumento.has(comando)) return true;

  const prefixosComArgumento = [
    'tocar ', 'toca ', 'toque ', 'colocar pra tocar ', 'coloca pra tocar ', 'coloque pra tocar ', 'bota pra tocar ', 'bote pra tocar ', 'buscar musica ', 'buscar ',
    'pesquisar musica ', 'pesquisar ', 'procurar musica ', 'procurar ',
    'botar uma musica ', 'bota uma musica ', 'botar musica ', 'bota musica ',
    'colocar uma musica ', 'coloca uma musica ', 'colocar musica ', 'coloca musica ',
    'colocar ', 'coloca ', 'botar ', 'bota ', 'bote ',
    'coloque uma musica ', 'coloque musica ', 'coloque ', 'colcar musica ', 'colcar ', 'colque musica ', 'colque ',
    'reproduzir ', 'reproduza ', 'assistir ', 'ver video ', 'ouvir ', 'escutar ',
    'poe uma musica ', 'por uma musica ', 'poe musica ', 'por musica ',
    'musica de ', 'musicas de ', 'video de ', 'video do ', 'outras musicas do ',
  ];
  return prefixosComArgumento.some((prefixo) => {
    const argumento = comando.startsWith(prefixo) ? comando.slice(prefixo.length).trim() : '';
    return argumento.length >= 2;
  });
}

export function ouvirEventosDeVozAndroid(aoEvento: (evento: EventoDeVozAndroid) => void): () => void {
  if (typeof window === 'undefined') return () => undefined;
  const eventosVistos = new Set<string>();
  const ordemEventosVistos: string[] = [];
  const tratar = (evento: Event) => {
    const detalhe = (evento as CustomEvent<unknown>).detail;
    if (!detalhe || typeof detalhe !== 'object' || !('tipo' in detalhe)) return;
    if ('entregaId' in detalhe && typeof detalhe.entregaId === 'number') {
      const entregaId = String(detalhe.entregaId);
      if (eventosVistos.has(entregaId)) return;
      eventosVistos.add(entregaId);
      ordemEventosVistos.push(entregaId);
      if (ordemEventosVistos.length > 256) {
        const removido = ordemEventosVistos.shift();
        if (removido) eventosVistos.delete(removido);
      }
    }
    aoEvento(detalhe as EventoDeVozAndroid);
  };
  window.addEventListener(EVENTO_DE_VOZ_ANDROID, tratar);
  return () => window.removeEventListener(EVENTO_DE_VOZ_ANDROID, tratar);
}
