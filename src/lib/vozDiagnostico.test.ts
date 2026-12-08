import { describe, expect, it } from 'vitest';
import {
  LIMIAR_BAIXO,
  LIMIAR_MUDO,
  classificarFalha,
  classificarNivel,
  mereceLeituraDoAparelho,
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

describe('classificarFalha', () => {
  it('navegador sem reconhecedor', () => {
    expect(classificarFalha({ ...base, suportado: false, codigo: 'no-speech' })).toBe('sem-suporte');
  });

  it('permissão negada em contexto seguro', () => {
    expect(classificarFalha({ ...base, codigo: 'not-allowed' })).toBe('sem-permissao');
    expect(classificarFalha({ ...base, codigo: 'service-not-allowed' })).toBe('sem-permissao');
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
    const relatorio = relatorioDaFalha({ ...base, codigo: 'no-speech', medicao: mediu(0.003) });

    expect(relatorio.causa).toBe('mudo');
    expect(relatorio.medido).toBe(true);
    expect(relatorio.pico).toBeCloseTo(0.003, 6);
    expect(relatorio.titulo).toBe('O microfone não entregou som');
    expect(relatorio.texto).toContain('pico 0%');
    expect(relatorio.texto).toContain('Se você estava falando');
    expect(relatorio.passos.join(' ')).toContain('Gravador de Voz');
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

  it('contexto inseguro manda para o túnel', () => {
    const relatorio = relatorioDaFalha({ ...base, codigo: 'not-allowed', seguro: false });

    expect(relatorio.causa).toBe('inseguro');
    expect(relatorio.passos.join(' ')).toContain('localhost:8000');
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
    for (const causa of ['sem-suporte', 'inseguro', 'sem-permissao', 'sem-rede', 'desconhecida'] as const) {
      expect(mereceLeituraDoAparelho(causa)).toBe(false);
    }
  });
});
