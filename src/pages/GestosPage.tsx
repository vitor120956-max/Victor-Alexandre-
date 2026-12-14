/**
 * A tela de gestos: a câmera liga quando o dono manda, e diz o que está vendo.
 *
 * Pedido do dono (0.99.21): *"quero que o JARVIS tenha acesso à câmera para ver o
 * movimento que eu fizer com a mão, aí ele arrasta a tela para cima ou para
 * baixo, curte um vídeo, abre ou fecha com algum movimento."*
 *
 * Três decisões que valem explicação:
 *
 * 1. **A câmera só abre ao clicar em Ligar.** Nada de "abre junto com a página".
 *    Câmera ligada sem pedido é o tipo de coisa que assusta, e com razão.
 * 2. **O vídeo nunca sai do aparelho.** O MediaPipe roda aqui; o que sobe para o
 *    servidor são só o nome do gesto e a confiança.
 * 3. **A tela mostra o que o JARVIS entendeu**, com a confiança medida. Sem isso
 *    o dono fica tentando gestos no escuro e achando que está quebrado — foi o
 *    que aconteceu com o microfone.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, CameraOff, Hand, AlertTriangle, Loader2, StopCircle } from 'lucide-react';

import { lerGesto, NOMES, type Gesto, type Ponto } from '../lib/gestos';
import { enviarGesto } from '../lib/api';
import { useApp } from '../context/AppContext';

interface ResultadoDoGesto {
  executou?: boolean;
  gesto?: string;
  acao?: string;
  motivo?: string;
}

/** O modelo é baixado por este endereço — o servidor não carrega binário no Git. */
const MODELO = '/modelos/hand_landmarker.task';

