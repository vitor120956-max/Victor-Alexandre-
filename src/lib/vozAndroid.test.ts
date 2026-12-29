import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PonteDeVozAndroid } from './vozAndroid';
import {
  EVENTO_DE_VOZ_ANDROID,
  erroReconhecedorEhOcupado,
  erroReconhecedorEhRecuperavel,
  erroReconhecedorEhSilencio,
  ouvirEventosDeVozAndroid,
  ponteDeVozAndroid,
  reconhecimentoAndroidDisponivel,
  resolverTranscricaoNativa,
  temAplicativoAndroidNativo,
} from './vozAndroid';

const contextoGlobal = globalThis as unknown as { window?: Window };
const janelaOriginal = contextoGlobal.window;
let ponteAnterior: PonteDeVozAndroid | undefined;

beforeEach(() => {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    writable: true,
    value: new EventTarget() as Window,
  });
  ponteAnterior = window.jarvisAndroidVoice;
});

afterEach(() => {
  if (ponteAnterior) window.jarvisAndroidVoice = ponteAnterior;
  else Reflect.deleteProperty(window, 'jarvisAndroidVoice');

  if (janelaOriginal === undefined) delete contextoGlobal.window;
  else {
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      writable: true,
      value: janelaOriginal,
    });
  }
});

describe('ponte nativa de voz do JARVIS', () => {
  it('distingue o navegador de um wrapper Android', () => {
    Reflect.deleteProperty(window, 'jarvisAndroidVoice');
    expect(ponteDeVozAndroid()).toBeNull();
    expect(temAplicativoAndroidNativo()).toBe(false);
    expect(reconhecimentoAndroidDisponivel()).toBe(false);
  });

  it('reconhece a ponte mesmo quando o aparelho não oferece o mecanismo local', () => {
    window.jarvisAndroidVoice = {
      disponivel: () => false,
      iniciar: vi.fn(),
      parar: vi.fn(),
    };
    expect(temAplicativoAndroidNativo()).toBe(true);
    expect(reconhecimentoAndroidDisponivel()).toBe(false);
  });

  it('trata falha de consulta sem lançar erro para a interface', () => {
    window.jarvisAndroidVoice = {
      disponivel: () => { throw new Error('bridge failed'); },
      iniciar: vi.fn(),
      parar: vi.fn(),
    };
    expect(reconhecimentoAndroidDisponivel()).toBe(false);
  });

  it('entrega eventos nativos e permite remover a assinatura', () => {
    const aoEvento = vi.fn();
    const remover = ouvirEventosDeVozAndroid(aoEvento);
    const detalhe = { tipo: 'parcial', texto: 'Jarvis' } as const;
    window.dispatchEvent(new CustomEvent(EVENTO_DE_VOZ_ANDROID, { detail: detalhe }));
    expect(aoEvento).toHaveBeenCalledWith(detalhe);

    remover();
    window.dispatchEvent(new CustomEvent(EVENTO_DE_VOZ_ANDROID, { detail: { tipo: 'parado' } }));
    expect(aoEvento).toHaveBeenCalledTimes(1);
  });

  it('deduplica por listener eventos nativos reentregues após retorno do segundo plano', () => {
    const aoEvento = vi.fn();
    const remover = ouvirEventosDeVozAndroid(aoEvento);
    const detalhe = { tipo: 'resultado', texto: 'Abrir música', entregaId: 71 } as const;
    window.dispatchEvent(new CustomEvent(EVENTO_DE_VOZ_ANDROID, { detail: detalhe }));
    window.dispatchEvent(new CustomEvent(EVENTO_DE_VOZ_ANDROID, { detail: detalhe }));
    expect(aoEvento).toHaveBeenCalledTimes(1);
    expect(aoEvento).toHaveBeenCalledWith(detalhe);
    remover();
  });
});

describe('recuperação da fala parcial do reconhecedor Android', () => {
  it.each(['recognizer-7', 'recognizer-6', 'no-match', 'no-speech'])('classifica %s como silêncio recuperável, não falha fatal', (codigo) => {
    expect(erroReconhecedorEhSilencio(codigo)).toBe(true);
  });

  it.each(['audio-capture', 'not-allowed', 'service-unavailable', 'permission', 'recognizer-8'])('não classifica %s como silêncio', (codigo) => {
    expect(erroReconhecedorEhSilencio(codigo)).toBe(false);
  });

  it('trata recognizer-8 como ocupado e recuperável, mas não como silêncio', () => {
    expect(erroReconhecedorEhOcupado('recognizer-8')).toBe(true);
    expect(erroReconhecedorEhRecuperavel('recognizer-8')).toBe(true);
    expect(erroReconhecedorEhSilencio('recognizer-8')).toBe(false);
  });

  it('repete a captura contínua após timeout e mantém falhas terminais sem retry', () => {
    expect(erroReconhecedorEhRecuperavel('capture-timeout')).toBe(true);
    expect(erroReconhecedorEhRecuperavel('recognizer-timeout')).toBe(true);
    expect(erroReconhecedorEhRecuperavel('not-allowed')).toBe(false);
    expect(erroReconhecedorEhRecuperavel('service-unavailable')).toBe(false);
  });

  it('não promove parcial a transcrição final quando o serviço falha', () => {
    expect(resolverTranscricaoNativa('', '', '  Boa noite Jarvis  ')).toBe('');
  });

  it('prioriza o resultado final e ignora textos vazios', () => {
    expect(resolverTranscricaoNativa('  ', 'Boa noite Jarvis', 'Boa noite')).toBe('Boa noite Jarvis');
    expect(resolverTranscricaoNativa('Oi', 'Boa noite Jarvis', 'Boa noite')).toBe('Oi');
    expect(resolverTranscricaoNativa('', '', '  ')).toBe('');
  });


});
