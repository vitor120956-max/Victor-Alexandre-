import { describe, expect, it } from 'vitest';
import pacote from '../../package.json';
import { abaEstaVelha, estadoDaVersao, VERSAO_DA_ABA } from './versaoDaTela';

/**
 * 0.99.27 — o dono mandou três prints com a correção "não aplicada". A tela que
 * ele estava vendo podia ser mais velha que o servidor, e nada dizia isso: o
 * aviso do topo era `display: none` abaixo de 1240 px (a tela dele é 1024) e o
 * rodapé da barra lateral fica atrás da barra de tarefas.
 */
describe('estadoDaVersao', () => {
  it('mostra a versão do servidor quando a tela bate', () => {
    const estado = estadoDaVersao(true, '0.99.27', '0.99.27');
    expect(estado.texto).toBe('v0.99.27');
    expect(estado.velha).toBe(false);
  });

  it('avisa em destaque quando a tela é mais velha que o servidor', () => {
    const estado = estadoDaVersao(true, '0.99.27', '0.99.24');
    expect(estado.velha).toBe(true);
    expect(estado.telaNova).toBe(false);
    expect(estado.texto).toContain('TELA v0.99.24');
    expect(estado.texto).toContain('velha');
    expect(estado.detalhe).toContain('ciclo automático');
  });

  it('avisa que a tela é mais nova quando o disco atualizou e o processo não reiniciou (0.105.97)', () => {
    // Tela do dono: web-dist .95 no disco, servidor .93 em execução.
    const estado = estadoDaVersao(true, '0.105.93', '0.105.95');
    expect(estado.velha).toBe(true);
    expect(estado.telaNova).toBe(true);
    expect(estado.texto).toContain('TELA v0.105.95');
    expect(estado.texto).not.toContain('(velha)');
    expect(estado.detalhe).toContain('não reiniciou');
    expect(estado.detalhe).not.toContain('atualizar.bat');
  });

  it('marca a direção do print real das 03:10 (tela .98, servidor .97)', () => {
    // 0.105.100 — o banner lia só `velha` e mostrava sempre "tela mais
    // velha, rode atualizar.bat", até para o disco atualizado com o
    // processo travado. A direção tem de vir no estado.
    const estado = estadoDaVersao(true, '0.105.97', '0.105.98');
    expect(estado.velha).toBe(true);
    expect(estado.telaNova).toBe(true);
    expect(estado.detalhe).not.toContain('atualizar.bat');
  });

  it('não chama de velha uma tela sem carimbo', () => {
    // Sem carimbo não se sabe a idade: acusar "velha" seria chute.
    const estado = estadoDaVersao(true, '0.99.27', null);
    expect(estado.velha).toBe(false);
    expect(estado.texto).toBe('v0.99.27');
    expect(estado.detalhe).toContain('sem carimbo');
  });

  it('com a API caída, diz modo navegador em vez de uma versão inventada', () => {
    const estado = estadoDaVersao(false, '0.99.27', '0.99.27');
    expect(estado.texto).toBe('MODO NAVEGADOR');
    expect(estado.velha).toBe(false);
  });

  it('sem versão do servidor, não inventa número nem acusa a tela', () => {
    const estado = estadoDaVersao(true, null, '0.99.27');
    expect(estado.texto).toBe('v?');
    expect(estado.velha).toBe(false);
  });
});

describe('estadoDaVersao — bundle velho com número novo (0.99.28)', () => {
  it('acusa a tela mesmo quando o número declarado é igual ao do servidor', () => {
    // O caso real: `versao.json` dizia 0.99.27 (atualizado à mão) e o
    // JavaScript dentro era da 0.99.22. Comparar só o número dizia "tudo bem".
    const estado = estadoDaVersao(true, '0.99.27', '0.99.27', true);
    expect(estado.velha).toBe(true);
    expect(estado.texto).toContain('TELA VELHA');
    expect(estado.detalhe).toContain('atualizar.bat');
  });

  it('sem o aviso do servidor, número igual continua sendo "tudo bem"', () => {
    expect(estadoDaVersao(true, '0.99.27', '0.99.27', false).velha).toBe(false);
  });
});


describe('abaEstaVelha / VERSAO_DA_ABA (0.105.109)', () => {
  it('a versão gravada na aba é a do package.json (define do Vite)', () => {
    expect(VERSAO_DA_ABA).toBe(pacote.version);
  });

  it('aba mais velha que o servidor é detectada — inclusive 9 vs 10', () => {
    expect(abaEstaVelha('0.105.104', '0.105.108')).toBe(true);
    expect(abaEstaVelha('0.105.9', '0.105.10')).toBe(true);
    expect(abaEstaVelha('0.99.24', '0.99.27')).toBe(true);
  });

  it('não acusa à toa: igual, mais nova ou ilegível é false', () => {
    expect(abaEstaVelha('0.105.108', '0.105.108')).toBe(false);
    expect(abaEstaVelha('0.105.109', '0.105.108')).toBe(false);
    expect(abaEstaVelha('', '0.105.108')).toBe(false);
    expect(abaEstaVelha('0.105.108', null)).toBe(false);
    expect(abaEstaVelha('sem-versao', '0.105.108')).toBe(false);
  });
});
