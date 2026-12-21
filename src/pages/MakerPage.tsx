import { useMemo, useState } from 'react';
import { Bot, Check, Code2, Download, Eye, Lightbulb, LoaderCircle, Radio, Sparkles, Volume2, Wrench } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { gerarRascunhoMaker } from '../lib/api';
import { extractMakerCode, isolatedHtmlPreview, type MakerMode } from '../lib/makerPreview';
import '../maker.css';

type Mode = MakerMode;
type Face = 'feliz' | 'curioso' | 'pensando' | 'sono';
type Lamp = 'verde' | 'azul' | 'ambar' | 'apagada';

const presets: Array<{ id: Face; label: string }> = [
  { id: 'feliz', label: 'Feliz' }, { id: 'curioso', label: 'Curioso' },
  { id: 'pensando', label: 'Pensando' }, { id: 'sono', label: 'Sono' },
];

export function MakerPage() {
  const { backendOnline, pushToast } = useApp();
  const [modo, setModo] = useState<Mode>('pagina');
  const [pedido, setPedido] = useState('Crie uma página bonita de apresentação para o JARVIS, com tema escuro, olhos robóticos animados e um botão de demonstração.');
  const [codigo, setCodigo] = useState('');
  const [provedor, setProvedor] = useState('');
  const [nota, setNota] = useState('');
  const [erro, setErro] = useState('');
  const [gerando, setGerando] = useState(false);
  const [aba, setAba] = useState<'previa' | 'codigo'>('previa');
  const [face, setFace] = useState<Face>('curioso');
  const [lampada, setLampada] = useState<Lamp>('azul');
  const [servo, setServo] = useState(35);
  const [bip, setBip] = useState(false);

  const codigoLimpo = useMemo(() => codigo ? extractMakerCode(codigo) : '', [codigo]);
  const gerar = async () => {
    if (pedido.trim().length < 3) {
      setErro('Descreva o que o JARVIS deve criar.');
      return;
    }
    setGerando(true);
    setErro('');
    setNota('');
    try {
      const resposta = await gerarRascunhoMaker(modo, pedido.trim());
      setCodigo(resposta.result.codigo);
      setProvedor(resposta.result.provedor);
      setNota(resposta.result.nota);
      setAba(modo === 'pagina' ? 'previa' : 'codigo');
    } catch (problema) {
      setErro(problema instanceof Error ? problema.message : 'Não consegui gerar o rascunho.');
    } finally {
      setGerando(false);
    }
  };

  const baixar = () => {
    if (!codigoLimpo) return;
    const mime = modo === 'pagina' ? 'text/html' : 'text/plain';
    const arquivo = new Blob([codigoLimpo], { type: `${mime};charset=utf-8` });
    const url = URL.createObjectURL(arquivo);
    const ancora = document.createElement('a');
    ancora.href = url;
    ancora.download = modo === 'pagina' ? 'jarvis-pagina.html' : 'jarvis-esp32.ino';
    ancora.click();
    URL.revokeObjectURL(url);
    pushToast('Rascunho baixado', `Salvei jarvis-${modo === 'pagina' ? 'pagina.html' : 'esp32.ino'} na pasta de downloads.`, 'success');
  };

  return (
    <div className="maker-page">
      <header className="page-heading maker-heading">
        <div><span className="eyebrow">OFICINA EXPERIMENTAL · JARVIS</span><h1>Maker Lab<span>.</span></h1><p>Crie páginas por conversa e prepare o cérebro do protótipo robótico.</p></div>
        <span className="maker-badge"><Wrench size={13} /> SIMULADOR LOCAL</span>
      </header>

      <section className="maker-notice panel">
        <Sparkles size={19} />
        <p><strong>O que vi no vídeo:</strong> um protótipo de bancada com telinha de olhos, luzes, buzzer e servo, junto a um notebook criando e conferindo uma página. Esta tela já permite rascunhar HTML/firmware e experimentar os controles em simulação. <b>Ela ainda não controla hardware real.</b></p>
      </section>

      <div className="maker-grid">
        <section className="panel maker-simulator">
          <div className="maker-section-heading"><div><span className="eyebrow">01 · ROBÔ VIRTUAL</span><h2>Teste uma expressão</h2></div><span className="maker-live"><i /> SIMULADO</span></div>
          <div className={`maker-face face-${face} lamp-${lampada}`} aria-label={`Olhos do robô: ${face}`}>
            <div className="maker-face-eyes"><i /><i /></div>
            <div className="maker-face-mouth" />
            {bip && <span className="maker-sound-wave">♪</span>}
          </div>
          <div className="maker-control-group"><span>EXPRESSÃO</span><div className="maker-presets">{presets.map((item) => <button key={item.id} className={face === item.id ? 'selected' : ''} onClick={() => setFace(item.id)}>{item.label}</button>)}</div></div>
          <div className="maker-control-group"><span>LUZ SIMULADA</span><div className="maker-presets">{(['verde', 'azul', 'ambar', 'apagada'] as Lamp[]).map((color) => <button key={color} className={lampada === color ? 'selected' : ''} onClick={() => setLampada(color)}>{color}</button>)}</div></div>
          <label className="maker-slider"><span>SERVO DEMONSTRATIVO <b>{servo}°</b></span><input type="range" min="0" max="90" value={servo} onChange={(event) => setServo(Number(event.target.value))} /><small>Limite de simulação 0–90°; a posição física exigirá calibração do seu mecanismo.</small></label>
          <button className={`button maker-beep ${bip ? 'is-beeping' : ''}`} onClick={() => { setBip(true); window.setTimeout(() => setBip(false), 700); }}><Volume2 size={15} /> Testar som (simulado)</button>
          <div className="maker-sim-warning"><Radio size={14} /> Nenhuma ordem está sendo enviada por Wi-Fi ou Bluetooth.</div>
        </section>

        <section className="panel maker-code-studio">
          <div className="maker-section-heading"><div><span className="eyebrow">02 · ESTÚDIO DE CÓDIGO</span><h2>Descreva o que quer criar</h2></div><Code2 size={19} /></div>
          <div className="maker-mode-switch" role="tablist" aria-label="Tipo de rascunho">
            <button role="tab" aria-selected={modo === 'pagina'} className={modo === 'pagina' ? 'active' : ''} onClick={() => { setModo('pagina'); setCodigo(''); setPedido('Crie uma página bonita de apresentação para o JARVIS, com tema escuro, olhos robóticos animados e um botão de demonstração.'); }}>Página web</button>
            <button role="tab" aria-selected={modo === 'firmware'} className={modo === 'firmware' ? 'active' : ''} onClick={() => { setModo('firmware'); setCodigo(''); setPedido('No ESP32 DevKit V1, mostre olhos curiosos no OLED SSD1306 e pisque o LED integrado quando eu pedir uma saudação.'); }}>Firmware ESP32</button>
          </div>
          <label className="maker-prompt-label" htmlFor="maker-prompt">PEDIDO PARA A IA</label>
          <textarea id="maker-prompt" value={pedido} onChange={(event) => setPedido(event.target.value)} maxLength={2500} rows={5} placeholder={modo === 'pagina' ? 'Ex.: Crie uma página responsiva para...' : 'Ex.: Faça os olhos piscarem e acenda a luz ao receber...'} />
          <div className="maker-generate-row"><span>{pedido.length}/2500 · requer provedor de IA configurado</span><button className="button button-primary" onClick={() => void gerar()} disabled={!backendOnline || gerando}>{gerando ? <LoaderCircle className="spin" size={15} /> : <Sparkles size={15} />}{gerando ? 'Gerando…' : 'Gerar rascunho'}</button></div>
          {!backendOnline && <p className="maker-error">Conecte o backend do JARVIS para gerar código. A simulação continua disponível.</p>}
          {erro && <p className="maker-error" role="alert">{erro}</p>}
          {codigo && <div className="maker-output">
            <div className="maker-output-head"><div><span className="eyebrow">RASCUNHO · {modo === 'pagina' ? 'HTML' : 'ESP32 C++'}</span><small>{provedor && `Gerado por ${provedor}`}</small></div><button className="button button-secondary" onClick={baixar}><Download size={14} /> Baixar</button></div>
            {modo === 'pagina' && <div className="maker-tabs"><button className={aba === 'previa' ? 'active' : ''} onClick={() => setAba('previa')}><Eye size={13} /> Prévia isolada</button><button className={aba === 'codigo' ? 'active' : ''} onClick={() => setAba('codigo')}><Code2 size={13} /> Código</button></div>}
            {modo === 'pagina' && aba === 'previa' ? <iframe className="maker-preview" title="Prévia isolada da página gerada" sandbox="allow-scripts" referrerPolicy="no-referrer" srcDoc={isolatedHtmlPreview(codigoLimpo)} /> : <pre className="maker-code"><code>{codigoLimpo}</code></pre>}
            {nota && <p className="maker-output-note"><Check size={14} /> {nota}</p>}
            {modo === 'firmware' && <p className="maker-output-note"><Radio size={14} /> O código não foi compilado nem carregado na placa. Revise os pinos, dependências e ligações antes de usar.</p>}
          </div>}
        </section>
      </div>

      <section className="panel maker-parts">
        <div className="maker-section-heading"><div><span className="eyebrow">03 · PRIMEIRO KIT</span><h2>Peças para começar</h2></div><Lightbulb size={19} /></div>
        <div className="maker-parts-grid">
          <article><strong>ESP32 DevKit V1</strong><span>Microcontrolador com Wi-Fi para receber comandos do JARVIS.</span></article>
          <article><strong>OLED SSD1306 0,96″ I²C</strong><span>Tela 128×64 para desenhar olhos e estados do robô.</span></article>
          <article><strong>LEDs + resistores 220–330 Ω</strong><span>Indicadores de estado; resistor em série para proteger os LEDs.</span></article>
          <article><strong>Buzzer ativo 3,3 V</strong><span>Bipes simples; confirme tensão e polaridade do componente comprado.</span></article>
          <article><strong>Microservo SG90</strong><span>Movimento demonstrativo; alimentar por 5 V separado, com GND comum.</span></article>
          <article><strong>Protoboard + jumpers</strong><span>Montagem inicial sem solda. Não conecte o servo diretamente à saída 3,3 V.</span></article>
        </div>
        <p className="maker-parts-foot"><Bot size={14} /> Recomendação inicial, não a identificação garantida das peças do vídeo. A integração física depende de confirmar os componentes e testar o circuito.</p>
      </section>
    </div>
  );
}
