import { useCallback, useEffect, useRef, useState } from 'react';
import type { MouseEvent } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Crosshair,
  Download,
  Gamepad2,
  Image as Imagem,
  Keyboard,
  Pencil,
  Power,
  RefreshCw,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import {
  FluxoDeTeclas,
  aprenderToque,
  baixarFotoDaTela,
  destinoPadrao,
  deveInterceptar,
  desligarControles,
  ehCampoDeTexto,
  esquecer,
  lerJogo,
  ligarControles,
  linhaDoEvento,
  montarLayout,
  pontoDoClique,
  teclaDoCode,
  testarTeclado,
  tocarTecla,
  validarRascunho,
  verLayout,
  type PontoNaTela,
  type RelatorioDoJogo,
  type TeclaAprendida,
  type TeclaProposta,
} from '../lib/jogoCelular';

/** De quanto em quanto tempo a tela relê o que está na frente do celular. */
const INTERVALO_DO_ESTADO = 3000;
/** O “ainda estou em foco” que a página manda ao servidor enquanto joga. */
const INTERVALO_DO_FOCO = 3000;

function mensagem(falha: unknown): string {
  return falha instanceof Error ? falha.message : 'Não consegui falar com o servidor.';
}

/** Uma tecla em edição na tela: a proposta do JARVIS ou o que o dono mudou. */
interface ItemRascunho extends TeclaProposta {
  id: string;
}

interface Marca {
  chave: string;
  rotulo: string;
  fx: number;
  fy: number;
  titulo: string;
  /** `salva` (tecla já gravada), `nova` (rascunho) e `selecionada`. */
  classe: string;
  destino?: PontoNaTela;
}

/** O campo da tecla: apertar a tecla (o navegador dá o `code`) ou digitar o nome. */
function CampoDeTecla({
  valor,
  aoMudar,
  modo,
  aoTrocarModo,
}: {
  valor: string;
  aoMudar: (tecla: string) => void;
  modo: 'capturar' | 'digitar';
  aoTrocarModo: () => void;
}) {
  return (
    <span className="aparelho-jogo-campo">
      {modo === 'capturar' ? (
        <input
          value={valor}
          readOnly
          onKeyDown={(evento) => {
            evento.preventDefault();
            aoMudar(evento.code);
          }}
          placeholder="aperte a tecla (J, espaço, seta…)"
          aria-label="Tecla do PC"
        />
      ) : (
        <input
          value={valor}
          onChange={(evento) => aoMudar(evento.target.value)}
          placeholder="ex.: J, espaço, seta para cima"
          maxLength={40}
          aria-label="Tecla do PC"
        />
      )}
      <button
        className="button"
        onClick={aoTrocarModo}
        title={modo === 'capturar' ? 'Prefiro digitar o nome da tecla.' : 'Prefiro apertar a tecla.'}
      >
        {modo === 'capturar' ? 'Digitar' : 'Apertar'}
      </button>
    </span>
  );
}

/**
 * 0.104.0 — o jogo no celular: reconhecer o app da tela e adaptar os controles.
 *
 * O dono pediu: *"faça o jarvis reconhecer o jogo e se adaptar ao meu jogo"*. E
 * escolheu como: a tecla do PC vira toque no botão do jogo, e as posições dos
 * botões são aprendidas do próprio toque dele no aparelho.
 *
 * 0.105.0 — o dono: *"foi meio ruim para configurar o analógico e os teclado
 * nao funcionou"* e *"a ideia e o jarvis ver o layout q o jogo da e ele mesmo
 * montar as configurações, ai se eu quiser mudar o botão ou arrumar a posição
 * vc deixa disponível"*. Esta tela ganhou:
 *
 * 1. **Montar sozinho**: o JARVIS lê a tela do jogo, vê o analógico e os
 *    botões e propõe as teclas (W, A, S, D no analógico; o que o dono já usava
 *    continua em cada botão). A proposta aparece em cima da foto.
 * 2. **O editor**: cada controle pode ter a tecla trocada, o tipo trocado
 *    (botão ↔ analógico), a posição arrastada para outro lugar com um clique
 *    na imagem, e pode ser tirado. Só depois de **Aplicar** é que grava.
 * 3. **O analógico**: tem centro e direção; aprende do arrasto do dedo do
 *    dono, ou do layout lido da tela.
 *
 * Reconhecer, aprender do toque, salvar, ligar os controles e o fluxo de
 * teclas continuam como antes.
 */
