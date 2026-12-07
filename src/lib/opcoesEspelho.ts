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
