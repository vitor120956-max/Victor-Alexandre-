import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  FluxoDeTeclas,
  baixarFotoDaTela,
  destinoPadrao,
  deveInterceptar,
  direcaoDaTecla,
  ehCampoDeTexto,
  lerRelatorio,
  lerSessao,
  linhaDoEvento,
  montarLayout,
  pontoDoClique,
  teclaDoCode,
  urlDaTela,
  validarRascunho,
  verLayout,
  type TeclaAprendida,
  type TeclaProposta,
} from './jogoCelular';

const TECLAS: TeclaAprendida[] = [
  { tecla: 'J', rotulo: 'J', codigos: ['KeyJ'], tipo: 'botao', fx: 0.9, fy: 0.5 },
  { tecla: 'SPACE', rotulo: 'ESPAÇO', codigos: ['Space'], tipo: 'botao', fx: 0.5, fy: 0.9 },
  { tecla: 'UP', rotulo: '↑', codigos: ['ArrowUp'], tipo: 'botao', fx: 0.5, fy: 0.1 },
];

const RELATORIO = {
  ok: true,
  erro: '',
  serial: '192.168.15.22:39373',
  pacote: 'com.jogo.luta',
  atividade: '.MainActivity',
  do_sistema: '',
  reconhecido: true,
  nome: 'Luta 3D',
  teclas: [{ tecla: 'J', rotulo: 'J', codigos: ['KeyJ'], fx: 0.9, fy: 0.5 }],
  jogos: [{ pacote: 'com.jogo.luta', nome: 'Luta 3D', teclas: [{ tecla: 'J', rotulo: 'J', codigos: ['KeyJ'], fx: 0.9, fy: 0.5 }] }],
  tela: { largura: 2340, altura: 1080, giro: 90, fonte: 'dumpsys window' },
  sessao: {
    ligado: true,
    serial: '192.168.15.22:39373',
    pacote_ativo: 'com.jogo.luta',
    teclas_ativas: ['J'],
    abaixadas: [],
    teclado: 'gancho',
    teclado_erro: '',
    erro: '',
    tela: { largura: 2340, altura: 1080, giro: 90, fonte: 'dumpsys window' },
    desde: '2026-10-23T12:00:00',
  },
};

