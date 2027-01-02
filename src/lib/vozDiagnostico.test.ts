import { describe, expect, it } from 'vitest';
import {
  LIMIAR_BAIXO,
  LIMIAR_MUDO,
  classificarFalha,
  classificarNivel,
  ehEntradaDeLoopback,
  juntarPassos,
  limparMarcacao,
  mereceLeituraDoAparelho,
  mereceTesteDaChamada,
  motivoDoNavegador,
  pareceCelular,
  relatorioDaFalha,
  type EntradaDaFalha,
} from './vozDiagnostico';

const base: EntradaDaFalha = { codigo: 'fim', seguro: true, suportado: true, medicao: null };

const mediu = (pico: number) => ({ feita: true, nivel: pico / 3, pico });
const semMedicao = (erro: string) => ({ feita: false, nivel: 0, pico: 0, erro });

describe('classificarNivel', () => {
  it('silêncio é mudo', () => {
    expect(classificarNivel(0)).toBe('mudo');
    expect(classificarNivel(LIMIAR_MUDO - 0.001)).toBe('mudo');
  });

  it('um sinal fraco é baixo', () => {
    expect(classificarNivel(LIMIAR_MUDO)).toBe('baixo');
    expect(classificarNivel(LIMIAR_BAIXO - 0.001)).toBe('baixo');
  });

  it('voz normal é normal', () => {
    expect(classificarNivel(LIMIAR_BAIXO)).toBe('normal');
    expect(classificarNivel(0.6)).toBe('normal');
  });

  it('valor inválido é mudo, não "normal" por accidente', () => {
    expect(classificarNivel(Number.NaN)).toBe('mudo');
    expect(classificarNivel(-1)).toBe('mudo');
  });
});

describe('ehEntradaDeLoopback', () => {
  it('reconhece os nomes de loopback/mixagem do Windows', () => {
    expect(ehEntradaDeLoopback('Padrão - Áudio CD (VIA HD Audio)')).toBe(true);
    expect(ehEntradaDeLoopback('Comunicações - Áudio CD (VIA HD Audio)')).toBe(true);
    expect(ehEntradaDeLoopback('Mixagem estéreo')).toBe(true);
    expect(ehEntradaDeLoopback('Stereo Mix (Realtek)')).toBe(true);
    expect(ehEntradaDeLoopback('O que você ouve')).toBe(true);
  });

  it('não confunde microfone de verdade com loopback', () => {
    expect(ehEntradaDeLoopback('Microfone (Realtek(R) Audio)')).toBe(false);
    expect(ehEntradaDeLoopback('Headset USB (Jabra)')).toBe(false);
    expect(ehEntradaDeLoopback('')).toBe(false);
    expect(ehEntradaDeLoopback(undefined)).toBe(false);
    expect(ehEntradaDeLoopback(null)).toBe(false);
  });
});

