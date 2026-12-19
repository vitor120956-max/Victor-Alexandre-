import { describe, expect, it } from 'vitest';
import { detectarPedidoAbrirAppAndroid } from './comandoAndroid';

describe('detectarPedidoAbrirAppAndroid', () => {
  it.each([
    ['abrir WhatsApp', 'whatsapp'],
    ['Abre o WhatsApp.', 'whatsapp'],
    ['quero que abra YouTube', 'youtube'],
    ['por favor, abrir YouTube', 'youtube'],
    ['procure no YouTube por receitas', null],
    ['abrir uma nova aba no YouTube', null],
    ['abrir Instagram', null],
    ['fechar WhatsApp', null],
  ] as const)('interpreta %s como %s', (texto, esperado) => {
    expect(detectarPedidoAbrirAppAndroid(texto)).toBe(esperado);
  });
});