describe('lerRelatorio', () => {
  it('lê o app da tela, as teclas e a sessão', () => {
    const lido = lerRelatorio(RELATORIO);
    expect(lido.ok).toBe(true);
    expect(lido.pacote).toBe('com.jogo.luta');
    expect(lido.nome).toBe('Luta 3D');
    expect(lido.reconhecido).toBe(true);
    expect(lido.doSistema).toBe(false);
    expect(lido.teclas).toEqual(TECLAS.slice(0, 1));
    expect(lido.jogos).toHaveLength(1);
    expect(lido.tela).toEqual({ largura: 2340, altura: 1080, giro: 90, fonte: 'dumpsys window' });
    expect(lido.sessao.ligado).toBe(true);
    expect(lido.sessao.teclado).toBe('gancho');
    expect(lido.sessao.teclasAtivas).toEqual(['J']);
  });

  it('resposta vazia ou de outro tipo não quebra a tela', () => {
    for (const bruto of [undefined, null, 'erro', 42, []]) {
      const lido = lerRelatorio(bruto);
      expect(lido.ok).toBe(false);
      expect(lido.pacote).toBe('');
      expect(lido.teclas).toEqual([]);
      expect(lido.jogos).toEqual([]);
      expect(lido.tela).toBeNull();
      expect(lido.sessao.ligado).toBe(false);
      expect(lido.sessao.teclado).toBe('indisponivel');
    }
  });

  it('descarta o que não presta em vez de mostrar valor inventado', () => {
    const lido = lerRelatorio({
      ok: true,
      teclas: [{ tecla: 'J', codigos: 'KeyJ', fx: 5, fy: -1 }, { rotulo: 'sem tecla' }, 'texto'],
      jogos: [{ nome: 'sem pacote' }, { pacote: 'com.x', teclas: [{ tecla: 'K', codigos: ['KeyK', 7], fx: 0.5, fy: 0.5 }] }],
      tela: { largura: 0, altura: 1080 },
      sessao: { ligado: 'sim', teclado: 'voz', teclas_ativas: ['J', 3] },
    });
    // A tecla sem `codigos` não serve para interceptar: sai da lista.
    expect(lido.teclas).toEqual([{ tecla: 'J', rotulo: 'J', codigos: [], tipo: 'botao', fx: 1, fy: 0 }]);
    expect(lido.jogos).toEqual([
      {
        pacote: 'com.x',
        nome: 'com.x',
        teclas: [{ tecla: 'K', rotulo: 'K', codigos: ['KeyK'], tipo: 'botao', fx: 0.5, fy: 0.5 }],
      },
    ]);
    expect(lido.tela).toBeNull();
    expect(lido.sessao.ligado).toBe(false);
    expect(lido.sessao.teclado).toBe('indisponivel');
    expect(lido.sessao.teclasAtivas).toEqual(['J']);
  });

  it('lê o analógico com o seu destino', () => {
    const lido = lerRelatorio({
      ok: true,
      teclas: [
        { tecla: 'W', rotulo: 'W', codigos: ['KeyW'], tipo: 'analogico', fx: 0.2, fy: 0.7, destino: { fx: 0.2, fy: 0.55 } },
        // Sem destino (ou com destino quebrado) não há para onde ir: é botão.
        { tecla: 'A', rotulo: 'A', codigos: ['KeyA'], tipo: 'analogico', fx: 0.2, fy: 0.7 },
        // Um destino fora da tela é trazido para a borda, nunca para fora dela.
        { tecla: 'S', rotulo: 'S', codigos: ['KeyS'], tipo: 'analogico', fx: 0.2, fy: 0.7, destino: { fx: 9, fy: -3 } },
        // Servidor velho, sem `tipo`: botão.
        { tecla: 'J', rotulo: 'J', codigos: ['KeyJ'], fx: 0.9, fy: 0.5 },
      ],
    });
    expect(lido.teclas[0]).toEqual({
      tecla: 'W', rotulo: 'W', codigos: ['KeyW'], tipo: 'analogico', fx: 0.2, fy: 0.7,
      destino: { fx: 0.2, fy: 0.55 },
    });
    expect(lido.teclas[1]).toEqual({ tecla: 'A', rotulo: 'A', codigos: ['KeyA'], tipo: 'botao', fx: 0.2, fy: 0.7 });
    expect(lido.teclas[2].destino).toEqual({ fx: 1, fy: 0 });
    expect(lido.teclas[3].tipo).toBe('botao');
  });

  it('servidor sem a sessão (versão antiga) devolve a sessão desligada', () => {
    expect(lerSessao(undefined)).toEqual({
      ligado: false,
      serial: '',
      pacoteAtivo: '',
      teclasAtivas: [],
      abaixadas: [],
      teclado: 'indisponivel',
      tecladoErro: '',
      erro: '',
      tela: null,
      desde: '',
    });
  });
});

describe('pontoDoClique', () => {
  const retangulo = { left: 100, top: 50, width: 400, height: 200 };

  it('transforma o clique em fração da imagem', () => {
    expect(pontoDoClique(300, 150, retangulo)).toEqual({ fx: 0.5, fy: 0.5 });
    expect(pontoDoClique(500, 50, retangulo)).toEqual({ fx: 1, fy: 0 });
    expect(pontoDoClique(460, 210, retangulo)).toEqual({ fx: 0.9, fy: 0.8 });
  });

  it('clique fora da imagem fica na borda, nunca fora da tela', () => {
    expect(pontoDoClique(0, 0, retangulo)).toEqual({ fx: 0, fy: 0 });
    expect(pontoDoClique(9999, 9999, retangulo)).toEqual({ fx: 1, fy: 1 });
  });

  it('imagem sem tamanho (ainda carregando) não divide por zero', () => {
    expect(pontoDoClique(10, 10, { left: 0, top: 0, width: 0, height: 0 })).toEqual({ fx: 0.5, fy: 0.5 });
  });
});

