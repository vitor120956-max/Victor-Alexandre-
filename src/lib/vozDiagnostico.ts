/**
 * 0.103.1 — o que aconteceu quando o microfone falhou.
 *
 * O reconhecedor de voz do navegador encerra a sessão e o botão volta para
 * "Como posso ajudar?" sem dizer nada. O dono vê o JARVIS mudo e conclui que
 * "o áudio do celular não funciona" — e não há como saber se foi ele em
 * silêncio, o microfone mudo, outro app com o microfone, a permissão ou o
 * serviço de voz sem rede.
 *
 * Este módulo transforma o que o navegador disse (`codigo`), o que a página é
 * (`seguro`, `suportado`) e a medição do microfone (`medicao`) em uma causa e
 * em um texto que o dono entende. É só decisão: não toca em microfone, não
 * fala com o servidor — por isso os testes cobrem a tabela inteira.
 */
import type { MedicaoDoMicrofone } from './medirMicrofone';

export type CausaDaFalha =
  | 'sem-suporte'
  | 'inseguro'
  | 'sem-permissao'
  | 'servico-negado'
  | 'microfone-ocupado'
  | 'sem-microfone'
  | 'sem-audio'
  | 'analise-indisponivel'
  | 'mudo'
  | 'baixo'
  | 'sem-rede'
  | 'nao-ouvi'
  | 'sem-resposta'
  | 'desconhecida';

export type FaixaDeNivel = 'mudo' | 'baixo' | 'normal';

/** Abaixo deste pico (0 a 1) nada chegou ao microfone além de ruído de fundo. */
export const LIMIAR_MUDO = 0.02;
/** Abaixo deste pico o som chegou, mas fraco demais para o reconhecedor. */
export const LIMIAR_BAIXO = 0.08;

export interface EntradaDaFalha {
  /**
   * O que o reconhecedor disse: `no-speech`, `audio-capture`, `network`,
   * `not-allowed`…; `fim` quando a sessão acabou sem erro; `sem-resposta`
   * quando ele não devolveu nenhum evento.
   */
  codigo: string;
  /** `window.isSecureContext` — sem contexto seguro o navegador não dá microfone. */
  seguro: boolean;
  /** O navegador tem `SpeechRecognition`/`webkitSpeechRecognition`. */
  suportado: boolean;
  medicao?: MedicaoDoMicrofone | null;
  /**
   * Pré-check `getUserMedia({audio})` feito antes de iniciar o
   * `SpeechRecognition`: `true` quando o microfone abriu, `false` quando foi
   * negado, `undefined` quando não foi testado. Separa "o microfone foi
   * negado" de "o serviço de reconhecimento de voz foi negado" — o último
   * acontece com a permissão do microfone já permitida.
   */
  microfoneAcessivel?: boolean;
  /**
   * 0.105.104 — aparelho do teste: `true` = celular, `false` = PC. Sem ele,
   * o texto decide pelo userAgent; sem UA legível, vale o comportamento
   * antigo (celular). Caso real: pico 2% no PC com o microfone real aberto
   * e o relatório mandando mexer no "painel rápido do celular" — o ramo
   * genérico de `mudo` assumia celular sempre (a .86 corrigiu só o loopback).
   */
  noCelular?: boolean;
}

export interface RelatorioDaFalha {
  causa: CausaDaFalha;
  codigo: string;
  titulo: string;
  texto: string;
  passos: string[];
  /** `true` quando o microfone foi aberto e medido. */
  medido: boolean;
  nivel: number;
  pico: number;
  /** Dispositivo que o navegador abriu na medição, quando ele o nomeou. */
  dispositivo?: string;
  /** O que o JARVIS leu do aparelho pelo `adb` (só leitura), quando houver. */
  aparelho?: AparelhoLido;
}

/** O que o servidor leu do aparelho: a conclusão e as linhas da prova. */
export interface AparelhoLido {
  resumo: string;
  passos: string[];
  /** As linhas do `dumpsys audio` que a leitura usou. */
  linhas: string[];
}

