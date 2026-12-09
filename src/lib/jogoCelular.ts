/**
 * 0.104.0 — o jogo no celular: reconhecer o app da tela e adaptar os controles.
 *
 * O dono pediu: *"faça o jarvis reconhecer o jogo e se adaptar ao meu jogo"*. E
 * escolheu como: **a tecla do PC vira toque no botão do jogo**, e as posições
 * dos botões são aprendidas **do próprio toque dele no aparelho**.
 *
 * Este arquivo é a metade da página: os tipos do que o servidor responde, a
 * leitura desconfiada desse JSON (o servidor pode ser velho ou ter falhado) e
 * as funções puras que a tela usa — a mira do ponto na imagem, a decisão de
 * interceptar uma tecla e o fluxo que manda as teclas ao servidor.
 *
 * O que a página **não** decide: se a tecla é de jogo e qual ponto ela toca.
 * Quem sabe é o servidor (`teclado_do_pc.canonicalizar` e o mapa salvo); a
 * página só manda o `code` que o navegador deu (`KeyJ`, `Digit1`, `ArrowLeft`).
 */
import { ApiError } from './api';

/**
 * 0.105.0 — os dois tipos de tecla.
 *
 * - `botao`: o dedo desce no ponto e solta.
 * - `analogico`: o dedo desce no centro (`fx`, `fy`), desliza até a direção
 *   (`destino`) e fica lá enquanto a tecla estiver apertada.
 */
export type TipoDeTecla = 'botao' | 'analogico';

export interface PontoNaTela {
  fx: number;
  fy: number;
}

export interface TeclaAprendida {
  tecla: string;
  rotulo: string;
  /** Os `KeyboardEvent.code` que o navegador manda para esta tecla. */
  codigos: string[];
  tipo: TipoDeTecla;
  fx: number;
  fy: number;
  /** Só no analógico: até onde o dedo desliza. */
  destino?: PontoNaTela;
}

/** Uma tecla do layout que o JARVIS montou — o que a tela revisa antes de aplicar. */
export interface TeclaProposta extends PontoNaTela {
  tecla: string;
  tipo: TipoDeTecla;
  destino?: PontoNaTela;
  /** `mantida`: a tecla já era desse controle; `sugerida`: o JARVIS escolheu. */
  origem: string;
  /** A tecla que sai quando o dono troca o nome desta. */
  substitui?: string;
}

export interface ControleLido extends PontoNaTela {
  /** O raio do anel, em fração da largura e da altura da tela. */
  raio: number;
  raioFy: number;
  /** `true` quando o anel é grande demais para botão (um segundo analógico). */
  grande: boolean;
}

export interface PropostaDeLayout {
  ok: boolean;
  pacote: string;
  nome: string;
  tela: { largura: number; altura: number } | null;
  analogico: ControleLido | null;
  botoes: ControleLido[];
  teclas: TeclaProposta[];
  resposta: string;
}

export interface JogoSalvo {
  pacote: string;
  nome: string;
  teclas: TeclaAprendida[];
}

export interface TelaDoCelular {
  largura: number;
  altura: number;
  giro: number;
  fonte: string;
}

export interface EstadoDaSessao {
  ligado: boolean;
  serial: string;
  pacoteAtivo: string;
  teclasAtivas: string[];
  abaixadas: string[];
  teclado: 'gancho' | 'pagina' | 'indisponivel';
  tecladoErro: string;
  erro: string;
  tela: TelaDoCelular | null;
  desde: string;
}

export interface RelatorioDoJogo {
  ok: boolean;
  erro: string;
  serial: string;
  pacote: string;
  atividade: string;
  doSistema: boolean;
  reconhecido: boolean;
  nome: string;
  teclas: TeclaAprendida[];
  jogos: JogoSalvo[];
  tela: TelaDoCelular | null;
  sessao: EstadoDaSessao;
}