export default function GestosPage() {
  const { executeSkill } = useApp();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const detectorRef = useRef<{ detectForVideo: (v: HTMLVideoElement, t: number) => unknown; close: () => void } | null>(null);
  const quadroRef = useRef<number>(0);
  const anteriorRef = useRef<{ y: number; quando: number } | null>(null);

  const [ligado, setLigado] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');
  const [leitura, setLeitura] = useState<{ gesto: Gesto; confianca: number; dedos: number }>({
    gesto: 'nenhum',
    confianca: 0,
    dedos: 0,
  });
  const [ultimoEnviado, setUltimoEnviado] = useState<ResultadoDoGesto | null>(null);
  const [execucoes, setExecucoes] = useState(0);

  const parar = useCallback(() => {
    if (quadroRef.current) cancelAnimationFrame(quadroRef.current);
    quadroRef.current = 0;
    streamRef.current?.getTracks().forEach((faixa) => faixa.stop());
    streamRef.current = null;
    detectorRef.current?.close();
    detectorRef.current = null;
    anteriorRef.current = null;
    setLigado(false);
    setLeitura({ gesto: 'nenhum', confianca: 0, dedos: 0 });
  }, []);

  // Fechar a aba não pode deixar a câmera acesa.
  useEffect(() => parar, [parar]);

  const enviarLeitura = useCallback((gesto: Gesto, confianca: number) => {
    void enviarGesto(gesto, confianca)
      .then((resposta) => {
        setUltimoEnviado(resposta.result ?? null);
        if (resposta.result?.executou) setExecucoes((total) => total + 1);
      })
      .catch(() => {
        // Falha de rede não pode derrubar a câmera: o dono continua vendo a mão.
        setUltimoEnviado({ motivo: 'o servidor não respondeu ao gesto' });
      });
  }, []);

  const ligar = useCallback(async () => {
    setErro('');
    setCarregando(true);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error(
          'O navegador não oferece a câmera nesta página. Isso acontece em `http://` numa rede — ' +
            'a câmera exige `https://` ou `localhost`. Abra pelo túnel (Máquina → “Abrir no celular”).',
        );
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      // O MediaPipe é carregado só agora: baixar 30 MB ao abrir a página seria
      // esconder o custo de ligar a câmera.
      const visao = await import('@mediapipe/tasks-vision');
      const arquivos = await visao.FilesetResolver.forVisionTasks(
        'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.3.0/wasm',
      );
      const detector = await visao.HandLandmarker.createFromOptions(arquivos, {
        baseOptions: { modelAssetPath: MODELO, delegate: 'GPU' },
        runningMode: 'VIDEO',
        numHands: 1,
      });
      detectorRef.current = detector as unknown as typeof detectorRef.current;

      // O servidor também precisa saber que ligou: a trava é dele, não da tela.
      await executeSkill('gestos.mao', { acao: 'ligar' }, { confirmed: true }).catch(() => undefined);

      setLigado(true);
      setCarregando(false);

      const laco = () => {
        const video = videoRef.current;
        const detectorAtual = detectorRef.current;
        if (!video || !detectorAtual) return;
        const agora = performance.now();
        let pontos: Ponto[] | null = null;
        try {
          const resultado = detectorAtual.detectForVideo(video, agora) as {
            landmarks?: Ponto[][];
          };
          pontos = resultado.landmarks?.[0] ?? null;
        } catch {
          pontos = null;
        }

        // Desenho simples: o dono vê que a mão foi encontrada.
        const canvas = canvasRef.current;
        if (canvas) {
          const contexto = canvas.getContext('2d');
          if (contexto) {
            contexto.clearRect(0, 0, canvas.width, canvas.height);
            pontos?.forEach((ponto) => {
              contexto.beginPath();
              contexto.arc(ponto.x * canvas.width, ponto.y * canvas.height, 3, 0, Math.PI * 2);
              contexto.fillStyle = '#8bd3a5';
              contexto.fill();
            });
          }
        }

        const interpretado = lerGesto(pontos, anteriorRef.current, agora);
        if (pontos) anteriorRef.current = { y: pontos[0].y, quando: agora };
        setLeitura(interpretado);

        if (interpretado.gesto !== 'nenhum') {
          enviarLeitura(interpretado.gesto, interpretado.confianca);
        }
        quadroRef.current = requestAnimationFrame(laco);
      };
      quadroRef.current = requestAnimationFrame(laco);
    } catch (falha) {
      parar();
      setCarregando(false);
      setErro(falha instanceof Error ? falha.message : 'Não consegui ligar a câmera.');
    }
  }, [enviarLeitura, executeSkill, parar]);

  const desligar = useCallback(() => {
    // Avisar o servidor é o que garante que ele pare de executar teclas, mesmo
    // que esta aba trave.
    void executeSkill('gestos.mao', { acao: 'desligar' }, { confirmed: true }).catch(() => undefined);
    parar();
    setUltimoEnviado(null);
  }, [executeSkill, parar]);

  return (
    <div className="pagina">
      <header className="pagina-cabecalho">
        <div>
          <h1>
            <Hand size={22} /> Gestos da mão
          </h1>
          <p>
            A câmera vê a sua mão e o PC aperta a tecla. <strong>O vídeo não sai do aparelho</strong> —
            só o nome do gesto vai para o servidor.
          </p>
        </div>
        {ligado ? (
          <button className="button button-perigo" onClick={desligar}>
            <StopCircle size={16} /> Desligar a câmera
          </button>
        ) : (
          <button className="button button-primary" disabled={carregando} onClick={() => void ligar()}>
            {carregando ? <Loader2 size={16} className="girando" /> : <Camera size={16} />}
            {carregando ? 'Preparando…' : 'Ligar a câmera'}
          </button>
        )}
      </header>

      {erro && (
        <div className="maquina-alerta maquina-alerta-erro">
          <AlertTriangle size={16} /> {erro}
        </div>
      )}

      <div className="gestos-palco">
        <video ref={videoRef} className="gestos-video" muted playsInline />
        <canvas ref={canvasRef} className="gestos-canvas" width={640} height={480} />
        {!ligado && (
          <div className="gestos-vazio">
            <CameraOff size={28} />
            <p>A câmera está desligada. Nada é lido até você clicar em “Ligar a câmera”.</p>
          </div>
        )}
      </div>

      <div className="gestos-painel">
        <div>
          <span className="gestos-rotulo">O JARVIS está vendo</span>
          <strong>{NOMES[leitura.gesto]}</strong>
          <span className="gestos-dica">
            {leitura.gesto === 'nenhum'
              ? 'Levante a mão aberta, com o computador/celular de frente para ela.'
              : `${Math.round(leitura.confianca * 100)}% de certeza · ${leitura.dedos} dedo(s)`}
          </span>
        </div>
        <div>
          <span className="gestos-rotulo">Teclas apertadas</span>
          <strong>{execucoes}</strong>
          <span className="gestos-dica">
            {ultimoEnviado?.motivo ?? (ultimoEnviado?.acao ? `Última: ${ultimoEnviado.acao}` : '—')}
          </span>
        </div>
      </div>

      <section className="gestos-ajuda">
        <h2>Os gestos</h2>
        <ul>
          <li>
            <strong>Palma aberta</strong> — tocar ou pausar
          </li>
          <li>
            <strong>Mão aberta subindo</strong> — rolar para cima (e descendo, para baixo)
          </li>
          <li>
            <strong>Dois dedos subindo</strong> — volume (e descendo, para baixo)
          </li>
          <li>
            <strong>Dois dedos em pé</strong> — próxima faixa
          </li>
        </ul>
        <p>
          <strong>Joinha não curte nada.</strong> Curtir quando erra publica para outra pessoa — se
          você quiser, é uma escolha sua e fica registrada em “gestos.mao”.
        </p>
      </section>
    </div>
  );
}
