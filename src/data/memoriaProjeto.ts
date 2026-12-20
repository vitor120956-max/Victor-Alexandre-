import type { MemoryNote } from '../types';

/** Regra estável do projeto, consultável pelo JARVIS sem substituir notas pessoais. */
export const MEMORIA_PROJETO_VOZ: MemoryNote = {
  id: 'jarvis-project-memory-voice-capture-v1',
  tag: 'Projeto · Voz',
  createdAt: '2026-12-11T00:00:00.000Z',
  content: 'REGRA DE CAPTURA DE VOZ: “Estou ouvindo” ou um build aprovado não provam que o microfone captou ou transcreveu fala; confirmar no aparelho. No Android, não iniciar nova sessão nativa antes do encerramento/liberação real da anterior — 350 ms é só heurística. Diferenciar áudio, parcial, final, espera e erro; cancelar retries quando a captura parar. Escopo da correção da tela inicial: não alterar envio de mensagem por voz, dupla confirmação ou edição de rascunho. A falha no aparelho segue não confirmada como resolvida.',
};

export function incluirMemoriaProjeto(notes: MemoryNote[]): MemoryNote[] {
  return notes.some((note) => note.id === MEMORIA_PROJETO_VOZ.id)
    ? notes
    : [MEMORIA_PROJETO_VOZ, ...notes];
}
