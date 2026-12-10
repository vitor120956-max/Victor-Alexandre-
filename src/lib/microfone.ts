/**
 * 0.103.1 — um microfone, um dono por vez.
 *
 * No Android o microfone é entregue a um consumidor por vez. Dois
 * reconhecedores de voz abertos juntos (ou um reconhecedor e um `getUserMedia`)
 * fazem o segundo falhar com `audio-capture` ou devolver texto vazio — e o
 * dono vê "o áudio do celular não funciona".
 *
 * A tela inicial tem o botão do meio, o painel de conversa tem o microfone e a
 * escuta contínua: três caminhos para o mesmo microfone, e nada impedia dois
 * deles de ligarem juntos. Este módulo arbitra: quem pede toma o microfone e
 * quem estava com ele recebe `aoPerder` para sair do caminho.
 *
 * Ele não sabe o que é reconhecimento de voz: só guarda quem está com o
 * microfone. Quem perde precisa parar o que estava fazendo — e rápido.
 */

type AoPerder = () => void;

interface Dono {
  nome: string;
  aoPerder: AoPerder;
}

let donoAtual: Dono | null = null;
let sequencia = 0;

/** Um nome que nenhum outro hook usa — cada instância tem o seu. */
export function novoNomeDeMicrofone(prefixo: string): string {
  sequencia += 1;
  return `${prefixo}-${sequencia}`;
}

/**
 * Toma o microfone. Se outro estava com ele, esse outro perde antes de o novo
 * dono ser gravado — e `liberarMicrofone` chamado por quem perdeu não mexe no
 * novo dono.
 */
export function pedirMicrofone(nome: string, aoPerder: AoPerder): void {
  const anterior = donoAtual;
  if (anterior && anterior.nome !== nome) {
    donoAtual = null;
    try {
      anterior.aoPerder();
    } catch {
      // Quem perdeu já tinha parado; o microfone segue para o novo dono.
    }
  }
  donoAtual = { nome, aoPerder };
}

/** Solta o microfone — só se quem chama for o dono. */
export function liberarMicrofone(nome: string): void {
  if (donoAtual?.nome === nome) donoAtual = null;
}

export function donoDoMicrofone(): string | null {
  return donoAtual?.nome ?? null;
}
