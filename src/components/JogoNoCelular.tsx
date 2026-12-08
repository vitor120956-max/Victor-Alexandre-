import { useCallback, useEffect, useRef, useState } from 'react';
import type { MouseEvent } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Crosshair,
  Gamepad2,
  Image as Imagem,
  Keyboard,
  Power,
  RefreshCw,
  Trash2,
  X,
} from 'lucide-react';
import {
  FluxoDeTeclas,
  aprenderToque,
  baixarFotoDaTela,
  deveInterceptar,
  desligarControles,
  ehCampoDeTexto,
  esquecer,
  lerJogo,
  ligarControles,
  linhaDoEvento,
  pontoDoClique,
  salvarTecla,
  teclaDoCode,
  testarTeclado,
  tocarTecla,
  type RelatorioDoJogo,
} from '../lib/jogoCelular';

/** De quanto em quanto tempo a tela relê o que está na frente do celular. */
const INTERVALO_DO_ESTADO = 3000;
/** O “ainda estou em foco” que a página manda ao servidor enquanto joga. */
const INTERVALO_DO_FOCO = 3000;

function mensagem(falha: unknown): string {
  return falha instanceof Error ? falha.message : 'Não consegui falar com o servidor.';
}

/**
 * 0.104.0 — o jogo no celular: reconhecer o app da tela e adaptar os controles.
 *
 * O dono pediu: *"faça o jarvis reconhecer o jogo e se adaptar ao meu jogo"*. E
 * escolheu como: a tecla do PC vira toque no botão do jogo, e as posições dos
 * botões são aprendidas do próprio toque dele no aparelho.
 *
 * Esta tela é o caminho para isso:
 *
 * 1. **Reconhecer**: mostra o app que está na frente da tela do celular e se já
 *    há controles aprendidos para ele (o servidor lê o aparelho; a tela só mostra).
 * 2. **Aprender do meu toque**: o dono toca (e segura um segundo) no botão do
 *    jogo; o servidor lê onde o dedo encostou. A mira aparece em cima da foto
 *    da tela do celular, e o dono pode clicar na imagem para ajustar.
 * 3. **Salvar**: liga aquele ponto a uma tecla do PC.
 * 4. **Ligar os controles**: abre a conexão de toque. No Windows, o JARVIS ouve
 *    o teclado do PC mesmo com a janela do espelho na frente. Com esta página em
 *    foco, é ela que cuida das teclas (por uma requisição longa, uma linha por
 *    tecla) — e o dono continua podendo digitar no chat.
 */
