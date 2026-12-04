/**
 * Gestos: a decisão testada com mãos de mentira.
 *
 * Não há câmera aqui — e é esse o ponto. A parte que decide qual gesto foi feito
 * é a que erra, e ela pode ser verificada com coordenadas fixas. Se ela estiver
 * certa, a câmera só precisa entregar os 21 pontos.
 */
import { describe, expect, it } from 'vitest';

import { lerGesto, type Ponto } from './gestos';

/** Monta uma mão com os dedos pedidos esticados, em pé e centrada. */
function mao(esticados: [boolean, boolean, boolean, boolean, boolean]): Ponto[] {
  // Pulso embaixo (y alto), dedos subindo (y menor). x=0.5 é o centro.
  const pontos: Ponto[] = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5 }));
  pontos[0] = { x: 0.5, y: 0.55 }; // pulso (centro da imagem é 0.5)

  const bases = [2, 5, 9, 13, 17]; // polegar, indicador, médio, anelar, mindinho
  const pontas = [4, 8, 12, 16, 20];
  const deslocamento = [0.16, 0.06, 0, -0.06, -0.12];

  bases.forEach((_, indice) => {
    const x = 0.5 + deslocamento[indice];
    // Base e ponta de todos os dedos, inclusive o mindinho — deixar uma sem
    // desenhar fazia o dedo dobrado contar como esticado (o teste acusou isso).
    pontos[bases[indice]] = { x, y: 0.62 };
    // Dedo dobrado volta para perto da base — dobrar "para baixo" aumentaria a
    // distância ao pulso e faria o dedo contar como esticado.
    pontos[pontas[indice]] = esticados[indice]
      ? { x, y: 0.35 }
      : { x: 0.5 + deslocamento[indice] * 0.5, y: 0.6 };
  });
  // O polegar sai para o lado, não para cima: é assim na mão de verdade.
  if (esticados[0]) {
    pontos[4] = { x: 0.28, y: 0.6 };
    pontos[2] = { x: 0.36, y: 0.66 };
  }
  return pontos;
}

describe('lerGesto', () => {
  it('não decide nada sem os 21 pontos', () => {
    expect(lerGesto(null).gesto).toBe('nenhum');
    expect(lerGesto([]).gesto).toBe('nenhum');
    expect(lerGesto(mao([true, true, true, true, true]).slice(0, 10)).gesto).toBe('nenhum');
  });

  it('reconhece a palma aberta', () => {
    const leitura = lerGesto(mao([true, true, true, true, true]));

    expect(leitura.gesto).toBe('palma');
    expect(leitura.dedos).toBe(5);
    expect(leitura.confianca).toBeGreaterThan(0.8);
  });

  it('reconhece o "paz" e não confunde com palma', () => {
    const leitura = lerGesto(mao([false, true, true, false, false]));

    expect(leitura.gesto).toBe('paz');
    expect(leitura.dedos).toBe(2);
  });

  it('reconhece o joinha', () => {
    expect(lerGesto(mao([true, false, false, false, false])).gesto).toBe('joinha');
  });

  it('punho não vira gesto nenhum', () => {
    const leitura = lerGesto(mao([false, false, false, false, false]));

    expect(leitura.gesto).toBe('nenhum');
    expect(leitura.confianca).toBe(0);
  });

  it('"três" não vira paz — melhor não agir que escolher o mais parecido', () => {
    expect(lerGesto(mao([false, true, true, true, false])).gesto).toBe('nenhum');
  });

  it('mão subindo precisa de dois quadros: posição sozinha não é movimento', () => {
    const pontos = mao([true, true, true, true, true]);

    // Sem `anterior`, não há como saber que a mão está subindo.
    expect(lerGesto(pontos, null).gesto).toBe('palma');
    expect(lerGesto(pontos, null).gesto).not.toBe('mao-cima');
  });

  it('mão aberta subindo vira "mao-cima" e descendo vira "mao-baixo"', () => {
    const subindo = mao([true, true, true, true, true]);
    const anteriorCima = { y: 0.85, quando: 1000 };
    const leitura = lerGesto(subindo, anteriorCima, 1200);

    expect(leitura.gesto).toBe('mao-cima');
    expect(leitura.confianca).toBeGreaterThan(0.7);

    const descendo = mao([true, true, true, true, true]);
    descendo.forEach((ponto) => {
      ponto.y += 0.2;
    });
    const leituraBaixo = lerGesto(descendo, { y: 0.5, quando: 1000 }, 1200);

    expect(leituraBaixo.gesto).toBe('mao-baixo');
  });

  it('movimento lento não dispara: mão parada não pode rolar a tela', () => {
    const pontos = mao([true, true, true, true, true]);
    // 1% da tela em 1 segundo: é tremida de mão, não gesto.
    const leitura = lerGesto(pontos, { y: 0.56, quando: 1000 }, 2000);

    expect(leitura.gesto).toBe('palma');
  });

  it('dois dedos subindo vira controle de volume, não de rolagem', () => {
    const doisDedos = mao([false, true, true, false, false]);
    // y menor = mais alto na imagem = subiu.
    doisDedos.forEach((ponto) => {
      ponto.y -= 0.2;
    });

    const leitura = lerGesto(doisDedos, { y: 0.95, quando: 1000 }, 1200);

    expect(leitura.gesto).toBe('dois-dedos-cima');
  });

  it('centralidade cai quando a mão vai para a borda', () => {
    const centro = lerGesto(mao([true, true, true, true, true]));
    const borda = mao([true, true, true, true, true]);
    borda.forEach((ponto) => {
      ponto.x = 0.02;
    });

    expect(centro.centralidade).toBeGreaterThan(0.85);
    expect(lerGesto(borda).centralidade).toBeLessThan(0.2);
  });
});
