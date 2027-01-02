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
declare const __VERSAO_DA_TELA__: string | undefined;

/**
 * 0.105.109 — a versão gravada NESTA aba no momento do build (define do
 * Vite). Sem isto, "servidor novo + aba velha em memória" era invisível: o
 * /api/health compara o DISCO com o processo, e o disco já está novo.
 */
export const VERSAO_DA_ABA: string =
  typeof __VERSAO_DA_TELA__ !== 'undefined' && __VERSAO_DA_TELA__ ? __VERSAO_DA_TELA__ : '';

function tripla(txt: string): [number, number, number] | null {
  const m = /^(\d+)\.(\d+)\.(\d+)$/.exec(txt || '');
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}

/** A aba em memória é mais velha que o servidor? Só afirma com os dois lidos. */
export function abaEstaVelha(versaoDaAba: string, versaoDoServidor: string | null): boolean {
  const a = tripla(versaoDaAba);
  const s = tripla(versaoDoServidor ?? '');
  if (!a || !s) return false;
  return a[0] * 1_000_000 + a[1] * 1_000 + a[2] < s[0] * 1_000_000 + s[1] * 1_000 + s[2];
}

export type EstadoDaVersao = {
  texto: string;
  /** A tela servida é mais velha que o servidor: o build não chegou. */
  velha: boolean;
  /**
   * 0.105.100 — a tela é MAIS NOVA que o servidor: os arquivos atualizaram,
   * mas o processo antigo não reiniciou. `velha` continua true nos dois
   * sentidos de divergência (é o gatilho do aviso); quem distingue a
   * direção para o texto é este campo — o banner mostrava sempre o texto
   * de "tela velha, rode atualizar.bat" até para o processo travado.
   */
  telaNova: boolean;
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
      telaNova: false,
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
    // 0.105.97 — divergência nem sempre é tela velha: quando os arquivos
    // atualizaram e o processo antigo não reiniciou, a tela servida é
    // MAIS NOVA que o servidor (disco .95, processo .93). Chamar de
    // "velha" e mandar atualizar.bat era o conselho errado nos dois casos.
    const numeros = (txt: string) => txt.split('.').map((p) => Number.parseInt(p, 10) || 0);
    const a = numeros(tela);
    const b = numeros(servidor);
    const telaMaisNova =
      !mesmoNumero &&
      (a[0] ?? 0) * 1_000_000 + (a[1] ?? 0) * 1_000 + (a[2] ?? 0) >
        (b[0] ?? 0) * 1_000_000 + (b[1] ?? 0) * 1_000 + (b[2] ?? 0);
    return {
      texto: `v${servidor} · TELA ${mesmoNumero ? 'VELHA' : `v${tela} (${telaMaisNova ? 'nova no disco' : 'velha'})`}`,
      velha: true,
      telaNova: telaMaisNova,
      detalhe: mesmoNumero
        ? `A tela diz ser a ${tela}, mas o código compilado dela é outro: recarregue a página (F5); se voltar, rode atualizar.bat.`
        : telaMaisNova
          ? `A tela servida é a ${tela}, mais nova que o servidor (${servidor}): os arquivos já atualizaram, mas o processo antigo não reiniciou. Feche a janela do JARVIS e abra de novo.`
          : `A tela servida é a ${tela} e o servidor é ${servidor}: o ciclo automático de atualização busca a versão nova sozinho (a cada 2 min) — recarregue a página (F5).`,
    };
  }
  return {
    texto: `v${servidor}`,
    velha: false,
    telaNova: false,
    detalhe: `Servidor ${servidor} · tela ${tela || 'sem carimbo'}`,
  };
}
