import { MonitorSmartphone, X } from 'lucide-react';
import { useState } from 'react';
import { useApp } from '../context/AppContext';
import { estadoDaVersao } from '../lib/versaoDaTela';

/**
 * Aviso de tela velha: o servidor é uma versão e a interface servida é outra.
 *
 * Nasceu de um print real: *“já atualizei mas ainda não tem a parte para botar
 * as APIs”*, com o rodapé dizendo `VERSÃO 0.5.0`. O Python estava novo; a tela
 * não. Sem este aviso, a pessoa não tem como saber qual das duas metades falhou
 * — e a conclusão natural é “o recurso não existe”.
 *
 * Limite honesto: se a tela servida for **antiga de verdade**, ela não tem este
 * componente e não consegue avisar nada. Ele existe para o caso de atualização
 * **pela metade** (Python novo, `web-dist` velho) — e aí a diferença aparece na
 * primeira tela nova que abrir. Para o caso antigo, o caminho é o
 * `conferir-versao.bat`, que roda fora do navegador.
 *
 * 0.105.100 — divergência tem dois sentidos e o texto muda com ele: tela
 * **mais nova** que o servidor (disco .98, processo .97, print real das
 * 03:10) significa que os arquivos já atualizaram e quem não reiniciou foi
 * o processo — mandar rodar `atualizar.bat` aqui era o conselho errado.
 * A direção vem do mesmo cálculo do selo do topo (`estadoDaVersao`).
 */
export function InterfaceBanner() {
  const { interfaceServida, backendVersion, backendOnline, abaVelha, versaoDaAba } = useApp();
  const [fechado, setFechado] = useState(false);
  // 0.105.109 — dois casos, dois avisos: a pasta servida divergir do
  // processo (disco) OU esta aba estar velha em memória (o servidor
  // atualizou sozinho; o health não enxerga a aba). A aba tem prioridade
  // quando o disco está certo — recarregar resolve na hora.
  const abaAntiga = abaVelha && !interfaceServida.velha;
  if (fechado || (!interfaceServida.velha && !abaAntiga)) return null;
  if (abaAntiga) {
    return (
      <div className="update-banner interface-banner">
        <MonitorSmartphone size={15} />
        <span>
          <b>Esta aba ficou velha.</b>{' '}
          Ela abriu na v{versaoDaAba || '?'} e o JARVIS já está na {backendVersion ?? '?'}. O servidor atualizou
          sozinho, mas esta página continua com o código antigo em memória — recarregue para entrar na versão nova.
        </span>
        <button
          type="button"
          className="button"
          onClick={() => window.location.reload()}
        >
          Recarregar
        </button>
        <button className="icon-button" onClick={() => setFechado(true)} aria-label="Fechar aviso de interface">
          <X size={15} />
        </button>
      </div>
    );
  }
  const telaNova = estadoDaVersao(
    backendOnline,
    backendVersion,
    interfaceServida.versao,
    interfaceServida.velha,
  ).telaNova;
  return (
    <div className="update-banner interface-banner">
      <MonitorSmartphone size={15} />
      <span>
        {telaNova ? (
          <>
            <b>A tela é mais nova que o servidor.</b>{' '}
            A interface servida ({interfaceServida.pasta}) é a {interfaceServida.versao ?? 'sem carimbo'} e o servidor em
            execução é {backendVersion ?? '?'}. Os arquivos da versão nova já estão no disco, mas o processo antigo não
            reiniciou: o JARVIS se reinicia sozinho — se demorar, recarregue a página (F5).
          </>
        ) : (
          <>
            <b>A tela é mais velha que o servidor.</b>{' '}
            A interface servida ({interfaceServida.pasta}) é a {interfaceServida.versao ?? 'sem carimbo'} e o servidor é{' '}
            {backendVersion ?? '?'}. O ciclo automático de atualização tenta de novo sozinho a cada 2 min: recarregue a
            página (F5) ou, se persistir, rode <code>atualizar.bat</code>.
          </>
        )}
      </span>
      <button className="icon-button" onClick={() => setFechado(true)} aria-label="Fechar aviso de interface">
        <X size={15} />
      </button>
    </div>
  );
}