describe('classificarFalha', () => {
  it('navegador sem reconhecedor', () => {
    expect(classificarFalha({ ...base, suportado: false, codigo: 'no-speech' })).toBe('sem-suporte');
  });

  it('permissão negada em contexto seguro', () => {
    expect(classificarFalha({ ...base, codigo: 'not-allowed' })).toBe('sem-permissao');
    expect(classificarFalha({ ...base, codigo: 'service-not-allowed' })).toBe('sem-permissao');
  });

  it('pré-check `getUserMedia` negado é a permissão do microfone', () => {
    expect(classificarFalha({ ...base, codigo: 'microfone-negado-precheck' })).toBe('sem-permissao');
    expect(classificarFalha({ ...base, codigo: 'microfone-negado-precheck', seguro: false })).toBe('inseguro');
  });

  it('microfone permitido e reconhecimento negado: o serviço é o culpado', () => {
    expect(classificarFalha({ ...base, codigo: 'not-allowed', microfoneAcessivel: true })).toBe('servico-negado');
    expect(classificarFalha({ ...base, codigo: 'service-not-allowed', microfoneAcessivel: true })).toBe('servico-negado');
  });

  it('sem o pré-check, o `not-allowed` mantém a classificação antiga', () => {
    expect(classificarFalha({ ...base, codigo: 'not-allowed', microfoneAcessivel: undefined })).toBe('sem-permissao');
  });

  it('permissão negada em `http://` numa rede é falta de contexto seguro', () => {
    expect(classificarFalha({ ...base, codigo: 'not-allowed', seguro: false })).toBe('inseguro');
  });

  it('sessão que acabou sem erro e sem medição: não ouvi', () => {
    expect(classificarFalha(base)).toBe('nao-ouvi');
    expect(classificarFalha({ ...base, codigo: 'no-speech' })).toBe('nao-ouvi');
  });

  it('`audio-capture` sem medição: o sistema não entregou áudio', () => {
    expect(classificarFalha({ ...base, codigo: 'audio-capture' })).toBe('sem-audio');
  });

  it('`network` sem medição: sem rede', () => {
    expect(classificarFalha({ ...base, codigo: 'network' })).toBe('sem-rede');
  });

  it('nenhum evento do reconhecedor', () => {
    expect(classificarFalha({ ...base, codigo: 'sem-resposta' })).toBe('sem-resposta');
  });

  it('código desconhecido não é inventado', () => {
    expect(classificarFalha({ ...base, codigo: 'language-not-supported' })).toBe('desconhecida');
  });

  it('a medição manda: microfone mudo explica o "não ouvi"', () => {
    expect(classificarFalha({ ...base, codigo: 'no-speech', medicao: mediu(0.004) })).toBe('mudo');
    expect(classificarFalha({ ...base, codigo: 'fim', medicao: mediu(0) })).toBe('mudo');
  });

  it('a medição manda: som baixo', () => {
    expect(classificarFalha({ ...base, codigo: 'no-speech', medicao: mediu(0.05) })).toBe('baixo');
  });

  it('microfone bom e reconhecedor mudo: não veio texto', () => {
    expect(classificarFalha({ ...base, codigo: 'no-speech', medicao: mediu(0.4) })).toBe('nao-ouvi');
    expect(classificarFalha({ ...base, codigo: 'audio-capture', medicao: mediu(0.4) })).toBe('nao-ouvi');
  });

  it('microfone bom e sem rede: sem rede', () => {
    expect(classificarFalha({ ...base, codigo: 'network', medicao: mediu(0.4) })).toBe('sem-rede');
  });

  it('microfone bom e reconhecedor que não respondeu', () => {
    expect(classificarFalha({ ...base, codigo: 'sem-resposta', medicao: mediu(0.4) })).toBe('sem-resposta');
    expect(classificarFalha({ ...base, codigo: 'sem-resposta', medicao: mediu(0.001) })).toBe('mudo');
  });

  it('o `getUserMedia` recusado diz quem é o culpado', () => {
    expect(classificarFalha({ ...base, medicao: semMedicao('NotAllowedError') })).toBe('sem-permissao');
    expect(classificarFalha({ ...base, medicao: semMedicao('NotFoundError') })).toBe('sem-microfone');
    expect(classificarFalha({ ...base, medicao: semMedicao('NotReadableError') })).toBe('microfone-ocupado');
    expect(classificarFalha({ ...base, medicao: semMedicao('AbortError') })).toBe('microfone-ocupado');
    expect(classificarFalha({ ...base, medicao: semMedicao('AudioContextSuspenso') })).toBe('analise-indisponivel');
    expect(classificarFalha({ ...base, medicao: semMedicao('SemAudio') })).toBe('analise-indisponivel');
  });

  it('sem `mediaDevices` em `http://` numa rede é contexto inseguro', () => {
    expect(classificarFalha({ ...base, seguro: false, medicao: semMedicao('SemMidia') })).toBe('inseguro');
    expect(classificarFalha({ ...base, seguro: true, medicao: semMedicao('SemMidia') })).toBe('sem-microfone');
  });

  it('o nome do erro não diferencia maiúsculas', () => {
    expect(classificarFalha({ ...base, medicao: semMedicao('notreadableerror') })).toBe('microfone-ocupado');
  });
});