export interface PontoAprendido extends PontoNaTela {
  pacote: string;
  x: number;
  y: number;
  tela: TelaDoCelular | null;
  /** Onde o dedo encostou (o centro, no analógico). */
  inicio: PontoNaTela;
  /** O caminho do dedo até o ponto. */
  arrasto: { dx: number; dy: number; distancia: number };
  /** O que o JARVIS acha que é: um arrasto longo é o analógico. */
  sugestao: TipoDeTecla;
}

export interface Retangulo {
  left: number;
  top: number;
  width: number;
  height: number;
}

// ── leitura desconfiada do que o servidor responde ───────────────────────────
function texto(valor: unknown): string {
  return typeof valor === 'string' ? valor : '';
}

function numero(valor: unknown): number {
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : 0;
}

function fracao(valor: unknown): number {
  return Math.min(1, Math.max(0, numero(valor)));
}

function objeto(valor: unknown): Record<string, unknown> {
  return valor && typeof valor === 'object' && !Array.isArray(valor) ? (valor as Record<string, unknown>) : {};
}

function lista(valor: unknown): unknown[] {
  return Array.isArray(valor) ? valor : [];
}

function lerTela(valor: unknown): TelaDoCelular | null {
  if (!valor || typeof valor !== 'object') return null;
  const bruto = objeto(valor);
  const largura = numero(bruto.largura);
  const altura = numero(bruto.altura);
  if (largura <= 0 || altura <= 0) return null;
  return { largura, altura, giro: numero(bruto.giro), fonte: texto(bruto.fonte) };
}

function lerPonto(valor: unknown): PontoNaTela | undefined {
  const bruto = objeto(valor);
  if (typeof bruto.fx !== 'number' || typeof bruto.fy !== 'number') return undefined;
  return { fx: fracao(bruto.fx), fy: fracao(bruto.fy) };
}

function lerTipo(valor: unknown): TipoDeTecla {
  return valor === 'analogico' ? 'analogico' : 'botao';
}

function lerTeclas(valor: unknown): TeclaAprendida[] {
  return lista(valor)
    .map((item) => objeto(item))
    .filter((item) => texto(item.tecla).length > 0)
    .map((item) => {
      const destino = lerPonto(item.destino);
      const base = {
        tecla: texto(item.tecla),
        rotulo: texto(item.rotulo) || texto(item.tecla),
        codigos: lista(item.codigos).filter((codigo): codigo is string => typeof codigo === 'string' && codigo.length > 0),
        fx: fracao(item.fx),
        fy: fracao(item.fy),
      };
      // Um analógico sem direção não sabe para onde ir: vira botão.
      return lerTipo(item.tipo) === 'analogico' && destino
        ? { ...base, tipo: 'analogico' as const, destino }
        : { ...base, tipo: 'botao' as const };
    });
}

function lerJogos(valor: unknown): JogoSalvo[] {
  return lista(valor)
    .map((item) => objeto(item))
    .filter((item) => texto(item.pacote).length > 0)
    .map((item) => ({
      pacote: texto(item.pacote),
      nome: texto(item.nome) || texto(item.pacote),
      teclas: lerTeclas(item.teclas),
    }));
}

export function lerSessao(valor: unknown): EstadoDaSessao {
  const bruto = objeto(valor);
  const teclado = texto(bruto.teclado);
  return {
    ligado: bruto.ligado === true,
    serial: texto(bruto.serial),
    pacoteAtivo: texto(bruto.pacote_ativo),
    teclasAtivas: lista(bruto.teclas_ativas).filter((item): item is string => typeof item === 'string'),
    abaixadas: lista(bruto.abaixadas).filter((item): item is string => typeof item === 'string'),
    teclado: teclado === 'gancho' || teclado === 'pagina' ? teclado : 'indisponivel',
    tecladoErro: texto(bruto.teclado_erro),
    erro: texto(bruto.erro),
    tela: lerTela(bruto.tela),
    desde: texto(bruto.desde),
  };
}