describe('deveInterceptar', () => {
  const evento = (code: string, extra: Partial<Parameters<typeof deveInterceptar>[0]> = {}) => ({
    code,
    repeat: false,
    ctrlKey: false,
    altKey: false,
    metaKey: false,
    ...extra,
  });

  it('a tecla aprendida vira toque', () => {
    expect(deveInterceptar(evento('KeyJ'), TECLAS)).toBe(true);
    expect(deveInterceptar(evento('Space'), TECLAS)).toBe(true);
    expect(deveInterceptar(evento('ArrowUp'), TECLAS)).toBe(true);
  });

  it('a tecla que o jogo não tem continua sendo do dono', () => {
    expect(deveInterceptar(evento('KeyK'), TECLAS)).toBe(false);
    expect(deveInterceptar(evento('Escape'), TECLAS)).toBe(false);
    expect(deveInterceptar(evento(''), TECLAS)).toBe(false);
    expect(deveInterceptar(evento('KeyJ'), [])).toBe(false);
  });

  it('repetição e atalho do sistema não viram toque', () => {
    expect(deveInterceptar(evento('KeyJ', { repeat: true }), TECLAS)).toBe(false);
    expect(deveInterceptar(evento('KeyJ', { ctrlKey: true }), TECLAS)).toBe(false);
    expect(deveInterceptar(evento('KeyJ', { altKey: true }), TECLAS)).toBe(false);
    expect(deveInterceptar(evento('KeyJ', { metaKey: true }), TECLAS)).toBe(false);
  });

  it('teclaDoCode devolve a tecla aprendida daquele código', () => {
    expect(teclaDoCode('KeyJ', TECLAS)?.tecla).toBe('J');
    expect(teclaDoCode('KeyK', TECLAS)).toBeNull();
  });
});

describe('ehCampoDeTexto', () => {
  it('reconhece onde o dono está digitando', () => {
    const campo = { tagName: 'INPUT', isContentEditable: false } as unknown as EventTarget;
    const area = { tagName: 'TEXTAREA', isContentEditable: false } as unknown as EventTarget;
    const rico = { tagName: 'DIV', isContentEditable: true } as unknown as EventTarget;
    const botao = { tagName: 'BUTTON', isContentEditable: false } as unknown as EventTarget;
    expect(ehCampoDeTexto(campo)).toBe(true);
    expect(ehCampoDeTexto(area)).toBe(true);
    expect(ehCampoDeTexto(rico)).toBe(true);
    expect(ehCampoDeTexto(botao)).toBe(false);
    expect(ehCampoDeTexto(null)).toBe(false);
  });
});

describe('linhaDoEvento', () => {
  it('é um JSON com a quebra que o servidor espera', () => {
    expect(linhaDoEvento('apertar', 'J', 'com.jogo.luta')).toBe('{"acao":"apertar","tecla":"J","pacote":"com.jogo.luta"}\n');
    expect(linhaDoEvento('foco')).toBe('{"acao":"foco","tecla":"","pacote":""}\n');
    expect(JSON.parse(linhaDoEvento('soltar', 'J'))).toEqual({ acao: 'soltar', tecla: 'J', pacote: '' });
  });
});

describe('urlDaTela', () => {
  it('muda a cada vez para o navegador não mostrar a foto antiga', () => {
    expect(urlDaTela(1)).toBe('/api/celular/jogo/tela?vez=1');
    expect(urlDaTela(2)).not.toBe(urlDaTela(1));
  });
});

