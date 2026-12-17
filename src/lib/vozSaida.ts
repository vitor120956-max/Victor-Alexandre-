/**
 * 0.105.0 — a voz do JARVIS que não sai.
 *
 * A 0.103.0 quebrou a resposta em pedaços para o `speechSynthesis` do Chrome
 * não cortar falas longas, e a 0.103.1 mediu o microfone quando ele cala. O
 * outro lado ficou sem nada: o dono pediu, o JARVIS "falou" e nenhuma voz saiu
 * — sem aviso, sem medida, sem saída. No celular isso é ainda pior, porque o
 * Chrome do Android depende do motor de voz do aparelho e o volume de mídia
 * é o canal por onde a fala sai.
 *
 * Este módulo faz duas coisas, e só:
 *
 * - `falarCom` fala os pedaços em ordem e **sabe quando a fala não começou**:
 *   sem `onstart` em `prazoDeInicioMs`, ou com `onerror`, a promise volta com
 *   `falha` em vez de o dono ficar no silêncio;
 * - `relatorioDaVoz` transforma esse código no que o dono lê — e diz se vale a
 *   pena o servidor ler o volume de mídia do aparelho.
 *
 * É decisão e laço de eventos: não toca em `window`, não fala com o servidor.
 * Por isso os testes cobrem a tabela inteira com um sintetizador de mentira.
 */
import { dividirParaFalar } from './fala';
import { limparMarcacao, type AparelhoLido } from './vozDiagnostico';

export type CausaDaVoz =
  | 'sem-suporte'
  | 'sem-vozes'
  | 'nao-iniciou'
  | 'sem-motor'
  | 'sem-permissao'
  | 'ocupado'
  | 'rede'
  | 'erro';

export interface EntradaDaVoz {
  /**
   * `sem-suporte` (o navegador não tem `speechSynthesis`), `nao-iniciou` (a
   * fala não começou no prazo) ou o `error` do evento do navegador
   * (`not-allowed`, `language-unavailable`, `audio-busy`…).
   */
  codigo: string;
  /** Quantas vozes o navegador listou (`speechSynthesis.getVoices().length`). */
  vozes: number;
}

export interface RelatorioDaVoz {
  causa: CausaDaVoz;
  codigo: string;
  titulo: string;
  texto: string;
  passos: string[];
  /** O que o JARVIS leu do aparelho pelo `adb` (só leitura), quando houver. */
  aparelho?: AparelhoLido;
}

/** Quanto tempo sem `onstart` vira "a voz não saiu". */
export const PRAZO_DE_INICIO_MS = 4000;
/** O Android precisa de um instante depois de `cancel()` antes de falar. */
export const PAUSA_APOS_CANCELAR_MS = 120;

const ERROS_SEM_MOTOR = new Set([
  'language-unavailable',
  'voice-unavailable',
  'synthesis-unavailable',
  'synthesis-failed',
]);
const ERROS_DE_AUDIO_OCUPADO = new Set(['audio-busy', 'audio-hardware']);
const ERROS_DE_INTERRUPCAO = new Set(['canceled', 'interrupted']);

export function classificarVoz(entrada: EntradaDaVoz): CausaDaVoz {
  const codigo = (entrada.codigo || '').trim().toLowerCase();
  if (codigo === 'sem-suporte') return 'sem-suporte';
  if (codigo === 'android-tts-timeout') return 'nao-iniciou';
  if (codigo === 'nao-iniciou') return entrada.vozes > 0 ? 'nao-iniciou' : 'sem-vozes';
  if (ERROS_SEM_MOTOR.has(codigo)) return 'sem-motor';
  if (codigo === 'not-allowed') return 'sem-permissao';
  if (ERROS_DE_AUDIO_OCUPADO.has(codigo)) return 'ocupado';
  if (codigo === 'network') return 'rede';
  return 'erro';
}

