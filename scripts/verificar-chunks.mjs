#!/usr/bin/env node
/** Falha se um chunk JS de produção voltar a ultrapassar o limite do Vite. */
import { readdir, stat } from 'node:fs/promises';
import { join } from 'node:path';

const diretorio = join(process.cwd(), 'dist', 'assets');
const LIMITE_BYTES = 500_000;
let nomes;
try {
  nomes = await readdir(diretorio);
} catch {
  console.error('Build não encontrado em dist/assets. Rode npm run build primeiro.');
  process.exit(1);
}

const chunks = await Promise.all(
  nomes.filter((nome) => nome.endsWith('.js')).map(async (nome) => ({
    nome,
    bytes: (await stat(join(diretorio, nome))).size,
  })),
);
if (chunks.length === 0) {
  console.error('Nenhum chunk JavaScript encontrado em dist/assets.');
  process.exit(1);
}
chunks.sort((a, b) => b.bytes - a.bytes);
const maior = chunks[0];
if (maior.bytes > LIMITE_BYTES) {
  console.error(`Chunk acima de ${LIMITE_BYTES} bytes: ${maior.nome} (${maior.bytes} bytes). Use carregamento sob demanda ou divisão de dependências.`);
  process.exit(1);
}
console.log(`Chunks verificados: ${chunks.length}; maior ${maior.nome} (${maior.bytes} bytes), abaixo do limite de ${LIMITE_BYTES}.`);