describe('FluxoDeTeclas', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  /** Um `fetch` de mentira que anota o que a página escreveu no corpo. */
  function dubleDoFetch() {
    const pedidos: { init: RequestInit; sinal: AbortSignal; linhas: string[]; terminou: () => boolean }[] = [];
    const fetchFalso = vi.fn((_url: string, init: RequestInit) => {
      const pedido = { init, sinal: init.signal as AbortSignal, linhas: [] as string[], terminou: () => false };
      pedidos.push(pedido);
      // O servidor de mentira responde quando o corpo do pedido acaba — como
      // o de verdade, que só devolve a resposta depois da última linha.
      return new Promise<Response>((resolve) => {
        const decodificador = new TextDecoder();
        const leitor = (init.body as ReadableStream<Uint8Array>).getReader();
        const consumir = async () => {
          for (;;) {
            const pedaco = await leitor.read();
            if (pedaco.done) break;
            pedido.linhas.push(decodificador.decode(pedaco.value));
          }
          pedido.terminou = () => true;
          resolve(new Response('{"ok":true}', { headers: { 'Content-Type': 'application/json' } }));
        };
        void consumir();
      });
    });
    vi.stubGlobal('fetch', fetchFalso);
    return pedidos;
  }

  it('abre uma requisição só e escreve as linhas aos poucos', async () => {
    const pedidos = dubleDoFetch();
    const fluxo = new FluxoDeTeclas();
    expect(fluxo.aberto).toBe(false);
    expect(fluxo.enviar(linhaDoEvento('tocar', 'J'))).toBe(false);

    expect(fluxo.abrir()).toBe(true);
    expect(fluxo.aberto).toBe(true);
    expect(pedidos).toHaveLength(1);
    expect(pedidos[0].init.method).toBe('POST');
    expect((pedidos[0].init as RequestInit & { duplex?: string }).duplex).toBe('half');
    expect(pedidos[0].sinal.aborted).toBe(false);

    expect(fluxo.enviar(linhaDoEvento('apertar', 'J', 'com.jogo.luta'))).toBe(true);
    expect(fluxo.enviar(linhaDoEvento('soltar', 'J'))).toBe(true);
    await vi.waitFor(() => expect(pedidos[0].linhas).toHaveLength(2));
    expect(pedidos[0].linhas).toEqual([
      '{"acao":"apertar","tecla":"J","pacote":"com.jogo.luta"}\n',
      '{"acao":"soltar","tecla":"J","pacote":""}\n',
    ]);
    // A requisição continua aberta enquanto a página estiver em foco.
    expect(pedidos[0].terminou()).toBe(false);

    // Abrir de novo não abre uma segunda requisição.
    expect(fluxo.abrir()).toBe(true);
    expect(pedidos).toHaveLength(1);
  });

  it('fechar deixa as últimas linhas chegarem e o fluxo para de aceitar tecla', async () => {
    const pedidos = dubleDoFetch();
    const fluxo = new FluxoDeTeclas();
    fluxo.abrir();
    fluxo.enviar(linhaDoEvento('soltar', 'J'));
    fluxo.fechar();
    expect(fluxo.aberto).toBe(false);
    expect(fluxo.enviar(linhaDoEvento('tocar', 'J'))).toBe(false);
    // O `soltar` foi escrito antes do fim do corpo: o servidor o recebe.
    await vi.waitFor(() => expect(pedidos[0].terminou()).toBe(true));
    expect(pedidos[0].linhas).toEqual(['{"acao":"soltar","tecla":"J","pacote":""}\n']);
    expect(pedidos[0].sinal.aborted).toBe(false);
    // Fechar duas vezes não quebra nem abre outra requisição.
    fluxo.fechar();
    expect(pedidos).toHaveLength(1);
  });

  it('reabrir enquanto a anterior ainda acaba não derruba a nova', async () => {
    const pedidos = dubleDoFetch();
    const fluxo = new FluxoDeTeclas();
    fluxo.abrir();
    fluxo.enviar(linhaDoEvento('soltar', 'J'));
    fluxo.fechar();
    // A página voltou ao foco antes de o servidor responder ao pedido anterior.
    expect(fluxo.abrir()).toBe(true);
    expect(pedidos).toHaveLength(2);
    await vi.waitFor(() => expect(pedidos[0].terminou()).toBe(true));
    // A nova continua de pé: o fim da velha não pode fechá-la.
    expect(fluxo.aberto).toBe(true);
    expect(fluxo.enviar(linhaDoEvento('apertar', 'K'))).toBe(true);
    await vi.waitFor(() => expect(pedidos[1].linhas).toHaveLength(1));
    expect(pedidos[1].linhas).toEqual(['{"acao":"apertar","tecla":"K","pacote":""}\n']);
    expect(pedidos[0].linhas).toEqual(['{"acao":"soltar","tecla":"J","pacote":""}\n']);
  });

  it('abortar corta a conexão na hora', () => {
    const pedidos = dubleDoFetch();
    const fluxo = new FluxoDeTeclas();
    fluxo.abrir();
    fluxo.abortar();
    expect(fluxo.aberto).toBe(false);
    expect(pedidos[0].sinal.aborted).toBe(true);
    expect(fluxo.enviar(linhaDoEvento('tocar', 'J'))).toBe(false);
  });

  it('sem navegador capaz de mandar o corpo aos poucos, abrir devolve false', () => {
    vi.stubGlobal('ReadableStream', undefined);
    const fluxo = new FluxoDeTeclas();
    expect(fluxo.abrir()).toBe(false);
    expect(fluxo.aberto).toBe(false);
  });
});

