export type MakerMode = 'pagina' | 'firmware';

export function extractMakerCode(response: string): string {
  const fenced = response.match(/```(?:html|htm|cpp|c\+\+)?\s*([\s\S]*?)```/i);
  return (fenced?.[1] ?? response).trim();
}

export function isolatedHtmlPreview(code: string): string {
  const csp = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; font-src 'none'; frame-src 'none'; object-src 'none'; form-action 'none'; base-uri 'none'">`;
  if (/<head\b[^>]*>/i.test(code)) return code.replace(/<head\b[^>]*>/i, (head) => `${head}${csp}`);
  return `<!doctype html><html><head><meta charset="utf-8">${csp}</head><body>${code}</body></html>`;
}