export function lerRelatorio(valor: unknown): RelatorioDoJogo {
  const bruto = objeto(valor);
  return {
    ok: bruto.ok === true,
    erro: texto(bruto.erro),
    serial: texto(bruto.serial),
    pacote: texto(bruto.pacote),
    atividade: texto(bruto.atividade),
    doSistema: texto(bruto.do_sistema).length > 0,
    reconhecido: bruto.reconhecido === true,
    nome: texto(bruto.nome),
    teclas: lerTeclas(bruto.teclas),
    jogos: lerJogos(bruto.jogos),
    tela: lerTela(bruto.tela),
    sessao: lerSessao(bruto.sessao),
  };
}

// ── as funções puras da tela ────────────────────────────────────────────────
/**
 * O ponto de um clique na imagem da tela do celular, em fração (0 a 1).
 *
 * A imagem está na rotação de agora — o mesmo espaço em que o toque é
 * injetado. Por isso a fração da imagem é a fração da tela.
 */
export function pontoDoClique(clientX: number, clientY: number, retangulo: Retangulo): { fx: number; fy: number } {
  if (retangulo.width <= 0 || retangulo.height <= 0) return { fx: 0.5, fy: 0.5 };
  const limitar = (valor: number) => Math.min(1, Math.max(0, valor));
  return {
    fx: Math.round(limitar((clientX - retangulo.left) / retangulo.width) * 10000) / 10000,
    fy: Math.round(limitar((clientY - retangulo.top) / retangulo.height) * 10000) / 10000,
  };
}

export interface EventoDeTecla {
  code: string;
  repeat: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
}

/**
 * Esta tecla é do jogo e deve virar toque?
 *
 * Repetição do teclado, `Ctrl`, `Alt` e `Meta` ficam de fora: atalho do
 * navegador e do sistema continua funcionando, e tecla presa não vira uma
 * chuva de toques.
 */
export function deveInterceptar(evento: EventoDeTecla, teclas: TeclaAprendida[]): boolean {
  if (evento.repeat || evento.ctrlKey || evento.altKey || evento.metaKey) return false;
  return teclas.some((tecla) => tecla.codigos.includes(evento.code));
}

/**
 * Para onde uma tecla empurra o analógico, por nome — o padrão quando o dono
 * transforma um botão em analógico. `W` e `UP` vão para cima; o resto sobe.
 */
export function direcaoDaTecla(tecla: string): { dx: number; dy: number } {
  const nome = (tecla || '').trim().toUpperCase();
  if (nome === 'W' || nome === 'UP' || nome === 'ARROWUP') return { dx: 0, dy: -1 };
  if (nome === 'S' || nome === 'DOWN' || nome === 'ARROWDOWN') return { dx: 0, dy: 1 };
  if (nome === 'A' || nome === 'LEFT' || nome === 'ARROWLEFT') return { dx: -1, dy: 0 };
  if (nome === 'D' || nome === 'RIGHT' || nome === 'ARROWRIGHT') return { dx: 1, dy: 0 };
  return { dx: 0, dy: -1 };
}

/** O ponto de destino de um analógico a partir do centro e da tecla. */
export function destinoPadrao(tecla: string, fx: number, fy: number, alcance = 0.08): PontoNaTela {
  const { dx, dy } = direcaoDaTecla(tecla);
  const limitar = (valor: number) => Math.round(Math.min(1, Math.max(0, valor)) * 10000) / 10000;
  return { fx: limitar(fx + dx * alcance), fy: limitar(fy + dy * alcance) };
}

/**
 * O nome canônico de uma tecla, para a tela saber que `KeyJ` e `J` (ou
 * `Numpad1` e `NUMPAD_1`) são a mesma tecla. Quem manda no nome é o servidor;
 * isto é só para o recado ficar certo.
 */
