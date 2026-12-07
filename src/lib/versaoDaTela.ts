/**
 * 0.99.27 — "a atualização não chegou na tela" virou um número no topo.
 *
 * O dono mandou três prints em que a correção que eu tinha acabado de commitar
 * não aparecia. Eu não tinha como saber, de longe, se era o código, o build ou
 * a versão errada sendo servida — e ele muito menos. A barra lateral mostra a
 * versão, mas na tela dele (1024 px) o rodapé dela fica atrás da barra de
 * tarefas, e o aviso do topo era `display: none` abaixo de 1240 px.
 *
 * Aqui a decisão é pura, sem React: o que mostrar, e se a tela está velha.
 */
export type EstadoDaVersao = {
  texto: string;
  /** A tela servida é mais velha que o servidor: o build não chegou. */
  velha: boolean;
  detalhe: string;
};

export function estadoDaVersao(
  backendOnline: boolean,
  backendVersion: string | null,
  versaoDaTela: string | null,
  /** 0.99.28 — o servidor comparou o **conteúdo** do bundle, não só o número.
   *  Foi o caso real: `versao.json` dizia 0.99.27 com o JavaScript da 0.99.22. */
  telaVelha = false,
): EstadoDaVersao {
  if (!backendOnline) {
    return {
      texto: 'MODO NAVEGADOR',
      velha: false,
      detalhe: 'A API Python não respondeu: só as funções do navegador estão ativas.',
    };
  }
  const servidor = backendVersion ?? '?';
  const tela = versaoDaTela ?? '';
  // Sem a versão do servidor não há com o que comparar: acusar "tela velha"
  // aqui seria inventar um defeito a partir de um dado que falta.
  const velha = telaVelha || (Boolean(tela) && Boolean(backendVersion) && tela !== backendVersion);
  if (velha) {
    const mesmoNumero = tela === servidor;
    return {
      texto: `v${servidor} · TELA ${mesmoNumero ? 'VELHA' : `v${tela} (velha)`}`,
      velha: true,
      detalhe: mesmoNumero
        ? `A tela diz ser a ${tela}, mas o código compilado dela é outro: rode atualizar.bat e recarregue.`
        : `A tela servida é a ${tela} e o servidor é ${servidor}: rode atualizar.bat e recarregue.`,
    };
  }
  return {
    texto: `v${servidor}`,
    velha: false,
    detalhe: `Servidor ${servidor} · tela ${tela || 'sem carimbo'}`,
  };
}
