import { describe, expect, it } from 'vitest';
import { detectarPedidoAbrirAppAndroid, ehPedidoDeAbrirAppAndroid, PRAZO_DE_CONFIRMACAO_DE_APP_MS } from './comandoAndroid';

describe('detectarPedidoAbrirAppAndroid', () => {
  it.each([
    ['abrir WhatsApp', 'whatsapp'],
    ['Abre o WhatsApp.', 'whatsapp'],
    ['Abrir YouTube ReVanced', 'youtube-revanced'],
    ['abrir YouTube revanced', 'youtube-revanced'],
    ['abrir YouTube revanched', 'youtube-revanced'],
    ['abrir YouTube revaced', 'youtube-revanced'],
    ['abrir YouTube revancer', 'youtube-revanced'],
    ['abrir YouTube relanced', 'youtube-revanced'],
    ['abrir YouTube revanche', 'youtube-revanced'],
    ['abrir revanced', 'youtube-revanced'],
    ['abrir revanched', 'youtube-revanced'],
    ['abrir revaced', 'youtube-revanced'],
    ['abrir revancer', 'youtube-revanced'],
    ['abrir relanced', 'youtube-revanced'],
    ['abrir revanche', 'youtube-revanced'],
    ['abrir o revanced', 'youtube-revanced'],
    ['abrir eu o revanced', 'youtube-revanced'],
    ['revanced', 'youtube-revanced'],
    ['ReVanced', 'youtube-revanced'],
    ['abrir ReVanced', 'youtube-revanced'],
    ['Jarvis, abrir YouTube ReVanced', 'youtube-revanced'],
    ['Já abriu YouTube Revanches', 'youtube-revanced'],
    ['Já abrir YouTube ReVanced', 'youtube-revanced'],
    ['ja abrir revanced', 'youtube-revanced'],
    ['já abrir revanched', 'youtube-revanced'],
    ['Abriu YouTube Revanced', 'youtube-revanced'],
    ['Abri YouTube Revanches', 'youtube-revanced'],
    ['Abre YouTube Revanced', 'youtube-revanced'],
    ['Abra YouTube ReVanced', 'youtube-revanced'],
    ['abrir revanched', 'youtube-revanced'],
    ['abrir revanced', 'youtube-revanced'],
    ['abrir YouTube', 'youtube'],
    ['entrar no YouTube ReVanced', 'youtube-revanced'],
    ['entrar no YouTube revanseis', 'youtube-revanced'],
    ['ir para o YouTube ReVanced', 'youtube-revanced'],
    ['ir pro YouTube ReVanced', 'youtube-revanced'],
    ['acessar o YouTube ReVanced', 'youtube-revanced'],
    ['quero entrar no WhatsApp', 'whatsapp'],
    ['pode ir para o YouTube', 'youtube'],
    ['abrir ReVanced', 'youtube-revanced'],
    ['abrir riva', 'youtube-revanced'],
    ['abrir reva', 'youtube-revanced'],
    ['abrir YouTube relax', null],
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
    expect(ehPedidoDeAbrirAppAndroid('ReVanced')).toBe(true);
    expect(ehPedidoDeAbrirAppAndroid('abrir uma nova aba no YouTube')).toBe(true);
    expect(ehPedidoDeAbrirAppAndroid('procure no YouTube por receitas')).toBe(false);
  });

  it('deixa tempo para o reconhecedor de confirmação iniciar no aparelho', () => {
    expect(PRAZO_DE_CONFIRMACAO_DE_APP_MS).toBe(30_000);
  });
});
