import { renderToString } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../context/AppContext', () => ({ useApp: () => ({ backendOnline: true }) }));
vi.mock('../lib/api', () => ({
  executarConselho: vi.fn(),
  getConselhoCatalogo: vi.fn(),
}));

import { ConselhoIAPage } from './ConselhoIAPage';

describe('ConselhoIAPage', () => {
  it('explica os dois fluxos e os limites de privacidade antes de qualquer envio', () => {
    const html = renderToString(<ConselhoIAPage />);
    expect(html).toContain('Paralelo + avaliador');
    expect(html).toContain('Redator → crítico → síntese');
    expect(html).toContain('Memória, histórico e arquivos não são anexados.');
    expect(html).toContain('Respostas são sugestões não verificadas');
    expect(html).toContain('Nenhum prompt sai do JARVIS até você pedir e confirmar');
  });
});
