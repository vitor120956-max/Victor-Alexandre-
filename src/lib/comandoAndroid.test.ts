import { describe, expect, it } from 'vitest';
import { detectarPedidoAbrirAppAndroid, ehPedidoDeAbrirAppAndroid } from './comandoAndroid';

describe('detectarPedidoAbrirAppAndroid', () => {
  it.each([
    ['abrir WhatsApp', 'whatsapp'],
    ['Abre o WhatsApp.', 'whatsapp'],
    ['Abrir YouTube ReVanced', 'youtube-revanced'],
    ['Jarvis, abrir YouTube ReVanced', 'youtube-revanced'],
    ['abrir ReVanced', 'youtube-revanced'],
    ['Jarvis, abrir YouTube', 'youtube'],
    ['quero que abra YouTube', 'youtube'],
    ['pode abrir o YouTube', 'youtube'],
    ['abrir YouTube, por favor', 'youtube'],
    ['abrir Instagram', null],
    ['por favor, abrir YouTube', 'youtube'],
    ['procure no YouTube por receitas', null],
    ['abrir uma nova aba no YouTube', null],
    ['abrir Instagram', null],
    ['fechar WhatsApp', null],
  ] as const)('interpreta %s como %s', (texto, esperado) => {
    expect(detectarPedidoAbrirAppAndroid(texto)).toBe(esperado);
  });

  it('identifica pedidos explícitos de abrir app sem confundir pesquisas ou navegação', () => {
    expect(ehPedidoDeAbrirAppAndroid('Jarvis, abrir Instagram')).toBe(true);
    expect(ehPedidoDeAbrirAppAndroid('abrir uma nova aba no YouTube')).toBe(true);
    expect(ehPedidoDeAbrirAppAndroid('procure no YouTube por receitas')).toBe(false);
  });
});
