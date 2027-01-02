import { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { classNames } from '../lib/utils';
import { executePythonSkill, lerModoDeChamadaDoAparelho, type ModoDoAparelho } from '../lib/api';
import {
  testarChamada,
  type FaseDaChamada,
  type PreferenciaDeSaida,
  type ResultadoDaChamada,
} from '../lib/chamadaDeTeste';
import { LIMIAR_BAIXO, mereceTesteDaChamada, type CausaDaFalha } from '../lib/vozDiagnostico';
import {
  escolherMicrofoneAutomatico,
  listarMicrofonesDoNavegador,
  microfonePreferido,
  salvarMicrofonePreferido,
  type MicrofoneDoNavegador,
} from '../lib/medirMicrofone';

/**
 * 0.105.0 — o cartão que aparece quando a voz do JARVIS não sai.
 *
 * A 0.103.1 fez o mesmo pelo microfone (`useSpeechInput` + `vozDiagnostico`);
 * aqui é o outro lado: a fala que o navegador não começou. O botão "Testar a
 * voz" fala uma frase curta e, se ela sair, o cartão some sozinho.
 *
 * `classe` é o nome que cada tela já usa para o relatório do microfone
 * (`voice-report` no painel, `chat-voice-report` na conversa).
 */
export function RelatorioDeVoz({ classe = 'voice-report' }: { classe?: string }) {
  const { relatorioDeVoz, testarVoz, fecharRelatorioDeVoz } = useApp();
  if (!relatorioDeVoz) return null;

  return (
    <div className={classNames(classe)} role="alert">
      <strong>{relatorioDeVoz.titulo}</strong>
      <p>{relatorioDeVoz.texto}</p>
      <ul>
        {relatorioDeVoz.passos.map((passo, indice) => <li key={indice}>{passo}</li>)}
      </ul>
      {relatorioDeVoz.aparelho && (
        <div className="voice-report-device">
          <p><b>No aparelho:</b> {relatorioDeVoz.aparelho.resumo}</p>
          {relatorioDeVoz.aparelho.linhas.length > 0 && (
            <>
              <p className="voice-report-lines-title">O que o aparelho respondeu:</p>
              <ul className="voice-report-lines">
                {relatorioDeVoz.aparelho.linhas.map((linha, indice) => <li key={indice}>{linha}</li>)}
              </ul>
            </>
          )}
        </div>
      )}
      <BlocoDaChamada />
      <div className="voice-report-foot">
        <span>A voz do JARVIS não saiu.</span>
        <button type="button" onClick={testarVoz}>Testar a voz</button>
        <button type="button" onClick={fecharRelatorioDeVoz}>Fechar</button>
      </div>
    </div>
  );
}

/**
 * 0.105.0 — o teste do modo chamada dentro do relatório do **microfone**.
 *
 * O dono cujo aparelho só tem som em ligação olha o relatório do microfone e
 * não achava o teste: ele só aparecia no cartão da voz que não sai. Aqui ele
 * aparece nos dois — mas nunca duas vezes na mesma tela.
 */
export function BlocoDaChamadaDoMicrofone({ causa }: { causa: CausaDaFalha }) {
  const { relatorioDeVoz } = useApp();
  if (relatorioDeVoz || !mereceTesteDaChamada(causa)) return null;
  return <BlocoDaChamada />;
}


/**
 * 0.105.105 — seletor de microfone do navegador dentro do relatório.
 *
 * O padrão do navegador pode ser um caminho mudo que nem o diagnóstico do
 * servidor vê (o WinMM ouve o microfone certo; o Chrome abre outro). Aqui
 * o dono escolhe o microfone de verdade para a MEDIÇÃO e o pré-check — a
 * escolha fica salva e o relatório seguinte nomeia o dispositivo aberto.
 * Limite honesto: o reconhecedor de voz em si não aceita `deviceId` — ele
 * usa o padrão do navegador (chrome://settings), e os passos do relatório
 * dizem isso. Sem nada para escolher (0 ou 1 microfone), não aparece.
 */
export function SeletorDeMicrofoneDoRelatorio() {
  const [lista, setLista] = useState<MicrofoneDoNavegador[]>([]);
  const [escolhido, setEscolhido] = useState<string>(() => microfonePreferido());
  const [ajustandoChrome, setAjustandoChrome] = useState(false);
  const [avisoChrome, setAvisoChrome] = useState('');
  useEffect(() => {
    let vivo = true;
    void listarMicrofonesDoNavegador().then((l) => {
      if (!vivo) return;
      setLista(l);
      // 0.105.106 — sem escolha salva, o JARVIS escolhe sozinho o microfone
      // de verdade pelo nome (nunca loopback): zero clique em configuração.
      if (!microfonePreferido()) {
        const automatico = escolherMicrofoneAutomatico(l);
        if (automatico) {
          setEscolhido(automatico);
          salvarMicrofonePreferido(automatico);
        }
      }
    });
    return () => {
      vivo = false;
    };
  }, []);
  if (lista.length <= 1) return null;
  return (
    <div className="voice-report-device">
      <p>
        <b>Microfone do navegador:</b> a medição usa o padrão — se ele abriu um
        caminho mudo, escolha o microfone de verdade e toque em Testar de novo.
      </p>
      <select
        aria-label="Microfone do navegador"
        value={escolhido}
        onChange={(e) => {
          setEscolhido(e.target.value);
          salvarMicrofonePreferido(e.target.value);
        }}
      >
        <option value="">Padrão do navegador</option>
        {lista.map((m) => (
          <option key={m.deviceId} value={m.deviceId}>{m.rotulo}</option>
        ))}
      </select>
      {/* 0.105.108 — braço autorizado pelo dono: o JARVIS fecha o Chrome,
          ajusta o microfone guardado (com backup) e reabre nesta página.
          A resposta some quando o Chrome fecha — é esperado. */}
      <button
        type="button"
        className="voice-report-remeasure"
        disabled={!escolhido || ajustandoChrome}
        title={
          escolhido
            ? 'O JARVIS fecha o Chrome, ajusta o microfone guardado (com backup) e reabre aqui'
            : 'Escolha primeiro um microfone específico (não o Padrão)'
        }
        onClick={() => {
          const rotulo = lista.find((m) => m.deviceId === escolhido)?.rotulo ?? '';
          setAjustandoChrome(true);
          setAvisoChrome('Fechando o Chrome para ajustar o microfone guardado — ele reabre sozinho nesta página…');
          void executePythonSkill(
            'pc.microfone_chrome',
            { device_id: escolhido, rotulo, url: window.location.href },
            { confirmed: true },
          )
            .then(() => {
              setAvisoChrome('Chrome ajustado — se esta página não reabrir sozinha, abra o Chrome que o JARVIS volta aqui.');
            })
            .catch(() => {
              setAvisoChrome('O Chrome fechou para o ajuste e deve reabrir nesta página.');
            })
            .finally(() => setAjustandoChrome(false));
        }}
      >
        {ajustandoChrome ? 'Ajustando o Chrome…' : 'Fazer o Chrome usar este microfone (fecha e reabre sozinho)'}
      </button>
      {avisoChrome ? <p>{avisoChrome}</p> : null}
    </div>
  );
}

type EstadoDaChamada = FaseDaChamada | 'pronto';
type ModoLido = ModoDoAparelho | 'pendente' | 'falhou' | 'sem-chamada';

function textoDaFase(fase: EstadoDaChamada): string {
  switch (fase) {
    case 'conectando':
      return 'Abrindo a chamada com o microfone…';
    case 'bip':
      return 'A chamada conectou. Aguarde o bip e encoste o celular no ouvido — ou deixe no viva-voz.';
    case 'microfone':
      return 'Agora fale alguma coisa com o microfone do celular.';
    default:
      return '';
  }
}

function textoDoMicrofone(resultado: ResultadoDaChamada): string {
  if (!resultado.microfoneMedido) return 'Não consegui medir o microfone dentro da chamada.';
  const pico = Math.round(resultado.picoMicrofone * 100);
  return resultado.picoMicrofone >= LIMIAR_BAIXO
    ? `O microfone entregou som dentro da chamada (pico ${pico}%).`
    : `O microfone não entregou som dentro da chamada (pico ${pico}%).`;
}

function textoDoModo(modo: ModoLido): string {
  if (modo === 'pendente') return 'Lendo o modo do aparelho…';
  if (modo === 'sem-chamada') return 'O teste não chegou a abrir a chamada, então não há modo de chamada para ler.';
  if (modo === 'falhou') return 'Não consegui ler o modo do aparelho durante o teste (sem aparelho ligado ao PC).';
  return modo.modo_de_chamada
    ? 'O aparelho estava em modo chamada durante o teste.'
    : 'O aparelho não entrou em modo chamada durante o teste. Feche a escuta do microfone do JARVIS (o botão de voz) e repita.';
}

/**
 * 0.105.0 — o teste do "modo chamada", para o dono cujo celular só tem som em
 * ligação. Numa ligação de verdade o JARVIS não entra (o Android não deixa);
 * o que a página pode é abrir uma chamada de internet consigo mesma, que põe o
 * aparelho em modo chamada, e ver se o bip sai.
 */
function BlocoDaChamada() {
  const [fase, setFase] = useState<EstadoDaChamada>('pronto');
  const [resultado, setResultado] = useState<ResultadoDaChamada | null>(null);
  const [modo, setModo] = useState<ModoLido>('pendente');
  const [ouviu, setOuviu] = useState<'sim' | 'nao' | null>(null);
  const [testado, setTestado] = useState<PreferenciaDeSaida | null>(null);

  const iniciar = async (preferencia: PreferenciaDeSaida) => {
    setTestado(preferencia);
    setResultado(null);
    setOuviu(null);
    setModo('pendente');
    setFase('conectando');
    let pediuModo = false;
    const leitura = await testarChamada({
      preferencia,
      aoFase: (fase) => {
        setFase(fase);
        // Só com a chamada conectada o aparelho está em modo chamada: ler
        // antes (com a permissão do microfone ainda na tela) daria "normal".
        if (fase === 'bip' && !pediuModo) {
          pediuModo = true;
          void lerModoDeChamadaDoAparelho().then((modo) => setModo(modo ?? 'falhou'));
        }
      },
    });
    if (!pediuModo) setModo('sem-chamada');
    setResultado(leitura);
    setFase('pronto');
  };

  const emAndamento = fase !== 'pronto';
  return (
    <div className="voice-report-device">
      <p>
        <b>O som só sai em chamada?</b> Teste o modo chamada: o JARVIS abre uma
        chamada de internet da página para ela mesma — sem ligar para ninguém — e
        envia um bip. Quem manda no volume é o volume da chamada.
      </p>
      <div className="voice-report-foot">
        <span>{emAndamento ? textoDaFase(fase) : 'Toque em um dos dois para começar.'}</span>
        <button type="button" disabled={emAndamento} onClick={() => void iniciar('ouvido')}>Testar no ouvido</button>
        <button type="button" disabled={emAndamento} onClick={() => void iniciar('viva-voz')}>Testar no viva-voz</button>
      </div>
      {resultado && !resultado.ok && <p><b>Não deu:</b> {resultado.motivo}</p>}
      {resultado?.ok && (
        <>
          <p><b>Bip enviado</b> ({resultado.bips} vezes). Microfone usado na chamada: {resultado.dispositivoUsado}.</p>
          {!ouviu && (
            <div className="voice-report-foot">
              <span>Você ouviu o bip?</span>
              <button type="button" onClick={() => setOuviu('sim')}>Sim</button>
              <button type="button" onClick={() => setOuviu('nao')}>Não</button>
            </div>
          )}
          {ouviu === 'sim' && (
            <p>O caminho da chamada funciona para a página. O próximo passo é fazer a voz do JARVIS passar por dentro dele.</p>
          )}
          {ouviu === 'nao' && (
            <p>
              O som da chamada não saiu para a página. Tente {testado === 'ouvido' ? 'o viva-voz' : 'o ouvido'};
              se nenhum dos dois der, o problema é do aparelho.
            </p>
          )}
          <p>{textoDoMicrofone(resultado)}</p>
          <p>Microfones que o navegador ofereceu: {resultado.dispositivos.join(', ') || 'nenhum'}.</p>
        </>
      )}
      {(resultado || emAndamento) && <p>{textoDoModo(modo)}</p>}
    </div>
  );
}
