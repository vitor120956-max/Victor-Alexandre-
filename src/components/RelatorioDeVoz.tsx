import { useApp } from '../context/AppContext';
import { classNames } from '../lib/utils';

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
      <div className="voice-report-foot">
        <span>A voz do JARVIS não saiu.</span>
        <button type="button" onClick={testarVoz}>Testar a voz</button>
        <button type="button" onClick={fecharRelatorioDeVoz}>Fechar</button>
      </div>
    </div>
  );
}
