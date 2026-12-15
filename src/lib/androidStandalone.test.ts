import { describe, expect, it } from 'vitest';
import { isBundledAndroidUi } from './androidStandalone';

describe('isBundledAndroidUi', () => {
  it('reconhece apenas o caminho empacotado no APK', () => {
    expect(isBundledAndroidUi({ hostname: 'appassets.androidplatform.net', pathname: '/assets/jarvis/index.html' })).toBe(true);
  });

  it('não confunde o servidor do PC nem outro caminho de asset com o modo local', () => {
    expect(isBundledAndroidUi({ hostname: '192.168.15.8', pathname: '/' })).toBe(false);
    expect(isBundledAndroidUi({ hostname: 'appassets.androidplatform.net', pathname: '/assets/outro/index.html' })).toBe(false);
    expect(isBundledAndroidUi(undefined)).toBe(false);
  });
});