describe('baixarFotoDaTela', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('devolve o endereço da imagem', async () => {
    const fetchFalso = vi.fn(
      async () =>
        new Response(new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' }), {
          headers: { 'Content-Type': 'image/png' },
        }),
    );
    vi.stubGlobal('fetch', fetchFalso);
    vi.stubGlobal('URL', { createObjectURL: () => 'blob:foto' });
    await expect(baixarFotoDaTela(7)).resolves.toBe('blob:foto');
    expect(fetchFalso).toHaveBeenCalledWith('/api/celular/jogo/tela?vez=7', { cache: 'no-store' });
  });

  it('quando o servidor recusa, o dono lê o motivo dele', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ detail: 'A foto da tela do celular só pode ser vista no próprio PC.' }), {
            status: 403,
            headers: { 'Content-Type': 'application/json' },
          }),
      ),
    );
    await expect(baixarFotoDaTela(1)).rejects.toThrow('só pode ser vista no próprio PC');
  });

  it('resposta que não é imagem não vira foto', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })),
    );
    await expect(baixarFotoDaTela(1)).rejects.toThrow('não devolveu uma imagem');
  });

  it('servidor fora do ar diz isso', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch');
      }),
    );
    await expect(baixarFotoDaTela(1)).rejects.toThrow('A API Python não está acessível');
  });
});

describe('o analógico', () => {
  it('cada tecla de direção empurra para o seu lado', () => {
    expect(direcaoDaTecla('W')).toEqual({ dx: 0, dy: -1 });
    expect(direcaoDaTecla('s')).toEqual({ dx: 0, dy: 1 });
    expect(direcaoDaTecla('A')).toEqual({ dx: -1, dy: 0 });
    expect(direcaoDaTecla('D')).toEqual({ dx: 1, dy: 0 });
    expect(direcaoDaTecla('ArrowUp')).toEqual({ dx: 0, dy: -1 });
    expect(direcaoDaTecla('ArrowLeft')).toEqual({ dx: -1, dy: 0 });
    // Uma tecla que não é de direção sobe, e nunca sai da tela.
    expect(direcaoDaTecla('J')).toEqual({ dx: 0, dy: -1 });
    expect(destinoPadrao('W', 0.5, 0.5)).toEqual({ fx: 0.5, fy: 0.42 });
    expect(destinoPadrao('D', 0.95, 0.5)).toEqual({ fx: 1, fy: 0.5 });
    expect(destinoPadrao('S', 0.5, 0.95)).toEqual({ fx: 0.5, fy: 1 });
  });

  const botao: TeclaProposta = { tecla: 'J', tipo: 'botao', fx: 0.9, fy: 0.5, origem: 'sugerida' };
  const analogico: TeclaProposta = {
    tecla: 'W', tipo: 'analogico', fx: 0.2, fy: 0.7, destino: { fx: 0.2, fy: 0.55 }, origem: 'sugerida',
  };

  it('o rascunho completo passa', () => {
    expect(validarRascunho([botao, analogico])).toBe('');
  });

  it('o rascunho sem tecla, com tecla repetida ou sem direção não passa', () => {
    expect(validarRascunho([])).toBe('Não há nenhuma tecla para salvar.');
    expect(validarRascunho([{ ...botao, tecla: '  ' }])).toBe('Falta escolher a tecla de um dos controles.');
    expect(validarRascunho([botao, { ...botao, tecla: 'KeyJ' }])).toBe('A tecla J está em dois controles.');
    expect(validarRascunho([{ ...analogico, destino: undefined }])).toContain('precisa de uma direção');
    expect(validarRascunho([{ ...analogico, destino: { fx: 0.2, fy: 0.7 } }])).toContain('precisa de uma direção');
    expect(validarRascunho(Array.from({ length: 41 }, () => botao))).toContain('teclas demais');
  });
});

