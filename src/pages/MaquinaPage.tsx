import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  ChevronDown,
  Cpu,
  Gamepad2,
  HardDriveDownload,
  ListTree,
  Monitor,
  RefreshCw,
  ShieldCheck,
  ShieldQuestion,
  Smartphone,
  Sparkles,
  Undo2,
  Zap,
  Trash2,
  Stethoscope,
  Usb,
  Volume2,
  Wrench,
} from 'lucide-react';
import type { SkillExecution } from '../lib/api';
import { JogoNoCelular } from '../components/JogoNoCelular';
import { useApp } from '../context/AppContext';
import { lerOpcoesDoEspelho, lerSaudeDoEspelho, type EstadoDoEspelho, type Orientacao, type Teclado } from '../lib/opcoesEspelho';
import '../maquina.css';

type Veredito = 'essencial' | 'driver' | 'sobra' | 'cuidado' | 'proprio';

/** 0.102.0 — um passo do relatório do teste do toque. */
type PassoDoTeste = { nome: string; ok: boolean; detalhe: string; ms: number };

type Linha = {
  nome: string;
  processo?: string;
  memoria_mb: number;
  pid?: number;
  o_que_e?: string;
  se_parar?: string;
  como_parar?: string;
  como_desfazer?: string;
  inicio?: string;
  ganho?: string;
  risco?: string;
};

type Relatorio = {
  sistema?: string;
  lido?: boolean;
  motivo?: string;
  processos_lidos?: number;
  memoria_total_mb?: number;
  grupos?: Partial<Record<Veredito, Linha[]>>;
  rotulos?: Partial<Record<Veredito, string>>;
  desconhecidos?: { nome: string; memoria_mb: number }[];
  desconhecidos_total?: number;
  ganho_sobra_mb?: number;
  ganho_driver_mb?: number;
  resumo?: string;
  aviso?: string;
  inicio?: { nome: string; comando: string; local?: string }[];
  nvidia?: {
    pergunta?: string;
    resposta?: string;
    como_parar?: string;
    como_voltar?: string;
    para_nao_voltar?: string;
  };
};

type Ferramenta = {
  id: string;
  nome: string;
  tamanho_mb: number;
  licenca: string;
  url: string;
  para_que: string;
  libera_skill?: string;
  admin?: boolean;
  nota?: string;
  presente?: boolean;
};

type Catalogo = {
  ferramentas?: Ferramenta[];
  total?: number;
  presentes?: number;
  tamanho_total_mb?: number;
  nao_portatil?: { nome: string; por_que: string }[];
  onde?: { caminho?: string; unidade?: string; removivel?: boolean };
  regra?: string;
};

type ItemLimpeza = {
  id?: string;
  pacote?: string;
  nome: string;
  servico?: string;
  tarefa?: string;
  veredito: 'sobra' | 'cuidado' | 'essencial';
  o_que_e: string;
  se_remover?: string;
  se_parar?: string;
  tamanho_estimado_mb?: number;
  tamanho_mb?: number | null;
  ganho?: string;
  estado?: string;
  comando: string;
  desfazer: string;
};

type Debloat = {
  lido?: boolean;
  motivo?: string;
  apps?: { apps?: ItemLimpeza[]; sobras?: number; estimado_sobra_mb?: number; nao_classificados?: string[]; nao_classificados_total?: number } | ItemLimpeza[];
  servicos?: ItemLimpeza[];
  tarefas?: ItemLimpeza[];
  espaco?: ItemLimpeza[];
  rotulos?: Record<string, string>;
  plano?: {
    script?: string;
    restaurar?: string;
    resumo?: string;
    linhas_comando?: number;
    aviso?: string;
    apps?: string[];
    tarefas?: string[];
    servicos?: string[];
    espaco?: string[];
  };
};

type Plano = {
  etapas?: Ferramenta & { acumulado_mb?: number; baixar_de?: string }[];
  tamanho_total_mb?: number;
  ja_tem?: string[];
  como_baixar?: string;
  aviso?: string;
  onde?: { caminho?: string; removivel?: boolean };
};

type AcaoFeita = {
  id?: string;
  tipo?: string;
  nome?: string;
  comando?: string;
  ok?: boolean;
  saida?: string;
  ganho?: string;
  desfazer?: string;
  /** 0.75.0: a causa curta (“admin”, “sumiu”…) e a frase pronta. */
  causa?: string;
  motivo?: string;
};

type ResultadoArrumar = {
  executado?: boolean;
  resumo?: string;
  feitas?: number;
  falhas?: number;
  diario?: string;
  acoes?: AcaoFeita[];
  lido?: boolean;
  motivo?: string;
  total?: number;
  desfeito?: boolean;
  numero?: number;
  instantaneo?: string;
  ponto_de_restauracao?: { criado?: boolean; motivo?: string };
  como_voltar_tudo?: string;
  sem_volta?: string[];
  // 0.75.0: o "por que falhou" vem nomeado, em vez de "o diário diz qual".
  falhas_por_causa?: Record<string, number>;
  nao_feitas?: { nome?: string; tipo?: string; comando?: string; motivo?: string; causa?: string; saida?: string }[];
  como_resolver?: string;
  elevado?: boolean | null;
  precisam_admin?: number;
  aviso_admin?: string;
  ousado?: boolean;
};

const ORDEM: Veredito[] = ['sobra', 'driver', 'cuidado', 'essencial', 'proprio'];

const EXPLICACAO: Record<Veredito, string> = {
  sobra: 'Pode fechar. Devolve RAM e não tira função que você usa.',
  driver: 'Peça do driver. Fechar não muda imagem nem FPS — tira o painel e o ShadowPlay.',
  cuidado: 'Funciona, mas fechar atrapalha: aba aberta, índice de busca, proteção.',
  essencial: 'Não feche. O Windows cai ou a sessão termina.',
  proprio: 'Do próprio JARVIS. Fechar derruba esta interface.',
};

const num = (valor: unknown, padrao = 0) => (typeof valor === 'number' && Number.isFinite(valor) ? valor : padrao);
const lista = <T,>(valor: unknown): T[] => (Array.isArray(valor) ? (valor as T[]) : []);
const mb = (valor: unknown) => {
  const n = num(valor);
  return n >= 1024 ? `${(n / 1024).toFixed(1)} GB` : `${Math.round(n)} MB`;
};

type Aparelho = {
  serial: string;
  nome?: string;
  estado?: string;
  por?: string;
  pronto?: boolean;
};

type Vizinho = {
  ip?: string;
  nome?: string;
  mac?: string;
  fabricante?: string;
};

