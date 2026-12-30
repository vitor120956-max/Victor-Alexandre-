import { describe, expect, it } from 'vitest';
import {
  comandoParaTocarSugestao,
  detectarPedidoDeRecomendacao,
  escolherIntroducao,
  extrairSugestaoDaIA,
  montarFraseSugestao,
  respostaDeConfirmacaoDaSugestao,
} from './recomendacaoMidia';

describe('recomendação musical por voz', () => {
  it('reconhece os pedidos que a usuária vai usar', () => {
    expect(detectarPedidoDeRecomendacao('qual a melhor música de Marília Mendonça?')).toBe(true);
    expect(detectarPedidoDeRecomendacao('que música você me recomenda para hoje?')).toBe(true);
    expect(detectarPedidoDeRecomendacao('me recomenda uma música para hoje')).toBe(true);
    expect(detectarPedidoDeRecomendacao('o que eu ouço hoje?')).toBe(true);
    expect(detectarPedidoDeRecomendacao('colocar a playlist 0.1 no modo aleatório')).toBe(false);
    expect(detectarPedidoDeRecomendacao('tocar tom de voz de Marília Mendonça')).toBe(false);
    expect(detectarPedidoDeRecomendacao('sim')).toBe(false);
  });

  it('interpreta sim e não da confirmação', () => {
    for (const sim of ['sim', 'Sim, pode', 'pode', 'pode ser', 'isso', 'coloque', 'coloca', 'põe', 'toca', 'beleza', 'ok']) {
      expect(respostaDeConfirmacaoDaSugestao(sim)).toBe('sim');
    }
    for (const nao of ['não', 'nao', 'não coloque', 'não quero', 'dispenso', 'deixa', 'outra']) {
      expect(respostaDeConfirmacaoDaSugestao(nao)).toBe('nao');
    }
    expect(respostaDeConfirmacaoDaSugestao('tocar set dos casados')).toBeNull();
    expect(respostaDeConfirmacaoDaSugestao('')).toBeNull();
  });

  it('extrai música e artista do JSON ou do texto da IA', () => {
    expect(extrairSugestaoDaIA('{"musica":"Tom de Voz","artista":"Marília Mendonça","genero":"sertanejo"}'))
      .toEqual({ musica: 'Tom de Voz', artista: 'Marília Mendonça', genero: 'sertanejo' });
    expect(extrairSugestaoDaIA('Sugestão: J Vila – 300 no 7'))
      .toEqual({ musica: '300 no 7', artista: 'J Vila' });
    expect(extrairSugestaoDaIA('não tenho certeza')).toBeNull();
  });

  it('fala somente um dado, nunca todos', () => {
    const contexto = { hora: 20, diaSemana: 'sexta-feira', temperaturaC: 31 };
    const vistos = new Set<string>();
    for (let i = 0; i < 40; i += 1) {
      const frase = escolherIntroducao(contexto);
      expect(frase).not.toBeNull();
      const quantos = [frase?.includes('noite') || frase?.includes('tarde') || frase?.includes('manhã'),
        frase?.includes('sexta-feira'), frase?.includes('graus')].filter(Boolean).length;
      expect(quantos).toBe(1);
      vistos.add(String(frase));
    }
    expect(vistos.size).toBeGreaterThan(1);
    expect(escolherIntroducao({})).toBeNull();
  });

  it('monta a frase e o comando de tocar sem repetir artista e música', () => {
    const sugestao = { musica: 'Tom de Voz', artista: 'Marília Mendonça' };
    expect(montarFraseSugestao('Nesta noite,', sugestao))
      .toBe('Nesta noite, Sugestão: Marília Mendonça – Tom de Voz. Deseja ouvir isso, senhor?');
    expect(comandoParaTocarSugestao(sugestao)).toBe('tocar Tom de Voz Marília Mendonça');
    expect(montarFraseSugestao(null, { musica: 'J Vila', artista: 'J Vila' }))
      .toBe('Sugestão: J Vila. Deseja ouvir isso, senhor?');
  });
});
