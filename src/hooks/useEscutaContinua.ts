import { useCallback, useEffect, useRef, useState } from 'react';
import { liberarMicrofone, novoNomeDeMicrofone, pedirMicrofone } from '../lib/microfone';
import { encontrarAtivacao, ehComandoDeMudo } from '../lib/palavraDeAtivacao';
import { temAplicativoAndroidNativo } from '../lib/vozAndroid';
import { registrarEvento } from '../lib/vozAgenteDiagnostico';

/**
 * 0.103.0 — escuta contínua com palavra de ativação.
 *
 * O dono quer chamar o JARVIS como se chama um assistente: diz "Jarvis" e ele
 * escuta. O que o navegador oferece é o reconhecimento de voz dele mesmo
 * (Chrome/Edge); este hook mantém o microfone ligado, procura a palavra e
 * separa o pedido.
 *
 * O que foi pensado para não dar errado:
 *
 * - **A própria voz do JARVIS não vira comando.** Enquanto ele fala a
 *   resposta, o reconhecimento é abortado; quando a fala termina, ele
 *   religa. Sem isto, a resposta falada contendo "JARVIS" chamaria o JARVIS
 *   de novo, em laço.
 * - **"Jarvis" sozinho abre uma janela de 12 s.** O dono diz "Jarvis", ouve
 *   o bip e fala o pedido; se não falar nada, volta a dormir.
 * - **Pedido com o JARVIS ocupado fica guardado** e sai assim que ele
 *   terminar, em vez de ser descartado.
 * - Silêncio e falhas temporárias de rede não encerram a escuta: a rede usa
 *   retentativas com backoff enquanto o usuário não desligar. Bloqueio de
 *   permissão continua sendo um erro que exige ação explícita.
 *
 * O que este hook não promete: o reconhecedor do navegador é um serviço do
 * próprio navegador (no Chrome, na nuvem) — precisa de internet, e a aba do
 * JARVIS precisa estar aberta.
 */

interface RecognitionResultLike {
  isFinal: boolean;
  0: { transcript: string };
}

interface RecognitionEventLike {
  resultIndex?: number;
  results: {
    length: number;
    [index: number]: RecognitionResultLike;
  };
}

interface RecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: RecognitionEventLike) => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type RecognitionConstructor = new () => RecognitionLike;

export type EstadoDaEscuta =
  | 'desligada'
  | 'dormindo'
  | 'ouvindo'
  | 'inseguro'
  | 'sem-permissao'
  | 'sem-suporte'
  | 'erro';

export interface OpcoesDaEscuta {
  /** Recebe o pedido já sem a palavra de ativação. */
  aoComando: (texto: string) => void;
  /** O JARVIS está falando a resposta: o microfone não pode ouvir a própria voz. */
  falando: boolean;
  /** Há um pedido em andamento: o comando fica guardado até terminar. */
  ocupado: boolean;
  /** Silencia o TTS quando uma ordem de mudo é reconhecida. */
  aoSilenciar: () => void;
}

const JANELA_DO_COMANDO_MS = 12_000;
const REINICIO_MS = 350;
const MUDO_APOS_FALA_MS = 500;
const ATRASO_MAX_REDE_MS = 8_000;

const MENSAGEM_INSEGURO =
  'O microfone precisa de uma conexão segura, e esta página está em `http://` numa rede. ' +
  'Não é permissão: o navegador nem oferece o microfone aqui. Abra o JARVIS pelo endereço ' +
  '`http://localhost:8000` do túnel (aba Máquina → “Abrir no celular (com voz)”) — por ali ' +
  'o microfone funciona.';

function recognitionConstructor(): RecognitionConstructor | undefined {
  if (typeof window === 'undefined') return undefined;
  const target = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return target.SpeechRecognition ?? target.webkitSpeechRecognition;
}