/**
 * 0.103.2 — o cartão e o aviso são texto puro: a marcação de ênfase do chat
 * (`**`, `*`, crase) apareceria como asterisco na tela.
 */
export function limparMarcacao(texto: string): string {
  return texto.replace(/\*\*|`|\*/g, '');
}

/** O que o navegador disse, em português — para o dono ler no print. */
export function motivoDoNavegador(codigo: string): string {
  const limpo = (codigo || '').trim().toLowerCase();
  switch (limpo) {
    case 'no-speech':
      return 'não ouviu fala';
    case '':
    case 'fim':
      return 'a sessão terminou sem aviso';
    case 'sem-resposta':
      return 'não devolveu nenhum evento';
    case 'sem-suporte':
      return 'não tem reconhecedor de voz';
    case 'audio-capture':
      return 'o sistema não entregou áudio';
    case 'network':
      return 'sem rede';
    case 'not-allowed':
    case 'service-not-allowed':
    case 'microfone-negado-precheck':
      return 'permissão negada';
    default:
      return limpo;
  }
}

/** Junta passos sem repetir o que já está na lista (ignorando marcação e caixa). */
export function juntarPassos(base: string[], novos: string[]): string[] {
  const chave = (texto: string) => limparMarcacao(texto).replace(/\s+/g, ' ').trim().toLowerCase();
  const vistos = new Set(base.map(chave));
  const saida = [...base];
  for (const passo of novos) {
    const limpo = limparMarcacao(passo).trim();
    if (!limpo || vistos.has(chave(limpo))) continue;
    vistos.add(chave(limpo));
    saida.push(limpo);
  }
  return saida;
}

export function classificarNivel(pico: number): FaixaDeNivel {
  // `NaN` e negativo também são "mudo": não há sinal.
  if (!(pico >= LIMIAR_MUDO)) return 'mudo';
  if (pico < LIMIAR_BAIXO) return 'baixo';
  return 'normal';
}

/**
 * 0.105.86 — entradas de loopback/mixagem não são microfone.
 *
 * No PC do dono, o navegador abriu "Padrão - Áudio CD (VIA HD Audio)" como
 * entrada: é a gravação do que **sai** da placa de som. Ela fica em silêncio
 * com a placa parada (pico 0% na medição e no teste de chamada), o bip de
 * saída funciona, e o relatório antigo só falava de celular ("painel rápido",
 * WhatsApp, USB-C) — caminho errado para quem está no Windows. Reconhecer o
 * nome troca o texto para o ajuste certo: escolher o mic real como entrada
 * padrão. Lista conservadora: só nomes conhecidos de loopback/mixagem.
 */
const PADROES_DE_LOOPBACK: readonly string[] = [
  'audio cd',
  'cd audio',
  'stereo mix',
  'mixagem',
  'o que voce ouve',
  'what u hear',
  'loopback',
];

export function ehEntradaDeLoopback(nome?: string | null): boolean {
  if (!nome) return false;
  const normalizado = nome
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
  return PADROES_DE_LOOPBACK.some((padrao) => normalizado.includes(padrao));
}

/** 0.105.104 — sinais de navegador móvel no user-agent. */
const TOKENS_DE_CELULAR = /android|iphone|ipad|ipod|mobile|windows phone/i;

/**
 * 0.105.104 — o teste rodou em celular? UA vazio/desconhecido mantém o
 * comportamento antigo (`true`): quem chamava sem dizer a plataforma segue
 * recebendo o texto de celular de antes.
 */
export function pareceCelular(userAgent?: string | null): boolean {
  const ua = (userAgent ?? '').trim();
  if (!ua) return true;
  return TOKENS_DE_CELULAR.test(ua);
}

function noCelularDa(entrada: EntradaDaFalha): boolean {
  if (typeof entrada.noCelular === 'boolean') return entrada.noCelular;
  const ua = typeof navigator === 'undefined' ? undefined : navigator.userAgent;
  return pareceCelular(ua);
}

const ERROS_DE_PERMISSAO = new Set(['notallowederror', 'securityerror']);
const ERROS_SEM_MICROFONE = new Set(['notfounderror', 'overconstrainederror']);
const ERROS_DE_MICROFONE_OCUPADO = new Set(['notreadableerror', 'aborterror', 'trackstarterror']);
const ERROS_DE_ANALISE_DE_AUDIO = new Set(['semaudio', 'audiocontextsuspenso']);

export function classificarFalha(entrada: EntradaDaFalha): CausaDaFalha {
  if (!entrada.suportado) return 'sem-suporte';
  const codigo = (entrada.codigo || '').trim().toLowerCase();
  const seguro = entrada.seguro !== false;

  if (codigo === 'not-allowed' || codigo === 'service-not-allowed') {
    // O pré-check `getUserMedia` passou: o microfone está permitido, e o que
    // nega é o serviço de reconhecimento de voz do navegador.
    if (entrada.microfoneAcessivel === true) return 'servico-negado';
    return seguro ? 'sem-permissao' : 'inseguro';
  }

  // Pré-check `getUserMedia` negado antes de iniciar o reconhecimento: o
  // problema é a permissão do microfone em si (não o serviço).
  if (codigo === 'microfone-negado-precheck') {
    return seguro ? 'sem-permissao' : 'inseguro';
  }

  const medicao = entrada.medicao ?? null;
  if (medicao && !medicao.feita) {
    const erro = (medicao.erro || '').trim().toLowerCase();
    if (ERROS_DE_PERMISSAO.has(erro)) return seguro ? 'sem-permissao' : 'inseguro';
    if (ERROS_SEM_MICROFONE.has(erro)) return 'sem-microfone';
    if (ERROS_DE_MICROFONE_OCUPADO.has(erro)) return 'microfone-ocupado';
    if (ERROS_DE_ANALISE_DE_AUDIO.has(erro)) return 'analise-indisponivel';
    if (erro === 'semmidia') return seguro ? 'sem-microfone' : 'inseguro';
  }

  if (medicao?.feita) {
    // O microfone abriu: o que ele entregou manda no diagnóstico.
    const faixa = classificarNivel(medicao.pico);
    if (faixa === 'mudo') return 'mudo';
    if (faixa === 'baixo') return 'baixo';
    if (codigo === 'sem-resposta') return 'sem-resposta';
    if (codigo === 'network') return 'sem-rede';
    return 'nao-ouvi';
  }

  if (codigo === 'audio-capture') return 'sem-audio';
  if (codigo === 'network') return 'sem-rede';
  if (codigo === 'sem-resposta') return 'sem-resposta';
  if (codigo === 'no-speech' || codigo === 'fim' || codigo === '') return 'nao-ouvi';
  return 'desconhecida';
}

function percentual(valor: number): string {
  const numero = Math.max(0, Math.min(100, Math.round((Number(valor) || 0) * 100)));
  return `${numero}%`;
}

interface Texto {
  titulo: string;
  texto: string;
  passos: string[];
}

function textoDaCausa(causa: CausaDaFalha, entrada: EntradaDaFalha, medicao: MedicaoDoMicrofone | null): Texto {
  const pico = medicao?.feita ? percentual(medicao.pico) : '';
  switch (causa) {
    case 'sem-suporte':
      return {
        titulo: 'Este navegador não tem reconhecimento de voz',
        texto: 'O JARVIS usa o reconhecedor de voz do próprio navegador, e este não tem.',
        passos: ['Abra o JARVIS no Chrome ou no Edge.'],
      };
    case 'inseguro':
      return {
        titulo: 'O microfone não existe neste endereço',
        texto: 'Esta página está em `http://` numa rede, e o navegador não entrega o microfone ali. Não é permissão.',
        passos: ['Abra o JARVIS pelo endereço `http://localhost:8000` do túnel (Máquina → “Abrir no celular (com voz)”).'],
      };
    case 'sem-permissao':
      return {
        titulo: 'O navegador bloqueou o microfone',
        texto: 'O microfone existe, mas a permissão está negada.',
        passos: [
          'Toque no ícone de informação ou no cadeado da barra de endereço → Microfone → Permitir.',
          'No Android: Ajustes → Aplicativos → Chrome → Permissões → Microfone → Permitir.',
        ],
      };
    case 'servico-negado':
      return {
        titulo: 'O microfone abriu, mas o serviço de reconhecimento foi bloqueado',
        texto: 'O teste do microfone passou (o navegador abriu o áudio), e mesmo assim o reconhecedor de voz encerrou com permissão negada. A permissão do microfone não é o problema: o serviço de reconhecimento de voz do navegador é.',
        passos: [
          'Recarregue a página (F5) — o reconhecedor é criado no load, em estado já negado.',
          'Em chrome://settings/content/microphone, remova a entrada e permita de novo o microfone para 127.0.0.1 e para localhost.',
          'Feche e abra o Chrome de novo; se persistir, tente o Edge.',
        ],
      };
    case 'microfone-ocupado':
      return {
        titulo: 'Outro aplicativo está com o microfone',
        texto: 'O sistema não deixou o JARVIS abrir o microfone porque outro app está usando.',
        passos: [
          'Feche o Google Assistant, a Bixby ou qualquer app com o ponto verde de microfone no topo da tela.',
          'Toque de novo.',
        ],
      };
    case 'sem-microfone':
      return {
        titulo: 'O aparelho não entregou microfone',
        texto: 'O navegador procurou um microfone e não achou nenhum.',
        passos: ['Se houver fone ou Bluetooth ligado, desligue e tente de novo.'],
      };
    case 'sem-audio':
      return {
        titulo: 'O sistema do celular não entregou áudio',
        texto: 'O microfone foi aberto, mas o áudio não chegou ao navegador.',
        passos: [
          'Se a ligação funciona e só os apps falham, o áudio está em modo de chamada ou o aparelho acha que há um fone: tire o fone, desligue o Bluetooth e limpe a porta USB-C.',
        ],
      };
    case 'analise-indisponivel':
      return {
        titulo: 'O navegador não conseguiu analisar o áudio',
        texto: 'O analisador de áudio ficou indisponível ou suspenso. Ainda não dá para concluir se o microfone está mudo.',
        passos: ['Toque em “Testar de novo” com a página aberta. Se repetir, recarregue o JARVIS no Chrome.'],
      };
    case 'mudo': {
      // 0.105.86 — abriu uma entrada de loopback ("Áudio CD", "Mixagem"): não
      // é microfone mudo, é o dispositivo errado. O caminho é o do Windows,
      // não o do celular.
      const dispositivoAberto = medicao?.dispositivo;
      if (ehEntradaDeLoopback(dispositivoAberto)) {
        return {
          titulo: 'A entrada aberta não é um microfone',
          texto: `O navegador abriu "${dispositivoAberto}" e ficou em silêncio (pico ${pico}). Áudio CD e Mixagem estéreo gravam o que sai da placa de som, não a sua voz: por isso o bip sai e nada volta.`,
          passos: [
            'No Windows: Configurações → Sistema → Som → Entrada — escolha o microfone de verdade (headset, USB ou da placa), nunca "Áudio CD" nem "Mixagem estéreo".',
            'Fale e veja a barra de volume da entrada mexer. Sem mexer, o Windows também não está ouvindo esse microfone.',
            'Confira no Gravador de Voz do Windows: grave 5 segundos e ouça. Se sair mudo lá, é o dispositivo ou o volume 0 — não o JARVIS.',
            'Depois toque em Testar de novo (ou no microfone de novo) e fale durante a barra.',
          ],
        };
      }
      if (!noCelularDa(entrada)) {
        // 0.105.104 — PC com microfone de verdade aberto e mudo NESTE teste
        // (janela curta de medição): a voz existe — o diagnóstico do
        // servidor já mediu o RMS subindo ao falar. O que falta é o
        // navegador ouvi-la falando durante a barra, com permissão e nível
        // certos; texto de celular aqui mandava o dono para o lugar errado.
        const cabeca = dispositivoAberto
          ? `O navegador abriu "${dispositivoAberto}" e ficou em silêncio (pico ${pico}). `
          : `Durante o teste o microfone ficou em silêncio (pico ${pico}). `;
        return {
          titulo: 'O microfone não entregou som',
          texto: `${cabeca}Se você estava falando durante a barra, o caminho do navegador até este microfone não está passando.`,
          passos: [
            'Fale durante a barra do teste: a medição dura poucos segundos, e silêncio nela não é microfone quebrado.',
            'No Chrome: abra chrome://settings/content/microphone e escolha o Microfone (VIA HD Audio) em vez de “Padrão” — o botão de voz usa o microfone padrão do navegador, que pode não ser o que o Windows inteiro usa.',
            'No Windows: Configurações → Sistema → Som → Entrada — escolha o microfone de verdade, fale vendo a barra mexer; se mal mexe, suba o volume da entrada. Botão direito no Microfone → Definir padrão e Definir como dispositivo de comunicação padrão.',
            'No cadeado da barra de endereço do navegador, confira Microfone = Permitir.',
            'Configurações → Privacidade e segurança → Microfone: deixe “Permitir que apps acessem o microfone” ligado.',
            'Feche outros apps usando o microfone (Discord, gravador de voz) e toque em Testar de novo.',
          ],
        };
      }
      return {
        titulo: 'O microfone não entregou som',
        texto: `Durante o teste o microfone ficou em silêncio (pico ${pico}). Se você estava falando, o microfone de gravação do aparelho está mudo para os apps.`,
        passos: [
          // 0.105.0 — o dono não tem o Gravador de Voz da Samsung, e o botão
          // “Acesso ao microfone” do painel rápido é a causa mais comum de
          // silêncio em todos os apps (o JARVIS lê esse botão pelo `adb`).
          'No painel rápido do celular, confira se “Acesso ao microfone” está ligado. Com ele desligado, todo app recebe silêncio.',
          'Grave um áudio de 5 segundos no WhatsApp e ouça. Se sair mudo, é o aparelho — não o JARVIS.',
          // 0.105.0 — o print do dono: a frase antiga ("a ligação e a câmera
          // usam os dois microfones") não é verdade. A ligação usa outro
          // caminho de áudio; os apps usam o microfone principal.
          'A ligação usa outro caminho de áudio, e por isso continua funcionando. Nos apps, quem grava é o microfone principal, que na maioria dos aparelhos fica embaixo, junto da porta USB-C.',
          'Na dúvida, toque em **Testar de novo** e fale durante a barra.',
        ],
      };
    }
    case 'baixo': {
      // 0.105.104 — no PC, som fraco pede nível de entrada, não o
      // "microfone de baixo do aparelho" do texto de celular.
      if (!noCelularDa(entrada)) {
        return {
          titulo: 'O microfone entregou um som muito baixo',
          texto: `Durante o teste o som chegou fraco (pico ${pico}).`,
          passos: [
            'Fale mais perto do microfone, em volume de conversa.',
            'No Windows: Configurações → Sistema → Som → Entrada — suba o volume do microfone até a barra quase encher quando você fala.',
          ],
        };
      }
      return {
        titulo: 'O microfone entregou um som muito baixo',
        texto: `Durante o teste o som chegou fraco (pico ${pico}).`,
        passos: [
          'Fale mais perto do microfone de baixo do aparelho.',
          'Tire a capa e não cubra o microfone com o dedo.',
        ],
      };
    }
    case 'sem-rede':
      return {
        titulo: 'O reconhecedor de voz ficou sem internet',
        texto: 'O reconhecedor do navegador manda o áudio para os servidores do Google e a conexão falhou.',
        passos: ['Confira o Wi-Fi ou o 4G e toque de novo.'],
      };
    case 'nao-ouvi':
      if (medicao?.feita) {
        return {
          titulo: 'O microfone funcionou, mas não veio texto',
          texto: `O microfone entregou som (pico ${pico}) e mesmo assim o reconhecedor do navegador não devolveu nenhuma palavra.`,
          passos: [
            'Toque de novo e fale uma frase curta.',
            'Se repetir, feche e abra o Chrome de novo: o serviço de voz dele pode ter travado.',
          ],
        };
      }
      return {
        titulo: 'Não ouvi nada',
        texto: 'A escuta terminou sem capturar nenhuma palavra.',
        passos: ['Toque de novo e fale logo em seguida.'],
      };
    case 'sem-resposta':
      return {
        titulo: 'O reconhecedor de voz não respondeu',
        texto: 'O navegador começou a escuta e não devolveu nenhum evento.',
        passos: ['Feche e abra o Chrome de novo.', 'Depois toque de novo e fale logo em seguida.'],
      };
    default:
      return {
        titulo: 'O reconhecimento de voz parou',
        texto: `O navegador encerrou com o código “${entrada.codigo}”.`,
        passos: ['Toque de novo.'],
      };
  }
}