describe('o layout que o JARVIS monta', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const PROPOSTA = {
    ok: true,
    pacote: 'com.jogo.luta',
    nome: '',
    tela: { largura: 2340, altura: 1080 },
    analogico: { fx: 0.18, fy: 0.72, raio: 0.11, raio_fy: 0.22 },
    botoes: [{ fx: 0.87, fy: 0.53, raio: 0.05, raio_fy: 0.09, grande: false }],
    teclas: [
      { tecla: 'W', tipo: 'analogico', fx: 0.18, fy: 0.72, destino: { fx: 0.18, fy: 0.544 }, origem: 'mantida' },
      { tecla: 'J', tipo: 'botao', fx: 0.87, fy: 0.53, origem: 'sugerida' },
    ],
    resposta: 'Achei um analógico e 1 botão na tela do jogo.',
  };

  it('ver o layout devolve a proposta lida com desconfiança', async () => {
    const fetchFalso = vi.fn(
      async () => new Response(JSON.stringify(PROPOSTA), { headers: { 'Content-Type': 'application/json' } }),
    );
    vi.stubGlobal('fetch', fetchFalso);
    const lido = await verLayout();
    expect(fetchFalso).toHaveBeenCalledWith('/api/celular/jogo/layout', expect.objectContaining({ method: 'POST' }));
    expect(lido.ok).toBe(true);
    expect(lido.pacote).toBe('com.jogo.luta');
    expect(lido.analogico).toEqual({ fx: 0.18, fy: 0.72, raio: 0.11, raioFy: 0.22, grande: false });
    expect(lido.botoes[0].raioFy).toBe(0.09);
    expect(lido.teclas[0].destino).toEqual({ fx: 0.18, fy: 0.544 });
    expect(lido.teclas[1]).toEqual({ tecla: 'J', tipo: 'botao', fx: 0.87, fy: 0.53, origem: 'sugerida' });
  });

  it('resposta incompleta não inventa controle', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{"teclas": [{"tecla": "W", "tipo": "analogico", "fx": 0.2, "fy": 0.7}]}')),
    );
    const lido = await verLayout();
    expect(lido.ok).toBe(false);
    expect(lido.analogico).toBeNull();
    expect(lido.botoes).toEqual([]);
    // Sem destino, a tecla volta a ser botão.
    expect(lido.teclas).toEqual([{ tecla: 'W', tipo: 'botao', fx: 0.2, fy: 0.7, origem: 'sugerida' }]);
  });

  it('montar manda as teclas revisadas e devolve o que ficou', async () => {
    const fetchFalso = vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            ok: true,
            pacote: 'com.jogo.luta',
            nome: 'Luta 3D',
            salvas: 2,
            teclas: [
              { tecla: 'W', rotulo: 'W', codigos: ['KeyW'], tipo: 'analogico', fx: 0.18, fy: 0.72, destino: { fx: 0.18, fy: 0.544 } },
              { tecla: 'K', rotulo: 'K', codigos: ['KeyK'], tipo: 'botao', fx: 0.87, fy: 0.53 },
            ],
          }),
          { headers: { 'Content-Type': 'application/json' } },
        ),
    );
    vi.stubGlobal('fetch', fetchFalso);
    const teclas: TeclaProposta[] = [
      { tecla: 'W', tipo: 'analogico', fx: 0.18, fy: 0.72, destino: { fx: 0.18, fy: 0.544 }, origem: 'mantida' },
      { tecla: 'K', tipo: 'botao', fx: 0.87, fy: 0.53, origem: 'sugerida', substitui: 'J' },
    ];
    const feito = await montarLayout('com.jogo.luta', teclas, 'Luta 3D');
    expect(fetchFalso).toHaveBeenCalledWith('/api/celular/jogo/montar', expect.objectContaining({ method: 'POST' }));
    const corpo = JSON.parse(String((fetchFalso.mock.calls[0] as unknown as [string, RequestInit])[1].body));
    expect(corpo).toEqual({ pacote: 'com.jogo.luta', teclas, nome: 'Luta 3D' });
    expect(feito.salvas).toBe(2);
    expect(feito.teclas[0].destino).toEqual({ fx: 0.18, fy: 0.544 });
    expect(feito.teclas[1].tipo).toBe('botao');
  });
});
