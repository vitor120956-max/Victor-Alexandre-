import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PonteDeVozAndroid } from './vozAndroid';
import {
  EVENTO_DE_VOZ_ANDROID,
  erroReconhecedorEhOcupado,
  erroReconhecedorEhRecuperavel,
  erroReconhecedorEhSilencio,
  ouvirEventosDeVozAndroid,
  parcialPodePedirConfirmacaoDeApp,
  parcialPodeResponderConfirmacaoApp,
  parcialPodeExecutarComandoMidia,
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

  it('usa a última transcrição parcial quando o serviço falha antes do resultado final', () => {
    expect(resolverTranscricaoNativa('', '', '  Boa noite Jarvis  ')).toBe('Boa noite Jarvis');
  });

  it('prioriza o resultado final e ignora textos vazios', () => {
    expect(resolverTranscricaoNativa('  ', 'Boa noite Jarvis', 'Boa noite')).toBe('Boa noite Jarvis');
    expect(resolverTranscricaoNativa('Oi', 'Boa noite Jarvis', 'Boa noite')).toBe('Oi');
    expect(resolverTranscricaoNativa('', '', '  ')).toBe('');
  });

  it('só aproveita parcial recuperável se for um destino Android permitido que pedirá confirmação', () => {
    expect(parcialPodePedirConfirmacaoDeApp('Já abriu YouTube Revanches', 'recognizer-timeout')).toBe(true);
    expect(parcialPodePedirConfirmacaoDeApp('abrir YouTube', 'no-match')).toBe(true);
    expect(parcialPodePedirConfirmacaoDeApp('abrir Instagram', 'recognizer-timeout')).toBe(false);
    expect(parcialPodePedirConfirmacaoDeApp('criar uma tarefa', 'recognizer-timeout')).toBe(false);
    expect(parcialPodePedirConfirmacaoDeApp('abrir YouTube Revanced', 'not-allowed')).toBe(false);
    expect(parcialPodePedirConfirmacaoDeApp('abrir YouTube Revanced', 'recognizer-8')).toBe(false);
  });

  it('resgata comando de mídia explícito se a fala terminou em silêncio/no-match ou timeout', () => {
    for (const texto of [
      'abrir música', 'botar música', 'colocar música', 'tocar música', 'tocar samba',
      'tocar mega funk', 'tocar o set dos casados', 'coloca pra tocar mega funk',
      'colocar 300 no set', 'coloca 300 no set', 'bota 300 no set',
      'tocar J Vila', 'tocar 300 no set', 'tocar vídeo do J Vila', 'música de J Vila',
      'coloque 300 no set', 'colcar 300 no set', 'outras músicas do J Vila',
      'próxima música', 'pausar', 'Jarvis, botar uma música',
      'selecione a primeira opção', 'escolher segunda opção', 'opção número 3',
      'coloque a primeira opção', 'bota a segunda opção', 'pesquisar novamente', 'buscar de novo',
    ]) {
      for (const codigo of ['recognizer-timeout', 'capture-timeout', 'recognizer-6', 'recognizer-7', 'no-match', 'no-speech']) {
        expect(parcialPodeExecutarComandoMidia(texto, codigo)).toBe(true);
      }
    }
    for (const codigo of ['recognizer-8', 'not-allowed', 'recognizer-5']) {
      expect(parcialPodeExecutarComandoMidia('abrir música', codigo)).toBe(false);
    }
    expect(parcialPodeExecutarComandoMidia('abrir WhatsApp', 'recognizer-7')).toBe(false);
    expect(parcialPodeExecutarComandoMidia('uma frase qualquer', 'recognizer-7')).toBe(false);
    expect(parcialPodeExecutarComandoMidia('uma frase qualquer', 'capture-timeout')).toBe(false);
    expect(parcialPodeExecutarComandoMidia('primeira', 'no-match')).toBe(false);
    expect(parcialPodeExecutarComandoMidia('selecione a primeira opção', 'no-match')).toBe(true);
  });

  it('resgata parcial recuperável somente quando for resposta curta explícita à confirmação de app', () => {
    expect(parcialPodeResponderConfirmacaoApp('sim pode', 'recognizer-timeout')).toBe(true);
    expect(parcialPodeResponderConfirmacaoApp('sim', 'no-match')).toBe(true);
    expect(parcialPodeResponderConfirmacaoApp('não', 'capture-timeout')).toBe(true);
    expect(parcialPodeResponderConfirmacaoApp('abrir YouTube', 'recognizer-timeout')).toBe(false);
    expect(parcialPodeResponderConfirmacaoApp('sim pode desligar', 'recognizer-timeout')).toBe(false);
    expect(parcialPodeResponderConfirmacaoApp('talvez', 'recognizer-timeout')).toBe(false);
    expect(parcialPodeResponderConfirmacaoApp('sim', 'not-allowed')).toBe(false);
    expect(parcialPodeResponderConfirmacaoApp('sim', 'recognizer-8')).toBe(false);
  });
});