export function nomeDaTecla(texto: string): string {
  const limpo = (texto || '').trim().toUpperCase();
  const letra = /^KEY([A-Z])$/.exec(limpo);
  if (letra) return letra[1];
  const digito = /^DIGIT(\d)$/.exec(limpo);
  if (digito) return digito[1];
  const numerico = /^NUMPAD_?(\d)$/.exec(limpo);
  if (numerico) return `NUMPAD_${numerico[1]}`;
  const seta = /^ARROW(LEFT|RIGHT|UP|DOWN)$/.exec(limpo);
  if (seta) return seta[1];
  return limpo;
}

/**
 * O que falta para o rascunho poder ser gravado — `''` quando está tudo certo.
 *
 * É a mesma conta que o servidor faz; aqui é só para o dono ver o motivo na
 * hora, sem um pedido que volta com erro.
 */
export function validarRascunho(itens: TeclaProposta[]): string {
  if (itens.length === 0) return 'Não há nenhuma tecla para salvar.';
  if (itens.length > 40) return 'São teclas demais para um jogo (o teto é 40).';
  const vistas = new Set<string>();
  for (const item of itens) {
    const tecla = nomeDaTecla(item.tecla);
    if (!tecla) return 'Falta escolher a tecla de um dos controles.';
    if (vistas.has(tecla)) return `A tecla ${tecla} está em dois controles.`;
    vistas.add(tecla);
    if (item.tipo === 'analogico') {
      const longe = item.destino
        && Math.hypot(item.destino.fx - item.fx, item.destino.fy - item.fy) >= 0.01;
      if (!longe) {
        return `O analógico ${tecla} precisa de uma direção: marque “direção” e clique na imagem.`;
      }
    }
  }
  return '';
}

/** A tecla aprendida que este `code` aciona — ou `null`. */
export function teclaDoCode(code: string, teclas: TeclaAprendida[]): TeclaAprendida | null {
  return teclas.find((tecla) => tecla.codigos.includes(code)) ?? null;
}

/**
 * O dono está digitando num campo? Aí a tecla é dele, não do jogo.
 *
 * Olha a forma do alvo (`tagName`, `isContentEditable`) em vez de
 * `instanceof HTMLElement`: o mesmo código roda no navegador e nos testes, que
 * não têm DOM.
 */
export function ehCampoDeTexto(alvo: EventTarget | null): boolean {
  if (!alvo || typeof alvo !== 'object') return false;
  const elemento = alvo as { tagName?: unknown; isContentEditable?: unknown };
  const tag = typeof elemento.tagName === 'string' ? elemento.tagName.toUpperCase() : '';
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || elemento.isContentEditable === true;
}

export type AcaoDaTecla = 'apertar' | 'soltar' | 'tocar' | 'foco';

/** Uma linha do fluxo de teclas: JSON e a quebra que o servidor espera. */
export function linhaDoEvento(acao: AcaoDaTecla, tecla = '', pacote = ''): string {
  return `${JSON.stringify({ acao, tecla, pacote })}\n`;
}

// ── o fluxo de teclas: uma requisição longa enquanto a página está em foco ──
/**
 * Por que não um POST por tecla: o servidor limita 40 POST por minuto por IP,
 * e um jogo de luta passa disso na primeira troca de golpes. A página abre
 * **uma** requisição quando ganha foco e escreve uma linha por tecla; quando
 * perde o foco, fecha — e o teclado volta a ser do dono.
 *
 * O corpo é um `ReadableStream` (`duplex: 'half'`), que o Chrome 105+ e o
 * Firefox 117+ mandam aos poucos. Onde o navegador não aceita, `abrir()`
 * devolve `false` e a tela diz que ali só o gancho do Windows funciona.
 */
export class FluxoDeTeclas {
  private controlador: AbortController | null = null;
  private fila: ReadableStreamDefaultController<Uint8Array> | null = null;
  private escrever: ((linha: string) => void) | null = null;
  private esperaDoCorte: ReturnType<typeof setTimeout> | null = null;

  get aberto(): boolean {
    return this.controlador !== null;
  }

