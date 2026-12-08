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

export interface TeclaAprendida {
  tecla: string;
  rotulo: string;
  /** Os `KeyboardEvent.code` que o navegador manda para esta tecla. */
  codigos: string[];
  fx: number;
  fy: number;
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

export interface PontoAprendido {
  pacote: string;
  x: number;
  y: number;
  fx: number;
  fy: number;
  tela: TelaDoCelular | null;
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

function lerTeclas(valor: unknown): TeclaAprendida[] {
  return lista(valor)
    .map((item) => objeto(item))
    .filter((item) => texto(item.tecla).length > 0)
    .map((item) => ({
      tecla: texto(item.tecla),
      rotulo: texto(item.rotulo) || texto(item.tecla),
      codigos: lista(item.codigos).filter((codigo): codigo is string => typeof codigo === 'string' && codigo.length > 0),
      fx: fracao(item.fx),
      fy: fracao(item.fy),
    }));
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

/** Espera o dono tocar (e segurar) num botão do jogo. */
export async function aprenderToque(espera = 25): Promise<PontoAprendido> {
  const bruto = objeto(await pedir<unknown>('/api/celular/jogo/aprender', {
    method: 'POST',
    body: JSON.stringify({ espera }),
  }));
  const ponto = objeto(bruto.ponto);
  return {
    pacote: texto(bruto.pacote),
    x: numero(ponto.x),
    y: numero(ponto.y),
    fx: fracao(ponto.fx),
    fy: fracao(ponto.fy),
    tela: lerTela(ponto.tela),
  };
}

export async function salvarTecla(entrada: {
  pacote: string;
  tecla: string;
  fx: number;
  fy: number;
  nome?: string;
}): Promise<{ pacote: string; nome: string; tecla: string }> {
  const bruto = objeto(await pedir<unknown>('/api/celular/jogo/salvar', {
    method: 'POST',
    body: JSON.stringify(entrada),
  }));
  return { pacote: texto(bruto.pacote), nome: texto(bruto.nome), tecla: texto(bruto.tecla) };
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