const PASSOS_DO_MOTOR = [
  'Ajustes → Acessibilidade → Texto para voz: confira se há um mecanismo (Google ou Samsung) instalado e selecionado.',
  'Se não houver, instale pelo Google Play o “Speech Recognition & Synthesis” (Google) e toque em Testar a voz.',
];

function textoDaCausa(causa: CausaDaVoz, entrada: EntradaDaVoz): { titulo: string; texto: string; passos: string[] } {
  const vozes = Math.max(0, Math.floor(Number(entrada.vozes) || 0));
  switch (causa) {
    case 'sem-suporte':
      return {
        titulo: 'Este navegador não tem voz',
        texto: 'O JARVIS usa a voz do próprio navegador, e este não tem nenhuma.',
        passos: ['Abra o JARVIS no Chrome ou no Edge.'],
      };
    case 'sem-vozes':
      return {
        titulo: 'O aparelho não tem voz para o navegador',
        texto: 'O Chrome não encontrou nenhuma voz instalada no aparelho — sem voz, o JARVIS não tem como falar.',
        passos: PASSOS_DO_MOTOR,
      };
    case 'nao-iniciou':
      if (entrada.codigo === 'android-tts-timeout') {
        return {
          titulo: 'A voz não saiu',
          texto: `O Android não confirmou o início da fala em ${Math.round(PRAZO_DE_INICIO_MS / 1000)} segundos.`,
          passos: [
            'Aumente o volume de mídia do celular: botão de volume → ⋮ → Multimídia.',
            'Em Ajustes → Acessibilidade → Texto para voz, confira se há um mecanismo instalado e selecione Português.',
            'Toque em Testar a voz.',
          ],
        };
      }
      return {
        titulo: 'A voz não saiu',
        texto: `O navegador tem ${vozes} ${vozes === 1 ? 'voz' : 'vozes'}, mas a fala não começou em ${Math.round(PRAZO_DE_INICIO_MS / 1000)} segundos.`,
        passos: [
          'Aumente o volume de mídia do celular: botão de volume → ⋮ → Multimídia.',
          'Se o espelho estiver aberto com o som no PC, o celular fica mudo: deixe o som no celular.',
          'Toque em Testar a voz.',
        ],
      };
    case 'sem-motor':
      return {
        titulo: 'O aparelho não tem voz para este idioma',
        texto: 'O mecanismo de voz não encontrou uma voz disponível para o português neste aparelho.',
        passos: PASSOS_DO_MOTOR,
      };
    case 'sem-permissao':
      return {
        titulo: 'O navegador bloqueou a fala',
        texto: 'A fala só começa depois de um toque na página, e o navegador não recebeu nenhum.',
        passos: ['Toque em Testar a voz.'],
      };
    case 'ocupado':
      return {
        titulo: 'O áudio está ocupado',
        texto: 'O navegador não conseguiu tocar a voz porque o áudio do aparelho está em uso.',
        passos: ['Feche outros apps de áudio e toque em Testar a voz.'],
      };
    case 'rede':
      return {
        titulo: 'A voz precisa de internet',
        texto: 'A voz escolhida precisa de rede e a conexão falhou.',
        passos: ['Confira o Wi-Fi ou o 4G e toque em Testar a voz.'],
      };
    default:
      return {
        titulo: 'A voz falhou',
        texto: `A saída de voz foi encerrada com o código “${(entrada.codigo || '').trim()}”.`,
        passos: ['Toque em Testar a voz.'],
      };
  }
}

export function relatorioDaVoz(entrada: EntradaDaVoz): RelatorioDaVoz {
  const causa = classificarVoz(entrada);
  const { titulo, texto, passos } = textoDaCausa(causa, entrada);
  return {
    causa,
    codigo: (entrada.codigo || '').trim(),
    titulo: limparMarcacao(titulo),
    texto: limparMarcacao(texto),
    passos: passos.map(limparMarcacao),
  };
}

/**
 * As causas em que ler o áudio do aparelho ajuda: o volume de mídia é por onde
 * a fala sai, e o modo silencioso costuma zerar a mídia junto.
 */