  abrir(): boolean {
    if (this.controlador) return true;
    if (typeof ReadableStream === 'undefined' || typeof TextEncoder === 'undefined' || typeof fetch === 'undefined') {
      return false;
    }
    const controlador = new AbortController();
    const codificador = new TextEncoder();
    // Cada requisição guarda a sua própria fila: a anterior ainda pode estar
    // acabando (o `fechar` só fecha o corpo e espera a resposta) quando uma
    // nova abre — e a nova não pode ser derrubada pela velha.
    let filaDestePedido: ReadableStreamDefaultController<Uint8Array> | null = null;
    this.fila = null;
    const corpo = new ReadableStream<Uint8Array>({
      start: (controladorDoFluxo) => {
        filaDestePedido = controladorDoFluxo;
        this.fila = controladorDoFluxo;
      },
      cancel: () => {
        if (this.fila === filaDestePedido) this.fila = null;
      },
    });
    this.controlador = controlador;
    this.escrever = (linha: string) => {
      try {
        filaDestePedido?.enqueue(codificador.encode(linha));
      } catch {
        // O fluxo já fechou (a página perdeu o foco): a tecla não tem para onde ir.
      }
    };
    const envio = fetch('/api/celular/jogo/teclas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-ndjson' },
      body: corpo,
      duplex: 'half',
      signal: controlador.signal,
    } as RequestInit);
    const encerrarSeForDele = () => {
      if (this.controlador === controlador) this.encerrar();
    };
    void envio.then(encerrarSeForDele, encerrarSeForDele);
    return true;
  }

  /** Escreve uma linha no fluxo. `false` quando o fluxo não está aberto. */
  enviar(linha: string): boolean {
    if (!this.escrever) return false;
    this.escrever(linha);
    return true;
  }

  /**
   * Encerra a requisição sem cortar o que já foi escrito: as últimas linhas
   * (os `soltar` de quem ainda estava com a tecla presa) chegam ao servidor.
   * Se ele não responder em 2 s, a conexão é cortada.
   */
  fechar(): void {
    const controlador = this.controlador;
    if (!controlador) return;
    this.escrever = null;
    try {
      this.fila?.close();
    } catch {
      // Já estava fechado.
    }
    this.fila = null;
    this.controlador = null;
    this.esperaDoCorte = setTimeout(() => controlador.abort(), 2000);
  }

  /** Corta a conexão agora (a tela foi desmontada). */
  abortar(): void {
    const controlador = this.controlador;
    this.encerrar();
    controlador?.abort();
  }

  private encerrar(): void {
    if (this.esperaDoCorte) {
      clearTimeout(this.esperaDoCorte);
      this.esperaDoCorte = null;
    }
    this.controlador = null;
    this.fila = null;
    this.escrever = null;
  }
}

// ── as chamadas ao servidor ─────────────────────────────────────────────────
async function pedir<T>(caminho: string, init?: RequestInit): Promise<T> {
  let resposta: Response;
  try {
    resposta = await fetch(caminho, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    });
  } catch (erro) {
    if (erro instanceof DOMException && erro.name === 'AbortError') {
      throw new ApiError('Pedido cancelado.', 0, 'CANCELADO');
    }
    throw new ApiError('A API Python não está acessível. Verifique se o servidor está em execução.', 0, 'API_OFFLINE');
  }
  const corpo = (await resposta.json().catch(() => null)) as {
    error?: { code?: string; message?: string };
    detail?: string;
  } | null;
  if (!resposta.ok) {
    throw new ApiError(
      corpo?.error?.message ?? corpo?.detail ?? `A API respondeu com HTTP ${resposta.status}.`,
      resposta.status,
      corpo?.error?.code ?? 'HTTP_ERROR',
    );
  }
  return corpo as T;
}

function mensagemDoErro(erro: unknown): string {
  return erro instanceof Error ? erro.message : 'Não consegui falar com o servidor.';
}

