/**
 * 0.104.0 — o painel do jogo no celular.
 *
 * O projeto testa a lógica pura do front, não o DOM montado. Aqui a única
 * exceção é de propósito: sem navegador no sandbox, renderizar o componente
 * uma vez é o que pega um erro de primeira renderização (uma importação
 * errada, um acesso a `document` fora do efeito) antes de o dono abrir a tela.
 */
import { renderToString } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { JogoNoCelular } from './JogoNoCelular';

describe('JogoNoCelular', () => {
  it('aparece com o que o dono precisa ver antes de o celular responder', () => {
    const html = renderToString(<JogoNoCelular />);
    expect(html).toContain('Jogo no celular');
    expect(html).toContain('Montar sozinho');
    expect(html).toContain('Aprender do meu toque');
    expect(html).toContain('Ver a tela do celular');
    expect(html).toContain('Ligar controles');
    expect(html).toContain('Lendo o que está na tela do celular');
  });

  it('não promete o que ainda não sabe: sem leitura, não há nome de jogo nem tecla', () => {
    const html = renderToString(<JogoNoCelular />);
    expect(html).not.toContain('controles aprendidos');
    expect(html).not.toContain('Teclas de');
  });
});