export const CAUSAS_DE_VOZ_QUE_MERECEM_LEITURA: ReadonlySet<CausaDaVoz> = new Set<CausaDaVoz>([
  'sem-vozes',
  'nao-iniciou',
  'sem-motor',
  'ocupado',
  'rede',
  'erro',
]);

export function mereceLeituraDoAparelho(causa: CausaDaVoz): boolean {
  return CAUSAS_DE_VOZ_QUE_MERECEM_LEITURA.has(causa);
}

/**
 * O mínimo do `SpeechSynthesisUtterance` que `falarCom` usa.
 *
 * Os eventos do navegador trazem `SpeechSynthesisEvent` e
 * `SpeechSynthesisErrorEvent`. `never` é o que aceita os dois sem `any`: o
 * parâmetro é ignorado por quem atribui, e `falarCom` lê o `error` do evento
 * de erro por um cast.
 */
export interface UtteranceLike {
  lang: string;
  rate: number;
  pitch: number;
  voice: unknown;
  onstart: ((event: never) => void) | null;
  onend: ((event: never) => void) | null;
  onerror: ((event: never) => void) | null;
}

/** O mínimo do `speechSynthesis` que `falarCom` usa. */
export interface SintetizadorLike {
  speak(utterance: UtteranceLike): void;
  cancel(): void;
  getVoices(): ArrayLike<{ lang: string }>;
}

export interface RelogioLike {
  agendar: (fn: () => void, ms: number) => number;
  cancelar: (id: number) => void;
}

export interface OpcoesDaFala {
  taxa?: number;
  tom?: number;
  idioma?: string;
  /** Devolve `false` quando uma fala mais nova começou: esta sai do caminho. */
  ativo?: () => boolean;
  aoEstado?: (falando: boolean) => void;
  relogio?: RelogioLike;
  pausaAposCancelarMs?: number;
  prazoDeInicioMs?: number;
}

export interface ResultadoDaFala {
  /** `false` quando uma fala mais nova tomou o lugar desta. */
  terminou: boolean;
  /** `''` quando tudo foi falado; senão `nao-iniciou` ou o `error` do navegador. */
  falha: string;
  /** Quantas vozes o navegador tinha quando a fala começou. */
  vozes: number;
  /** Quantos pedaços foram falados por inteiro. */
  pedacos: number;
}

const relogioPadrao: RelogioLike = {
  agendar: (fn, ms) => setTimeout(fn, ms) as unknown as number,
  cancelar: (id) => clearTimeout(id),
};

export function vozDoIdioma(vozes: ArrayLike<{ lang: string }>, idioma: string): { lang: string } | undefined {
  const prefixo = idioma.toLowerCase().slice(0, 2);
  for (let indice = 0; indice < vozes.length; indice += 1) {
    const voz = vozes[indice];
    if (String(voz?.lang || '').toLowerCase().startsWith(prefixo)) return voz;
  }
  return undefined;
}

/**
 * Fala o texto em pedaços curtos, em ordem, e resolve quando termina — ou
 * quando descobre que a voz não saiu.
 *
 * O que a 0.103.0 já fazia e continua: cada pedaço tem um prazo de segurança
 * (o Chrome engole o `onend` de vez em quando) e `cancel()` antes de começar.
 * O que muda:
 *
 * - sem `onstart` em `prazoDeInicioMs`, a fala é dada como falha — antes o
 *   JARVIS ficava "falando" para sempre, mudo;
 * - a fala só começa depois de `pausaAposCancelarMs`: no Android, `speak()`
 *   logo depois de `cancel()` costuma ser engolido;
 * - `canceled`/`interrupted` é o próprio JARVIS parando, não uma falha.
 */
