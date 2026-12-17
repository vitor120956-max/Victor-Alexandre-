import { dividirParaFalar } from './fala';
import { PRAZO_DE_INICIO_MS, type OpcoesDaFala, type ResultadoDaFala } from './vozSaida';

/** Evento enviado pela ponte TextToSpeech da Activity Android. */
export const EVENTO_DE_SAIDA_ANDROID = 'jarvis-native-tts';

export interface PonteDeSaidaAndroid {
  /** Valor relativo ao volume configurado, entre 0,7 e 1,4. */
  falar: (texto: string, id: string, taxa: number) => void;
  /** Ponte nova, opcional para continuar compatível com APKs já instalados. */
  falarComTom?: (texto: string, id: string, taxa: number, tom: number) => void;
  /** Interrompe apenas a fala cujo ID foi informado. */
  parar: (id: string) => void;
}

interface EventoDeSaidaAndroid {
  tipo: 'start' | 'done' | 'error';
  id: string;
  codigo?: string;
}

declare global {
  interface Window {
    jarvisAndroidTts?: PonteDeSaidaAndroid;
  }
}

let sequenciaDeFalas = 0;

const relogioPadrao = {
  agendar: (fn: () => void, ms: number) => setTimeout(fn, ms) as unknown as number,
  cancelar: (id: number) => clearTimeout(id),
};

const ERROS_DE_INTERRUPCAO = new Set(['canceled', 'cancelled', 'interrupted']);

/** Só seleciona a ponte de saída; não consulta a ponte de microfone/reconhecimento. */
export function ponteDeSaidaAndroid(): PonteDeSaidaAndroid | null {
  if (typeof window === 'undefined') return null;
  const ponte = window.jarvisAndroidTts;
  if (!ponte || typeof ponte.falar !== 'function' || typeof ponte.parar !== 'function') return null;
  return ponte;
}

/**
 * Fala pelo `TextToSpeech` nativo, aguardando os eventos da Activity entre
 * cada trecho. A saída é independente do reconhecimento e do `speechSynthesis`
 * do navegador; este último permanece como fallback fora do app Android.
 */
export function falarComAndroid(
  ponte: PonteDeSaidaAndroid,
  texto: string,
  opcoes: OpcoesDaFala = {},
): Promise<ResultadoDaFala> {
  const pedacos = dividirParaFalar(texto);
  const vozes = 1; // mecanismo Android presente; não é a lista de vozes do navegador.
  if (!pedacos.length) return Promise.resolve({ terminou: true, falha: '', vozes, pedacos: 0 });
  if (typeof window === 'undefined') {
    return Promise.resolve({ terminou: false, falha: 'sem-suporte', vozes: 0, pedacos: 0 });
  }

  const janela = window;
  const relogio = opcoes.relogio ?? relogioPadrao;
  const ativo = opcoes.ativo ?? (() => true);
  const taxa = opcoes.taxa ?? 1;
  const tom = Math.max(0.5, Math.min(2, opcoes.tom ?? 1));
  const prazoDeInicio = opcoes.prazoDeInicioMs ?? PRAZO_DE_INICIO_MS;
  const chamada = `jarvis-tts-${Date.now().toString(36)}-${++sequenciaDeFalas}`;

  return new Promise<ResultadoDaFala>((resolve) => {
    let indice = 0;
    let encerrado = false;
    let idAtual = '';
    let iniciou = false;
    let prazoInicio = 0;
    let prazoFim = 0;
    let duracaoEsperadaMs = 0;

    const limparPrazos = () => {
      relogio.cancelar(prazoInicio);
      relogio.cancelar(prazoFim);
    };

    const pararAtual = () => {
      if (!idAtual) return;
      try {
        ponte.parar(idAtual);
      } catch {
        // Encerrar a promessa e o relatório não depende da ponte aceitar parar.
      }
    };

    const concluir = (terminou: boolean, falha: string, parar = false) => {
      if (encerrado) return;
      encerrado = true;
      limparPrazos();
      janela.removeEventListener(EVENTO_DE_SAIDA_ANDROID, receberEvento);
      if (parar) pararAtual();
      opcoes.aoEstado?.(false);
      resolve({ terminou, falha, vozes, pedacos: indice });
    };

    const falarProximo = () => {
      if (encerrado) return;
      if (!ativo()) {
        concluir(false, '', true);
        return;
      }
      if (indice >= pedacos.length) {
        concluir(true, '');
        return;
      }

      idAtual = `${chamada}-${indice}`;
      iniciou = false;
      const id = idAtual;
      const pedaco = pedacos[indice];
      duracaoEsperadaMs = Math.max(prazoDeInicio, pedaco.length * 160);
      prazoInicio = relogio.agendar(() => {
        if (!encerrado && !iniciou && idAtual === id) concluir(false, 'android-tts-timeout', true);
      }, prazoDeInicio);

      try {
        if (ponte.falarComTom) ponte.falarComTom(pedaco, id, taxa, tom);
        else ponte.falar(pedaco, id, taxa);
      } catch {
        concluir(false, 'synthesis-unavailable', true);
      }
    };

    function receberEvento(evento: Event) {
      const detalhe = (evento as CustomEvent<unknown>).detail;
      if (!detalhe || typeof detalhe !== 'object') return;
      const nativo = detalhe as Partial<EventoDeSaidaAndroid>;
      if (typeof nativo.id !== 'string' || nativo.id !== idAtual) return;
      if (nativo.tipo !== 'start' && nativo.tipo !== 'done' && nativo.tipo !== 'error') return;

      if (!ativo()) {
        concluir(false, '', true);
        return;
      }
      if (nativo.tipo === 'start') {
        if (iniciou) return;
        iniciou = true;
        relogio.cancelar(prazoInicio);
        prazoFim = relogio.agendar(() => {
          if (encerrado || idAtual !== nativo.id) return;
          if (!ativo()) concluir(false, '', true);
          else concluir(false, 'synthesis-failed', true);
        }, duracaoEsperadaMs);
        return;
      }
      if (nativo.tipo === 'done') {
        limparPrazos();
        indice += 1;
        idAtual = '';
        falarProximo();
        return;
      }

      const codigo = String(nativo.codigo || 'synthesis-failed').trim().toLowerCase();
      concluir(false, ERROS_DE_INTERRUPCAO.has(codigo) ? '' : codigo, false);
    }

    janela.addEventListener(EVENTO_DE_SAIDA_ANDROID, receberEvento);
    opcoes.aoEstado?.(true);
    falarProximo();
  });
}
