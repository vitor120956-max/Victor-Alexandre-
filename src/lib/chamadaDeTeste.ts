/**
 * 0.105.0 — o teste do "modo chamada" no navegador.
 *
 * O dono: *"mas nao tem como fazer o jarvis usar a funçao de chamada ou de
 * ligaçao? q e oq faz o audio pegar?"*. A resposta tem duas metades, e as duas
 * são fatos do Android, não opinião:
 *
 * 1. **Numa ligação de verdade, não.** O áudio da ligação vai do chip do
 *    aparelho direto para a operadora; o Android não deixa um app comum — nem
 *    uma página — colocar som dentro dela nem ouvir o que passa por ela. A
 *    permissão que abriria essa porta é do sistema.
 * 2. **Mas o aparelho tem um "modo chamada" que não precisa de ligação.** Quando
 *    uma página abre uma chamada de internet (WebRTC) com o microfone, o Chrome
 *    do Android liga o modo de comunicação do sistema — o modo das chamadas de
 *    internet, com o volume da chamada — e toca o som no auscultador ou no
 *    viva-voz, conforme o microfone escolhido. É o que este módulo faz: abre
 *    uma chamada da página para ela mesma, **sem ligar para ninguém**, envia um
 *    bip, mede o que o microfone entrega dentro da chamada e solta tudo.
 *
 * O que ele **não** faz: tocar a voz do JARVIS por aí. A voz do navegador sai
 * pelo canal de mídia, que o modo chamada não muda. Se o bip sair, o próximo
 * passo é gerar a voz como áudio e enviá-la por dentro da chamada.
 *
 * É laço de eventos e decisão: não toca em `window` nem fala com o servidor.
 * Os testes cobrem o caminho inteiro com um navegador de mentira.
 */
import { medirCom, nomeDoErro, type AnalisadorDeAudio } from './medirMicrofone';

export type PreferenciaDeSaida = 'ouvido' | 'viva-voz' | 'padrao';
export type FaseDaChamada = 'conectando' | 'bip' | 'microfone';

export interface ResultadoDaChamada {
  /** `true` quando a chamada conectou e o bip foi enviado. */
  ok: boolean;
  /** Por que não deu — vazio quando `ok`. */
  motivo: string;
  /** Os microfones que o navegador ofereceu (rótulos), depois da permissão. */
  dispositivos: string[];
  /** O rótulo do microfone usado — ou "padrão do navegador". */
  dispositivoUsado: string;
  /** Quantos bips foram enviados. */
  bips: number;
  /** `true` quando o microfone foi medido dentro da chamada. */
  microfoneMedido: boolean;
  /** Maior pico do microfone dentro da chamada (0 a 1). */
  picoMicrofone: number;
}

/** O mínimo de uma faixa de áudio: o que os dublês e o navegador têm em comum. */
export interface FaixaLike {
  stop: () => void;
}

export interface FluxoLike {
  id?: string;
  getTracks: () => FaixaLike[];
}

export interface DispositivoLike {
  kind: string;
  deviceId: string;
  label: string;
}

export interface ParLike {
  connectionState: string;
  onicecandidate: ((evento: { candidate: unknown }) => void) | null;
  ontrack: ((evento: { track: FaixaLike; streams: FluxoLike[] }) => void) | null;
  addTrack: (faixa: FaixaLike, fluxo: FluxoLike) => void;
  createOffer: () => Promise<unknown>;
  createAnswer: () => Promise<unknown>;
  setLocalDescription: (descricao: unknown) => Promise<void>;
  setRemoteDescription: (descricao: unknown) => Promise<void>;
  addIceCandidate: (candidato: unknown) => Promise<void>;
  close: () => void;
}

export interface NoLike {
  connect: (destino: unknown) => void;
  disconnect: () => void;
}

export interface OsciladorLike {
  type: string;
  frequency: { value: number };
  connect: (destino: unknown) => void;
  start: (quando: number) => void;
  stop: (quando: number) => void;
}