export function falarCom(
  sintetizador: SintetizadorLike,
  criar: (texto: string) => UtteranceLike,
  texto: string,
  opcoes: OpcoesDaFala = {},
): Promise<ResultadoDaFala> {
  const pedacos = dividirParaFalar(texto);
  const vozes = sintetizador.getVoices().length;
  if (!pedacos.length) return Promise.resolve({ terminou: true, falha: '', vozes, pedacos: 0 });

  const relogio = opcoes.relogio ?? relogioPadrao;
  const ativo = opcoes.ativo ?? (() => true);
  const idioma = opcoes.idioma ?? 'pt-BR';
  const prazoDeInicio = opcoes.prazoDeInicioMs ?? PRAZO_DE_INICIO_MS;
  const pausa = opcoes.pausaAposCancelarMs ?? PAUSA_APOS_CANCELAR_MS;

  return new Promise<ResultadoDaFala>((resolve) => {
    let indice = 0;
    let encerrado = false;
    let prazoDeInicioId = 0;
    let prazoDoPedacoId = 0;

    const concluir = (terminou: boolean, falha: string) => {
      if (encerrado) return;
      encerrado = true;
      relogio.cancelar(prazoDeInicioId);
      relogio.cancelar(prazoDoPedacoId);
      opcoes.aoEstado?.(false);
      resolve({ terminou, falha, vozes, pedacos: indice });
    };

    const proximo = () => {
      if (!ativo()) {
        concluir(false, '');
        return;
      }
      if (indice >= pedacos.length) {
        concluir(true, '');
        return;
      }
      const pedaco = pedacos[indice];
      const utterance = criar(pedaco);
      utterance.lang = idioma;
      utterance.rate = opcoes.taxa ?? 1;
      utterance.pitch = Math.max(0.5, Math.min(2, opcoes.tom ?? 1));
      const voz = vozDoIdioma(sintetizador.getVoices(), idioma);
      if (voz) utterance.voice = voz;

      let avancou = false;
      // O `cancel()` que este pedaço pediu não é uma falha: o `onerror` com
      // `canceled`/`interrupted` que ele dispara é deste pedaço, não do dono.
      let canceladoPorNos = false;
      const cancelar = () => {
        canceladoPorNos = true;
        sintetizador.cancel();
      };
      const avancar = (falha: string) => {
        if (avancou || encerrado) return;
        avancou = true;
        relogio.cancelar(prazoDeInicioId);
        relogio.cancelar(prazoDoPedacoId);
        if (falha) {
          // Uma fala que começou atrasada não pode tocar depois do relatório:
          // só cancela se esta fala ainda for a dona do sintetizador.
          if (ativo()) cancelar();
          concluir(false, falha);
          return;
        }
        indice += 1;
        proximo();
      };

      utterance.onstart = () => {
        relogio.cancelar(prazoDeInicioId);
      };
      utterance.onend = () => avancar('');
      utterance.onerror = (event) => {
        if (avancou || encerrado) return;
        const erro = event as unknown as { error?: string } | undefined;
        const codigo = String(erro?.error || 'erro').toLowerCase();
        if (ERROS_DE_INTERRUPCAO.has(codigo)) {
          // Parada que não foi pedida por este pedaço (outro dono do áudio, o
          // sistema): a fala para, sem virar relatório de falha.
          if (!canceladoPorNos) concluir(false, '');
          return;
        }
        avancar(codigo);
      };

      opcoes.aoEstado?.(true);
      sintetizador.speak(utterance);
      prazoDeInicioId = relogio.agendar(() => {
        if (encerrado) return;
        avancar('nao-iniciou');
      }, prazoDeInicio);
      prazoDoPedacoId = relogio.agendar(() => {
        // O prazo da falha e o do pedaço podem vencer no mesmo instante.
        if (encerrado) return;
        if (!ativo()) {
          concluir(false, '');
          return;
        }
        // Começou e não terminou no prazo: o Chrome engoliu o `onend`.
        cancelar();
        avancar('');
      }, Math.max(4000, pedaco.length * 160));
    };

    sintetizador.cancel();
    opcoes.aoEstado?.(true);
    if (pausa > 0) relogio.agendar(proximo, pausa);
    else proximo();
  });
}