export function relatorioDaFalha(entrada: EntradaDaFalha): RelatorioDaFalha {
  const medicao = entrada.medicao ?? null;
  const causa = classificarFalha(entrada);
  const { titulo, texto, passos } = textoDaCausa(causa, entrada, medicao);
  return {
    causa,
    codigo: (entrada.codigo || '').trim(),
    titulo: limparMarcacao(titulo),
    texto: limparMarcacao(texto),
    passos: passos.map(limparMarcacao),
    medido: Boolean(medicao?.feita),
    nivel: medicao?.feita ? medicao.nivel : 0,
    pico: medicao?.feita ? medicao.pico : 0,
    ...(medicao?.feita && medicao.dispositivo ? { dispositivo: medicao.dispositivo } : {}),
  };
}

/** As causas em que ler o áudio do aparelho pelo `adb` ajuda a decidir. */
export const CAUSAS_QUE_MERECEM_LEITURA_DO_APARELHO: ReadonlySet<CausaDaFalha> = new Set<CausaDaFalha>([
  'mudo',
  'baixo',
  'sem-audio',
  'microfone-ocupado',
  'sem-microfone',
  'nao-ouvi',
  'sem-resposta',
]);

export function mereceLeituraDoAparelho(causa: CausaDaFalha): boolean {
  return CAUSAS_QUE_MERECEM_LEITURA_DO_APARELHO.has(causa);
}

/**
 * 0.105.0 — as causas em que o teste do "modo chamada" ajuda: o microfone
 * abriu e não entregou som (ou quase). É o caso do dono cujo aparelho só tem
 * som em ligação — e o teste do modo chamada é o que separa "o aparelho não
 * tem microfone para app" de "o caminho da chamada funciona".
 *
 * Onde a permissão foi negada, o reconhecedor ficou sem rede ou não há
 * microfone nenhum, o teste não diz nada de novo.
 */
export const CAUSAS_QUE_MERECEM_TESTE_DA_CHAMADA: ReadonlySet<CausaDaFalha> = new Set<CausaDaFalha>([
  'mudo',
  'baixo',
  'sem-audio',
]);

export function mereceTesteDaChamada(causa: CausaDaFalha): boolean {
  return CAUSAS_QUE_MERECEM_TESTE_DA_CHAMADA.has(causa);
}