export interface GanhoLike {
  gain: {
    value: number;
    setValueAtTime: (valor: number, tempo: number) => void;
    linearRampToValueAtTime: (valor: number, tempo: number) => void;
  };
  connect: (destino: unknown) => void;
  disconnect: () => void;
}

export interface AnalisadorLike {
  fftSize: number;
  getFloatTimeDomainData: (buffer: Float32Array) => void;
}

export interface ContextoLike {
  currentTime: number;
  /** Presente no navegador: é preciso estar `running` para o bip e o analisador funcionarem. */
  state?: string;
  resume?: () => Promise<void>;
  close: () => Promise<void>;
  createMediaStreamDestination: () => { stream: FluxoLike };
  createMediaStreamSource: (fluxo: FluxoLike) => NoLike;
  createOscillator: () => OsciladorLike;
  createGain: () => GanhoLike;
  createAnalyser: () => AnalisadorLike;
}

export interface AudioLike {
  srcObject: unknown;
  /** `true` no elemento que só puxa a faixa do microfone, sem tocar nada. */
  muted?: boolean;
  play: () => Promise<void>;
  pause: () => void;
}

export interface MidiaLike {
  getUserMedia: (restricoes: unknown) => Promise<FluxoLike>;
  enumerateDevices?: () => Promise<DispositivoLike[]>;
}

export interface DependenciasDaChamada {
  midia?: MidiaLike | null;
  criarPar?: () => ParLike;
  criarContexto?: () => ContextoLike;
  criarAudio?: () => AudioLike;
  criarFluxo?: (faixas: FaixaLike[]) => FluxoLike;
  dormir?: (ms: number) => Promise<void>;
  agora?: () => number;
}

export interface OpcoesDaChamada extends DependenciasDaChamada {
  preferencia?: PreferenciaDeSaida;
  duracaoDoMicrofoneMs?: number;
  limiteDeConexaoMs?: number;
  aoFase?: (fase: FaseDaChamada) => void;
}

export const BIPS_DO_TESTE = 3;
export const DURACAO_DO_BIP_MS = 300;
export const ESPACO_ENTRE_BIPS_MS = 300;
export const VOLUME_DO_BIP = 0.35;
export const FREQUENCIA_DO_BIP_HZ = 880;
export const FOLGA_ANTES_DO_BIP_MS = 150;
export const ESPERA_APOS_OS_BIPS_MS = 200;
export const LIMITE_DE_CONEXAO_MS = 8000;
export const ESPERA_DAS_FAIXAS_MS = 1500;
export const INTERVALO_DA_ESPERA_MS = 100;
const LIMITE_PARA_RETOMAR_AUDIO_MS = 1000;
export const DURACAO_DO_MICROFONE_MS = 4000;
export const INTERVALO_DO_MICROFONE_MS = 80;

// Os rótulos mudam com o aparelho e com o idioma: o Chrome do Android chama o
// auscultador de "Earpiece" e o viva-voz de "Speakerphone"; um Samsung em
// português pode escrever "Auricular" e "Viva-voz". `phone` só entra no
// auscultador depois de descartar o viva-voz — "Speaker phone" é viva-voz.
const MARCAS_DO_OUVIDO = /\b(earpiece|receiver|handset|auricular|auscultador|ouvido|phone)\b/i;
const MARCAS_DO_VIVA_VOZ = /\b(speakerphone|speaker|viva[- ]?voz|alto[- ]?falante)\b/i;

/**
 * Liga os candidatos de um lado ao outro. O navegador rejeita candidato que
 * chega antes da descrição remota — e o candidato que se perde é justamente o
 * que faria a chamada conectar. Por isso os que chegam cedo ficam na fila.
 */
function ligarCandidatos(origem: ParLike, destino: ParLike): () => void {
  const fila: unknown[] = [];
  let pronto = false;
  origem.onicecandidate = (evento) => {
    if (!evento.candidate) return;
    if (pronto) void destino.addIceCandidate(evento.candidate).catch(() => undefined);
    else fila.push(evento.candidate);
  };
  return () => {
    pronto = true;
    for (const candidato of fila) void destino.addIceCandidate(candidato).catch(() => undefined);
    fila.length = 0;
  };
}