/** O app na frente da tela do celular, os controles aprendidos e a sessão. */
export async function lerJogo(): Promise<RelatorioDoJogo> {
  return lerRelatorio(await pedir<unknown>('/api/celular/jogo'));
}

/** Espera o dono tocar (e segurar) num botão do jogo — ou arrastar o analógico. */
export async function aprenderToque(espera = 25): Promise<PontoAprendido> {
  const bruto = objeto(await pedir<unknown>('/api/celular/jogo/aprender', {
    method: 'POST',
    body: JSON.stringify({ espera }),
  }));
  const ponto = objeto(bruto.ponto);
  const arrasto = objeto(ponto.arrasto);
  const inicio = lerPonto(ponto.inicio) ?? { fx: fracao(ponto.fx), fy: fracao(ponto.fy) };
  return {
    pacote: texto(bruto.pacote),
    x: numero(ponto.x),
    y: numero(ponto.y),
    fx: fracao(ponto.fx),
    fy: fracao(ponto.fy),
    tela: lerTela(ponto.tela),
    inicio,
    arrasto: { dx: numero(arrasto.dx), dy: numero(arrasto.dy), distancia: numero(arrasto.distancia) },
    sugestao: lerTipo(bruto.sugestao),
  };
}

export async function salvarTecla(entrada: {
  pacote: string;
  tecla: string;
  fx: number;
  fy: number;
  nome?: string;
  tipo?: TipoDeTecla;
  destino?: PontoNaTela;
}): Promise<{ pacote: string; nome: string; tecla: string }> {
  const bruto = objeto(await pedir<unknown>('/api/celular/jogo/salvar', {
    method: 'POST',
    body: JSON.stringify(entrada),
  }));
  return { pacote: texto(bruto.pacote), nome: texto(bruto.nome), tecla: texto(bruto.tecla) };
}

function lerProposta(valor: unknown): PropostaDeLayout {
  const bruto = objeto(valor);
  const tela = objeto(bruto.tela);
  const analogico = objeto(bruto.analogico);
  const temAnalogico = typeof analogico.fx === 'number' && typeof analogico.fy === 'number';
  const lerControle = (item: unknown) => {
    const controle = objeto(item);
    return {
      fx: fracao(controle.fx),
      fy: fracao(controle.fy),
      raio: numero(controle.raio),
      raioFy: numero(controle.raio_fy),
      grande: controle.grande === true,
    };
  };
  const teclas = lista(bruto.teclas)
    .map((item) => objeto(item))
    .filter((item) => texto(item.tecla).length > 0)
    .map((item) => {
      const destino = lerPonto(item.destino);
      const base = {
        tecla: texto(item.tecla),
        fx: fracao(item.fx),
        fy: fracao(item.fy),
        origem: texto(item.origem) || 'sugerida',
      };
      // Sem destino, o analógico não sabe para onde ir: vira botão.
      return lerTipo(item.tipo) === 'analogico' && destino
        ? { ...base, tipo: 'analogico' as const, destino }
        : { ...base, tipo: 'botao' as const };
    });
  return {
    ok: bruto.ok === true,
    pacote: texto(bruto.pacote),
    nome: texto(bruto.nome),
    tela: numero(tela.largura) > 0 && numero(tela.altura) > 0
      ? { largura: numero(tela.largura), altura: numero(tela.altura) }
      : null,
    analogico: temAnalogico ? lerControle(bruto.analogico) : null,
    botoes: lista(bruto.botoes).map(lerControle),
    teclas,
    resposta: texto(bruto.resposta),
  };
}

/**
 * Tira uma foto da tela do jogo, vê onde estão o analógico e os botões e
 * devolve as teclas que o JARVIS montaria. **Não grava nada.**
 */
export async function verLayout(): Promise<PropostaDeLayout> {
  return lerProposta(await pedir<unknown>('/api/celular/jogo/layout', { method: 'POST' }));
}

