import { CircleAlert, CircleCheck, CircleDashed } from 'lucide-react';
import type { AIStatus } from '../lib/api';

/**
 * Quem está respondendo — em português, sempre visível no chat.
 *
 * O dono, depois de semanas de uso: *"acho que é com chave, nem eu tenho
 * certeza"*. A informação existia espalhada (selo no topo, Configurações,
 * comando "testar ia"), mas nunca onde a dúvida nasce: na conversa.
 *
 * Regra deste selo: **não adivinhar**. Sem chave, ele diz que não há — em vez
 * de mostrar um modelo que talvez não exista.
 */

export type TomDoSelo = 'ok' | 'sem-chave' | 'desligada';

export interface TextoDoSelo {
  tom: TomDoSelo;
  titulo: string;
  detalhe: string;
}

/** Separado do JSX para poder ser testado sem DOM (o projeto não usa testing-library). */
export function textoDoSelo(status: AIStatus, habilitada: boolean): TextoDoSelo {
  if (!status.configured) {
    return {
      tom: 'sem-chave',
      titulo: 'Sem chave: eu respondo sozinho',
      detalhe: 'Entendo comandos, contas e o que está no meu alcance. Conversa livre precisa de chave.',
    };
  }
  if (!habilitada) {
    return {
      tom: 'desligada',
      titulo: 'IA externa desligada nas configurações',
      detalhe: 'Você desligou o modelo. Só as skills locais respondem — nada é enviado para fora.',
    };
  }
  const modelo = status.model || 'modelo não informado';
  const lugar = status.local ? 'nesta máquina' : status.provider;
  const chaves =
    status.keys && status.keys > 1 ? ` · ${status.keys} chaves, eu troco quando uma estoura` : '';
  return {
    tom: 'ok',
    titulo: `Conversando com ${modelo}`,
    detalhe: `via ${lugar}${chaves}`,
  };
}

export function IABadge({ status, habilitada }: { status: AIStatus; habilitada: boolean }) {
  const selo = textoDoSelo(status, habilitada);
  const Icone = selo.tom === 'ok' ? CircleCheck : selo.tom === 'desligada' ? CircleAlert : CircleDashed;
  return (
    <div
      className={`ia-badge ia-badge-${selo.tom}`}
      title={selo.tom === 'ok' ? 'É este modelo que responde quando o assunto sai dos comandos.' : selo.detalhe}
    >
      <Icone size={14} />
      <div>
        <strong>{selo.titulo}</strong>
        <small>{selo.detalhe}</small>
      </div>
    </div>
  );
}