export function useEscutaContinua({ aoComando, falando, ocupado, aoSilenciar }: OpcoesDaEscuta) {
  const [estado, setEstado] = useState<EstadoDaEscuta>('desligada');
  const [erro, setErro] = useState('');
  const recognitionRef = useRef<RecognitionLike | null>(null);
  const ativaRef = useRef(false);
  const estadoRef = useRef<EstadoDaEscuta>('desligada');
  const falandoRef = useRef(falando);
  const ocupadoRef = useRef(ocupado);
  const aoComandoRef = useRef(aoComando);
  const aoSilenciarRef = useRef(aoSilenciar);
  const mudoAteRef = useRef(0);
  const adiadoRef = useRef(false);
  const reinicioRef = useRef<number | undefined>(undefined);
  const janelaRef = useRef<number | undefined>(undefined);
  const pendenteRef = useRef('');
  const audioRef = useRef<AudioContext | null>(null);
  // 0.103.1 — o microfone tem um dono por vez: o botão de voz e a escuta não
  // podem abrir dois reconhecedores juntos (no Android o segundo fica sem áudio).
  const nomeRef = useRef(novoNomeDeMicrofone('escuta'));
  const falhasDeRedeRef = useRef(0);
  const modoNativo = temAplicativoAndroidNativo();
  const supported = !modoNativo && typeof window !== 'undefined' && Boolean(recognitionConstructor());

  const marcar = useCallback((novo: EstadoDaEscuta) => {
    estadoRef.current = novo;
    setEstado(novo);
  }, []);

  useEffect(() => {
    aoComandoRef.current = aoComando;
  }, [aoComando]);

  useEffect(() => {
    ocupadoRef.current = ocupado;
  }, [ocupado]);

  useEffect(() => {
    aoSilenciarRef.current = aoSilenciar;
  }, [aoSilenciar]);

  const despachar = useCallback(() => {
    const comando = pendenteRef.current;
    if (!comando || ocupadoRef.current) return;
    pendenteRef.current = '';
    // Agente de diagnóstico: o comando foi efetivamente enviado.
    registrarEvento('envio', 'useEscutaContinua.despachar', 'ok', {
      detalhe: 'comando despachado para o JARVIS',
      texto: comando,
      origem: 'falado',
    });
    aoComandoRef.current(comando);
  }, []);

  useEffect(() => {
    if (!ocupado) despachar();
  }, [ocupado, despachar]);

  const campainha = useCallback(() => {
    const contexto = audioRef.current;
    if (!contexto) return;
    try {
      const oscilador = contexto.createOscillator();
      const ganho = contexto.createGain();
      oscilador.type = 'sine';
      oscilador.frequency.value = 880;
      const agora = contexto.currentTime;
      ganho.gain.setValueAtTime(0.0001, agora);
      ganho.gain.exponentialRampToValueAtTime(0.12, agora + 0.02);
      ganho.gain.exponentialRampToValueAtTime(0.0001, agora + 0.22);
      oscilador.connect(ganho);
      ganho.connect(contexto.destination);
      oscilador.start(agora);
      oscilador.stop(agora + 0.25);
    } catch {
      // O bip é um extra: sem ele, a escuta continua.
    }
  }, []);

  const tentarReiniciar = useCallback(() => {
    if (!ativaRef.current) return;
    if (falandoRef.current) {
      adiadoRef.current = true;
      return;
    }
    window.clearTimeout(reinicioRef.current);
    const atraso = falhasDeRedeRef.current > 0
      ? Math.min(ATRASO_MAX_REDE_MS, REINICIO_MS * (2 ** Math.min(falhasDeRedeRef.current, 5)))
      : REINICIO_MS;
    reinicioRef.current = window.setTimeout(() => {
      if (!ativaRef.current) return;
      if (falandoRef.current) {
        adiadoRef.current = true;
        return;
      }
      try {
        recognitionRef.current?.start();
      } catch {
        // Já estava ouvindo.
      }
    }, atraso);
  }, []);

  const fecharJanela = useCallback(() => {
    window.clearTimeout(janelaRef.current);
    janelaRef.current = undefined;
  }, []);

  const abrirJanela = useCallback(() => {
    fecharJanela();
    marcar('ouvindo');
    janelaRef.current = window.setTimeout(() => {
      if (estadoRef.current === 'ouvindo') marcar('dormindo');
    }, JANELA_DO_COMANDO_MS);
  }, [fecharJanela, marcar]);

  const desligar = useCallback(() => {
    const tinhaPendente = Boolean(pendenteRef.current);
    ativaRef.current = false;
    liberarMicrofone(nomeRef.current);
    adiadoRef.current = false;
    pendenteRef.current = '';
    window.clearTimeout(reinicioRef.current);
    fecharJanela();
    try {
      recognitionRef.current?.abort();
    } catch {
      // Já parado.
    }
    recognitionRef.current = null;
    setErro('');
    marcar('desligada');
    if (tinhaPendente) {
      // O comando estava guardado e a escuta parou antes de enviá-lo: a rota
      // saiu de contexto sem cumprir a ordem pedida.
      registrarEvento('contexto', 'useEscutaContinua.desligar', 'fora-contexto', {
        detalhe: 'escuta encerrada com comando pendente: a ordem foi perdida',
      });
    }
  }, [fecharJanela, marcar]);

  const ligar = useCallback(() => {
    if (modoNativo) {
      setErro('');
      marcar('sem-suporte');
      return;
    }
    const Constructor = recognitionConstructor();
    if (!Constructor) {
      setErro('Este navegador não tem reconhecimento de voz. Use o Chrome ou o Edge.');
      marcar('sem-suporte');
      return;
    }
    if (window.isSecureContext === false) {
      setErro(MENSAGEM_INSEGURO);
      marcar('inseguro');
      return;
    }
    if (ativaRef.current) return;
    // Se o botão de voz estiver com o microfone, ele sai do caminho; e se
    // alguém tomar o microfone depois, a escuta desliga sozinha.
    pedirMicrofone(nomeRef.current, () => {
      desligar();
    });

    setErro('');
    falhasDeRedeRef.current = 0;
    pendenteRef.current = '';
    try {
      audioRef.current = audioRef.current ?? new AudioContext();
      void audioRef.current.resume();
    } catch {
      audioRef.current = null;
    }

    const recognition = new Constructor();
    recognition.lang = 'pt-BR';
    recognition.continuous = true;
    recognition.interimResults = false;

    recognition.onresult = (event) => {
      if (!ativaRef.current) return;
      if (falandoRef.current || Date.now() < mudoAteRef.current) return;
      for (let index = event.resultIndex ?? 0; index < event.results.length; index += 1) {
        const resultado = event.results[index];
        if (!resultado?.isFinal) continue;
        const texto = resultado[0]?.transcript?.trim() ?? '';
        if (!texto) continue;
        falhasDeRedeRef.current = 0;
        const ativacao = encontrarAtivacao(texto);
        const pedidoPossivelDeMudo = ativacao.achou ? ativacao.comando : texto;
        if (ehComandoDeMudo(pedidoPossivelDeMudo)) {
          desligar();
          aoSilenciarRef.current();
          return;
        }
        let comando = '';
        if (estadoRef.current === 'ouvindo') {
          // Janela aberta: o que vier é o pedido, com ou sem a palavra de novo.
          comando = ativacao.achou ? ativacao.comando : texto;
          if (!comando) {
            abrirJanela();
            continue;
          }
        } else {
          if (!ativacao.achou) continue;
          campainha();
          comando = ativacao.comando;
          if (!comando) {
            abrirJanela();
            continue;
          }
        }
        fecharJanela();
        marcar('dormindo');
        pendenteRef.current = comando;
        // Agente de diagnóstico: reconheceu o comando e vai despachar.
        registrarEvento('reconhecimento', 'useEscutaContinua.recognition.onresult', 'ok', {
          detalhe: 'palavra de ativação + comando reconhecidos',
          texto: comando,
          origem: 'falado',
        });
        despachar();
      }
    };

    recognition.onerror = (event) => {
      const codigo = event.error;
      if (codigo === 'aborted' || codigo === 'no-speech') return;
      if (codigo === 'not-allowed' || codigo === 'service-not-allowed') {
        ativaRef.current = false;
        setErro(
          window.isSecureContext === false
            ? MENSAGEM_INSEGURO
            : 'O navegador bloqueou o microfone. Clique no cadeado da barra de endereço, ' +
                'escolha Microfone → Permitir e clique no botão de novo.',
        );
        marcar('sem-permissao');
        return;
      }
      if (codigo === 'network') {
        // Enquanto a pessoa mantiver a escuta ligada, falhas de rede são
        // temporárias: manteremos o retry com backoff, sem encerrar o modo.
        falhasDeRedeRef.current += 1;
        return;
      }
      ativaRef.current = false;
      setErro(
        codigo === 'audio-capture'
          ? 'O sistema não entregou áudio do microfone. Se a ligação do celular funciona e só os ' +
              'apps falham, pode ser um fone fantasma: tire qualquer fone do conector. A aba ' +
              'Máquina tem o diagnóstico “Microfone e áudio do celular”.'
          : `O reconhecimento de voz parou (${codigo}). Clique no botão para tentar de novo.`,
      );
      marcar('erro');
    };

    recognition.onend = () => {
      if (ativaRef.current) tentarReiniciar();
    };

    recognitionRef.current = recognition;
    ativaRef.current = true;
    marcar('dormindo');
    try {
      recognition.start();
      registrarEvento('ativacao', 'useEscutaContinua.ligar', 'ok', {
        detalhe: 'escuta contínua iniciada (palavra de ativação)',
      });
    } catch {
      setErro('Não foi possível iniciar o microfone agora.');
      desligar();
      registrarEvento('ativacao', 'useEscutaContinua.ligar', 'falhou', {
        detalhe: 'o navegador não iniciou a escuta contínua',
      });
    }
  }, [abrirJanela, campainha, despachar, desligar, fecharJanela, marcar, modoNativo, tentarReiniciar]);

  const toggle = useCallback(() => {
    if (ativaRef.current) {
      desligar();
    } else {
      ligar();
    }
  }, [desligar, ligar]);

  // A voz do JARVIS não pode virar comando: aborta enquanto ele fala e
  // religa quando termina.
  useEffect(() => {
    const estavaFalando = falandoRef.current;
    falandoRef.current = falando;
    if (falando) {
      try {
        recognitionRef.current?.abort();
      } catch {
        // Já parado.
      }
      return;
    }
    if (estavaFalando) mudoAteRef.current = Date.now() + MUDO_APOS_FALA_MS;
    if (adiadoRef.current) {
      adiadoRef.current = false;
      tentarReiniciar();
    }
  }, [falando, tentarReiniciar]);

  useEffect(
    () => () => {
      ativaRef.current = false;
      liberarMicrofone(nomeRef.current);
      window.clearTimeout(reinicioRef.current);
      window.clearTimeout(janelaRef.current);
      try {
        recognitionRef.current?.abort();
      } catch {
        // Já parado.
      }
      void audioRef.current?.close();
    },
    [],
  );

  const ativa = estado === 'dormindo' || estado === 'ouvindo';
  return { supported, estado, erro, ativa, toggle, desligar };
}
