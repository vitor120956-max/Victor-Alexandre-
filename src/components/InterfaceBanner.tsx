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
  const { interfaceServida, backendVersion, backendOnline } = useApp();
  const [fechado, setFechado] = useState(false);
  if (fechado || !interfaceServida.velha) return null;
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
            reiniciou: o JARVIS está reiniciando sozinho — se demorar muito, feche a janela e abra de novo. Para
            conferir, clique duas vezes em <code>conferir-versao.bat</code>.
          </>
        ) : (
          <>
            <b>A tela é mais velha que o servidor.</b>{' '}
            A interface servida ({interfaceServida.pasta}) é a {interfaceServida.versao ?? 'sem carimbo'} e o servidor é{' '}
            {backendVersion ?? '?'}. A atualização não chegou nesta pasta: rode <code>atualizar.bat</code> e abra de novo.
            Para conferir, clique duas vezes em <code>conferir-versao.bat</code>.
          </>
        )}
      </span>
      <button className="icon-button" onClick={() => setFechado(true)} aria-label="Fechar aviso de interface">
        <X size={15} />
      </button>
    </div>
  );
}