/**
 * Grava as teclas do layout (o que o dono revisou). As teclas que não estão na
 * lista continuam como estão.
 */
export async function montarLayout(
  pacote: string,
  teclas: Omit<TeclaProposta, 'origem'>[],
  nome?: string,
): Promise<{ pacote: string; nome: string; salvas: number; teclas: TeclaAprendida[] }> {
  const bruto = objeto(await pedir<unknown>('/api/celular/jogo/montar', {
    method: 'POST',
    body: JSON.stringify({ pacote, teclas, ...(nome ? { nome } : {}) }),
  }));
  return {
    pacote: texto(bruto.pacote),
    nome: texto(bruto.nome),
    salvas: numero(bruto.salvas),
    teclas: lerTeclas(bruto.teclas),
  };
}

/** Sem `tecla`, apaga o jogo inteiro. */
export async function esquecer(pacote: string, tecla?: string): Promise<void> {
  await pedir<unknown>('/api/celular/jogo/esquecer', {
    method: 'POST',
    body: JSON.stringify(tecla ? { pacote, tecla } : { pacote }),
  });
}

export async function ligarControles(): Promise<EstadoDaSessao> {
  return lerSessao(await pedir<unknown>('/api/celular/jogo/ligar', { method: 'POST' }));
}

export async function desligarControles(): Promise<EstadoDaSessao> {
  return lerSessao(await pedir<unknown>('/api/celular/jogo/desligar', { method: 'POST' }));
}

/** Um toque de teste no ponto da tecla. */
export async function tocarTecla(pacote: string, tecla: string): Promise<{ tecla: string; x: number; y: number }> {
  const bruto = objeto(await pedir<unknown>('/api/celular/jogo/tecla', {
    method: 'POST',
    body: JSON.stringify({ pacote, tecla, acao: 'tocar' }),
  }));
  return { tecla: texto(bruto.tecla) || tecla, x: numero(bruto.x), y: numero(bruto.y) };
}

/** O dono aperta uma tecla e o JARVIS diz qual ouviu. */
export async function testarTeclado(): Promise<{ ok: boolean; tecla: string; erro: string }> {
  try {
    const bruto = objeto(await pedir<unknown>('/api/celular/jogo/teclado', { method: 'POST' }));
    return { ok: bruto.ok === true, tecla: texto(bruto.tecla), erro: texto(bruto.erro) };
  } catch (erro) {
    return { ok: false, tecla: '', erro: mensagemDoErro(erro) };
  }
}

/** A foto da tela do celular. `vez` muda a URL para o navegador não guardar a antiga. */
/**
 * Baixa a foto da tela do celular e devolve um endereço que a página pode
 * mostrar. A foto só é servida ao próprio PC: quando o servidor recusa, o
 * motivo dele é o que o dono lê (não um "não consegui" genérico).
 */
export async function baixarFotoDaTela(vez: number): Promise<string> {
  let resposta: Response;
  try {
    resposta = await fetch(urlDaTela(vez), { cache: 'no-store' });
  } catch {
    throw new ApiError('A API Python não está acessível. Verifique se o servidor está em execução.', 0, 'API_OFFLINE');
  }
  if (!resposta.ok) {
    const corpo = (await resposta.json().catch(() => null)) as { detail?: unknown } | null;
    const detalhe = typeof corpo?.detail === 'string' ? corpo.detail : '';
    throw new ApiError(detalhe || `Não consegui a foto da tela do celular (HTTP ${resposta.status}).`, resposta.status, 'HTTP_ERROR');
  }
  const tipo = resposta.headers.get('content-type') ?? '';
  if (!tipo.startsWith('image/')) {
    throw new ApiError('O servidor não devolveu uma imagem da tela do celular.', resposta.status, 'HTTP_ERROR');
  }
  return URL.createObjectURL(await resposta.blob());
}

export function urlDaTela(vez: number): string {
  return `/api/celular/jogo/tela?vez=${vez}`;
}