export function JogoNoCelular() {
  const [relatorio, setRelatorio] = useState<RelatorioDoJogo | null>(null);
  const [erro, setErro] = useState('');
  const [ocupado, setOcupado] = useState('');
  const [aprendendo, setAprendendo] = useState(false);
  const [ponto, setPonto] = useState<{ fx: number; fy: number } | null>(null);
  const [pacoteDoPonto, setPacoteDoPonto] = useState('');
  const [tecla, setTecla] = useState('');
  const [modoDaTecla, setModoDaTecla] = useState<'capturar' | 'digitar'>('capturar');
  const [nome, setNome] = useState('');
  const [foto, setFoto] = useState<{ url: string; vez: number } | null>(null);
  const [fotoErro, setFotoErro] = useState('');
  /** O endereço temporário da foto mostrada, para liberar quando trocar. */
  const fotoAtual = useRef<string | null>(null);
  const [recado, setRecado] = useState<{ texto: string; ok: boolean } | null>(null);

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

  const aprender = useCallback(async () => {
    setAprendendo(true);
    aprendendoRef.current = true;
    setRecado(null);
    setPonto(null);
    setFotoErro('');
    try {
      const achado = await aprenderToque(25);
      setPonto({ fx: achado.fx, fy: achado.fy });
      setPacoteDoPonto(achado.pacote);
      setRecado({ texto: 'Achei o toque. Confira a mira na imagem e escolha a tecla.', ok: true });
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
  }, [trocarFoto]);

  const verFoto = useCallback(async () => {
    setFotoErro('');
    try {
      trocarFoto(await baixarFotoDaTela(Date.now()), Date.now());
    } catch (falha) {
      setFotoErro(mensagem(falha));
    }
  }, [trocarFoto]);

  const clicarNaFoto = useCallback(
    (evento: MouseEvent<HTMLImageElement>) => {
      if (!appNaTela) return;
      const retangulo = evento.currentTarget.getBoundingClientRect();
      setPonto(pontoDoClique(evento.clientX, evento.clientY, retangulo));
      setPacoteDoPonto(pacote);
    },
    [appNaTela, pacote],
  );

  const salvar = useCallback(async () => {
    if (!ponto || !pacoteDoPonto || !tecla.trim()) return;
    setOcupado('salvar');
    try {
      const salvo = await salvarTecla({
        pacote: pacoteDoPonto,
        tecla: tecla.trim(),
        fx: ponto.fx,
        fy: ponto.fy,
        ...(nome.trim() ? { nome: nome.trim() } : {}),
      });
      setRecado({
        texto: `Guardei: a tecla ${salvo.tecla} toca o ponto (${Math.round(ponto.fx * 100)}%, ${Math.round(ponto.fy * 100)}%) da tela de ${salvo.nome}.`,
        ok: true,
      });
      setPonto(null);
      setTecla('');
      setNome('');
      await atualizar();
    } catch (falha) {
      setRecado({ texto: mensagem(falha), ok: false });
    } finally {
      setOcupado('');
    }
  }, [ponto, pacoteDoPonto, tecla, nome, atualizar]);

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
  const marcas = [
    ...teclasDoJogo.map((item) => ({
      chave: `tecla:${item.tecla}`,
      rotulo: item.rotulo,
      fx: item.fx,
      fy: item.fy,
      titulo: `Tecla ${item.rotulo}`,
      nova: false,
    })),
    ...(ponto ? [{ chave: 'nova', rotulo: '+', fx: ponto.fx, fy: ponto.fy, titulo: 'Ponto novo', nova: true }] : []),
  ];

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
        tecla do PC que você escolher vira um toque no botão do jogo.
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
          className="button"
          onClick={() => void aprender()}
          disabled={!appNaTela || aprendendo || Boolean(ocupado)}
          title="Espera você tocar num botão do jogo e lê onde o dedo encostou."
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
          <strong>segure por um segundo</strong>. O aparelho só me conta o toque enquanto o dedo está na tela.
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
            {marcas.map((marca) => (
              <span
                key={marca.chave}
                className={marca.nova ? 'aparelho-jogo-mira nova' : 'aparelho-jogo-mira'}
                style={{ left: `${marca.fx * 100}%`, top: `${marca.fy * 100}%` }}
                title={marca.titulo}
              >
                {marca.rotulo}
              </span>
            ))}
          </div>
          <p className="aparelho-opcoes-dica">
            {appNaTela
              ? 'Clique na imagem para ajustar o ponto (ou para escolher um botão sem tocar no celular).'
              : 'Abra o jogo no celular para poder apontar um botão.'}{' '}
            <button className="button" onClick={fecharFoto}>
              <X size={13} /> Fechar a imagem
            </button>
          </p>
          {fotoErro && (
            <p className="aparelho-jogo-aviso">
              <AlertTriangle size={14} /> {fotoErro}
            </p>
          )}
        </div>
      )}

      {ponto && (
        <div className="aparelho-jogo-salvar">
          <p>
            Ponto em <strong>{Math.round(ponto.fx * 100)}%</strong> da largura e{' '}
            <strong>{Math.round(ponto.fy * 100)}%</strong> da altura, no app <code>{pacoteDoPonto}</code>.
          </p>
          <div className="aparelho-jogo-acoes">
            <button
              className={modoDaTecla === 'capturar' ? 'button button-primary' : 'button'}
              onClick={() => setModoDaTecla('capturar')}
              title="Aperte a tecla e o JARVIS a captura."
            >
              Apertar a tecla
            </button>
            <button
              className={modoDaTecla === 'digitar' ? 'button button-primary' : 'button'}
              onClick={() => setModoDaTecla('digitar')}
              title="Escreva o nome da tecla (ex.: seta para cima)."
            >
              Digitar o nome
            </button>
          </div>
          <label className="field">
            <span>Tecla do PC</span>
            {modoDaTecla === 'capturar' ? (
              <input
                value={tecla}
                readOnly
                onKeyDown={(evento) => {
                  evento.preventDefault();
                  setTecla(evento.code);
                }}
                placeholder="aperte a tecla (J, espaço, seta…)"
              />
            ) : (
              <input
                value={tecla}
                onChange={(evento) => setTecla(evento.target.value)}
                placeholder="ex.: J, espaço, seta para cima"
                maxLength={40}
              />
            )}
          </label>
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
              onClick={() => void salvar()}
              disabled={!tecla.trim() || ocupado === 'salvar'}
            >
              <CheckCircle2 size={15} /> {ocupado === 'salvar' ? 'Salvando…' : 'Salvar tecla'}
            </button>
            <button className="button" onClick={() => setPonto(null)}>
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
