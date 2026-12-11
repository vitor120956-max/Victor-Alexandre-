/**
 * 0.101.0 — as opções do espelho: a tela do celular na vertical ou na
 * horizontal, e o teclado para jogar.
 *
 * A página só pode mostrar no menu o que o servidor reconhece. Se o aparelho
 * responder algo fora da lista (rotação que o menu não tem, leitura que falhou),
 * o menu **ignora** em vez de tentar mostrar um valor que não existe — um
 * `<select>` com valor desconhecido fica em branco, e menu em branco é pior que
 * menu no padrão.
 */

export type Orientacao = 'auto' | 'vertical' | 'horizontal';
export type Teclado = 'padrao' | 'jogos';

export const ORIENTACOES: readonly Orientacao[] = ['auto', 'vertical', 'horizontal'];
export const TECLADOS: readonly Teclado[] = ['padrao', 'jogos'];

export interface OpcoesDoEspelho {
  orientacao?: Orientacao;
  teclado?: Teclado;
}

function ehOrientacao(valor: unknown): valor is Orientacao {
  return typeof valor === 'string' && (ORIENTACOES as readonly string[]).includes(valor);
}

function ehTeclado(valor: unknown): valor is Teclado {
  return typeof valor === 'string' && (TECLADOS as readonly string[]).includes(valor);
}

/**
 * Lê `opcoes` da resposta de `celular.status`.
 *
 * Devolve só as chaves reconhecidas. `orientacao` vem do aparelho e pode ser
 * `desconhecida` (o `settings get` devolveu `null`, o adb não respondeu);
 * `teclado` é o que ficou lembrado no servidor.
 */
export function lerOpcoesDoEspelho(dados: unknown): OpcoesDoEspelho {
  if (!dados || typeof dados !== 'object') return {};
  const opcoes = (dados as { opcoes?: unknown }).opcoes;
  if (!opcoes || typeof opcoes !== 'object') return {};
  const bruto = opcoes as { orientacao?: unknown; teclado?: unknown };
  const lido: OpcoesDoEspelho = {};
  if (ehOrientacao(bruto.orientacao)) lido.orientacao = bruto.orientacao;
  if (ehTeclado(bruto.teclado)) lido.teclado = bruto.teclado;
  return lido;
}

/**
 * 0.103.0 — a saúde do espelho, lida da mesma resposta de `celular.status`.
 *
 * O dono relatou que a taxa de quadros caiu e a imagem ficou embaralhada. O
 * JARVIS agora vigia o console do scrcpy e reabre sozinho quando a rede cai
 * ou a imagem quebra; esta leitura é o que aparece na tela para ele ver o que
 * aconteceu sem precisar mandar print de console.
 *
 * Devolve `null` quando não há espelho nem história para contar — a página
 * não mostra um bloco vazio.
 */
export type SaudeDoEspelho =
  | 'ok'
  | 'caido'
  | 'degradado'
  /** 0.103.3 — o scrcpy está vivo, mas a janela não responde. */
  | 'travado'
  /** 0.103.3 — o scrcpy morreu sozinho (o dono não fechou). */
  | 'morreu'
  | 'recuperando'
  | 'desistiu'
  | 'fechado';

export const SAUDES_DO_ESPELHO: readonly SaudeDoEspelho[] = [
  'ok',
  'caido',
  'degradado',
  'travado',
  'morreu',
  'recuperando',
  'desistiu',
  'fechado',
];

export interface EstadoDoEspelho {
  aberto: boolean;
  saude: SaudeDoEspelho;
  titulo: string;
  detalhe: string;
  /** O dono precisa saber: caiu, a imagem quebrou, travou ou o JARVIS desistiu. */
  atencao: boolean;
  /** 0.103.3 — o que o Windows registrou sobre o scrcpy quando ele travou ou morreu. */
  eventos: string[];
}

const TITULOS: Record<SaudeDoEspelho, string> = {
  ok: 'Espelho aberto e estável',
  caido: 'A conexão do espelho caiu',
  degradado: 'A imagem do espelho está com erro',
  travado: 'O espelho travou',
  morreu: 'O espelho fechou sozinho',
  recuperando: 'O JARVIS está reabrindo o espelho',
  desistiu: 'O JARVIS não conseguiu reabrir o espelho',
  fechado: 'Nenhum espelho aberto',
};

function ehSaude(valor: unknown): valor is SaudeDoEspelho {
  return typeof valor === 'string' && (SAUDES_DO_ESPELHO as readonly string[]).includes(valor);
}

function numeros(valor: unknown): number[] {
  return Array.isArray(valor) ? valor.filter((item): item is number => typeof item === 'number') : [];
}

export function lerSaudeDoEspelho(dados: unknown): EstadoDoEspelho | null {
  if (!dados || typeof dados !== 'object') return null;
  const bruto = (dados as { espelho?: unknown }).espelho;
  if (!bruto || typeof bruto !== 'object') return null;
  const espelho = bruto as Record<string, unknown>;
  const aberto = espelho.aberto === true;
  const saude = ehSaude(espelho.saude) ? espelho.saude : aberto ? 'ok' : 'fechado';
  if (!aberto && saude === 'fechado') return null;

  const qps = numeros(espelho.qps);
  const puladosLista = numeros(espelho.pulados);
  const pulados = puladosLista.length ? puladosLista.reduce((soma, item) => soma + item, 0) : 0;
  const reaberturas = typeof espelho.reaberturas === 'number' ? espelho.reaberturas : 0;
  const travamentos = typeof espelho.travamentos === 'number' ? espelho.travamentos : 0;
  const perfil = typeof espelho.perfil === 'string' ? espelho.perfil : '';
  const motivo = typeof espelho.motivo === 'string' ? espelho.motivo : '';
  const eventos = Array.isArray(espelho.eventos)
    ? espelho.eventos.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
    : [];

  const ultimo = qps.length ? qps[qps.length - 1] : null;
  const minimo = qps.length ? Math.min(...qps) : null;
  const medidas = [
    ultimo !== null ? `${ultimo} quadros por segundo${minimo !== null && minimo < ultimo ? ` (mínimo ${minimo})` : ''}` : null,
    pulados ? `${pulados} quadros pulados` : null,
    perfil ? `perfil ${perfil}` : null,
    reaberturas ? `reaberto ${reaberturas}×` : null,
    travamentos ? `travou ${travamentos}×` : null,
  ].filter((item): item is string => Boolean(item));

  return {
    aberto,
    saude,
    titulo: TITULOS[saude],
    // 0.103.3 — o motivo sempre aparece: "reaberto 2×" sozinho não dizia por quê.
    detalhe: [medidas.join(' · '), motivo].filter(Boolean).join(' — '),
    atencao:
      saude === 'caido' || saude === 'degradado' || saude === 'travado' || saude === 'morreu' || saude === 'desistiu',
    eventos,
  };
}
