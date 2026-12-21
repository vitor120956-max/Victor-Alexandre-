import { describe, expect, it } from 'vitest';
import { extractMakerCode, isolatedHtmlPreview } from './makerPreview';

describe('Maker Lab code output', () => {
  it('extracts the generated HTML/C++ block while preserving plain responses', () => {
    expect(extractMakerCode('```html\n<h1>JARVIS</h1>\n```')).toBe('<h1>JARVIS</h1>');
    expect(extractMakerCode('```cpp\nvoid setup() {}\n```')).toBe('void setup() {}');
    expect(extractMakerCode('A resposta sem bloco')).toBe('A resposta sem bloco');
  });

  it('puts a restrictive CSP inside a supplied HTML head', () => {
    const preview = isolatedHtmlPreview('<html><head><title>Teste</title></head><body>ok</body></html>');
    expect(preview).toContain("default-src 'none'");
    expect(preview).toContain("connect-src 'none'");
    expect(preview).toContain('form-action \'none\'');
    expect(preview.indexOf('Content-Security-Policy')).toBeLessThan(preview.indexOf('<title>'));
  });

  it('wraps a fragment in an isolated document with network blocked', () => {
    const preview = isolatedHtmlPreview('<h1>Olá</h1>');
    expect(preview).toContain('<body><h1>Olá</h1></body>');
    expect(preview).toContain("img-src data: blob:");
  });
});
