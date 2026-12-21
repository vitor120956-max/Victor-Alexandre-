import { renderToString } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../context/AppContext', () => ({ useApp: () => ({ backendOnline: true, pushToast: () => undefined }) }));

import { MakerPage } from './MakerPage';

describe('MakerPage', () => {
  it('renderiza o simulador sem afirmar que há hardware conectado', () => {
    const html = renderToString(<MakerPage />);
    expect(html).toContain('Maker Lab');
    expect(html).toContain('SIMULADOR LOCAL');
    expect(html).toContain('Nenhuma ordem está sendo enviada por Wi-Fi ou Bluetooth.');
    expect(html).toContain('Ela ainda não controla hardware real.');
    expect(html).toContain('Página web');
    expect(html).toContain('Firmware ESP32');
  });
});
