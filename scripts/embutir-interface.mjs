#!/usr/bin/env node
/**
 * Copia a interface compilada de `dist/` para `web-dist/`.
 *
 * `dist/` está no .gitignore; `web-dist/` é versionado de propósito, para que a
 * API possa servir a interface sem Node instalado — o caminho de quem roda o
 * JARVIS de um pendrive e não quer (ou não consegue) rodar `npm install`.
 *
 * Uso:
 *   npm run build            # gera dist/ com Vite
 *   npm run build:embutido   # build + cópia para web-dist/
 */
import { cpSync, existsSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { relative, sep } from 'node:path';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = fileURLToPath(new URL('..', import.meta.url));
const ORIGEM = join(RAIZ, 'dist');
const DESTINO = join(RAIZ, 'web-dist');

if (!existsSync(join(ORIGEM, 'index.html'))) {
  console.error('dist/index.html não existe. Rode `npm run build` antes.');
  process.exit(1);
}

rmSync(DESTINO, { recursive: true, force: true });
cpSync(ORIGEM, DESTINO, { recursive: true });

function medir(pasta) {
  const arquivos = [];
  const visitar = (caminho) => {
    for (const entrada of readdirSync(caminho, { withFileTypes: true })) {
      const completo = join(caminho, entrada.name);
      if (entrada.isDirectory()) visitar(completo);
      else arquivos.push({ caminho: completo, bytes: statSync(completo).size });
    }
  };
  visitar(pasta);
  return arquivos;
}

/**
 * Carimbo da interface: `versao.json` dentro do `web-dist`.
 *
 * Existe para responder a uma pergunta que já custou três idas e voltas: “eu
 * atualizei, por que a tela continua a antiga?”. A API lê este arquivo, compara
 * com a própria versão e diz — em `/api/health`, na tela e no
 * `conferir-versao.bat`. Data de arquivo mente (cópia por pendrive, backup
 * restaurado); versão escrita dentro do build não.
 */
const pacote = JSON.parse(readFileSync(join(RAIZ, 'package.json'), 'utf-8'));
writeFileSync(
  join(DESTINO, 'versao.json'),
  JSON.stringify({ versao: pacote.version, geradoEm: new Date().toISOString() }, null, 2) + '\n',
  'utf-8',
);

/**
 * 0.99.28 — carimbo de **conteúdo**, além do de versão.
 *
 * O `versao.json` diz o número que o package.json tinha, e eu o atualizava à mão
 * enquanto rodava só `npm run build` (que escreve em `dist/`, fora do git). O
 * resultado: `web-dist` dizia 0.99.27 com o JavaScript da 0.99.22 dentro, e a
 * API respondia "tudo bem". Este arquivo resume o que existe de verdade em
 * `assets/`; a API compara com o `dist/` e acusa quando não batem.
 */
const resumoDosAssets = () => {
  const linhas = [];
  const visitar = (caminho) => {
    // A ordem precisa coincidir com `sorted(Path.rglob(...))` no backend:
    // localeCompare muda a posição de letras maiúsculas e carimba outro hash.
    const entradas = readdirSync(caminho, { withFileTypes: true }).sort((a, b) => {
      if (a.name < b.name) return -1;
      if (a.name > b.name) return 1;
      return 0;
    });
    for (const entrada of entradas) {
      const completo = join(caminho, entrada.name);
      if (entrada.isDirectory()) visitar(completo);
      else if (entrada.isFile()) {
        const resumo = createHash('sha256').update(readFileSync(completo)).digest('hex').slice(0, 16);
        linhas.push(`${relative(DESTINO, completo).split(sep).join('/')} ${resumo}`);
      }
    }
  };
  visitar(join(DESTINO, 'assets'));
  return createHash('sha256').update(linhas.join('\n')).digest('hex').slice(0, 32);
};
writeFileSync(join(DESTINO, 'assets.sha256'), resumoDosAssets() + '\n', 'utf-8');

const arquivos = medir(DESTINO);
const total = arquivos.reduce((soma, item) => soma + item.bytes, 0);
const maiores = [...arquivos].sort((a, b) => b.bytes - a.bytes).slice(0, 5);
const mb = (bytes) => `${(bytes / 1024 / 1024).toFixed(2)} MB`;

writeFileSync(
  join(DESTINO, 'LEIA-ME.txt'),
  [
    'Interface compilada, versionada de propósito.',
    '',
    'Motivo: a API Python serve esta pasta quando `dist/` não existe, então dá',
    'para usar o JARVIS sem Node e sem `npm install` — o caso de quem roda de',
    'um pendrive lento.',
    '',
    'Para regerar: npm run build:embutido',
    'Não edite estes arquivos à mão: eles vêm do `npm run build`.',
    '',
  ].join('\n'),
  'utf-8',
);

console.log(`web-dist atualizado: ${arquivos.length} arquivos, ${mb(total)}, versão ${pacote.version}.`);
for (const item of maiores) {
  console.log(`  ${mb(item.bytes).padStart(9)}  ${item.caminho.slice(DESTINO.length + 1)}`);
}
