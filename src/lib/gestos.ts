/**
 * Que gesto a mão está fazendo? — decisão pura, testável sem câmera.
 *
 * Pedido do dono (0.99.21): *"quero que o JARVIS tenha acesso à câmera para ver o
 * movimento que eu fizer com a mão, aí ele arrasta a tela para cima ou para
 * baixo, curte um vídeo, abre ou fecha com algum movimento."*
 *
 * Este arquivo **não** abre a câmera e **não** desenha nada: recebe os 21 pontos
 * que o MediaPipe devolveu e responde o nome do gesto + uma confiança. A câmera,
 * o modelo e o envio da tecla ficam de fora de propósito — assim a parte que
 * decide pode ser testada com números fixos.
 *
 * ## Por que poucos gestos
 *
 * Cada gesto a mais é uma chance de errar com a mão passando perto. O dono tem
 * **toque fantasma** no celular: um gesto falso aqui é a mesma família de
 * problema. Ficam seis, todos com geometria bem distinta entre si.
 *
 * ## A câmera precisa de `https://` ou `localhost`
 *
 * Isso é regra do navegador, não escolha do projeto. Pelo túnel
 * (`http://localhost:8000`) funciona; por `http://192.168.x.x` o navegador nem
 * oferece a câmera — o mesmo motivo que já derrubou o microfone.
 */

/** Um ponto do MediaPipe: x e y normalizados (0..1), z relativo. */
export interface Ponto {
  x: number;
  y: number;
  z?: number;
}

/** Os gestos que existem. Lista fechada: o servidor só conhece estes nomes. */
export type Gesto =
  | 'mao-cima'
  | 'mao-baixo'
  | 'dois-dedos-cima'
  | 'dois-dedos-baixo'
  | 'palma'
  | 'paz'
  | 'joinha'
  | 'nenhum';

export interface LeituraDoGesto {
  gesto: Gesto;
  confianca: number;
  /** Distância da mão ao centro da imagem, de 0 (fora) a 1 (centro). */
  centralidade: number;
  /** Quantos dedos estão estendidos. Útil para explicar o que o JARVIS "viu". */
  dedos: number;
}

// Índices do MediaPipe HandLandmarker (documentação oficial).
const PULSO = 0;
const POLEGAR_PONTA = 4;
const INDICADOR_BASE = 5;
const INDICADOR_PONTA = 8;
const MEDIO_BASE = 9;
const MEDIO_PONTA = 12;
const ANELAR_BASE = 13;
const ANELAR_PONTA = 16;
const MINDINHO_BASE = 17;
const MINDINHO_PONTA = 20;

function distancia(a: Ponto, b: Ponto): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

/** Largura da palma: régua para medir tudo em unidade de mão, não em pixel. */
function larguraDaPalma(pontos: Ponto[]): number {
  return Math.max(distancia(pontos[INDICADOR_BASE], pontos[MINDINHO_BASE]), 0.0001);
}

/**
 * Um dedo está esticado?
 *
 * A ponta fica **mais longe do pulso** que a base do mesmo dedo quando ele está
 * esticado, e mais perto quando está dobrado. Medir por distância ao pulso
 * funciona com a mão em qualquer ângulo — medir só o `y` falha com a mão de lado.
 */
function dedoEsticado(pontos: Ponto[], base: number, ponta: number): boolean {
  const pulso = pontos[PULSO];
  return distancia(pontos[ponta], pulso) > distancia(pontos[base], pulso) * 1.15;
}

/**
 * O polegar não fica alinhado com o pulso: a referência é o outro lado da mão.
 *
 * Também precisa estar **longe do indicador**. Dobrado sobre a palma, a ponta do
 * polegar fica perto do indicador — e sem esta segunda condição um punho fechado
 * era lido como "joinha", que no servidor é a tecla de curtir.
 */
function polegarEsticado(pontos: Ponto[]): boolean {
  const palma = larguraDaPalma(pontos);
  const longeDoIndicador =
    distancia(pontos[POLEGAR_PONTA], pontos[INDICADOR_BASE]) > palma * 0.8;
  const longeDoPulso = distancia(pontos[POLEGAR_PONTA], pontos[PULSO]) > palma * 0.9;
  return longeDoIndicador && longeDoPulso;
}