/** O microfone que o dono pediu, ou `null` para deixar o navegador escolher. */
export function escolherDispositivo(
  dispositivos: DispositivoLike[],
  preferencia: PreferenciaDeSaida,
): DispositivoLike | null {
  if (preferencia === 'padrao') return null;
  for (const dispositivo of dispositivos) {
    if (!dispositivo || dispositivo.kind !== 'audioinput' || !dispositivo.deviceId) continue;
    const rotulo = dispositivo.label || '';
    const doVivaVoz = MARCAS_DO_VIVA_VOZ.test(rotulo);
    const doOuvido = MARCAS_DO_OUVIDO.test(rotulo) && !doVivaVoz;
    if (preferencia === 'ouvido' && doOuvido) return dispositivo;
    if (preferencia === 'viva-voz' && doVivaVoz) return dispositivo;
  }
  return null;
}

const dormirPadrao = (ms: number) => new Promise<void>((resolve) => {
  setTimeout(resolve, ms);
});

function erroComNome(nome: string): Error {
  const erro = new Error(nome);
  erro.name = nome;
  return erro;
}

function motivoDoErro(erro: unknown, limiteMs: number): string {
  const nome = nomeDoErro(erro);
  const detalhe = erro instanceof Error && erro.message && erro.message !== nome ? `: ${erro.message}` : '';
  switch (nome) {
    case 'NotAllowedError':
      return 'O navegador não deixou abrir o microfone (permissão negada).';
    case 'NotFoundError':
      return 'O navegador não encontrou nenhum microfone.';
    case 'NotReadableError':
      return 'O microfone está ocupado por outro app.';
    case 'OverconstrainedError':
      return 'O microfone escolhido não existe mais; tente de novo.';
    case 'SemWebRTC':
      return 'Este navegador não faz chamadas de internet (WebRTC).';
    case 'SemAudio':
      return 'O navegador não conseguiu ativar o áudio para este teste.';
    case 'FalhaNaReproducao':
      return 'O navegador não conseguiu reproduzir o bip. Toque para iniciar o teste novamente.';
    case 'SemMicrofone':
      return 'O navegador abriu o microfone, mas não entregou nenhuma faixa de áudio.';
    case 'SemBip':
      return 'A chamada conectou, mas o navegador não entregou o som dela.';
    case 'SemConexao':
      return 'A chamada caiu antes de conectar.';
    case 'TempoEsgotado':
      return `A chamada não conectou em ${Math.round(limiteMs / 1000)} s.`;
    default:
      return `O teste do modo chamada falhou (${nome}${detalhe}).`;
  }
}

interface RaizDoNavegador {
  navigator?: { mediaDevices?: unknown };
  RTCPeerConnection?: new () => unknown;
  AudioContext?: new () => unknown;
  Audio?: new () => unknown;
  MediaStream?: new (faixas: unknown[]) => unknown;
}

function raizDoNavegador(): RaizDoNavegador {
  return globalThis as unknown as RaizDoNavegador;
}

function midiaDoNavegador(): MidiaLike | null {
  const midia = raizDoNavegador().navigator?.mediaDevices;
  return (midia as MidiaLike | undefined) ?? null;
}

function criarParPadrao(): ParLike {
  const Construtor = raizDoNavegador().RTCPeerConnection;
  if (!Construtor) throw erroComNome('SemWebRTC');
  return new Construtor() as ParLike;
}

function criarContextoPadrao(): ContextoLike {
  const Construtor = raizDoNavegador().AudioContext;
  if (!Construtor) throw erroComNome('SemAudio');
  return new Construtor() as ContextoLike;
}

function criarAudioPadrao(): AudioLike {
  const Construtor = raizDoNavegador().Audio;
  if (!Construtor) throw erroComNome('SemAudio');
  return new Construtor() as AudioLike;
}

function criarFluxoPadrao(faixas: FaixaLike[]): FluxoLike {
  const Construtor = raizDoNavegador().MediaStream;
  if (!Construtor) throw erroComNome('SemWebRTC');
  return new Construtor(faixas) as FluxoLike;
}

