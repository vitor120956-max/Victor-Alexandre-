import { describe, expect, it } from 'vitest';
import { LIMITE_TEXTO_COMPARTILHADO, prepararTextoCompartilhado } from './compartilhamentoPagina';

describe('handoff explícito de texto visível do navegador', () => {
  it('ignora conteúdo vazio e remove NUL', () => {
    expect(prepararTextoCompartilhado('  \u0000  ')).toBe('');
    expect(prepararTextoCompartilhado('  título\u0000\ntexto  ')).toContain('título\ntexto');
  });

  it('prepara um rascunho, sem enviar, e respeita o limite do chat', () => {
    const draft = prepararTextoCompartilhado('x'.repeat(1200));
    expect(draft).toContain('rascunho, não enviado');
    expect(draft).toContain('[prévia limitada; confira a página original]');
    expect(draft.length).toBeLessThanOrEqual(1000);
    expect(draft).toContain('x'.repeat(LIMITE_TEXTO_COMPARTILHADO));
  });
});