/** Lista de quais dedos estão esticados, na ordem polegar → mindinho. */
function dedosEsticados(pontos: Ponto[]): boolean[] {
  return [
    polegarEsticado(pontos),
    dedoEsticado(pontos, INDICADOR_BASE, INDICADOR_PONTA),
    dedoEsticado(pontos, MEDIO_BASE, MEDIO_PONTA),
    dedoEsticado(pontos, ANELAR_BASE, ANELAR_PONTA),
    dedoEsticado(pontos, MINDINHO_BASE, MINDINHO_PONTA),
  ];
}

/**
 * Traduz uma leitura do MediaPipe em gesto.
 *
 * `anterior` serve para o que depende de **movimento**, não de forma: "mão para
 * cima" é a mão aberta subindo na imagem, e isso só existe comparando dois
 * quadros. Sem `anterior`, os gestos de movimento nunca são devolvidos — em vez
 * de adivinhar pela posição, o que faria a tela rolar com a mão parada.
 */
export function lerGesto(
  pontos: Ponto[] | null | undefined,
  anterior?: { y: number; quando: number } | null,
  agora = 0,
): LeituraDoGesto {
  const vazio: LeituraDoGesto = { gesto: 'nenhum', confianca: 0, centralidade: 0, dedos: 0 };
  if (!pontos || pontos.length < 21) return vazio;

  const esticados = dedosEsticados(pontos);
  const dedos = esticados.filter(Boolean).length;
  const pulso = pontos[PULSO];
  // Centro da imagem é (0.5, 0.5): mão na borda é mão que vai sair do quadro.
  const centralidade = Math.max(0, 1 - Math.hypot(pulso.x - 0.5, pulso.y - 0.5) * 2);
  const base = { centralidade, dedos };

  const [polegar, indicador, medio, anelar, mindinho] = esticados;
  const doisDedos = !polegar && indicador && medio && !anelar && !mindinho;
  const maoAberta = dedos === 5;

  // Movimento vem ANTES da forma parada: a mesma mão aberta é "palma" quando
  // está parada e "mão subindo" quando sobe. Se a forma fosse checada primeiro,
  // ela venceria sempre e o gesto de rolar nunca existiria.
  if (anterior && agora > anterior.quando) {
    const dt = Math.min(Math.max((agora - anterior.quando) / 1000, 0.05), 1);
    // Velocidade em fração da imagem por segundo. Subir = y diminuindo.
    const velocidade = (anterior.y - pulso.y) / dt;
    const LIMIAR = 0.55; // ~meia tela por segundo: lento demais e dispara sozinho
    if (Math.abs(velocidade) > LIMIAR) {
      const confianca = Math.min(0.95, 0.72 + Math.abs(velocidade) * 0.1);
      if (doisDedos) {
        return {
          ...base,
          gesto: velocidade > 0 ? 'dois-dedos-cima' : 'dois-dedos-baixo',
          confianca,
        };
      }
      if (maoAberta) {
        return { ...base, gesto: velocidade > 0 ? 'mao-cima' : 'mao-baixo', confianca };
      }
    }
  }

  // Palma aberta parada: os cinco esticados. É o gesto mais fácil de acertar e
  // o mais improvável de sair sozinho — daí ser o play/pause.
  if (maoAberta) {
    return { ...base, gesto: 'palma', confianca: 0.9 };
  }

  // Paz: indicador e médio, o resto dobrado. Sem polegar, senão se confunde com
  // "três" de lado.
  if (doisDedos) {
    return { ...base, gesto: 'paz', confianca: 0.87 };
  }

  // Joinha: só o polegar. Desligado no servidor por padrão (curtir é público).
  if (polegar && !indicador && !medio && !anelar && !mindinho) {
    return { ...base, gesto: 'joinha', confianca: 0.8 };
  }

  // Punho e gestos não mapeados não retornam nada aproveitável: é melhor não
  // agir do que escolher o "mais parecido".
  return { ...base, gesto: 'nenhum', confianca: 0 };
}

/** Nome legível para a tela — o dono vê o que o JARVIS entendeu. */
export const NOMES: Record<Gesto, string> = {
  'mao-cima': 'Mão aberta subindo',
  'mao-baixo': 'Mão aberta descendo',
  'dois-dedos-cima': 'Dois dedos subindo',
  'dois-dedos-baixo': 'Dois dedos descendo',
  palma: 'Palma aberta',
  paz: 'Dois dedos em pé',
  joinha: 'Joinha',
  nenhum: 'Nenhum',
};