export function MaquinaPage() {
  const { backendOnline, executeSkill, pushToast, hostToken } = useApp();
  const [painel, setPainel] = useState<'processos' | 'pendrive' | 'limpeza' | 'celular'>('processos');
  // 0.98.2 — o QR de pareamento vive aqui, e não no chat, por um motivo prático:
  // o chat mostra texto, e um QR dentro de um bloco de texto não é escaneável.
  // 0.99.6 — a lista de aparelhos, como no Bluetooth do Windows: o aparelho
  // aparece, você clica e conecta. O QR continua, mas é o caminho de quando o
  // celular **não** se anuncia — com a lista, o caso comum é um clique.
  const [aparelhos, setAparelhos] = useState<Aparelho[]>([]);
  const [vizinhos, setVizinhos] = useState<Vizinho[]>([]);
  const [listaBusy, setListaBusy] = useState(false);
  const [listaErro, setListaErro] = useState('');
  const [listaResumo, setListaResumo] = useState('');
  /** 0.99.25 — a versão do scrcpy tem de estar na TELA, não só na resposta.
   *  O dono chegou a perguntar "então atualizou?" — se o número não aparece,
   *  ele não tem como saber, e a resposta vira confiança em mim. */
  const [ferramentasCelular, setFerramentasCelular] = useState<{
    /** 0.99.26 — o caminho, para a linha da versão saber que o scrcpy existe
     *  mesmo quando o número não pôde ser medido (antes ela sumia). */
    scrcpy?: string;
    versao_scrcpy?: string;
    scrcpy_suporta_android_16?: boolean | null;
    nota?: string;
  } | null>(null);
  const [conectando, setConectando] = useState('');
  /** 0.103.0 — a saúde do espelho: taxa de quadros, quedas e reaberturas. */
  const [saudeEspelho, setSaudeEspelho] = useState<EstadoDoEspelho | null>(null);
  const [qr, setQr] = useState<{ imagem: string; passos: string; aviso: string; texto: string } | null>(null);

  // Quem o `adb` alcança e quem está no roteador. Uma varredura de mDNS leva
  // alguns segundos, por isso o botão próprio em vez de carregar junto da tela.
  const procurarAparelhos = useCallback((silencioso = false) => {
    if (!silencioso) {
      setListaBusy(true);
      // Procurar de propósito é o "tentar de novo" do dono: o erro anterior
      // sai da tela. A busca silenciosa (ao abrir a aba) não apaga o aviso de
      // uma conexão que acabou de falhar.
      setListaErro('');
    }
    void executeSkill('celular.sem-fio', { acao: 'listar' })
      .then((resposta) => {
        if (!resposta.ok) {
          setListaErro(resposta.error?.message ?? 'Não consegui listar os aparelhos.');
          return;
        }
        const dados = (resposta.result ?? {}) as Record<string, unknown>;
        setAparelhos(Array.isArray(dados.conectados) ? (dados.conectados as Aparelho[]) : []);
        setVizinhos(Array.isArray(dados.na_rede) ? (dados.na_rede as Vizinho[]) : []);
        setListaResumo(String(dados.resumo ?? ''));
      })
      .catch((erro: unknown) => setListaErro(erro instanceof Error ? erro.message : 'Falha ao listar.'))
      .finally(() => setListaBusy(false));
  }, [executeSkill]);

  // 0.99.26 — a versão do scrcpy em chamada **própria**, fora do `procurarAparelhos`.
  // Ele é chamado a cada 2 s enquanto o celular está conectado: pendurar o
  // status ali multiplicava a leitura por minuto e, junto com a medição por
  // `subprocess`, derrubou a página com "a skill excedeu o tempo limite".
  const lerFerramentasDoCelular = useCallback(() => {
    void executeSkill('celular.status', {}, { confirmed: true })
      .then((resposta) => {
        const dados = (resposta.result ?? {}) as { ferramentas?: typeof ferramentasCelular };
        if (dados.ferramentas) setFerramentasCelular(dados.ferramentas);
        // 0.101.0 — a orientação é a verdade do aparelho e pode mudar sozinha
        // (o dono gira o celular na mão); o teclado só é lido enquanto ele não
        // escolheu na tela.
        const opcoes = lerOpcoesDoEspelho(dados);
        if (opcoes.orientacao) setOrientacao(opcoes.orientacao);
        if (opcoes.teclado && !tecladoEscolhidoNaTela.current) setTeclado(opcoes.teclado);
        setSaudeEspelho(lerSaudeDoEspelho(dados));
      })
      .catch(() => undefined);
  }, [executeSkill]);

  // O clique no aparelho: é o `conectar` com o `serial` que o próprio `adb`
  // anunciou. Ninguém digita IP, e o endereço vem de quem sabe qual é.
  const conectarAparelho = useCallback((serial: string) => {
    setConectando(serial);
    setListaErro('');
    // O `confirmed` vai no **terceiro argumento**, não dentro dos parâmetros.
    // 0.99.16 — estava dentro do objeto de parâmetros, o servidor nunca o lia, e
    // toda conexão era recusada com "Confirme a gravação antes de executar esta
    // skill": o dono clicava em Conectar e nada acontecia, duas versões seguidas.
    void executeSkill('celular.sem-fio', { acao: 'conectar', endereco: serial }, { confirmed: true })
      .then((resposta) => {
        if (!resposta.ok) {
          setListaErro(resposta.error?.message ?? 'Não consegui conectar.');
          return;
        }
        const dados = (resposta.result ?? {}) as Record<string, unknown>;
        // 0.99.7 — o servidor agora sabe a diferença entre "o adb aceitou o
        // endereço" e "o aparelho está pronto". Se não está, a tela diz **por
        // quê**: antes o botão voltava ao normal como se tivesse dado certo.
        if (dados.ok === false) {
          const motivo = String(dados.motivo ?? 'Não consegui conectar.');
          const dica = String(dados.dica ?? '');
          setListaErro(dica ? `${motivo} ${dica}` : motivo);
          procurarAparelhos(true);
          return;
        }
        pushToast(
          'Celular conectado',
          String(dados.resumo ?? `${serial} conectado. Você já pode espelhar a tela.`),
          'success',
        );
        procurarAparelhos();
      })
      .catch((erro: unknown) => setListaErro(erro instanceof Error ? erro.message : 'Falha ao conectar.'))
      .finally(() => setConectando(''));
  }, [executeSkill, procurarAparelhos, pushToast]);

  // "preparar o celular": baixa platform-tools e scrcpy, com SHA-256 conferido.
  // Só aparece quando o espelhamento disse que falta ferramenta — o dono não
  // deveria precisar saber o nome de uma skill interna para conseguir espelhar.
  const diagnosticarAudio = useCallback(() => {
    setAudioCelular(null);
    void executeSkill('celular.audio', {}, { confirmed: true })
      .then((resposta) => {
        const dados = (resposta.result ?? {}) as { resumo?: string; passos?: string[]; motivo?: string };
        setAudioCelular({ resumo: dados.resumo, passos: dados.passos ?? [], erro: dados.motivo });
      })
      .catch((erro: unknown) => {
        setAudioCelular({ erro: erro instanceof Error ? erro.message : String(erro) });
      });
  }, [executeSkill]);

  const rodarDiagnostico = useCallback(() => {
    setDiagnostico(null);
    void executeSkill('celular.diagnostico', {}, { confirmed: true })
      .then((resposta) => {
        const dados = (resposta.result ?? {}) as {
          veredito?: string;
          problemas?: { id?: string; titulo?: string; gravidade?: string; detalhe?: string }[];
          temperatura?: string;
          resumo?: string;
          motivo?: string;
        };
        setDiagnostico({
          veredito: dados.veredito ?? dados.resumo,
          problemas: dados.problemas ?? [],
          temperatura: dados.temperatura,
          erro: dados.motivo,
        });
      })
      .catch((erro: unknown) => {
        setDiagnostico({ erro: erro instanceof Error ? erro.message : String(erro) });
      });
  }, [executeSkill]);

  const prepararCelular = useCallback(() => {
    setEspelhando(true);
    setEspelho({ ok: false, motivo: 'Conferindo as ferramentas e baixando o que falta (pode levar alguns minutos)…' });
    void executeSkill('celular.preparar', {}, { confirmed: true })
      .then((resposta) => {
        if (!resposta.ok) {
          setEspelho({ ok: false, motivo: resposta.error?.message ?? 'Não consegui preparar.' });
          return;
        }
        const dados = (resposta.result ?? {}) as Record<string, unknown>;
        const completo = Boolean(dados.completo);
        // 0.99.23 — quem sabe o que foi baixado é o servidor: quando o motivo era
        // scrcpy velho ele baixa **só** o scrcpy e devolve a versão nova. Repetir
        // "platform-tools e scrcpy" aqui diria que baixou coisa que não baixou.
        const recado = String(dados.resposta ?? '').trim();
        setEspelho({
          ok: completo,
          resposta: completo
            ? recado || 'Ferramentas prontas. Clique em Espelhar de novo.'
            : undefined,
          motivo: completo ? undefined : String(dados.nota ?? 'Ainda falta alguma ferramenta.'),
        });
      })
      .catch((erro: unknown) =>
        setEspelho({ ok: false, motivo: erro instanceof Error ? erro.message : 'Falha ao preparar.' }),
      )
      .finally(() => setEspelhando(false));
  }, [executeSkill]);

  // 0.101.0 — o menu do espelho. A tela do celular gira na hora (mesmo com o
  // espelho aberto); o teclado vale a partir do próximo Espelhar.
  const [menuEspelho, setMenuEspelho] = useState(false);
  const [orientacao, setOrientacao] = useState<Orientacao>('auto');
  const [teclado, setTeclado] = useState<Teclado>('padrao');
  const [girando, setGirando] = useState(false);
  /** O teclado é o do dono a partir do momento em que ele mexe no menu: o
   *  status (que chega a cada 2 s) não pode desfazer a escolha. */
  const tecladoEscolhidoNaTela = useRef(false);

  const girarTela = useCallback((modo: Orientacao) => {
    setGirando(true);
    void executeSkill('celular.orientacao', { modo }, { confirmed: true })
      .then((resposta) => {
        if (!resposta.ok) {
          pushToast('Tela do celular', resposta.error?.message ?? 'Não consegui girar a tela.', 'warning');
          return;
        }
        const dados = (resposta.result ?? {}) as { confirmado?: boolean; resposta?: string };
        setOrientacao(modo);
        pushToast(
          'Tela do celular',
          String(dados.resposta ?? 'Tela alterada.'),
          dados.confirmado === false ? 'warning' : 'success',
        );
      })
      .catch((erro: unknown) =>
        pushToast('Tela do celular', erro instanceof Error ? erro.message : 'Falha ao girar a tela.', 'warning'),
      )
      .finally(() => setGirando(false));
  }, [executeSkill, pushToast]);

  // 0.102.0 — o primeiro tijolo do mapeamento de teclas. O botão não promete o
  // mapeamento pronto: ele roda o teste do toque e mostra o relatório inteiro,
  // para o dono me mandar a tela se algo parar.
  const [testandoMapa, setTestandoMapa] = useState(false);
  const [mapa, setMapa] = useState<{
    ok: boolean;
    resposta: string;
    passos: PassoDoTeste[];
    /** 0.103.3 — o que o JARVIS mediu quando a conexão de toque caiu. */
    log: string;
  } | null>(null);

  const testarMapeamento = useCallback(() => {
    setTestandoMapa(true);
    setMapa(null);
    void executeSkill('celular.mapeamento', { acao: 'testar' }, { confirmed: true })
      .then((resposta) => {
        if (!resposta.ok) {
          setMapa({
            ok: false,
            resposta: resposta.error?.message ?? 'Não consegui rodar o teste do toque.',
            passos: [],
            log: '',
          });
          return;
        }
        const dados = (resposta.result ?? {}) as {
          ok?: boolean;
          resposta?: string;
          passos?: PassoDoTeste[];
          log?: string;
        };
        setMapa({
          ok: dados.ok !== false,
          resposta: String(dados.resposta ?? '').replace(/\*\*/g, ''),
          passos: dados.passos ?? [],
          log: String(dados.log ?? ''),
        });
      })
      .catch((erro: unknown) =>
        setMapa({
          ok: false,
          resposta: erro instanceof Error ? erro.message : 'Falha no teste do toque.',
          passos: [],
          log: '',
        }),
      )
      .finally(() => setTestandoMapa(false));
  }, [executeSkill]);

  const espelharTela = useCallback((opcoes?: { som?: 'celular' | 'pc' }) => {
    setEspelhando(true);
    setEspelho(null);
    void executeSkill('celular.espelhar', { ...(opcoes ?? {}), teclado }, { confirmed: true })
      .then((resposta) => {
        if (!resposta.ok) {
          setEspelho({ ok: false, motivo: resposta.error?.message ?? 'Não consegui abrir o espelhamento.' });
          return;
        }
        const dados = (resposta.result ?? {}) as typeof espelho;
        setEspelho(dados);
        if (dados?.ok === false) return;
        pushToast('Espelhamento', String(dados?.resposta ?? dados?.resumo ?? 'Janela do celular aberta.'), 'success');
      })
      .catch((erro: unknown) =>
        setEspelho({ ok: false, motivo: erro instanceof Error ? erro.message : 'Falha ao espelhar.' }),
      )
      .finally(() => setEspelhando(false));
  }, [executeSkill, pushToast, teclado]);

  const abrirNoCelular = useCallback(() => {
    setTunelBusy(true);
    void executeSkill('celular.sem-fio', { acao: 'chamar_pelo_celular' })
      .then((resposta) => {
        if (!resposta.ok) {
          setTunel({ ok: false, motivo: resposta.error?.message ?? 'Não consegui ligar o túnel.' });
          return;
        }
        setTunel((resposta.result ?? {}) as typeof tunel);
        pushToast('Túnel do celular verificado.', 'success');
      })
      .catch((erro: unknown) =>
        setTunel({ ok: false, motivo: erro instanceof Error ? erro.message : 'Falha ao ligar o túnel.' }),
      )
      .finally(() => setTunelBusy(false));
  }, [executeSkill, pushToast]);

  // A conexão também é perguntada: quem cai é o `adbd` do celular, não o JARVIS.
  useEffect(() => {
    let vivo = true;
    const olhar = async () => {
      try {
        const resposta = await fetch('/api/celular/conexao');
        if (!resposta.ok) return;
        const dados = (await resposta.json()) as typeof conexao;
        if (vivo) setConexao(dados);
      } catch {
        // Sem resposta: fica o que já sabia.
      }
    };
    void olhar();
    const relogio = window.setInterval(() => void olhar(), 15000);
    return () => {
      vivo = false;
      window.clearInterval(relogio);
    };
  }, []);

  // Enquanto houver QR na tela, pergunta ao servidor como está o pareamento.
  useEffect(() => {
    if (!qr?.imagem) return;
    let vivo = true;
    const olhar = async () => {
      try {
        const resposta = await fetch('/api/celular/pareamento');
        if (!resposta.ok) return;
        const dados = (await resposta.json()) as typeof pareando;
        if (!vivo) return;
        setPareando(dados);
        if (dados?.pendente === false && dados?.venceu) {
          setQrErro(String(dados.motivo ?? 'O QR venceu. Gere outro.'));
        }
        // Já está conectado? Então a lista é o que interessa agora.
        if ((dados?.estado ?? '').includes('conectado')) {
          procurarAparelhos(true);
        }
      } catch {
        // Sem resposta: a tela segue mostrando o que já sabia.
      }
    };
    void olhar();
    const relogio = window.setInterval(() => void olhar(), 2000);
    return () => {
      vivo = false;
      window.clearInterval(relogio);
    };
  }, [qr?.imagem, procurarAparelhos]);

  // Abrir a aba e não ver nada é indistinguível de estar quebrado. Busca
  // sozinha ao entrar — a varredura é de leitura e não muda nada no aparelho.
  useEffect(() => {
    if (painel === 'celular' && backendOnline) procurarAparelhos(true);
  }, [painel, backendOnline, procurarAparelhos]);
  // Uma vez por entrada na aba: a versão do scrcpy aparece sem depender de ação.
  useEffect(() => {
    if (painel === 'celular' && backendOnline) lerFerramentasDoCelular();
  }, [painel, backendOnline, lerFerramentasDoCelular]);
  // 0.103.0 — com o espelho aberto, a saúde é relida a cada 5 s enquanto a
  // aba está aberta: é ela que mostra a queda de quadros acontecendo. Sem
  // espelho aberto não há o que vigiar, e a leitura para.
  useEffect(() => {
    if (painel !== 'celular' || !backendOnline || !saudeEspelho?.aberto) return undefined;
    const id = window.setInterval(lerFerramentasDoCelular, 5000);
    return () => window.clearInterval(id);
  }, [painel, backendOnline, saudeEspelho?.aberto, lerFerramentasDoCelular]);
  const [qrErro, setQrErro] = useState('');
  const [qrBusy, setQrBusy] = useState(false);
  // 0.99.16 — o andamento do pareamento, perguntado ao servidor. Antes a tela
  // gerava o QR e ficava esperando o dono dizer "pareou", enquanto o celular
  // ficava em "Pareando dispositivo…" e ninguém procurava nada.
  // 0.99.16 — a conexão sem fio cai quando a tela do celular apaga. O servidor
  // religa sozinho; a tela só conta isso, para o dono não achar que quebrou.
  // 0.99.16 — o túnel que faz o celular abrir o JARVIS em `localhost` e o
  // microfone funcionar (contexto seguro sem certificado).
  const [tunel, setTunel] = useState<{ ok?: boolean; url?: string; resumo?: string; motivo?: string; o_que_fazer?: string; passos?: string[] } | null>(null);
  const [tunelBusy, setTunelBusy] = useState(false);
  // 0.99.16 — a tela dizia "pode espelhar a tela" e não tinha como espelhar:
  // o dono teria de adivinhar que existia uma skill para digitar no chat.
  const [espelhando, setEspelhando] = useState(false);
  const [espelho, setEspelho] = useState<{
    ok?: boolean;
    resumo?: string;
    resposta?: string;
    motivo?: string;
    o_que_fazer?: string;
    faltando?: string[];
    /** 0.99.25 — vem do servidor: `espelhar` recusou porque o scrcpy é velho.
     *  Não inferir isso do texto do erro: a regex não casava e o botão de
     *  atualizar não aparecia na tela do dono. */
    precisa_atualizar_o_scrcpy?: boolean;
    /** 0.99.29 — o renderizador do PC que o scrcpy pediu (`opengl`), quando o
     *  padrão do Windows (Direct3D 9) não desenhava o quadro. */
    renderizador?: string;
    versao_scrcpy?: string;
  } | null>(null);
  /** 0.99.16 — diagnóstico de áudio: "ligação funciona, app não grava". */
  const [audioCelular, setAudioCelular] = useState<{ resumo?: string; passos?: string[]; erro?: string } | null>(null);
  /** 0.99.18 — o dono procurou "rodar diagnóstico" na tela e não achou: só existia como skill. */
  const [diagnostico, setDiagnostico] = useState<{
    veredito?: string;
    problemas?: { id?: string; titulo?: string; gravidade?: string; detalhe?: string }[];
    temperatura?: string;
    erro?: string;
  } | null>(null);
  const [conexao, setConexao] = useState<{ estado?: string; serial?: string; quando?: string } | null>(null);
  const [pareando, setPareando] = useState<{ pendente?: boolean; estado?: string; segundos_restantes?: number; venceu?: boolean; motivo?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState('');
  const [relatorio, setRelatorio] = useState<Relatorio | null>(null);
  const [catalogo, setCatalogo] = useState<Catalogo | null>(null);
  const [plano, setPlano] = useState<Plano | null>(null);
  const [limpeza, setLimpeza] = useState<Debloat | null>(null);
  const [arrumando, setArrumando] = useState(false);
  const [ousado, setOusado] = useState(false);
  const [arrumado, setArrumado] = useState<ResultadoArrumar | null>(null);
  const [aberto, setAberto] = useState<string>('');
  // Plano (sem executar) só para saber, antes do clique, se falta administrador.
  const [planoArrumar, setPlanoArrumar] = useState<ResultadoArrumar | null>(null);
  // Pedido de elevação: o JARVIS não pode virar administrador sozinho (o UAC é
  // seu), mas pode abrir o aviso do Windows em vez de te mandar achar o .bat.
  const [elevando, setElevando] = useState(false);
  const [resultadoElevar, setResultadoElevar] = useState<{ motivo?: string; aceito?: boolean } | null>(null);

  const carregarProcessos = useCallback(async () => {
    const resposta: SkillExecution = await executeSkill('maquina.processos', {});
    if (!resposta.ok) {
      setErro(resposta.error?.message ?? 'A leitura dos processos falhou.');
      return null;
    }
    const dados = (resposta.result ?? {}) as Relatorio;
    setRelatorio(dados);
    return dados;
  }, [executeSkill]);

  const carregarPendrive = useCallback(async () => {
    const [lista, ordem] = await Promise.all([
      executeSkill('maquina.portatil', {}),
      executeSkill('maquina.plano', {}),
    ]);
    if (lista.ok && lista.result) setCatalogo(lista.result as Catalogo);
    if (ordem.ok && ordem.result) setPlano(ordem.result as Plano);
    if (!lista.ok) setErro(lista.error?.message ?? 'O catálogo do pendrive falhou.');
  }, [executeSkill]);

  const carregarLimpeza = useCallback(async () => {
    const resposta: SkillExecution = await executeSkill('maquina.debloat', {});
    if (!resposta.ok) {
      setErro(resposta.error?.message ?? 'A leitura de limpeza falhou.');
      return;
    }
    setLimpeza((resposta.result ?? {}) as Debloat);
  }, [executeSkill]);

  /**
   * O plano dos braços, medido sem executar. É o que permite dizer **antes** do
   * clique: “esta janela não está elevada; 13 de 16 vão falhar” — o aviso que
   * faltou em 01/11/2026.
   */
  const carregarPlanoArrumar = useCallback(async () => {
    const resposta: SkillExecution = await executeSkill('maquina.arrumar', { planejar_apenas: true }, { dryRun: true });
    if (resposta.ok) setPlanoArrumar((resposta.result ?? {}) as ResultadoArrumar);
  }, [executeSkill]);

  const recarregar = useCallback(async () => {
    if (!backendOnline) return;
    setBusy(true);
    setErro('');
    try {
      if (painel === 'processos') await carregarProcessos();
      else if (painel === 'pendrive') await carregarPendrive();
      else {
        await carregarLimpeza();
        await carregarPlanoArrumar();
      }
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não consegui falar com a API.');
    } finally {
      setBusy(false);
    }
  }, [backendOnline, carregarLimpeza, carregarPlanoArrumar, carregarPendrive, carregarProcessos, painel]);

  useEffect(() => {
    void recarregar();
  }, [recarregar]);

  const copiar = async (texto: string, rotulo: string) => {
    try {
      await navigator.clipboard.writeText(texto);
      pushToast('Copiado', rotulo, 'success');
    } catch {
      pushToast('Copie à mão', texto, 'info');
    }
  };

  const pedirAdministrador = async () => {
    setElevando(true);
    setErro('');
    try {
      const resposta = await executeSkill('maquina.administrador', {}, { confirmed: true });
      const dados = (resposta.result ?? {}) as { motivo?: string; aceito?: boolean };
      setResultadoElevar(dados);
      if (!resposta.ok) {
        setErro(resposta.error?.message ?? 'O Windows não abriu o pedido de permissão.');
        return;
      }
      pushToast(
        dados.aceito ? 'Pedido enviado ao Windows' : 'Não reabri como administrador',
        dados.motivo ?? '',
        dados.aceito ? 'info' : 'warning',
      );
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não consegui falar com a API.');
    } finally {
      setElevando(false);
    }
  };

  const arrumar = async (desfazer = false) => {
    setArrumando(true);
    setErro('');
    try {
      const resposta = await executeSkill(
        desfazer ? 'maquina.desfazer' : 'maquina.arrumar',
        desfazer ? {} : { ousado, ponto_de_restauracao: true },
        { confirmed: true },
      );
      if (!resposta.ok) {
        setErro(resposta.error?.message ?? 'O JARVIS recusou arrumar.');
        return;
      }
      const resultado = (resposta.result ?? {}) as ResultadoArrumar;
      setArrumado(resultado);
      pushToast(
        desfazer ? 'Desfazer' : 'Arrumado',
        resultado.resumo ?? 'Feito.',
        'success',
      );
      if (!desfazer) void carregarLimpeza();
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não consegui falar com a API.');
    } finally {
      setArrumando(false);
    }
  };

  const salvar = (texto: string, arquivo: string) => {
    const blob = new Blob([texto], { type: 'application/octet-stream' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = arquivo;
    link.click();
    URL.revokeObjectURL(url);
    pushToast('Arquivo salvo', arquivo, 'success');
  };

  const appsDebloat = Array.isArray(limpeza?.apps) ? limpeza.apps : (limpeza?.apps?.apps ?? []);
  const sobras = Array.isArray(limpeza?.apps) ? 0 : num(limpeza?.apps?.sobras);
  const mbSobra = Array.isArray(limpeza?.apps) ? 0 : num(limpeza?.apps?.estimado_sobra_mb);
  const naoClassificados = Array.isArray(limpeza?.apps) ? [] : lista<string>(limpeza?.apps?.nao_classificados);
  const servicosLimpeza = lista<ItemLimpeza>(limpeza?.servicos);
  const tarefasLimpeza = lista<ItemLimpeza>(limpeza?.tarefas);
  const espacoLimpeza = lista<ItemLimpeza>(limpeza?.espaco);
  const script = limpeza?.plano?.script ?? '';
  const restaurarScript = limpeza?.plano?.restaurar ?? '';

  const nvidia = relatorio?.nvidia;
  const grupos = relatorio?.grupos ?? {};
  const presentes = num(catalogo?.presentes);
  const totalFerramentas = num(catalogo?.total);
  const removivel = Boolean(plano?.onde?.removivel ?? catalogo?.onde?.removivel);

  return (
    <div className="maquina-page">
      <header className="page-heading">
        <div>
          <span className="eyebrow">O QUE RODA E O QUE VAI NO PENDRIVE</span>
          <h1>Máquina<span>.</span></h1>
          <p>Nada é fechado nem baixado aqui: a página lê, explica e devolve o comando.</p>
        </div>
        <button className="button" onClick={() => void recarregar()} disabled={busy || !backendOnline}>
          <RefreshCw size={16} /> {busy ? 'Lendo…' : 'Atualizar'}
        </button>
      </header>

      <div className="maquina-abas">
        <button className={painel === 'processos' ? 'ativo' : ''} onClick={() => setPainel('processos')}>
          <ListTree size={16} /> Processos
          <small>o que está aberto e o que não precisa</small>
        </button>
        <button className={painel === 'pendrive' ? 'ativo' : ''} onClick={() => setPainel('pendrive')}>
          <Usb size={16} /> Pendrive
          <small>portátil de verdade × o que é do PC</small>
        </button>
        <button className={painel === 'limpeza' ? 'ativo' : ''} onClick={() => setPainel('limpeza')}>
          <Trash2 size={16} /> Limpeza
          <small>o que sai do Windows sem quebrar nada</small>
        </button>
        <button className={painel === 'celular' ? 'ativo' : ''} onClick={() => setPainel('celular')}>
          <Smartphone size={16} /> Celular
          <small>parear por QR, sem digitar IP</small>
        </button>
      </div>

      {!backendOnline && (
        <div className="maquina-alerta">
          <AlertTriangle size={16} /> A API está offline: nada foi lido. Suba com{' '}
          <code>.venv\Scripts\python iniciar.py</code>.
        </div>
      )}
      {erro && (
        <div className="maquina-alerta maquina-alerta-erro">
          <AlertTriangle size={16} /> {erro}
          <button className="maquina-link" onClick={() => setErro('')}>fechar</button>
        </div>
      )}

      {painel === 'processos' && (
        <>
          {relatorio && relatorio.lido === false && (
            <div className="maquina-alerta">
              <AlertTriangle size={16} /> {relatorio.motivo ?? 'Esta leitura é do Windows.'}
            </div>
          )}

          <div className="metric-grid maquina-metricas">
            <div className="metric-card">
              <span className="metric-icon"><Cpu size={18} /></span>
              <div><strong>{num(relatorio?.processos_lidos)}</strong><span>Processos lidos</span></div>
              <small>{mb(relatorio?.memoria_total_mb)} em uso</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><HardDriveDownload size={18} /></span>
              <div><strong>{mb(relatorio?.ganho_sobra_mb)}</strong><span>Sobras recuperáveis</span></div>
              <small>fechando as sobras</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><Cpu size={18} /></span>
              <div><strong>{mb(relatorio?.ganho_driver_mb)}</strong><span>Driver NVIDIA</span></div>
              <small>seguro, mas tira o painel</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><ShieldQuestion size={18} /></span>
              <div><strong>{num(relatorio?.desconhecidos_total)}</strong><span>Não classificados</span></div>
              <small>ficam em paz</small>
            </div>
          </div>

          {nvidia && (
            <section className="panel maquina-nvidia">
              <header>
                <div>
                  <span className="maquina-selo">a sua pergunta</span>
                  <h2>{nvidia.pergunta ?? 'O NVIDIA Container precisa estar aberto?'}</h2>
                </div>
              </header>
              <p>{nvidia.resposta}</p>
              <div className="maquina-comandos">
                <button onClick={() => void copiar(nvidia.como_parar ?? '', 'Comando para parar o NVIDIA Container')}>
                  <span>parar agora</span>
                  <code>{nvidia.como_parar || '—'}</code>
                </button>
                <button onClick={() => void copiar(nvidia.como_voltar ?? '', 'Comando para religar o NVIDIA Container')}>
                  <span>voltar a funcionar</span>
                  <code>{nvidia.como_voltar || '—'}</code>
                </button>
                <button onClick={() => void copiar(nvidia.para_nao_voltar ?? '', 'Como impedir de voltar no boot')}>
                  <span>não voltar no boot</span>
                  <code>{nvidia.para_nao_voltar || 'Serviços > NvContainerLocalSystem > Manual'}</code>
                </button>
              </div>
            </section>
          )}

          {relatorio?.resumo && <p className="maquina-resumo">{relatorio.resumo}</p>}

          <div className="maquina-grupos">
            {ORDEM.map((chave) => {
              const itens = grupos[chave] ?? [];
              if (!itens.length) return null;
              return (
                <section key={chave} className={`panel maquina-grupo maquina-grupo-${chave}`}>
                  <header>
                    <div>
                      <h2>{relatorio?.rotulos?.[chave] ?? chave}</h2>
                      <p>{EXPLICACAO[chave]}</p>
                    </div>
                    <strong>{mb(itens.reduce((soma, item) => soma + num(item.memoria_mb), 0))}</strong>
                  </header>
                  <ul>
                    {itens.map((item) => {
                      const id = `${chave}:${item.nome}`;
                      const expandido = aberto === id;
                      return (
                        <li key={id} className={expandido ? 'aberto' : ''}>
                          <button
                            className="maquina-linha"
                            onClick={() => setAberto(expandido ? '' : id)}
                            aria-expanded={expandido}
                          >
                            <ChevronDown size={15} />
                            <span className="nome">{item.nome}</span>
                            <span className="mem">{mb(item.memoria_mb)}</span>
                          </button>
                          {expandido && (
                            <div className="maquina-detalhe">
                              {item.o_que_e && <p>{item.o_que_e}</p>}
                              {item.se_parar && (
                                <p><b>Se parar:</b> {item.se_parar}</p>
                              )}
                              {item.como_parar && (
                                <button className="maquina-codigo" onClick={() => void copiar(item.como_parar ?? '', item.nome)}>
                                  <code>{item.como_parar}</code>
                                </button>
                              )}
                              {item.como_desfazer && (
                                <p className="maquina-volta"><b>Desfazer:</b> <code>{item.como_desfazer}</code></p>
                              )}
                              {item.inicio && <p className="maquina-volta"><b>No boot:</b> {item.inicio}</p>}
                              {item.ganho && <p className="maquina-volta"><b>Ganho:</b> {item.ganho} · risco {item.risco ?? '—'}</p>}
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
          </div>

          {(relatorio?.desconhecidos?.length ?? 0) > 0 && (
            <section className="panel maquina-grupo maquina-grupo-desconhecido">
              <header>
                <div>
                  <h2>Não classificados</h2>
                  <p>Não sei o que fazem, então não digo para fechar. Se um deles for seu, me diga o nome.</p>
                </div>
                <strong>{num(relatorio?.desconhecidos_total)}</strong>
              </header>
              <ul>
                {lista<{ nome: string; memoria_mb: number }>(relatorio?.desconhecidos).map((item) => (
                  <li key={item.nome}>
                    <div className="maquina-linha maquina-linha-estatica">
                      <span className="nome">{item.nome}</span>
                      <span className="mem">{mb(item.memoria_mb)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {lista<{ nome: string; comando: string; local?: string }>(relatorio?.inicio).length > 0 && (
            <section className="panel maquina-inicio">
              <header><h2>O que abre sozinho no boot</h2><p>É aqui que se ganha RAM de forma permanente, sem fechar nada na mão.</p></header>
              <ul>
                {lista<{ nome: string; comando: string; local?: string }>(relatorio?.inicio).slice(0, 40).map((item) => (
                  <li key={`${item.nome}-${item.comando}`}>
                    <strong>{item.nome}</strong>
                    <code>{item.comando}</code>
                    {item.local && <small>{item.local}</small>}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {relatorio?.aviso && <p className="maquina-resumo maquina-resumo-fraco">{relatorio.aviso}</p>}
        </>
      )}

      {painel === 'pendrive' && (
        <>
          <div className="metric-grid maquina-metricas">
            <div className="metric-card">
              <span className="metric-icon"><Usb size={18} /></span>
              <div><strong>{presentes}/{totalFerramentas}</strong><span>Já no pendrive</span></div>
              <small>{mb(catalogo?.tamanho_total_mb)} para o catálogo inteiro</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><HardDriveDownload size={18} /></span>
              <div><strong>{mb(plano?.tamanho_total_mb)}</strong><span>Falta baixar</span></div>
              <small>{lista(plano?.etapas).length} itens</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><Ban size={18} /></span>
              <div><strong>{lista(catalogo?.nao_portatil).length}</strong><span>Não dá para levar</span></div>
              <small>driver e runtime</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><Cpu size={18} /></span>
              <div><strong>{removivel ? 'removível' : 'no PC'}</strong><span>Onde está o JARVIS</span></div>
              <small>{plano?.onde?.caminho ?? catalogo?.onde?.caminho ?? '—'}</small>
            </div>
          </div>

          {catalogo?.regra && <p className="maquina-resumo">{catalogo.regra}</p>}

          <section className="panel maquina-plano">
            <header>
              <div>
                <h2>Ordem para baixar</h2>
                <p>{plano?.como_baixar ?? 'Nada é baixado por esta página.'}</p>
              </div>
              {plano?.aviso && <small className="maquina-selo">{plano.aviso}</small>}
            </header>
            {lista<{ id: string; nome: string; tamanho_mb: number; acumulado_mb?: number; para_que: string; libera?: string; baixar_de?: string }>(plano?.etapas).length === 0 ? (
              <div className="maquina-vazio">
                <Usb size={26} />
                <p>Todas as ferramentas do catálogo já estão na pasta.</p>
              </div>
            ) : (
              <ol className="maquina-etapas">
                {lista<{ id: string; nome: string; tamanho_mb: number; acumulado_mb?: number; para_que: string; libera?: string; baixar_de?: string }>(plano?.etapas).map((etapa, indice) => (
                  <li key={etapa.id}>
                    <span className="indice">{indice + 1}</span>
                    <div>
                      <strong>{etapa.nome}</strong>
                      <p>{etapa.para_que}</p>
                      {etapa.libera && <small>libera: {etapa.libera}</small>}
                    </div>
                    <div className="maquina-etapa-numeros">
                      <span>{etapa.tamanho_mb} MB</span>
                      <small>{etapa.acumulado_mb} MB acumulados</small>
                      <a href={etapa.baixar_de} target="_blank" rel="noreferrer">site oficial</a>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section className="panel maquina-catalogo">
            <header>
              <div>
                <h2>Os {totalFerramentas} portáteis</h2>
                <p>Roda do pendrive, sem instalador e sem reiniciar.</p>
              </div>
            </header>
            <div className="maquina-cartoes">
              {lista<Ferramenta>(catalogo?.ferramentas).map((item) => (
                <article key={item.id} className={item.presente ? 'maquina-cartao presente' : 'maquina-cartao'}>
                  <header>
                    <strong>{item.nome}</strong>
                    <span>{item.presente ? 'no pendrive' : `${item.tamanho_mb} MB`}</span>
                  </header>
                  <p>{item.para_que}</p>
                  <footer>
                    <span>{item.licenca}</span>
                    {item.admin && <span className="maquina-tag">pede admin</span>}
                    <a href={item.url} target="_blank" rel="noreferrer">baixar</a>
                  </footer>
                  {item.libera_skill && <small>libera {item.libera_skill}</small>}
                </article>
              ))}
            </div>
          </section>

          <section className="panel maquina-nao">
            <header>
              <div>
                <h2>Do PC, não do pendrive</h2>
                <p>Isto não é ferramenta solta: instala no Windows, vira serviço e pede reinício. Prometer portátil aqui seria mentira.</p>
              </div>
            </header>
            <ul>
              {lista<{ nome: string; por_que: string }>(catalogo?.nao_portatil).map((item) => (
                <li key={item.nome}>
                  <Ban size={15} />
                  <div><strong>{item.nome}</strong><p>{item.por_que}</p></div>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}

      {painel === 'limpeza' && (
        <>
          {limpeza && limpeza.lido === false && (
            <div className="maquina-alerta">
              <AlertTriangle size={16} /> {limpeza.motivo ?? 'Esta leitura é do Windows.'}
            </div>
          )}

          <div className="metric-grid maquina-metricas">
            <div className="metric-card">
              <span className="metric-icon"><Trash2 size={18} /></span>
              <div><strong>{sobras}</strong><span>Apps de loja sem uso</span></div>
              <small>~{mbSobra} MB estimados</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><Wrench size={18} /></span>
              <div><strong>{tarefasLimpeza.filter((i) => i.veredito === 'sobra').length}</strong><span>Tarefas de telemetria</span></div>
              <small>{tarefasLimpeza.length} do catálogo nesta máquina</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><Cpu size={18} /></span>
              <div><strong>{servicosLimpeza.filter((i) => i.veredito === 'sobra').length}</strong><span>Serviços sem uso</span></div>
              <small>todos voltam com um comando</small>
            </div>
            <div className="metric-card">
              <span className="metric-icon"><HardDriveDownload size={18} /></span>
              <div><strong>{espacoLimpeza.filter((i) => i.veredito !== 'essencial').length}</strong><span>Caches a limpar</span></div>
              <small>{naoClassificados.length} app fora do catálogo</small>
            </div>
          </div>

          <section className="panel maquina-braco">
            <header>
              <div>
                <span className="maquina-selo">os braços</span>
                <h2>Não quero apertar nada</h2>
                <p>
                  Isto não gera script: o JARVIS executa a limpeza agora — fecha processo de sobra,
                  remove app de loja sem uso, desativa tarefa de telemetria e serviço inútil, limpa
                  cache e lixeira. Antes, ele grava a <b>foto do que existe</b> (apps, serviços e
                  tarefas) e tenta criar um <b>ponto de restauração</b> do Windows. Driver e
                  essencial nunca entram.
                </p>
                {planoArrumar?.aviso_admin && (
                  <div className="maquina-aviso-admin">
                    <p>{planoArrumar.aviso_admin}</p>
                    <button className="button" onClick={() => void pedirAdministrador()} disabled={elevando || !backendOnline}>
                      <ShieldCheck size={15} /> {elevando ? 'Pedindo ao Windows…' : 'Reabrir como administrador'}
                    </button>
                    {resultadoElevar?.motivo && <small>{resultadoElevar.motivo}</small>}
                  </div>
                )}
                <label className="maquina-ousado">
                  <input type="checkbox" checked={ousado} onChange={(evento) => setOusado(evento.target.checked)} />
                  <span>
                    <b>Modo ousado</b> — inclui o que tem volta: Xbox, Teams, Search, Superfetch e
                    hibernação. WinSxS, Windows.old, Installer e Prefetch continuam fora.
                  </span>
                </label>
              </div>
              <div className="maquina-braco-botoes">
                <button className="button button-primary" onClick={() => void arrumar(false)} disabled={arrumando || !backendOnline}>
                  <Zap size={16} /> {arrumando ? 'Arrumando…' : 'Arrumar agora'}
                </button>
                <button className="button" onClick={() => void arrumar(true)} disabled={arrumando || !backendOnline}>
                  <Undo2 size={16} /> Desfazer a última
                </button>
              </div>
            </header>

            {arrumado && (
              <div className="maquina-braco-resultado">
                <p className="maquina-braco-resumo">{arrumado.resumo}</p>
                {arrumado.instantaneo && (
                  <small className="maquina-nota">Foto de antes: <code>{arrumado.instantaneo}</code></small>
                )}
                <small className="maquina-nota">
                  {arrumado.ponto_de_restauracao?.criado
                    ? 'Ponto de restauração criado — Win+R, rstrui, escolha “JARVIS antes da limpeza”.'
                    : arrumado.ponto_de_restauracao?.motivo ?? ''}
                </small>
                {arrumado.diario && <small className="maquina-nota">Diário: <code>{arrumado.diario}</code></small>}
                {lista<AcaoFeita>(arrumado.acoes).length > 0 && (
                  <ul>
                    {lista<AcaoFeita>(arrumado.acoes).map((acao) => {
                      const falta = lista<NonNullable<ResultadoArrumar['nao_feitas']>[number]>(arrumado.nao_feitas)
                        .find((item) => item.nome === acao.nome && item.comando === acao.comando);
                      return (
                        <li key={acao.id ?? acao.nome} className={acao.ok ? 'ok' : 'falhou'}>
                          <b>{acao.ok ? '✓' : '✕'}</b>
                          <span>{acao.nome}</span>
                          <small>{acao.ok ? acao.ganho || acao.tipo : falta?.motivo ?? acao.saida}</small>
                        </li>
                      );
                    })}
                  </ul>
                )}
                {arrumado.como_resolver && <p className="maquina-nota">{arrumado.como_resolver}</p>}
                {lista<string>(arrumado.sem_volta).length > 0 && (
                  <p className="maquina-nota">
                    Sem volta (não têm como voltar): {lista<string>(arrumado.sem_volta).join(', ')}.
                  </p>
                )}
              </div>
            )}
          </section>

          {limpeza?.plano?.resumo && <p className="maquina-resumo">{limpeza.plano.resumo}</p>}

          <section className="panel maquina-script">
            <header>
              <div>
                <h2>O script, para você ler antes</h2>
                <p>{limpeza?.plano?.aviso ?? 'Uma linha por comando. Nada roda daqui: você salva, lê e roda como administrador.'}</p>
              </div>
              <div className="maquina-script-botoes">
                <button className="button" onClick={() => void copiar(script, 'Script de limpeza')} disabled={!script}>
                  Copiar script
                </button>
                <button className="button button-primary" onClick={() => salvar(script, 'debloat.bat')} disabled={!script}>
                  Salvar debloat.bat
                </button>
                <button className="button" onClick={() => salvar(restaurarScript, 'restaurar-windows.bat')} disabled={!restaurarScript}>
                  Salvar restaurar.bat
                </button>
              </div>
            </header>
            <pre className="maquina-pre">{script || 'Sem script: nada do catálogo foi encontrado nesta máquina.'}</pre>
            <p className="maquina-nota">
              O que é <b>cuidado</b> já vem comentado com <code>rem</code>: descomente só o que você não usa.
              O <code>restaurar-windows.bat</code> religa serviço e tarefa e mostra o comando de volta de cada app.
            </p>
          </section>

          {[
            { titulo: 'Apps de loja', itens: appsDebloat, dica: 'Sai inteiro pelo próprio Windows; a loja reinstala.' },
            { titulo: 'Tarefas agendadas', itens: tarefasLimpeza, dica: 'Telemetria e manutenção que ninguém pediu.' },
            { titulo: 'Serviços', itens: servicosLimpeza, dica: 'Só os sem uso viram comando; o NVIDIA Container fica comentado.' },
            { titulo: 'Espaço em disco', itens: espacoLimpeza, dica: 'Mede o que existe; nunca promete número que não mediu.' },
          ].map(({ titulo, itens, dica }) => (
            itens.length === 0 ? null : (
              <section key={titulo} className="panel maquina-grupo">
                <header>
                  <div>
                    <h2>{titulo}</h2>
                    <p>{dica}</p>
                  </div>
                  <strong>{itens.length}</strong>
                </header>
                <ul>
                  {itens.map((item) => {
                    const id = `limpeza:${item.id ?? item.pacote ?? item.nome}`;
                    const expandido = aberto === id;
                    return (
                      <li key={id} className={expandido ? 'aberto' : ''}>
                        <button
                          className={`maquina-linha maquina-veredito-${item.veredito}`}
                          onClick={() => setAberto(expandido ? '' : id)}
                          aria-expanded={expandido}
                        >
                          <ChevronDown size={15} />
                          <span className="nome">{item.nome}</span>
                          <span className={`maquina-veredito maquina-veredito-${item.veredito}`}>{item.veredito}</span>
                          <span className="mem">
                            {item.tamanho_mb != null ? mb(item.tamanho_mb)
                              : item.tamanho_estimado_mb ? `~${item.tamanho_estimado_mb} MB`
                                : item.ganho ?? ''}
                          </span>
                        </button>
                        {expandido && (
                          <div className="maquina-detalhe">
                            <p>{item.o_que_e}</p>
                            {item.se_remover && <p><b>Se remover:</b> {item.se_remover}</p>}
                            {item.se_parar && <p><b>Se parar:</b> {item.se_parar}</p>}
                            {item.estado && <p className="maquina-volta"><b>Agora:</b> {item.estado}</p>}
                            {item.comando && (
                              <button className="maquina-codigo" onClick={() => void copiar(item.comando, item.nome)}>
                                <code>{item.comando}</code>
                              </button>
                            )}
                            {item.desfazer && <p className="maquina-volta"><b>Desfazer:</b> <code>{item.desfazer}</code></p>}
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </section>
            )
          ))}

          {naoClassificados.length > 0 && (
            <section className="panel maquina-grupo maquina-grupo-desconhecido">
              <header>
                <div>
                  <h2>Apps fora do catálogo</h2>
                  <p>Podem ser seus. Não classifico o que não conheço — e não mando remover.</p>
                </div>
                <strong>{naoClassificados.length}</strong>
              </header>
              <ul>
                {naoClassificados.slice(0, 40).map((nome) => (
                  <li key={nome}><div className="maquina-linha maquina-linha-estatica"><span className="nome">{nome}</span></div></li>
                ))}
              </ul>
            </section>
          )}

          <section className="panel maquina-regra">
            <header><Sparkles size={16} /> <h2>O que este plano nunca toca</h2></header>
            <p>
              Microsoft Store, instalador do <code>winget</code>, Segurança do Windows, runtime VCLibs/UI.Xaml,
              Calculadora, Fotos, Ferramenta de Captura, fila de impressão, Wi-Fi, áudio, horário e a pasta
              <code>C:\Windows\Installer</code>. Tirar qualquer um deles não libera espaço de verdade e quebra
              alguma coisa que você usa todo dia.
            </p>
          </section>
        </>
      )}

      {painel === 'celular' && (
        <section className="panel maquina-celular">
          <header><Smartphone size={16} /> <h2>Celular</h2></header>
          <p>
            Ligue a <strong>Depuração sem fio</strong> no celular e ele aparece abaixo. Clique em conectar —
            sem digitar IP, sem código. Se ele não aparecer, o QR continua ali embaixo.
          </p>
          <div className="maquina-aparelhos-topo">
            <button className="button" disabled={listaBusy || !backendOnline} onClick={() => procurarAparelhos()}>
              <RefreshCw size={16} /> {listaBusy ? 'Procurando…' : 'Procurar aparelhos'}
            </button>
            {listaBusy && <span className="maquina-aparelhos-dica">varrendo a rede (alguns segundos)…</span>}
            {!!aparelhos.length && (
              <button className="button" disabled={tunelBusy || !backendOnline} onClick={abrirNoCelular}>
                <Smartphone size={16} /> {tunelBusy ? 'Abrindo…' : 'Abrir no celular (com voz)'}
              </button>
            )}
          </div>

          {!!tunel && (
            <div className={tunel.ok ? 'maquina-tunel' : 'maquina-alerta'}>
              {tunel.ok ? (
                <>
                  <p>
                    <CheckCircle2 size={16} /> <strong>Abra no celular:</strong>{' '}
                    <code>{tunel.url}</code>
                  </p>
                  <p className="maquina-tunel-dica">
                    Por esse endereço o <strong>microfone funciona</strong> — o navegador trata
                    `localhost` como seguro, sem precisar de certificado. O tráfego vai pelo `adb`,
                    então nada fica aberto no roteador.
                  </p>
                  {!!tunel.passos?.length && (
                    <ol className="maquina-tunel-passos">
                      {tunel.passos.map((passo) => <li key={passo}>{passo}</li>)}
                    </ol>
                  )}
                </>
              ) : (
                <p>
                  <AlertTriangle size={16} /> {tunel.motivo}
                  {tunel.o_que_fazer ? <> {tunel.o_que_fazer}</> : null}
                </p>
              )}
            </div>
          )}
          {listaErro && (
            <p className="maquina-alerta maquina-alerta-erro"><AlertTriangle size={16} /> {listaErro}</p>
          )}

          {!!aparelhos.length && (
            <p className="maquina-aparelhos-aviso">
              Conectar muda o modo de depuração do aparelho — por isso continua pedindo confirmação.
              Procurar a lista não muda nada.
            </p>
          )}
          {!!aparelhos.length && (
            <ul className="maquina-aparelhos">
              {aparelhos.map((aparelho) => {
                const nome = (aparelho.nome || '').trim();
                const rotulo = nome && nome !== aparelho.serial ? nome : aparelho.serial;
                const por = aparelho.por === 'cabo' ? 'cabo' : 'Wi-Fi';
                const pronto = Boolean(aparelho.pronto);
                return (
                  <li key={aparelho.serial} className={pronto ? 'aparelho pronto' : 'aparelho'}>
                    <Smartphone size={18} />
                    <div className="aparelho-texto">
                      <strong>{rotulo}</strong>
                      <small>
                        {aparelho.serial} · {por}
                        {pronto ? '' : ` · ${aparelho.estado || 'não conectado'}`}
                      </small>
                    </div>
                    {pronto ? (
                      <>
                        <button
                          className="button button-primary aparelho-conectar"
                          disabled={espelhando}
                          onClick={() => espelharTela()}
                          title="Imagem no PC e som no celular (inclusive Bluetooth). Já usa h265 — o h264 do Samsung deixa a janela preta."
                        >
                          <Monitor size={15} /> {espelhando ? 'Abrindo…' : 'Espelhar'}
                        </button>
                        <button
                          className="button"
                          onClick={() => diagnosticarAudio()}
                          title="Ligação funciona mas WhatsApp/Chrome não gravam? Mede o áudio do aparelho."
                        >
                          <Volume2 size={15} /> Áudio do celular
                        </button>
                        <span className="aparelho-selo">conectado</span>
                        <button
                          className="button"
                          disabled={espelhando}
                          onClick={() => espelharTela({ som: 'pc' })}
                          title="O padrão deixa o som no celular/Bluetooth. Este manda o áudio para o PC — e muta o aparelho."
                        >
                          <Volume2 size={15} /> Som no PC
                        </button>
                        <button
                          className="button"
                          onClick={() => rodarDiagnostico()}
                          title="Travamento de tela, frame e calor: mede e diz a causa."
                        >
                          <Stethoscope size={15} /> Diagnóstico
                        </button>
                        <button
                          className="button"
                          onClick={() => setMenuEspelho((aberto) => !aberto)}
                          aria-expanded={menuEspelho}
                          title="Tela na vertical ou na horizontal, e teclado para jogar."
                        >
                          <ChevronDown size={15} /> Opções
                        </button>
                      </>
                    ) : (
                      <button
                        className="button button-primary aparelho-conectar"
                        disabled={conectando === aparelho.serial}
                        onClick={() => conectarAparelho(aparelho.serial)}
                      >
                        {conectando === aparelho.serial ? 'Conectando…' : 'Conectar'}
                      </button>
                    )}
                    {pronto && menuEspelho && (
                      <div className="aparelho-opcoes">
                        <label className="field">
                          <span>Tela do celular</span>
                          <select
                            value={orientacao}
                            disabled={girando}
                            onChange={(event) => girarTela(event.target.value as Orientacao)}
                          >
                            <option value="auto">Automática (segue o celular)</option>
                            <option value="vertical">Vertical</option>
                            <option value="horizontal">Horizontal</option>
                          </select>
                        </label>
                        <label className="field">
                          <span>Teclado</span>
                          <select
                            value={teclado}
                            onChange={(event) => {
                              tecladoEscolhidoNaTela.current = true;
                              setTeclado(event.target.value as Teclado);
                            }}
                          >
                            <option value="padrao">Padrão (digitar)</option>
                            <option value="jogos">Físico (jogos)</option>
                          </select>
                        </label>
                        <p className="aparelho-opcoes-dica">
                          A tela muda na hora, mesmo com o espelho aberto. O teclado vale a partir do
                          próximo Espelhar.
                          {teclado === 'jogos' &&
                            ' Na primeira vez, aperte Alt+K na janela do celular para conferir o layout.'}
                        </p>
                        {saudeEspelho && (
                          <div
                            className={
                              saudeEspelho.atencao ? 'aparelho-espelho-saude atencao' : 'aparelho-espelho-saude'
                            }
                            role="status"
                          >
                            <strong>{saudeEspelho.titulo}</strong>
                            {saudeEspelho.detalhe && <span>{saudeEspelho.detalhe}</span>}
                            {!!saudeEspelho.eventos.length && (
                              <ul className="aparelho-espelho-eventos">
                                {saudeEspelho.eventos.map((evento, indice) => (
                                  <li key={indice}>{evento}</li>
                                ))}
                              </ul>
                            )}
                          </div>
                        )}
                        <div className="aparelho-opcoes-mapa">
                          <button
                            className="button"
                            onClick={() => testarMapeamento()}
                            disabled={testandoMapa}
                            title="Faz um arrasto no meio da tela do celular e mostra o que aconteceu."
                          >
                            <Gamepad2 size={15} /> {testandoMapa ? 'Testando o toque…' : 'Testar o toque'}
                          </button>
                          <p className="aparelho-opcoes-dica">
                            Para jogar com o teclado, o JARVIS precisa transformar tecla em toque na
                            tela — o scrcpy não faz isso. Este é o primeiro teste: com a tela do
                            celular ligada, ele faz um arrasto no meio da tela e você vê uma
                            bolinha branca. Ainda não é o mapeamento pronto.
                          </p>
                          {mapa && (
                            <div
                              className={
                                mapa.ok ? 'aparelho-mapa-resultado ok' : 'aparelho-mapa-resultado falhou'
                              }
                            >
                              <p>{mapa.resposta}</p>
                              {!!mapa.passos.length && (
                                <ol>
                                  {mapa.passos.map((passo) => (
                                    <li key={passo.nome} className={passo.ok ? 'ok' : 'falhou'}>
                                      {passo.ok ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
                                      <span>{passo.nome}</span>
                                      <small>{passo.detalhe}</small>
                                    </li>
                                  ))}
                                </ol>
                              )}
                              {!!mapa.log && (
                                <pre className="aparelho-mapa-log">{mapa.log}</pre>
                              )}
                            </div>
                          )}
                        </div>
                        {/* 0.104.0 — reconhecer o jogo e adaptar os controles a ele. */}
                        <JogoNoCelular />
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {!!diagnostico && (
            <div className={diagnostico.erro ? 'maquina-alerta maquina-alerta-erro' : 'maquina-tunel'}>
              {diagnostico.erro ? (
                <p><AlertTriangle size={16} /> {diagnostico.erro}</p>
              ) : (
                <>
                  <p><Stethoscope size={16} /> {diagnostico.veredito}</p>
                  {!!diagnostico.temperatura && (
                    <p className="maquina-tunel-dica">{diagnostico.temperatura}</p>
                  )}
                  {!!diagnostico.problemas?.length && (
                    <ol className="maquina-tunel-passos">
                      {diagnostico.problemas.map((problema) => (
                        <li key={problema.id ?? problema.titulo}>
                          <strong>{problema.titulo}</strong>
                          {problema.detalhe ? ` — ${problema.detalhe}` : ''}
                        </li>
                      ))}
                    </ol>
                  )}
                </>
              )}
            </div>
          )}

          {!!audioCelular && (
            <div className={audioCelular.erro ? 'maquina-alerta maquina-alerta-erro' : 'maquina-tunel'}>
              {audioCelular.erro ? (
                <p><AlertTriangle size={16} /> {audioCelular.erro}</p>
              ) : (
                <>
                  <p><Volume2 size={16} /> {audioCelular.resumo}</p>
                  {!!audioCelular.passos?.length && (
                    <ol className="maquina-tunel-passos">
                      {audioCelular.passos.map((passo) => (
                        <li key={passo}>{passo}</li>
                      ))}
                    </ol>
                  )}
                </>
              )}
            </div>
          )}

          {!!espelho && (
            <div className={espelho.ok === false ? 'maquina-alerta maquina-alerta-erro' : 'maquina-tunel'}>
              {espelho.ok === false ? (
                <p>
                  <AlertTriangle size={16} /> {espelho.motivo}
                  {espelho.o_que_fazer ? <> {espelho.o_que_fazer}</> : null}
                  {/* 0.99.23 — o caso do dono não era "falta instalar": era scrcpy
                      3.3.1 instalado, que no Android 16 abre a janela preta. O botão
                      de preparar tem de aparecer também quando a ferramenta é antiga,
                      senão ele lê o aviso e não tem o que clicar. */}
                  {(espelho.precisa_atualizar_o_scrcpy === true
                    || /(scrcpy|adb|platform-tools).*(não está instalado|nao esta instalado)/i.test(String(espelho.motivo ?? ''))
                    || /scrcpy.*(antigo|atualiz|não consegui medir)/i.test(`${espelho.motivo ?? ''} ${espelho.resposta ?? ''}`)) && (
                    <> Posso baixar e conferir as duas ferramentas por você — clique em{' '}
                      <button className="maquina-link" disabled={espelhando} onClick={prepararCelular}>
                        preparar o celular
                      </button>.
                    </>
                  )}
                </p>
              ) : (
                <>
                  <p><CheckCircle2 size={16} /> {espelho.resposta ?? espelho.resumo ?? 'Janela do celular aberta.'}</p>
                  {/* 0.99.29 — quando o JARVIS troca o renderizador sozinho, isso
                      tem de estar na TELA: é a diferença entre "abriu" e "abriu e
                      eu tive de trocar o desenho do PC", e o dono merece saber
                      o que o programa mexeu no jeito de abrir. */}
                  {espelho.renderizador && (
                    <p className="maquina-tunel-dica">
                      Renderizador do PC: <strong>{espelho.renderizador}</strong> — o padrão do
                      Windows (Direct3D 9) abria a janela sem imagem neste PC. Já ficou
                      guardado: as próximas abrem direto assim.
                    </p>
                  )}
                  {/* 0.99.16 — o dono viu a janela fechar ao desbloquear o celular e
                      não sabia por quê. Explicar antes economiza um ciclo de "quebrou?" */}
                  <p className="maquina-tunel-dica">
                    Enquanto a janela estiver aberta, mexa no celular por ela — mouse e teclado
                    do PC. Se a tela do aparelho apagar (ou você bloquear), a conexão por Wi-Fi
                    cai e a janela fecha junto: é o Android, não o JARVIS. Para reabrir, clique em
                    Espelhar de novo.
                  </p>
                </>
              )}
            </div>
          )}

          {!listaBusy && !aparelhos.length && !vizinhos.length && (
            <p className="maquina-aparelhos-vazio">
              Nenhum aparelho encontrado. Confira no celular: <strong>Depuração sem fio</strong> ligada, no
              mesmo Wi-Fi deste PC (rede de visitante isola os aparelhos).
            </p>
          )}

          {!aparelhos.length && !!vizinhos.length && (
            <div className="maquina-vizinhos">
              <p>
                Nenhum aparelho de <strong>adb</strong> apareceu, mas a rede está funcionando — vi{' '}
                {vizinhos.length} aparelho(s) no roteador. Se o seu celular está na lista abaixo, o que falta
                é a Depuração sem fio se anunciar: ligue e desligue ela no aparelho.
              </p>
              <ul>
                {vizinhos.slice(0, 8).map((host) => (
                  <li key={String(host.ip ?? host.mac ?? Math.random())}>
                    <span>{host.ip}</span>
                    {host.nome && host.nome !== host.ip ? <em> {host.nome}</em> : null}
                    {host.fabricante ? <small> [{host.fabricante}]</small> : null}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* 0.99.25 — a versão do scrcpy na tela. O dono perguntou "então
              atualizou?" porque o número nunca aparecia em lugar nenhum, e sem
              ele a resposta era confiar na minha palavra. */}
          {!!ferramentasCelular?.scrcpy && (
            <p className={ferramentasCelular.scrcpy_suporta_android_16 === false ? 'maquina-alerta' : 'maquina-aparelhos-resumo'}>
              {ferramentasCelular.scrcpy_suporta_android_16 === false && <AlertTriangle size={16} />}
              {/* 0.99.26 — sem número a linha **não some**. Antes ela só existia se
                  a versão fosse conhecida, e o dono mandou um print com o espelho
                  recusado e nenhuma linha na tela: o silêncio parecia "está tudo
                  bem". Agora diz que não mediu e oferece o botão. */}
              {ferramentasCelular.versao_scrcpy ? `scrcpy ${ferramentasCelular.versao_scrcpy}` : 'scrcpy instalado'}
              {ferramentasCelular.scrcpy_suporta_android_16 === false ? (
                <> — antigo para o Android 16, a janela abre preta.{' '}
                  <button className="maquina-link" disabled={espelhando} onClick={prepararCelular}>
                    atualizar o scrcpy
                  </button>
                </>
              ) : ferramentasCelular.scrcpy_suporta_android_16 === true ? (
                <> — versão que suporta o Android 16.</>
              ) : (
                <> — ainda não medi a versão.{' '}
                  <button className="maquina-link" disabled={espelhando} onClick={prepararCelular}>
                    atualizar o scrcpy
                  </button>
                </>
              )}
            </p>
          )}

          {conexao?.estado === 'caida' && (
            <p className="maquina-alerta">
              <AlertTriangle size={16} /> A conexão caiu — quase sempre porque a tela do celular apagou.
              Estou tentando religar sozinho; se persistir, acenda a tela do aparelho.
            </p>
          )}
          {conexao?.estado === 'reconectado' && (
            <p className="maquina-pareando-ok">
              <CheckCircle2 size={16} /> A conexão tinha caído e eu reliiguei sozinho
              {conexao.quando ? ` (${new Date(conexao.quando).toLocaleTimeString('pt-BR')})` : ''} — não
              precisou pedir.
            </p>
          )}

          {listaResumo && !!aparelhos.length && (
            <p className="maquina-aparelhos-resumo">{listaResumo}</p>
          )}

          <details className="maquina-qr-caixa">
            <summary>O celular não aparece na lista — parear por QR</summary>
            <p>
            O QR abre o pareamento sem digitar IP nem código. Ele é gerado aqui e mostrado <strong>nesta
            tela</strong>: escaneie com o celular, não com o mesmo aparelho em que o JARVIS está aberto.
          </p>
          <button
            className="button"
            disabled={qrBusy || !backendOnline}
            onClick={() => {
              setQrBusy(true);
              setQrErro('');
              void executeSkill('celular.sem-fio', { acao: 'qrcode' })
                .then((resposta) => {
                  if (!resposta.ok) {
                    setQrErro(resposta.error?.message ?? 'Não consegui gerar o QR.');
                    return;
                  }
                  const dados = (resposta.result ?? {}) as Record<string, unknown>;
                  if (dados.ja_conectado) {
                    setQrErro(String(dados.resumo ?? 'O celular já está conectado.'));
                    return;
                  }
                  const imagem = String(dados.imagem ?? '');
                  setQr({
                    imagem: imagem ? `${imagem}${imagem.includes('?') ? '&' : '?'}t=${Date.now()}` : '',
                    passos: String(dados.passos ?? ''),
                    aviso: String(dados.aviso ?? ''),
                    texto: String(dados.servico ?? ''),
                  });
                })
                .catch((erro: unknown) => setQrErro(erro instanceof Error ? erro.message : 'Falha ao gerar o QR.'))
                .finally(() => setQrBusy(false));
            }}
          >
            <RefreshCw size={16} /> {qrBusy ? 'Gerando…' : 'Gerar QR de pareamento'}
          </button>
          {!hostToken && (
            <p className="maquina-alerta">
              <AlertTriangle size={16} /> O token do host não está na tela: abra esta página no mesmo PC do
              JARVIS (o QR tem a senha do pareamento e não sai sem token).
            </p>
          )}
          {qrErro && (
            <p className="maquina-alerta maquina-alerta-erro"><AlertTriangle size={16} /> {qrErro}</p>
          )}
          {qr && qr.imagem && (
            <div className="maquina-qr">
              <img src={qr.imagem} alt="QR de pareamento do celular" width={280} height={280} />
              <div>
                <p>{qr.passos}</p>
                <p className="maquina-qr-aviso"><AlertTriangle size={14} /> {qr.aviso}</p>
                <p><strong>Escaneie e não faça mais nada.</strong> Eu procuro o anúncio do celular na rede e fecho o pareamento sozinho — o andamento aparece aqui embaixo.</p>
                {pareando?.pendente && (
                  <div className="maquina-pareando">
                    <span className="maquina-pareando-luz" />
                    <div>
                      <strong>
                        {pareando.estado === 'procurando_anuncio'
                          ? 'Escaneou — procurando o anúncio do celular…'
                          : 'Esperando você escanear…'}
                      </strong>
                      <small>
                        {typeof pareando.segundos_restantes === 'number'
                          ? `O código vale por ${pareando.segundos_restantes}s.`
                          : ''}
                      </small>
                    </div>
                  </div>
                )}
                {(pareando?.estado ?? '').includes('conectado') && (
                  <p className="maquina-pareando-ok">
                    <CheckCircle2 size={16} /> Conectado — pode espelhar a tela.
                  </p>
                )}
                {pareando?.estado === 'pareado_sem_conexao' && (
                  <p className="maquina-alerta">
                    <AlertTriangle size={16} /> Pareou. Abra a Depuração sem fio na tela do celular
                    para ele anunciar a porta de conexão.
                  </p>
                )}
                {pareando?.venceu && (
                  <p className="maquina-alerta maquina-alerta-erro">
                    <AlertTriangle size={16} /> {pareando.motivo}
                  </p>
                )}
                <p>
                  Se preferir o caminho antigo, ele continua valendo: no celular, o código de seis dígitos
                  em “Parear com código” e diga <strong>“pareia com o código NNNNNN”</strong>.
                </p>
              </div>
            </div>
          )}
          </details>
        </section>
      )}
    </div>
  );
}