export function JogoNoCelular() {
  const [relatorio, setRelatorio] = useState<RelatorioDoJogo | null>(null);
  const [erro, setErro] = useState('');
  const [ocupado, setOcupado] = useState('');
  const [aprendendo, setAprendendo] = useState(false);
  const [foto, setFoto] = useState<{ url: string; vez: number } | null>(null);
  const [fotoErro, setFotoErro] = useState('');
  /** O endereço temporário da foto mostrada, para liberar quando trocar. */
  const fotoAtual = useRef<string | null>(null);
  const [recado, setRecado] = useState<{ texto: string; ok: boolean } | null>(null);

  // O editor: o que está sendo montado (o layout inteiro ou uma tecla só).
  const [rascunho, setRascunho] = useState<ItemRascunho[]>([]);
  const [modo, setModo] = useState<'layout' | 'tecla' | null>(null);
  const [pacoteDoRascunho, setPacoteDoRascunho] = useState('');
  const [nome, setNome] = useState('');
  const [selecionado, setSelecionado] = useState('');
  const [ajuste, setAjuste] = useState<'centro' | 'destino'>('centro');
  const [campo, setCampo] = useState<Record<string, 'capturar' | 'digitar'>>({});
  const proximoId = useRef(0);

  const fluxo = useRef<FluxoDeTeclas | null>(null);
  if (fluxo.current === null) fluxo.current = new FluxoDeTeclas();
  /** As teclas que esta página deixou abaixadas e ainda não soltou. */
  const pressionadas = useRef<Set<string>>(new Set());
  const aprendendoRef = useRef(false);

  const ligado = relatorio?.sessao.ligado ?? false;
  const pacote = relatorio?.pacote ?? '';
  const teclasDoJogo = relatorio?.reconhecido ? relatorio.teclas : [];
  const appNaTela = relatorio !== null && relatorio.ok && relatorio.pacote !== '' && !relatorio.doSistema;

  // O que os ouvintes de teclado precisam saber, sem recriar o ouvinte a cada leitura.
  const teclasRef = useRef(teclasDoJogo);
  const pacoteRef = useRef(pacote);
  useEffect(() => {
    teclasRef.current = teclasDoJogo;
    pacoteRef.current = pacote;
  }, [teclasDoJogo, pacote]);

  const atualizar = useCallback(async () => {
    try {
      const lido = await lerJogo();
      setRelatorio(lido);
      setErro('');
    } catch (falha) {
      setErro(mensagem(falha));
    }
  }, []);

  // A leitura do estado é um laço que espera a anterior terminar: duas leituras
  // nunca correm juntas, e a página não se atropela quando o `adb` demora.
  useEffect(() => {
    let vivo = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const laco = async () => {
      // Enquanto o dono está tocando no aparelho, o servidor está ocupado lendo
      // o toque: a página não chama mais o `adb`.
      if (!aprendendoRef.current) await atualizar();
      if (vivo) timer = setTimeout(laco, INTERVALO_DO_ESTADO);
    };
    void laco();
    return () => {
      vivo = false;
      if (timer) clearTimeout(timer);
    };
  }, [atualizar]);

  const soltarTudo = useCallback(() => {
    const atual = fluxo.current;
    for (const nome of pressionadas.current) atual?.enviar(linhaDoEvento('soltar', nome, pacoteRef.current));
    pressionadas.current.clear();
  }, []);

  // Com os controles ligados, a página em foco é dona das teclas do jogo: abre
  // uma requisição longa e a fecha quando perde o foco (o teclado volta a ser do
  // dono, e o gancho do Windows reassume).
  useEffect(() => {
    if (!ligado) {
      fluxo.current?.abortar();
      return;
    }
    const decidir = () => {
      const emFoco = document.visibilityState === 'visible' && document.hasFocus();
      if (emFoco) {
        fluxo.current?.abrir();
      } else {
        soltarTudo();
        fluxo.current?.fechar();
      }
    };
    decidir();
    window.addEventListener('focus', decidir);
    window.addEventListener('blur', decidir);
    document.addEventListener('visibilitychange', decidir);
    const batida = setInterval(() => {
      const atual = fluxo.current;
      if (!atual) return;
      // O servidor caiu ou reiniciou com a página em foco: tenta abrir de novo.
      // Sem foco, não: a página que perdeu o foco não deve disputá-lo com o
      // gancho do Windows.
      if (!atual.aberto && document.visibilityState === 'visible' && document.hasFocus()) atual.abrir();
      atual.enviar(linhaDoEvento('foco'));
    }, INTERVALO_DO_FOCO);
    return () => {
      window.removeEventListener('focus', decidir);
      window.removeEventListener('blur', decidir);
      document.removeEventListener('visibilitychange', decidir);
      clearInterval(batida);
      pressionadas.current.clear();
      fluxo.current?.abortar();
    };
  }, [ligado, soltarTudo]);

  useEffect(() => {
    if (!ligado) return;
    const aoApertar = (evento: KeyboardEvent) => {
      // Digitando no chat (ou em qualquer campo), a tecla é do dono.
      if (ehCampoDeTexto(evento.target)) return;
      const teclas = teclasRef.current;
      if (!deveInterceptar(evento, teclas)) return;
      const alvo = teclaDoCode(evento.code, teclas);
      const atual = fluxo.current;
      if (!alvo || !atual || !atual.aberto) return;
      evento.preventDefault();
      atual.enviar(linhaDoEvento('apertar', alvo.tecla, pacoteRef.current));
      pressionadas.current.add(alvo.tecla);
    };
    const aoSoltar = (evento: KeyboardEvent) => {
      // Sem olhar onde está o foco: a tecla que esta página abaixou tem de ser
      // solta mesmo que o dono tenha clicado no chat antes de largar.
      const alvo = teclaDoCode(evento.code, teclasRef.current);
      const atual = fluxo.current;
      if (!alvo || !atual || !atual.aberto) return;
      if (!pressionadas.current.has(alvo.tecla)) return;
      evento.preventDefault();
      atual.enviar(linhaDoEvento('soltar', alvo.tecla, pacoteRef.current));
      pressionadas.current.delete(alvo.tecla);
    };
    window.addEventListener('keydown', aoApertar);
    window.addEventListener('keyup', aoSoltar);
    return () => {
      window.removeEventListener('keydown', aoApertar);
      window.removeEventListener('keyup', aoSoltar);
    };
  }, [ligado]);

  const trocarFoto = useCallback((url: string, vez: number) => {
    if (fotoAtual.current) URL.revokeObjectURL(fotoAtual.current);
    fotoAtual.current = url;
    setFoto({ url, vez });
    setFotoErro('');
  }, []);

  const fecharFoto = useCallback(() => {
    if (fotoAtual.current) URL.revokeObjectURL(fotoAtual.current);
    fotoAtual.current = null;
    setFoto(null);
    setFotoErro('');
  }, []);

  // A foto é um recurso temporário do navegador: some junto com a tela.
  useEffect(
    () => () => {
      if (fotoAtual.current) URL.revokeObjectURL(fotoAtual.current);
      fotoAtual.current = null;
    },
    [],
  );

  const verFoto = useCallback(async () => {
    setFotoErro('');
    try {
      trocarFoto(await baixarFotoDaTela(Date.now()), Date.now());
    } catch (falha) {
      setFotoErro(mensagem(falha));
    }
  }, [trocarFoto]);

  // ── o editor ──────────────────────────────────────────────────────────────
  const abrirEditor = useCallback(
    (itens: ItemRascunho[], novoModo: 'layout' | 'tecla', pacoteAlvo: string, nomeInicial = '') => {
      setRascunho(itens);
      setModo(novoModo);
      setPacoteDoRascunho(pacoteAlvo);
      setNome(nomeInicial);
      setSelecionado(itens[0]?.id ?? '');
      setAjuste('centro');
      setCampo({});
    },
    [],
  );

  const fecharEditor = useCallback(() => {
    setRascunho([]);
    setModo(null);
    setSelecionado('');
    setNome('');
  }, []);

  const mudarItem = useCallback((id: string, mudanca: (item: ItemRascunho) => ItemRascunho) => {
    setRascunho((atual) => atual.map((item) => (item.id === id ? mudanca(item) : item)));
  }, []);

  const trocarTipo = useCallback(
    (id: string) => {
      mudarItem(id, (item) => {
        if (item.tipo === 'analogico') return { ...item, tipo: 'botao' as const, destino: undefined };
        return { ...item, tipo: 'analogico' as const, destino: destinoPadrao(item.tecla, item.fx, item.fy) };
      });
      setAjuste('centro');
    },
    [mudarItem],
  );

  const tirarItem = useCallback(
    (id: string) => {
      const resto = rascunho.filter((item) => item.id !== id);
      setRascunho(resto);
      setSelecionado(resto[0]?.id ?? '');
    },
    [rascunho],
  );

  const acrescentar = useCallback(() => {
    proximoId.current += 1;
    const id = `novo-${proximoId.current}`;
    setRascunho((atual) => [
      ...atual,
      { id, tecla: '', tipo: 'botao' as const, fx: 0.5, fy: 0.5, origem: 'acrescentada' },
    ]);
    setSelecionado(id);
    setAjuste('centro');
  }, []);

  const clicarNaFoto = useCallback(
    (evento: MouseEvent<HTMLImageElement>) => {
      const retangulo = evento.currentTarget.getBoundingClientRect();
      const ponto = pontoDoClique(evento.clientX, evento.clientY, retangulo);
      if (rascunho.length > 0) {
        // Com o editor aberto, o clique ajusta o controle selecionado: o
        // centro, ou a direção do analógico.
        mudarItem(selecionado, (item) =>
          item.tipo === 'analogico' && ajuste === 'destino'
            ? { ...item, destino: ponto }
            : { ...item, fx: ponto.fx, fy: ponto.fy },
        );
        return;
      }
      if (!appNaTela) return;
      // Sem editor, um clique na imagem começa um botão novo naquele ponto.
      proximoId.current += 1;
      const id = `novo-${proximoId.current}`;
      abrirEditor(
        [{ id, tecla: '', tipo: 'botao', fx: ponto.fx, fy: ponto.fy, origem: 'apontada' }],
        'tecla',
        pacote,
      );
    },
    [appNaTela, abrirEditor, ajuste, mudarItem, pacote, rascunho.length, selecionado],
  );

  const aplicar = useCallback(async () => {
    const problema = validarRascunho(rascunho);
    if (problema) {
      setRecado({ texto: problema, ok: false });
      return;
    }
    setOcupado('montar');
    try {
      // A `origem` é só da tela: o servidor não a recebe.
      const teclas = rascunho.map(({ tecla, tipo, fx, fy, destino, substitui }) => ({
        tecla,
        tipo,
        fx,
        fy,
        ...(tipo === 'analogico' && destino ? { destino } : {}),
        ...(substitui ? { substitui } : {}),
      }));
      const feito = await montarLayout(pacoteDoRascunho, teclas, nome.trim() || undefined);
      const analogicas = feito.teclas.filter((item) => item.tipo === 'analogico').length;
      setRecado({
        texto:
          modo === 'layout'
            ? `Montei o layout de ${feito.nome}: ${feito.salvas} teclas, ${analogicas} delas no analógico. `
              + 'As teclas que você já tinha e não entraram na lista continuam como estavam.'
            : `Guardei: no jogo ${feito.nome}, a tecla ${feito.teclas.find((item) => item.tecla.toUpperCase() === teclas[0].tecla.trim().toUpperCase())?.rotulo ?? teclas[0].tecla} `
              + `toca o ponto (${Math.round(teclas[0].fx * 100)}%, ${Math.round(teclas[0].fy * 100)}%) da tela.`,
        ok: true,
      });
      fecharEditor();
      await atualizar();
    } catch (falha) {
      setRecado({ texto: mensagem(falha), ok: false });
    } finally {
      setOcupado('');
    }
  }, [atualizar, fecharEditor, modo, nome, pacoteDoRascunho, rascunho]);

  // ── o que o dono pede ─────────────────────────────────────────────────────
  const aprender = useCallback(async () => {
    setAprendendo(true);
    aprendendoRef.current = true;
    setRecado(null);
    setFotoErro('');
    try {
      const achado = await aprenderToque(25);
      const analogico = achado.sugestao === 'analogico';
      proximoId.current += 1;
      abrirEditor(
        [
          {
            id: `novo-${proximoId.current}`,
            tecla: '',
            tipo: achado.sugestao,
            // No analógico, o centro é onde o dedo encostou e a direção é onde
            // ele parou; num botão, é o próprio ponto.
            fx: analogico ? achado.inicio.fx : achado.fx,
            fy: analogico ? achado.inicio.fy : achado.fy,
            ...(analogico ? { destino: { fx: achado.fx, fy: achado.fy } } : {}),
            origem: 'aprendida',
          },
        ],
        'tecla',
        achado.pacote,
      );
      setRecado({
        texto: analogico
          ? 'Você arrastou: parece o analógico. O centro é onde o dedo encostou e a direção é onde ele parou. Confira na imagem e escolha a tecla.'
          : 'Achei o toque. Confira a mira na imagem e escolha a tecla.',
        ok: true,
      });
      try {
        trocarFoto(await baixarFotoDaTela(Date.now()), Date.now());
      } catch (falha) {
        // O ponto vale mesmo sem a foto: o dono ainda pode salvar a tecla.
        setFotoErro(mensagem(falha));
      }
    } catch (falha) {
      setRecado({ texto: mensagem(falha), ok: false });
    } finally {
      setAprendendo(false);
      aprendendoRef.current = false;
    }
  }, [abrirEditor, trocarFoto]);

  const montarSozinho = useCallback(async () => {
    setOcupado('layout');
    setRecado(null);
    setFotoErro('');
    try {
      const proposta = await verLayout();
      const itens: ItemRascunho[] = proposta.teclas.map((item) => {
        proximoId.current += 1;
        return { ...item, id: `layout-${proximoId.current}` };
      });
      if (itens.length === 0) {
        setRecado({ texto: proposta.resposta || 'Não achei nenhum controle na tela.', ok: false });
        return;
      }
      abrirEditor(itens, 'layout', proposta.pacote, proposta.nome);
      setRecado({ texto: proposta.resposta, ok: true });
      try {
        trocarFoto(await baixarFotoDaTela(Date.now()), Date.now());
      } catch (falha) {
        setFotoErro(mensagem(falha));
      }
    } catch (falha) {
      setRecado({ texto: mensagem(falha), ok: false });
    } finally {
      setOcupado('');
    }
  }, [abrirEditor, trocarFoto]);

  const editar = useCallback(
    (item: TeclaAprendida) => {
      proximoId.current += 1;
      abrirEditor(
        [
          {
            id: `editar-${proximoId.current}`,
            tecla: item.tecla,
            tipo: item.tipo,
            fx: item.fx,
            fy: item.fy,
            ...(item.destino ? { destino: item.destino } : {}),
            origem: 'salva',
            substitui: item.tecla,
          },
        ],
        'tecla',
        pacote,
      );
      setRecado({ texto: `Mude o que quiser na tecla ${item.rotulo} e salve.`, ok: true });
    },
    [abrirEditor, pacote],
  );

  const testar = useCallback(
    async (teclaAlvo: string) => {
      setOcupado(`testar:${teclaAlvo}`);
      try {
        const feito = await tocarTecla(pacote, teclaAlvo);
        setRecado({
          texto: `Toque dado: ${feito.tecla} em (${feito.x}, ${feito.y}). Veja a bolinha na tela do celular.`,
          ok: true,
        });
      } catch (falha) {
        setRecado({ texto: mensagem(falha), ok: false });
      } finally {
        setOcupado('');
      }
    },
    [pacote],
  );

  const apagar = useCallback(
    async (pacoteAlvo: string, teclaAlvo?: string) => {
      setOcupado(`esquecer:${pacoteAlvo}:${teclaAlvo ?? ''}`);
      try {
        await esquecer(pacoteAlvo, teclaAlvo);
        setRecado({
          texto: teclaAlvo
            ? `Esqueci a tecla ${teclaAlvo} do jogo ${pacoteAlvo}.`
            : `Esqueci o jogo ${pacoteAlvo} e todas as suas teclas.`,
          ok: true,
        });
        await atualizar();
      } catch (falha) {
        setRecado({ texto: mensagem(falha), ok: false });
      } finally {
        setOcupado('');
      }
    },
    [atualizar],
  );

  const ligar = useCallback(async () => {
    setOcupado('ligar');
    try {
      const estado = await ligarControles();
      setRecado({
        texto: estado.ligado ? 'Controles ligados.' : 'Não consegui ligar os controles.',
        ok: estado.ligado,
      });
      await atualizar();
    } catch (falha) {
      setRecado({ texto: mensagem(falha), ok: false });
    } finally {
      setOcupado('');
    }
  }, [atualizar]);

  const desligar = useCallback(async () => {
    setOcupado('desligar');
    try {
      await desligarControles();
      setRecado({ texto: 'Controles desligados. O teclado do PC voltou ao normal.', ok: true });
      await atualizar();
    } catch (falha) {
      setRecado({ texto: mensagem(falha), ok: false });
    } finally {
      setOcupado('');
    }
  }, [atualizar]);

  const ouvirTeclado = useCallback(async () => {
    setOcupado('teclado');
    setRecado({ texto: 'Aperte uma tecla agora (10 s)…', ok: true });
    try {
      const ouvido = await testarTeclado();
      setRecado(
        ouvido.ok
          ? { texto: `Ouvi a tecla ${ouvido.tecla}.`, ok: true }
          : { texto: ouvido.erro || 'Não ouvi nada.', ok: false },
      );
    } finally {
      setOcupado('');
    }
  }, []);

  const sessao = relatorio?.sessao;
  const itemSelecionado = rascunho.find((item) => item.id === selecionado);
  // A tecla que o rascunho vai gravar por cima sai da lista das salvas: senão
  // a imagem mostraria duas miras para a mesma tecla.
  const emEdicao = new Set(
    rascunho
      .flatMap((item) => [item.substitui, item.tecla])
      .filter((tecla): tecla is string => Boolean(tecla))
      .map((tecla) => tecla.trim().toUpperCase()),
  );
  const marcas: Marca[] = [
    ...teclasDoJogo
      .filter((item) => !emEdicao.has(item.tecla.trim().toUpperCase()))
      .map((item) => ({
        chave: `tecla:${item.tecla}`,
        rotulo: item.rotulo,
        fx: item.fx,
        fy: item.fy,
        titulo: `Tecla ${item.rotulo}`,
        classe: 'salva',
        destino: item.destino,
      })),
    ...rascunho.map((item) => ({
      chave: `rascunho:${item.id}`,
      rotulo: item.tecla || '+',
      fx: item.fx,
      fy: item.fy,
      titulo: item.tipo === 'analogico' ? 'Analógico (centro)' : 'Botão',
      classe: item.id === selecionado ? 'nova selecionada' : 'nova',
      destino: item.tipo === 'analogico' ? item.destino : undefined,
    })),
  ];
  const setas = marcas.filter((marca): marca is Marca & { destino: PontoNaTela } => Boolean(marca.destino));

  return (
    <section className="aparelho-jogo" aria-label="Jogo no celular">
      <div className="aparelho-jogo-titulo">
        <Gamepad2 size={15} />
        <strong>Jogo no celular</strong>
        <button
          className="button"
          onClick={() => void atualizar()}
          disabled={Boolean(ocupado) || aprendendo}
          title="Lê de novo o que está na frente da tela do celular."
        >
          <RefreshCw size={14} /> Atualizar
        </button>
      </div>
      <p className="aparelho-opcoes-dica">
        O JARVIS reconhece o app que está na frente da tela do celular e adapta os controles a ele: cada
        tecla do PC que você escolher vira um toque no botão do jogo. Ele também vê o layout do jogo e monta
        sozinho — e o que você quiser mudar, você muda.
      </p>

      {erro && (
        <p className="aparelho-jogo-aviso">
          <AlertTriangle size={14} /> {erro}
        </p>
      )}
      {!relatorio && !erro && <p className="aparelho-jogo-aviso">Lendo o que está na tela do celular…</p>}
      {relatorio && !relatorio.ok && (
        <p className="aparelho-jogo-aviso">
          <AlertTriangle size={14} /> {relatorio.erro || 'Não consegui ler a tela do celular.'}
        </p>
      )}
      {relatorio?.ok && !relatorio.pacote && (
        <p className="aparelho-jogo-aviso">Não há nenhum app aberto na tela do celular.</p>
      )}
      {relatorio?.ok && relatorio.doSistema && (
        <p className="aparelho-jogo-aviso">
          O que está na frente da tela é a barra do sistema (ou o teclado). Abra o jogo.
        </p>
      )}
      {appNaTela && relatorio && (
        <p className="aparelho-jogo-app">
          Na tela do celular: <strong>{relatorio.nome}</strong> <code>{relatorio.pacote}</code>{' '}
          <span className={relatorio.reconhecido ? 'aparelho-selo' : 'aparelho-selo apagado'}>
            {relatorio.reconhecido ? 'controles aprendidos' : 'ainda sem controles'}
          </span>
        </p>
      )}

      <div className="aparelho-jogo-acoes">
        <button
          className="button button-primary"
          onClick={() => void montarSozinho()}
          disabled={!appNaTela || aprendendo || Boolean(ocupado)}
          title="Tira uma foto da tela do jogo, vê onde estão o analógico e os botões e monta as teclas para você conferir."
        >
          <Wand2 size={15} /> {ocupado === 'layout' ? 'Olhando a tela do jogo…' : 'Montar sozinho'}
        </button>
        <button
          className="button"
          onClick={() => void aprender()}
          disabled={!appNaTela || aprendendo || Boolean(ocupado)}
          title="Espera você tocar num botão do jogo (ou arrastar o analógico) e lê o caminho do dedo."
        >
          <Crosshair size={15} /> {aprendendo ? 'Esperando o seu toque…' : 'Aprender do meu toque'}
        </button>
        <button
          className="button"
          onClick={verFoto}
          disabled={!relatorio?.ok || aprendendo}
          title="Mostra uma foto da tela do celular para você apontar o botão."
        >
          <Imagem size={15} /> Ver a tela do celular
        </button>
      </div>
      {aprendendo && (
        <p className="aparelho-jogo-espera" role="status">
          <RefreshCw size={14} className="girando" /> Estou de olho no aparelho: toque no botão do jogo e{' '}
          <strong>segure por um segundo</strong> (no analógico, encoste no centro, arraste até a direção e
          segure). O aparelho só me conta o toque enquanto o dedo está na tela.
        </p>
      )}

      {foto && (
        <div className="aparelho-jogo-foto">
          <div className="aparelho-jogo-moldura">
            <img
              src={foto.url}
              alt="Foto da tela do celular"
              draggable={false}
              onClick={clicarNaFoto}
            />
            {setas.length > 0 && (
              <svg className="aparelho-jogo-setas" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                {setas.map((seta) => (
                  <line
                    key={seta.chave}
                    x1={seta.fx * 100}
                    y1={seta.fy * 100}
                    x2={seta.destino.fx * 100}
                    y2={seta.destino.fy * 100}
                    className={seta.classe.includes('nova') ? 'nova' : 'salva'}
                  />
                ))}
              </svg>
            )}
            {marcas.map((marca) => (
              <span
                key={marca.chave}
                className={`aparelho-jogo-mira ${marca.classe}`}
                style={{ left: `${marca.fx * 100}%`, top: `${marca.fy * 100}%` }}
                title={marca.titulo}
              >
                {marca.rotulo}
              </span>
            ))}
            {setas.map((seta) => (
              <span
                key={`${seta.chave}:destino`}
                className={`aparelho-jogo-destino ${seta.classe.includes('nova') ? 'nova' : 'salva'}`}
                style={{ left: `${seta.destino.fx * 100}%`, top: `${seta.destino.fy * 100}%` }}
                title="Direção do analógico"
              />
            ))}
          </div>
          <p className="aparelho-opcoes-dica">
            {rascunho.length > 0
              ? 'Clique na imagem para ajustar o controle selecionado.'
              : appNaTela
                ? 'Clique na imagem para marcar um botão (ou para escolher um botão sem tocar no celular).'
                : 'Abra o jogo no celular para poder apontar um botão.'}{' '}
            <button className="button" onClick={fecharFoto}>
              <X size={13} /> Fechar a imagem
            </button>{' '}
            {/* 0.105.0 — a foto inteira (a tela de verdade, sem as miras) para o
                dono guardar ou mandar: é por ela que o JARVIS aprende a ver o
                layout de um jogo novo. */}
            <a className="button" href={foto.url} download="tela-do-celular.png">
              <Download size={13} /> Baixar a foto
            </a>
          </p>
          {fotoErro && (
            <p className="aparelho-jogo-aviso">
              <AlertTriangle size={14} /> {fotoErro}
            </p>
          )}
        </div>
      )}

      {rascunho.length > 0 && (
        <div className="aparelho-jogo-salvar">
          <h4>{modo === 'layout' ? 'O que o JARVIS montou' : 'Tecla do jogo'}</h4>
          <p className="aparelho-opcoes-dica">
            {modo === 'layout'
              ? 'Confira na imagem: o que não for controle, tire; o que faltar, acrescente. O que você já usava continua na mesma tecla. Nada é gravado até você aplicar.'
              : 'Escolha a tecla do PC e confira o ponto na imagem. Clique na imagem para ajustar.'}
          </p>
          <ul className="aparelho-jogo-rascunho">
            {rascunho.map((item) => (
              <li key={item.id} className={item.id === selecionado ? 'selecionado' : ''}>
                <button
                  className="button"
                  onClick={() => setSelecionado(item.id)}
                  title="Selecionar este controle para ajustar na imagem."
                >
                  {item.id === selecionado ? <CheckCircle2 size={13} /> : <Crosshair size={13} />}
                  {item.tipo === 'analogico' ? 'Analógico' : 'Botão'}
                </button>
                <CampoDeTecla
                  valor={item.tecla}
                  aoMudar={(tecla) => mudarItem(item.id, (atual) => ({ ...atual, tecla }))}
                  modo={campo[item.id] ?? 'capturar'}
                  aoTrocarModo={() =>
                    setCampo((atual) => ({
                      ...atual,
                      [item.id]: (atual[item.id] ?? 'capturar') === 'capturar' ? 'digitar' : 'capturar',
                    }))
                  }
                />
                <button
                  className="button"
                  onClick={() => trocarTipo(item.id)}
                  title="Um botão é um toque parado; um analógico desce no centro e desliza até a direção."
                >
                  {item.tipo === 'analogico' ? 'Virar botão' : 'Virar analógico'}
                </button>
                <small>
                  {Math.round(item.fx * 100)}% × {Math.round(item.fy * 100)}%
                  {item.origem === 'mantida' && ' · tecla que você já usava'}
                  {item.origem === 'aprendida' && ' · do seu toque'}
                  {item.origem === 'sugerida' && ' · sugerida'}
                </small>
                {modo === 'layout' && (
                  <button className="button" onClick={() => tirarItem(item.id)} title="Tirar este controle.">
                    <X size={13} /> Tirar
                  </button>
                )}
              </li>
            ))}
          </ul>
          {itemSelecionado?.tipo === 'analogico' && (
            <div className="aparelho-jogo-acoes">
              <span>O clique na imagem ajusta:</span>
              <button
                className={ajuste === 'centro' ? 'button button-primary' : 'button'}
                onClick={() => setAjuste('centro')}
              >
                o centro
              </button>
              <button
                className={ajuste === 'destino' ? 'button button-primary' : 'button'}
                onClick={() => setAjuste('destino')}
              >
                a direção
              </button>
            </div>
          )}
          <label className="field">
            <span>Nome do jogo (opcional)</span>
            <input
              value={nome}
              onChange={(evento) => setNome(evento.target.value)}
              placeholder="ex.: Luta 3D"
              maxLength={60}
            />
          </label>
          <div className="aparelho-jogo-acoes">
            <button
              className="button button-primary"
              onClick={() => void aplicar()}
              disabled={ocupado === 'montar'}
            >
              <CheckCircle2 size={15} />{' '}
              {ocupado === 'montar' ? 'Gravando…' : modo === 'layout' ? 'Aplicar layout' : 'Salvar tecla'}
            </button>
            {modo === 'layout' && (
              <button className="button" onClick={acrescentar} title="Acrescenta um botão; depois clique na imagem para posicioná-lo.">
                + Acrescentar botão
              </button>
            )}
            <button className="button" onClick={fecharEditor}>
              Cancelar
            </button>
          </div>
        </div>
      )}

      {relatorio?.reconhecido && (
        <div className="aparelho-jogo-teclas">
          <h4>Teclas de {relatorio.nome}</h4>
          <ul>
            {relatorio.teclas.map((item) => (
              <li key={item.tecla}>
                <Keyboard size={14} />
                <strong>{item.rotulo}</strong>
                <small>
                  {item.tipo === 'analogico' ? 'analógico · ' : ''}
                  {Math.round(item.fx * 100)}% × {Math.round(item.fy * 100)}%
                </small>
                <button
                  className="button"
                  onClick={() => void testar(item.tecla)}
                  disabled={!ligado || Boolean(ocupado)}
                  title={ligado ? 'Dá um toque nesse ponto.' : 'Ligue os controles para testar.'}
                >
                  Testar
                </button>
                <button
                  className="button"
                  onClick={() => editar(item)}
                  disabled={Boolean(ocupado) || aprendendo}
                  title="Trocar a tecla, o tipo (botão ou analógico) ou a posição."
                >
                  <Pencil size={13} /> Mudar
                </button>
                <button
                  className="button"
                  onClick={() => void apagar(relatorio.pacote, item.tecla)}
                  disabled={Boolean(ocupado)}
                  title="Apaga esta tecla."
                >
                  <Trash2 size={13} /> Esquecer
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="aparelho-jogo-controles">
        <h4>Controles</h4>
        {!ligado ? (
          <>
            <div className="aparelho-jogo-acoes">
              <button className="button button-primary" onClick={() => void ligar()} disabled={Boolean(ocupado)}>
                <Power size={15} /> {ocupado === 'ligar' ? 'Ligando…' : 'Ligar controles'}
              </button>
            </div>
            <p className="aparelho-opcoes-dica">
              Abre a conexão de toque com o celular e, no Windows, passa a ouvir o teclado do PC. Enquanto o
              jogo estiver na tela do celular, as teclas aprendidas viram toque — e o resto do teclado continua
              normal.
            </p>
          </>
        ) : (
          <>
            <p className="aparelho-jogo-linha">
              <CheckCircle2 size={14} /> Controles ligados em <code>{sessao?.serial}</code>.
            </p>
            <p className="aparelho-jogo-linha">
              <Keyboard size={14} />{' '}
              {sessao?.teclado === 'gancho'
                ? 'Teclado do PC: ouvido pelo JARVIS, mesmo com a janela do espelho na frente.'
                : `Teclado do PC: só com esta página em foco. ${sessao?.tecladoErro ?? ''}`}
            </p>
            <p className="aparelho-jogo-linha">
              Teclas ativas:{' '}
              {sessao?.teclasAtivas.length ? sessao.teclasAtivas.join(', ') : 'nenhuma — abra o jogo no celular'}
            </p>
            {sessao?.erro && (
              <p className="aparelho-jogo-aviso">
                <AlertTriangle size={14} /> {sessao.erro}
              </p>
            )}
            <div className="aparelho-jogo-acoes">
              <button className="button" onClick={() => void ouvirTeclado()} disabled={Boolean(ocupado)}>
                <Keyboard size={15} /> {ocupado === 'teclado' ? 'Ouvindo…' : 'Testar o teclado'}
              </button>
              <button className="button" onClick={() => void desligar()} disabled={Boolean(ocupado)}>
                <Power size={15} /> {ocupado === 'desligar' ? 'Desligando…' : 'Desligar controles'}
              </button>
            </div>
          </>
        )}
      </div>

      {!!relatorio?.jogos.length && (
        <div className="aparelho-jogo-jogos">
          <h4>Jogos com controles</h4>
          <ul>
            {relatorio.jogos.map((item) => (
              <li key={item.pacote}>
                <strong>{item.nome}</strong>
                <code>{item.pacote}</code>
                <small>{item.teclas.map((tecla) => tecla.rotulo).join(', ') || 'sem teclas'}</small>
                <button
                  className="button"
                  onClick={() => void apagar(item.pacote)}
                  disabled={Boolean(ocupado)}
                  title="Apaga o jogo e todas as suas teclas."
                >
                  <Trash2 size={13} /> Esquecer jogo
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {recado && (
        <p className={recado.ok ? 'aparelho-jogo-recado ok' : 'aparelho-jogo-recado falhou'} role="status">
          {recado.ok ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />} {recado.texto}
        </p>
      )}
    </section>
  );
}
