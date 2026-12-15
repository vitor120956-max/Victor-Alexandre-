import { renderToString } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { GitHubRepoPanel } from './GitHubRepoPanel';

describe('GitHubRepoPanel', () => {
  const renderizar = () => renderToString(
    <GitHubRepoPanel installationId={77} repo="vitor120956-max/Victor-Alexandre-" defaultBranch="main" />,
  );

  it('explica que a automação só prepara um PR em rascunho e não faz merge', () => {
    const html = renderizar();
    expect(html).toContain('Código e pull requests');
    expect(html).toContain('O JARVIS só prepara um PR em rascunho; não altera a branch base nem faz merge.');
    expect(html).toContain('não altera a branch base');
  });

  it('mostra os limites e exige leitura antes de atualizar um arquivo existente', () => {
    const html = renderizar();
    expect(html).toContain('256 KB');
    expect(html).toContain('10 arquivos');
    expect(html).toContain('credenciais');
    expect(html).toContain('Preparar para revisão');
    expect(html).toContain('Leia um arquivo ou comece um novo.');
  });
});