describe('relatorioDaFalha', () => {
  it('microfone mudo diz o que foi medido e o que fazer', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'no-speech', noCelular: true, medicao: mediu(0.003) });

    expect(relatorio.causa).toBe('mudo');
    expect(relatorio.medido).toBe(true);
    expect(relatorio.pico).toBeCloseTo(0.003, 6);
    expect(relatorio.titulo).toBe('O microfone não entregou som');
    expect(relatorio.texto).toContain('pico 0%');
    expect(relatorio.texto).toContain('Se você estava falando');
    // 0.105.0 — o dono não tem o Gravador de Voz da Samsung: o teste é um
    // áudio no WhatsApp, e o botão “Acesso ao microfone” vem primeiro.
    expect(relatorio.passos.join(' ')).toContain('WhatsApp');
    expect(relatorio.passos[0]).toContain('Acesso ao microfone');
    // 0.105.0 — a ligação usa outro caminho de áudio; a frase antiga ("a
    // ligação e a câmera usam os dois microfones") saiu.
    expect(relatorio.passos.join(' ')).toContain('outro caminho de áudio');
    expect(relatorio.passos.join(' ')).not.toContain('os dois microfones');
    // O passo do botão é o mesmo que o servidor manda: `juntarPassos` funde os dois.
    const doServidor = 'No painel rápido do celular, confira se **“Acesso ao microfone”** está ligado. Com ele desligado, todo app recebe silêncio.';
    expect(juntarPassos(relatorio.passos, [doServidor])).toEqual(relatorio.passos);
  });

  it('entrada de loopback muda: o problema é o dispositivo, não o mic do celular', () => {
    const relatorio = relatorioDaFalha({
      ...base,
      codigo: 'fim',
      medicao: { feita: true, nivel: 0, pico: 0, dispositivo: 'Padrão - Áudio CD (VIA HD Audio)' },
    });

    expect(relatorio.causa).toBe('mudo');
    expect(relatorio.dispositivo).toBe('Padrão - Áudio CD (VIA HD Audio)');
    expect(relatorio.titulo).toBe('A entrada aberta não é um microfone');
    expect(relatorio.texto).toContain('Áudio CD (VIA HD Audio)');
    expect(relatorio.passos.join(' ')).toContain('Som → Entrada');
    expect(relatorio.passos.join(' ')).toContain('Gravador de Voz do Windows');
    // Nada do caminho de celular para quem está no PC.
    expect(relatorio.passos.join(' ')).not.toContain('painel rápido do celular');
    expect(relatorio.passos.join(' ')).not.toContain('WhatsApp');
  });

  it('mudo no PC: orientação é de Windows e navegador, não de celular (0.105.104)', () => {
    // Caso real colado pelo dono: pico 2% no teste do navegador, com o
    // diagnóstico do servidor já provando que o microfone entrega áudio.
    const relatorio = relatorioDaFalha({
      ...base,
      codigo: 'no-speech',
      noCelular: false,
      medicao: { feita: true, nivel: 0.001, pico: 0.01, dispositivo: 'Microfone (VIA HD Audio)' },
    });

    expect(relatorio.causa).toBe('mudo');
    expect(relatorio.titulo).toBe('O microfone não entregou som');
    expect(relatorio.texto).toContain('Microfone (VIA HD Audio)');
    expect(relatorio.passos.join(' ')).not.toContain('painel rápido do celular');
    expect(relatorio.passos.join(' ')).not.toContain('WhatsApp');
    expect(relatorio.passos.join(' ')).toContain('Som → Entrada');
    expect(relatorio.passos.join(' ')).toContain('cadeado');
    // 0.105.105 — o padrão DO NAVEGADOR pode ser outro caminho mudo: os
    // passos nomeiam a escolha no Chrome e o padrão de comunicação do
    // Windows, não só o padrão comum.
    expect(relatorio.passos.join(' ')).toContain('chrome://settings/content/microphone');
    expect(relatorio.passos.join(' ')).toContain('comunicação padrão');
  });

  it('baixo no PC pede volume de entrada, não microfone de baixo (0.105.104)', () => {
    const relatorio = relatorioDaFalha({
      ...base,
      codigo: 'no-speech',
      noCelular: false,
      medicao: mediu(0.05),
    });
    expect(relatorio.causa).toBe('baixo');
    expect(relatorio.passos.join(' ')).toContain('volume do microfone');
    expect(relatorio.passos.join(' ')).not.toContain('microfone de baixo do aparelho');
  });

  it('pareceCelular lê o user-agent e mantém o padrão antigo sem ele (0.105.104)', () => {
    expect(pareceCelular('Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36')).toBe(true);
    expect(pareceCelular('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36')).toBe(false);
    expect(pareceCelular(undefined)).toBe(true);
    expect(pareceCelular('')).toBe(true);
  });

  it('microfone bom e sem texto diz as duas coisas', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'fim', medicao: mediu(0.42) });

    expect(relatorio.causa).toBe('nao-ouvi');
    expect(relatorio.texto).toContain('pico 42%');
    expect(relatorio.texto).toContain('não devolveu nenhuma palavra');
  });

  it('sem medição não fala de pico nem de porcentagem', () => {
    const relatorio = relatorioDaFalha(base);

    expect(relatorio.medido).toBe(false);
    expect(relatorio.nivel).toBe(0);
    expect(relatorio.pico).toBe(0);
    expect(relatorio.texto).not.toContain('%');
    expect(relatorio.titulo).toBe('Não ouvi nada');
  });

  it('contexto de áudio suspenso não é confundido com microfone mudo', () => {
    const relatorio = relatorioDaFalha({ ...base, medicao: semMedicao('AudioContextSuspenso') });

    expect(relatorio.causa).toBe('analise-indisponivel');
    expect(relatorio.medido).toBe(false);
    expect(relatorio.titulo).toBe('O navegador não conseguiu analisar o áudio');
    expect(relatorio.texto).toContain('não dá para concluir');
    expect(relatorio.texto).not.toContain('microfone ficou em silêncio');
  });

  it('contexto inseguro manda para o túnel', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'not-allowed', seguro: false });

    expect(relatorio.causa).toBe('inseguro');
    expect(relatorio.passos.join(' ')).toContain('localhost:8000');
  });

  it('serviço de reconhecimento negado: diz que o microfone abriu e o que fazer', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'service-not-allowed', microfoneAcessivel: true });

    expect(relatorio.causa).toBe('servico-negado');
    expect(relatorio.titulo).toContain('serviço de reconhecimento');
    expect(relatorio.texto).toContain('teste do microfone passou');
    expect(relatorio.passos.join(' ')).toContain('Recarregue a página');
    expect(relatorio.passos.join(' ')).toContain('chrome://settings/content/microphone');
  });

  it('código desconhecido aparece no texto, sem inventar causa', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'language-not-supported' });

    expect(relatorio.causa).toBe('desconhecida');
    expect(relatorio.texto).toContain('language-not-supported');
  });

  it('nenhum relatório promete conserto', () => {
    const entradas: EntradaDaFalha[] = [
      base,
      { ...base, codigo: 'no-speech', medicao: mediu(0) },
      { ...base, codigo: 'audio-capture' },
      { ...base, codigo: 'network' },
      { ...base, codigo: 'not-allowed' },
      { ...base, codigo: 'sem-resposta', medicao: mediu(0.3) },
      { ...base, medicao: semMedicao('NotReadableError') },
      { ...base, suportado: false },
    ];
    for (const entrada of entradas) {
      const relatorio = relatorioDaFalha(entrada);
      expect(relatorio.titulo.length).toBeGreaterThan(5);
      expect(relatorio.texto.length).toBeGreaterThan(10);
      expect(relatorio.passos.length).toBeGreaterThan(0);
    }
  });
});