function rotuloDoDispositivo(dispositivo: DispositivoLike): string {
  return (dispositivo.label || '').trim() || 'Microfone sem nome';
}

async function listarMicrofones(midia: MidiaLike): Promise<DispositivoLike[]> {
  if (!midia.enumerateDevices) return [];
  try {
    const todos = await midia.enumerateDevices();
    return todos.filter((dispositivo) => dispositivo && dispositivo.kind === 'audioinput');
  } catch {
    // Sem a lista, o teste segue com o microfone padrão do navegador.
    return [];
  }
}

/**
 * A chamada de teste inteira: abre o microfone, liga a página nela mesma,
 * envia os bips, mede o microfone dentro da chamada e solta tudo. Nunca
 * estoura: o erro vira `motivo`.
 */
export async function testarChamada(opcoes: OpcoesDaChamada = {}): Promise<ResultadoDaChamada> {
  const preferencia = opcoes.preferencia ?? 'ouvido';
  const limite = opcoes.limiteDeConexaoMs ?? LIMITE_DE_CONEXAO_MS;
  const duracaoDoMicrofone = opcoes.duracaoDoMicrofoneMs ?? DURACAO_DO_MICROFONE_MS;
  const agora = opcoes.agora ?? (() => Date.now());
  const dormir = opcoes.dormir ?? dormirPadrao;
  const resultado: ResultadoDaChamada = {
    ok: false,
    motivo: '',
    dispositivos: [],
    dispositivoUsado: 'padrão do navegador',
    bips: 0,
    microfoneMedido: false,
    picoMicrofone: 0,
  };

  const midia = opcoes.midia === undefined ? midiaDoNavegador() : opcoes.midia;
  if (!midia?.getUserMedia) {
    resultado.motivo = 'Este navegador não oferece microfone nesta página.';
    return resultado;
  }
  // Sem WebRTC não há chamada para abrir — e abrir o microfone à toa só faria
  // o aparelho piscar o modo de áudio.
  if (!opcoes.criarPar && !raizDoNavegador().RTCPeerConnection) {
    resultado.motivo = motivoDoErro(erroComNome('SemWebRTC'), limite);
    return resultado;
  }
  const criarPar = opcoes.criarPar ?? criarParPadrao;
  const criarContexto = opcoes.criarContexto ?? criarContextoPadrao;
  const criarAudio = opcoes.criarAudio ?? criarAudioPadrao;
  const criarFluxo = opcoes.criarFluxo ?? criarFluxoPadrao;

  const faixas: FaixaLike[] = [];
  const pares: ParLike[] = [];
  const audios: AudioLike[] = [];
  let contexto: ContextoLike | null = null;
  let retomadaDoContexto: Promise<void> = Promise.resolve();
  const soltar = () => {
    for (const faixa of faixas) {
      try {
        faixa.stop();
      } catch {
        // Já estava parada.
      }
    }
    for (const par of pares) {
      try {
        par.close();
      } catch {
        // Já estava fechado.
      }
    }
    for (const elemento of audios) {
      try {
        elemento.pause();
        elemento.srcObject = null;
      } catch {
        // Já estava pausado.
      }
    }
    if (contexto) {
      try {
        void contexto.close().catch(() => undefined);
      } catch {
        // Um contexto já fechado não pode impedir a limpeza do restante.
      }
    }
  };

  try {
    // `testarChamada` é disparado por um toque. Crie e retome o contexto antes
    // da primeira espera assíncrona, enquanto o navegador ainda reconhece esse
    // gesto; criar o AudioContext só depois da permissão pode deixá-lo suspenso.
    contexto = criarContexto();
    try {
      const retomada = contexto.resume?.();
      if (retomada) {
        retomadaDoContexto = Promise.race([
          retomada.then(() => undefined, () => undefined),
          dormir(LIMITE_PARA_RETOMAR_AUDIO_MS).catch(() => undefined),
        ]);
      }
    } catch {
      // O estado abaixo distingue uma falha recuperável de um contexto suspenso.
    }

    let escolhido = escolherDispositivo(await listarMicrofones(midia), preferencia);
    let fluxoDoMicrofone = await midia.getUserMedia({
      audio: escolhido ? { deviceId: { exact: escolhido.deviceId } } : true,
    });
    let faixasDoMicrofone = fluxoDoMicrofone.getTracks();
    faixas.push(...faixasDoMicrofone);

    // Antes da permissão, o navegador costuma esconder os rótulos dos
    // dispositivos. Se a primeira enumeração não permitiu escolher, a abertura
    // acima concede acesso; enumere de novo e troque o fluxo padrão pelo
    // dispositivo pedido, em vez de fingir que o primeiro clique já escolheu.
    if (!escolhido) {
      escolhido = escolherDispositivo(await listarMicrofones(midia), preferencia);
      if (escolhido) {
        for (const faixa of faixasDoMicrofone) faixa.stop();
        fluxoDoMicrofone = await midia.getUserMedia({
          audio: { deviceId: { exact: escolhido.deviceId } },
        });
        faixasDoMicrofone = fluxoDoMicrofone.getTracks();
        faixas.push(...faixasDoMicrofone);
      }
    }

    resultado.dispositivoUsado = escolhido ? rotuloDoDispositivo(escolhido) : 'padrão do navegador';
    resultado.dispositivos = (await listarMicrofones(midia)).map(rotuloDoDispositivo);
    const faixaDoMicrofone = faixasDoMicrofone[0];
    if (!faixaDoMicrofone) throw erroComNome('SemMicrofone');

    await retomadaDoContexto;
    if (contexto.state && contexto.state !== 'running') throw erroComNome('SemAudio');
    const destino = contexto.createMediaStreamDestination();
    const faixaDoBip = destino.stream.getTracks()[0];
    if (!faixaDoBip) throw erroComNome('SemBip');
    // O MediaStreamDestination não faz parte do fluxo do microfone; guarde a
    // faixa aqui também para encerrá-la mesmo se o fechamento do contexto atrasar.
    faixas.push(faixaDoBip);

    const parA = criarPar();
    const parB = criarPar();
    pares.push(parA, parB);
    const soltarCandidatosDeB = ligarCandidatos(parA, parB);
    const soltarCandidatosDeA = ligarCandidatos(parB, parA);
    let faixaDoBipRemota: FaixaLike | null = null;
    let faixaDoMicrofoneRemota: FaixaLike | null = null;
    parB.ontrack = (evento) => {
      const id = evento.streams[0]?.id;
      if (id && id === destino.stream.id) faixaDoBipRemota = evento.track;
      else if (id && id === fluxoDoMicrofone.id) faixaDoMicrofoneRemota = evento.track;
      else if (!faixaDoBipRemota) faixaDoBipRemota = evento.track;
      else faixaDoMicrofoneRemota = evento.track;
    };
    parA.addTrack(faixaDoBip, destino.stream);
    parA.addTrack(faixaDoMicrofone, fluxoDoMicrofone);

    opcoes.aoFase?.('conectando');
    const oferta = await parA.createOffer();
    await parA.setLocalDescription(oferta);
    await parB.setRemoteDescription(oferta);
    soltarCandidatosDeB();
    const resposta = await parB.createAnswer();
    await parB.setLocalDescription(resposta);
    await parA.setRemoteDescription(resposta);
    soltarCandidatosDeA();

    const inicioDaEspera = agora();
    while (parA.connectionState !== 'connected') {
      if (parA.connectionState === 'failed' || parA.connectionState === 'closed') throw erroComNome('SemConexao');
      if (agora() - inicioDaEspera >= limite) throw erroComNome('TempoEsgotado');
      await dormir(INTERVALO_DA_ESPERA_MS);
    }
    // O `ontrack` chega junto com a descrição remota; a espera curta cobre o
    // navegador que só entrega a faixa depois de a conexão subir.
    const inicioDasFaixas = agora();
    while (!faixaDoBipRemota && agora() - inicioDasFaixas < ESPERA_DAS_FAIXAS_MS) {
      await dormir(INTERVALO_DA_ESPERA_MS);
    }
    if (!faixaDoBipRemota) throw erroComNome('SemBip');
    const bipRemoto = faixaDoBipRemota;
    const microfoneRemoto = faixaDoMicrofoneRemota;

    const audioDoBip = criarAudio();
    audios.push(audioDoBip);
    audioDoBip.srcObject = criarFluxo([bipRemoto]);
    // A chamada já conectou: leia o modo do aparelho mesmo se o navegador
    // bloquear a reprodução local do bip.
    opcoes.aoFase?.('bip');
    try {
      await audioDoBip.play();
    } catch {
      // Sem reprodução local, o dono ouviria silêncio e culparia o aparelho.
      throw erroComNome('FalhaNaReproducao');
    }
    if (microfoneRemoto) {
      // Um elemento mudo só para o navegador entregar a faixa do microfone:
      // sem nada puxando por ela, alguns navegadores não entregam o sinal.
      const audioDoMicrofone = criarAudio();
      audios.push(audioDoMicrofone);
      audioDoMicrofone.muted = true;
      audioDoMicrofone.srcObject = criarFluxo([microfoneRemoto]);
      try {
        await audioDoMicrofone.play();
      } catch {
        // A medição usa o analisador, não este elemento.
      }
    }

    const oscilador = contexto.createOscillator();
    oscilador.type = 'sine';
    oscilador.frequency.value = FREQUENCIA_DO_BIP_HZ;
    const ganho = contexto.createGain();
    ganho.gain.value = 0;
    oscilador.connect(ganho);
    ganho.connect(destino);
    const comeco = contexto.currentTime + FOLGA_ANTES_DO_BIP_MS / 1000;
    const duracaoDoBip = DURACAO_DO_BIP_MS / 1000;
    const passo = (DURACAO_DO_BIP_MS + ESPACO_ENTRE_BIPS_MS) / 1000;
    for (let indice = 0; indice < BIPS_DO_TESTE; indice += 1) {
      const inicioDoBip = comeco + indice * passo;
      ganho.gain.setValueAtTime(0, inicioDoBip);
      ganho.gain.linearRampToValueAtTime(VOLUME_DO_BIP, inicioDoBip + 0.02);
      ganho.gain.setValueAtTime(VOLUME_DO_BIP, inicioDoBip + duracaoDoBip - 0.02);
      ganho.gain.linearRampToValueAtTime(0, inicioDoBip + duracaoDoBip);
    }
    oscilador.start(comeco);
    oscilador.stop(comeco + BIPS_DO_TESTE * passo);
    resultado.bips = BIPS_DO_TESTE;
    await dormir(FOLGA_ANTES_DO_BIP_MS + BIPS_DO_TESTE * (DURACAO_DO_BIP_MS + ESPACO_ENTRE_BIPS_MS) + ESPERA_APOS_OS_BIPS_MS);

    if (microfoneRemoto) {
      opcoes.aoFase?.('microfone');
      const fonte = contexto.createMediaStreamSource(criarFluxo([microfoneRemoto]));
      const analisador = contexto.createAnalyser();
      analisador.fftSize = 2048;
      fonte.connect(analisador);
      const buffer = new Float32Array(analisador.fftSize);
      const medidor: AnalisadorDeAudio = {
        ler: () => {
          analisador.getFloatTimeDomainData(buffer);
          return buffer;
        },
        parar: () => {
          try {
            fonte.disconnect();
          } catch {
            // Já estava desconectada.
          }
        },
      };
      const medicao = await medirCom(medidor, {
        duracaoMs: duracaoDoMicrofone,
        intervaloMs: INTERVALO_DO_MICROFONE_MS,
        agora,
        dormir,
      });
      resultado.microfoneMedido = medicao.feita;
      resultado.picoMicrofone = medicao.pico;
    }
    resultado.ok = true;
    return resultado;
  } catch (erro) {
    resultado.motivo = motivoDoErro(erro, limite);
    return resultado;
  } finally {
    soltar();
  }
}
