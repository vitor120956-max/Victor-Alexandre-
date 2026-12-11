/**
 * 0.103.0 — dividir a resposta para o navegador falar.
 *
 * O `speechSynthesis` do Chrome/Edge interrompe falas longas (o limite de
 * ~15 s por utterance é um defeito antigo do navegador). Em vez de torcer, a
 * resposta é quebrada em pedaços curtos nas fronteiras de frase e falada em
 * sequência; o estado "falando" fica ligado do primeiro ao último pedaço.
 *
 * O que os testes prendem: nenhuma palavra some, nenhum pedaço passa do
 * limite e número com ponto ("3.5") não vira duas frases.
 */

export const LIMITE_DO_PEDACO = 180;

function quebrar(texto: string, limite: number): string[] {
  const saida: string[] = [];
  let atual = '';
  for (const parte of texto.split(/(?<=[,;:])\s+/)) {
    if (parte.length > limite) {
      if (atual) {
        saida.push(atual);
        atual = '';
      }
      let palavra = '';
      for (const p of parte.split(/\s+/)) {
        if ((`${palavra} ${p}`).trim().length > limite) {
          if (palavra) saida.push(palavra);
          palavra = p;
        } else {
          palavra = (`${palavra} ${p}`).trim();
        }
      }
      if (palavra) saida.push(palavra);
      continue;
    }
    if ((`${atual} ${parte}`).trim().length > limite) {
      if (atual) saida.push(atual);
      atual = parte;
    } else {
      atual = (`${atual} ${parte}`).trim();
    }
  }
  if (atual) saida.push(atual);
  return saida;
}

export function dividirParaFalar(texto: string, limite: number = LIMITE_DO_PEDACO): string[] {
  const limpo = String(texto ?? '')
    .replace(/[`*_#>|]/g, ' ')
    .replace(/[•—]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (!limpo) return [];
  const pedacos: string[] = [];
  let atual = '';
  for (const bruta of limpo.split(/(?<=[.!?…])\s+/)) {
    const frase = bruta.trim();
    if (!frase) continue;
    if (!atual) {
      atual = frase;
    } else if (`${atual} ${frase}`.length <= limite) {
      atual = `${atual} ${frase}`;
    } else {
      pedacos.push(atual);
      atual = frase;
    }
  }
  if (atual) pedacos.push(atual);
  return pedacos.flatMap((pedaco) => (pedaco.length <= limite ? [pedaco] : quebrar(pedaco, limite)));
}
