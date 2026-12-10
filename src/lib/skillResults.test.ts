import { describe, expect, it } from 'vitest';
import { formatPythonChatResult } from './skillResults';

describe('formatPythonChatResult · celular', () => {
  it('mostra a resposta do status, que é o que a pessoa precisa ler', () => {
    const texto = formatPythonChatResult('celular.status', {
      situacao: 'autorizado',
      resposta: 'adb: D:\\JARVIS\\adb.exe · scrcpy: D:\\JARVIS\\scrcpy.exe\n\nPronto: R58M12 autorizado.',
      proximo_passo: 'Próximo passo é `celular.espelhar`.',
    });
    expect(texto).toContain('adb:');
    expect(texto).toContain('R58M12');
  });

  it('lista o SHA-256 de cada ferramenta baixada', () => {
    const texto = formatPythonChatResult('celular.preparar', {
      resposta: 'Baixei e extraí as duas ferramentas.',
      baixados: [
        { ferramenta: 'platform-tools', pasta: 'D:\\ferramentas\\platform-tools', sha256: 'abcdef0123456789abcdef' },
        { ferramenta: 'scrcpy', pasta: 'D:\\ferramentas\\scrcpy', sha256: 'fedcba9876543210fedcba' },
      ],
    });
    expect(texto).toContain('platform-tools');
    expect(texto).toContain('abcdef0123456789');
  });

  it('não repete o próximo passo quando ele já está no texto', () => {
    const texto = formatPythonChatResult('celular.status', {
      resposta: 'Sem cabo. Rode `celular.plano`.',
      proximo_passo: 'Rode `celular.plano`.',
    });
    expect(texto.match(/celular\.plano/g)).toHaveLength(1);
  });

  it('lista os aparelhos com o serial pronto para escolher (0.98.0)', () => {
    // O dono: "faz ele listar quais aparelhos estão conectados na rede/roteador
    // para eu poder escolher e mexer no celular". O serial é o que se diz de volta.
    const texto = formatPythonChatResult('celular.sem-fio', {
      resumo: '1 aparelho pronto para usar agora: 192.168.15.22:38625.',
      conectados: [{ serial: '192.168.15.22:38625', nome: 'A34', estado: 'device', por: 'rede', pronto: true }],
      na_rede: [{ ip: '192.168.15.20', nome: 'TV', fabricante: 'Samsung' }],
      como_escolher: 'Diga o serial que aparece na lista.',
    });
    expect(texto).toContain('192.168.15.22:38625');
    expect(texto).toContain('Wi-Fi');
    expect(texto).toContain('pronto');
    expect(texto).toContain('A34');
    expect(texto).toContain('TV');
    expect(texto).toContain('Diga o serial');
  });

  it('não chama de pronto o aparelho que só foi anunciado pelo mDNS (0.98.0)', () => {
    const texto = formatPythonChatResult('celular.sem-fio', {
      resumo: 'Achei aparelho(s) na rede, mas nenhum conectado ainda.',
      conectados: [{ serial: '192.168.15.22:45513', estado: 'pareado, ainda não conectado', por: 'rede', pronto: false }],
      na_rede: [],
    });
    expect(texto).toContain('192.168.15.22:45513');
    expect(texto).toContain('ainda não conectado');
    expect(texto).not.toContain('— Wi-Fi, pronto');
  });

  it('leva ao lugar onde o QR aparece de verdade (0.98.2)', () => {
    // O chat mostra texto: um QR dentro de um bloco de texto não é escaneável.
    // O resultado tem de dizer onde o código está, sem fingir que está aqui.
    const texto = formatPythonChatResult('celular.sem-fio', {
      servico: 'studio-jarvis-a1',
      passos: 'No celular: Depuração sem fio → Parear com QR code.',
      aviso: 'Escaneie apenas dentro do diálogo de pareamento.',
      depois: 'Diga “pareou?” e eu fecho.',
    });
    expect(texto).toContain('Máquina → Celular');
    expect(texto).toContain('Depuração sem fio');
    expect(texto).toContain('pareou');
    expect(texto).toContain('Escaneie apenas');
  });

  it('usa `resposta` como saída de qualquer skill que a traga', () => {
    expect(formatPythonChatResult('qualquer.skill', { resposta: 'Texto pronto da skill.' })).toBe('Texto pronto da skill.');
  });
});
