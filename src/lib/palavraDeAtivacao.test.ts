import { describe, expect, it } from 'vitest';
import { PALAVRAS_DE_ATIVACAO, encontrarAtivacao, ehComandoDeMudo, normalizar } from './palavraDeAtivacao';

describe('normalizar', () => {
  it('tira acento e caixa', () => {
    expect(normalizar('JÁRVIS')).toBe('jarvis');
  });

  it('não quebra com texto vazio', () => {
    expect(normalizar('')).toBe('');
  });
});

describe('ehComandoDeMudo', () => {
  it.each(['fique em silêncio', 'desligar', 'mutar', 'MUTE!', 'silenciar', 'mudo'])('reconhece “%s”', (texto) => {
    expect(ehComandoDeMudo(texto)).toBe(true);
  });

  it('não silencia em frases que apenas mencionam o comando', () => {
    expect(ehComandoDeMudo('pode mutar o áudio do vídeo?')).toBe(false);
    expect(ehComandoDeMudo('quero ficar em silêncio')).toBe(false);
  });
});

describe('encontrarAtivacao', () => {
  it('acha a palavra no começo e devolve o pedido sem a pontuação', () => {
    expect(encontrarAtivacao('Jarvis, que horas são?')).toEqual({
      achou: true,
      comando: 'que horas são?',
      palavra: 'jarvis',
    });
  });

  it('aceita a palavra sozinha: quem chama é para o JARVIS ficar ouvindo', () => {
    expect(encontrarAtivacao('Jarvis')).toEqual({ achou: true, comando: '', palavra: 'jarvis' });
    expect(encontrarAtivacao('Jarvis!').comando).toBe('');
  });

  it('não depende de caixa nem de acento', () => {
    expect(encontrarAtivacao('JARVIS abrir o bloco de notas').comando).toBe('abrir o bloco de notas');
    expect(encontrarAtivacao('Járvis, toca uma música').comando).toBe('toca uma música');
  });

  it('acha a palavra no meio da frase', () => {
    expect(encontrarAtivacao('oi Jarvis, abre o navegador').comando).toBe('abre o navegador');
  });

  it('usa a última ocorrência quando a palavra se repete', () => {
    expect(encontrarAtivacao('Jarvis... Jarvis, abrir').comando).toBe('abrir');
  });

  it('pedido antes da palavra não é capturado', () => {
    expect(encontrarAtivacao('que horas são, Jarvis')).toEqual({ achou: true, comando: '', palavra: 'jarvis' });
  });

  it('aceita dois-pontos e travessão depois da palavra', () => {
    expect(encontrarAtivacao('Jarvis: abrir o bloco').comando).toBe('abrir o bloco');
    expect(encontrarAtivacao('Jarvis — qual a hora').comando).toBe('qual a hora');
  });

  it.each(PALAVRAS_DE_ATIVACAO)('reconhece a variante %s', (palavra) => {
    expect(encontrarAtivacao(`${palavra} qual a hora`).comando).toBe('qual a hora');
  });

  it.each(['jardim', 'jarra', 'jabuti', 'viajei', 'já vi', 'o jarvisão está ali', 'jar', 'javascript'])(
    'não chama com %s',
    (frase) => {
      expect(encontrarAtivacao(frase).achou).toBe(false);
    },
  );

  it('não chama com frase vazia nem com espaços', () => {
    expect(encontrarAtivacao('').achou).toBe(false);
    expect(encontrarAtivacao('   ').achou).toBe(false);
  });

  it('devolve o pedido com os acentos do que foi falado', () => {
    expect(encontrarAtivacao('Jarvis, qual a cotação do dólar').comando).toBe('qual a cotação do dólar');
  });

  it('não confunde a palavra colada em pontuação com parte de outra', () => {
    expect(encontrarAtivacao('(Jarvis) abrir').comando).toBe('abrir');
    expect(encontrarAtivacao('"Jarvis"').achou).toBe(true);
  });
});
