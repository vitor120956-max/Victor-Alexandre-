/**
 * O selo de IA: o dono usou o JARVIS sem saber se havia chave.
 *
 * *"acho que é com chave, nem eu tenho certeza"* — o defeito não era a chave
 * faltar, era a tela não dizer. O projeto não usa `@testing-library` (os testes
 * de front aqui são de lógica pura), então o que se testa é o **texto que vai
 * para a tela**, não o DOM montado.
 */
import { describe, expect, it } from 'vitest';
import { textoDoSelo } from './IABadge';
import type { AIStatus } from '../lib/api';

const base: AIStatus = { configured: true, provider: 'OpenRouter', model: 'deepseek:free', external: true };

describe('textoDoSelo', () => {
  it('diz o nome do modelo quando há chave — é o caso medido no PC do dono', () => {
    const selo = textoDoSelo(base, true);
    expect(selo.titulo).toContain('deepseek:free');
    expect(selo.detalhe).toContain('OpenRouter');
  });

  it('sem chave, não insinua que existe modelo', () => {
    const selo = textoDoSelo({ ...base, configured: false }, true);
    expect(selo.titulo).toContain('Sem chave');
    expect(selo.titulo).not.toContain('deepseek');
  });

  it('chave existe mas o dono desligou: diz isso, não "sem chave"', () => {
    const selo = textoDoSelo(base, false);
    expect(selo.titulo).toContain('desligada');
    expect(selo.titulo).not.toContain('Sem chave');
  });

  it('uma chave só não mostra contagem', () => {
    expect(textoDoSelo({ ...base, keys: 1 }, true).detalhe).not.toContain('chaves');
  });

  it('com várias chaves, avisa que troca sozinho', () => {
    expect(textoDoSelo({ ...base, keys: 3 }, true).detalhe).toContain('3 chaves');
  });

  it('modelo local não é apresentado como provedor externo', () => {
    expect(textoDoSelo({ ...base, local: true, provider: 'Groq' }, true).detalhe).toContain('nesta máquina');
  });

  it('modelo vazio não vira espaço em branco na tela', () => {
    expect(textoDoSelo({ ...base, model: null }, true).titulo).toContain('modelo não informado');
  });
});