describe('mereceLeituraDoAparelho', () => {
  it('as causas de áudio do aparelho pedem a leitura do `adb`', () => {
    for (const causa of ['mudo', 'baixo', 'sem-audio', 'microfone-ocupado', 'sem-microfone', 'nao-ouvi', 'sem-resposta'] as const) {
      expect(mereceLeituraDoAparelho(causa)).toBe(true);
    }
  });

  it('as causas que o aparelho não explica não pedem', () => {
    for (const causa of [
      'sem-suporte', 'inseguro', 'sem-permissao', 'analise-indisponivel', 'sem-rede', 'desconhecida',
    ] as const) {
      expect(mereceLeituraDoAparelho(causa)).toBe(false);
    }
  });
});

describe('mereceTesteDaChamada', () => {
  it('o microfone que abriu e não entregou som pede o teste do modo chamada', () => {
    for (const causa of ['mudo', 'baixo', 'sem-audio'] as const) {
      expect(mereceTesteDaChamada(causa)).toBe(true);
    }
  });

  it('onde o teste não diz nada de novo, ele não aparece', () => {
    for (const causa of [
      'sem-suporte', 'inseguro', 'sem-permissao', 'microfone-ocupado', 'sem-microfone',
      'analise-indisponivel', 'sem-rede', 'nao-ouvi', 'sem-resposta', 'desconhecida',
    ] as const) {
      expect(mereceTesteDaChamada(causa)).toBe(false);
    }
  });
});

describe('limparMarcacao', () => {
  it('tira a marcação que o chat usa e o cartão não', () => {
    expect(limparMarcacao('**fone** e `MODE_NORMAL` e *Permitir*')).toBe('fone e MODE_NORMAL e Permitir');
  });

  it('não mexe no resto do texto', () => {
    expect(limparMarcacao('Grave 5 segundos no Gravador de Voz.')).toBe('Grave 5 segundos no Gravador de Voz.');
    expect(limparMarcacao('')).toBe('');
  });
});

describe('motivoDoNavegador', () => {
  it('traduz para o dono o que o navegador disse', () => {
    expect(motivoDoNavegador('no-speech')).toBe('não ouviu fala');
    expect(motivoDoNavegador('audio-capture')).toBe('o sistema não entregou áudio');
    expect(motivoDoNavegador('network')).toBe('sem rede');
    expect(motivoDoNavegador('not-allowed')).toBe('permissão negada');
    expect(motivoDoNavegador('sem-resposta')).toBe('não devolveu nenhum evento');
    expect(motivoDoNavegador('sem-suporte')).toBe('não tem reconhecedor de voz');
  });

  it('sessão que acabou sem aviso é a mesma coisa, com ou sem código', () => {
    expect(motivoDoNavegador('')).toBe('a sessão terminou sem aviso');
    expect(motivoDoNavegador('fim')).toBe('a sessão terminou sem aviso');
    expect(motivoDoNavegador('  FIM  ')).toBe('a sessão terminou sem aviso');
  });

  it('código desconhecido aparece como veio — sem inventar tradução', () => {
    expect(motivoDoNavegador('language-not-supported')).toBe('language-not-supported');
  });
});

describe('juntarPassos', () => {
  it('acrescenta o que falta sem repetir', () => {
    expect(juntarPassos(['A', 'B'], ['B', 'C'])).toEqual(['A', 'B', 'C']);
  });

  it('ignora marcação, caixa e espaço sobrando na comparação', () => {
    expect(juntarPassos(['Grave 5 segundos no **Gravador de Voz**.'], ['grave 5 segundos no gravador de voz. ']))
      .toEqual(['Grave 5 segundos no **Gravador de Voz**.']);
    expect(juntarPassos(['Use `adb`'], ['use adb', 'Use  adb'])).toEqual(['Use `adb`']);
  });

  it('passo vazio não entra e a lista original não muda', () => {
    const base = ['A'];
    expect(juntarPassos(base, ['', '   ', 'B'])).toEqual(['A', 'B']);
    expect(base).toEqual(['A']);
  });

  it('o que entra já vem sem marcação', () => {
    expect(juntarPassos([], ['Tire o **fone** do conector.'])).toEqual(['Tire o fone do conector.']);
  });
});

describe('relatorioDaFalha — o que o dono lê', () => {
  it('nenhum relatório mostra asterisco ou crase na tela', () => {
    const entradas: EntradaDaFalha[] = [
      base,
      { ...base, codigo: 'no-speech', medicao: mediu(0) },
      { ...base, codigo: 'no-speech', medicao: mediu(0.05) },
      { ...base, codigo: 'audio-capture' },
      { ...base, codigo: 'network' },
      { ...base, codigo: 'not-allowed' },
      { ...base, codigo: 'sem-resposta', medicao: mediu(0.3) },
      { ...base, medicao: semMedicao('NotReadableError') },
      { ...base, suportado: false },
      { ...base, codigo: 'language-not-supported' },
    ];
    for (const entrada of entradas) {
      const relatorio = relatorioDaFalha(entrada);
      const tudo = [relatorio.titulo, relatorio.texto, ...relatorio.passos].join(' ');
      expect(tudo).not.toMatch(/[*`]/);
    }
  });

  it('microfone mudo: a dúvida é se o dono estava falando — então dá para medir de novo', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'no-speech', medicao: mediu(0.01) });

    expect(relatorio.causa).toBe('mudo');
    expect(relatorio.texto).toContain('Se você estava falando');
    expect(relatorio.passos.some((passo) => passo.includes('Testar de novo'))).toBe(true);
  });
});
