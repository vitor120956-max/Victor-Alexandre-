export interface WorkspaceFile {
  path: string;
  bytes: number;
  modifiedAt: string;
  downloadUrl: string;
}

export interface DocumentReadResult {
  path: string;
  format: string;
  bytes: number;
  text: string;
  downloadUrl: string;
  pages?: number;
  slides?: number;
  sheets?: number;
  paragraphs?: number;
  tables?: number;
  truncated?: boolean;
}

export interface UploadedFile {
  ok: boolean;
  path: string;
  bytes: number;
  downloadUrl: string;
}

export interface ReverseArtifact {
  path: string;
  bytes: number;
  kind: string;
  format: string;
  downloadUrl: string;
}

export interface ReverseArtifactList {
  ok: boolean;
  root: string;
  artifacts: ReverseArtifact[];
  count: number;
  limit: number;
}

export interface SchemaProperty {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  enum?: string[];
  enumLabels?: string[];
  format?: string;
  maxLength?: number;
}

export interface PythonSkill {
  id: string;
  name: string;
  description: string;
  category: string;
  runtime: 'python';
  inputSchema: {
    type: string;
    properties: Record<string, SchemaProperty>;
    required?: string[];
  };
  sideEffects: boolean;
  dryRunSupported: boolean;
  requiresConfirmation: boolean;
  /** Ações que de fato gravam; vazio = a skill inteira pede confirmação. */
  acoesQueConfirmam?: string[];
  /** Limite do servidor em segundos — é o número que a bolha do chat mostra. */
  timeoutSeconds?: number;
}

export function normalizeSkillParameters(skill: PythonSkill, parameters: Record<string, unknown>): Record<string, unknown> {
  const normalized = { ...parameters };
  for (const [name, property] of Object.entries(skill.inputSchema.properties)) {
    if (property.type !== 'integer' && property.type !== 'number') continue;
    const current = normalized[name];
    if (typeof current !== 'string') continue;
    if (!current.trim()) {
      if (property.default !== undefined) normalized[name] = property.default;
      else throw new Error(`Preencha o campo numérico “${property.title ?? name}”.`);
    } else {
      const numeric = Number(current);
      if (!Number.isFinite(numeric)) throw new Error(`Use um número válido em “${property.title ?? name}”.`);
      normalized[name] = numeric;
    }
  }
  return normalized;
}

export interface SkillExecution {
  ok: boolean;
  skill?: string;
  dryRun?: boolean;
  result?: Record<string, unknown>;
  durationMs?: number;
  executedAt?: string;
  error?: { code: string; message: string };
}

export interface LegalDocumentSource {
  id: string;
  title: string;
  shortTitle: string;
  type: string;
  number: string;
  date: string;
  ementa: string;
  situation: string;
  version: string;
  source: string;
  articleCount: number;
  upstreamPath: string;
}

export interface LegalSourcesResult {
  documents: LegalDocumentSource[];
  documentCount: number;
  articleCount: number;
  upstream: { repository: string; commit: string; url: string; description: string };
  notice: string;
}

export interface LegalArticleResult {
  documentId: string;
  documentTitle: string;
  documentShortTitle: string;
  article: string;
  articleNumber: string;
  text: string;
  snippet: string;
  source: string;
  truncated: boolean;
  notice: string;
}

export interface LegalSearchItem extends LegalArticleResult {
  score: number;
}

export interface LegalSearchResult {
  query: string;
  results: LegalSearchItem[];
  resultCount: number;
  returned: number;
  searchedDocuments: number;
  notice: string;
}

/** Uma chave, do ponto de vista da cota: o que o provedor respondeu por último. */
export interface SaudeDaChave {
  numero: number;
  estado: 'ok' | 'no_limite' | 'recusada' | 'apertando';
  codigo: number | null;
  desde: string | null;
  retry_after: number | null;
  restam_pedidos: number | null;
  limite_pedidos: number | null;
  restam_tokens: number | null;
  limite_tokens: number | null;
  aperto: 'pedidos' | 'tokens' | null;
}

/** Diário da cota: medido nas respostas do provedor, nunca adivinhado. */
export interface SaudeDasChaves {
  situacao: 'ok' | 'apertando' | 'esgotado' | 'sem_chave' | 'local';
  total: number;
  disponiveis: number;
  no_limite: number[];
  recusadas: number[];
  chaves: SaudeDaChave[];
  aviso: string | null;
  resumo: string;
  ultima_resposta: string | null;
  ultima_recusa: string | null;
  fracao_de_aviso: number;
}

export interface AIStatus {
  configured: boolean;
  provider: string;
  model: string | null;
  external: boolean;
  /** Modelo rodando nesta máquina (llama.cpp/Ollama): não sai dado para fora. */
  local?: boolean;
  /** Quantas chaves existem no .env. Com mais de uma, o JARVIS troca sozinho
   *  quando uma estoura a cota diária/minuto. */
  keys?: number;
  /** Qual chave respondeu por último (1-based), só quando há mais de uma. */
  key_in_use?: number | null;
  /** Situação da cota — é daqui que sai o aviso de “acabando” e “acabou”. */
  saude?: SaudeDasChaves;
}

export interface BackendHealth {
  ok: boolean;
  service: string;
  version: string;
  time: string;
  skills: number;
  /** Modo dono: ligado com JARVIS_HOST_CONFIAR_LOCAL=1. Nesta máquina o token não é digitado. */
  confiarLocal?: boolean;
  /** Pasta da interface servida: `dist`, `web-dist` ou `ausente`. */
  interface?: string;
  /** Versão carimbada no build da tela servida. `null` = build de antes da 0.79.1. */
  interfaceVersao?: string | null;
  /** A tela é mais velha que o servidor: atualização não chegou nesta pasta. */
  interfaceVelha?: boolean;
}

/** Um modelo de IA oferecido na tela, com o que ele custa. */
export interface ModeloIA {
  id: string;
  nome: string;
  perfil: string;
  quando: string;
  atual: boolean;
}

/** Um provedor no catálogo: se é grátis e onde pegar a chave. */
export interface ProvedorIA {
  id: string;
  nome: string;
  gratis: string;
  resumo: string;
  onde: string;
  nota: string;
  chave_dica: string;
  modelo: string;
  atual: boolean;
}

export interface ModelosIA {
  modelo: string;
  padrao: string;
  provedor: string;
  provedor_id?: string;
  provedor_nome?: string;
  gratis?: string;
  provedores?: ProvedorIA[];
  base: string;
  local: boolean;
  opcoes: ModeloIA[];
  nota: string;
}

/** Um modelo que a chave desta conta realmente enxerga. */
export interface ModeloDescoberto {
  id: string;
  gratis: boolean;
}

export interface ModelosDescobertos {
  provedor: string;
  base: string;
  modelos: ModeloDescoberto[];
  total: number;
  gratis: number;
  resumo: string;
}

export interface RemocaoSugerida {
  pacote: string;
  nota: string;
}

export interface Lembrete {
  id: string;
  titulo: string;
  quando: string;
  tipo: 'atrasado' | 'chegando';
  minutos: number;
  texto: string;
  nota: string;
}

export interface LembretesAgenda {
  ok: boolean;
  total: number;
  lembretes: Lembrete[];
  texto: string;
  antecedencia: number;
  agora: string;
}

export interface PlanoPendente {
  confirmacao: string;
  acao: string;
  arquivo: string;
  rotulo: string;
  tipo: string;
  comando: string;
  sha256: string;
  remocao?: RemocaoSugerida;
  expira_em: number;
}

export interface PlanosPendentes {
  ok: boolean;
  planos: PlanoPendente[];
  total: number;
  local: boolean;
  instalar: boolean;
  confiarLocal: boolean;
}

export interface FalhaDeVoz {
  codigo: string;
  causa: string;
  nivel: number;
  pico: number;
  medido: boolean;
}

export interface LeituraDoAparelho {
  lido: boolean;
  resumo: string;
  passos: string[];
  /** As linhas do `dumpsys audio` que a leitura usou — a prova do diagnóstico. */
  linhas: string[];
}

/**
 * 0.103.1 — o microfone falhou no aparelho: o servidor lê o áudio dele
 * (`adb shell dumpsys audio`, só leitura) e devolve o que encontrou.
 *
 * Nunca estoura: sem servidor, sem aparelho ou com erro, devolve `null` — o
 * relatório que a tela já montou continua valendo sozinho.
 */
export async function registrarFalhaDeVoz(falha: FalhaDeVoz): Promise<LeituraDoAparelho | null> {
  try {
    const resposta = await apiFetch<Partial<LeituraDoAparelho>>('/api/voz/falha', {
      method: 'POST',
      body: JSON.stringify(falha),
    });
    if (!resposta || typeof resposta.resumo !== 'string' || !resposta.lido) return null;
    const passos = Array.isArray(resposta.passos)
      ? resposta.passos.filter((passo): passo is string => typeof passo === 'string' && passo.trim().length > 0)
      : [];
    const linhas = Array.isArray(resposta.linhas)
      ? resposta.linhas.filter((linha): linha is string => typeof linha === 'string' && linha.trim().length > 0)
      : [];
    return { lido: true, resumo: resposta.resumo, passos, linhas };
  } catch {
    return null;
  }
}

/** 0.105.0 — o que o aparelho respondeu durante o teste do modo chamada. */
export interface ModoDoAparelho {
  lido: boolean;
  modo_de_chamada: boolean;
  fone_conectado: boolean;
}

/**
 * 0.105.0 — o teste do modo chamada pergunta ao servidor se o aparelho entrou
 * em modo de chamada enquanto a página tocava o bip. É a leitura que separa
 * "o som não saiu" de "o aparelho nem chegou a entrar em modo chamada".
 *
 * Nunca estoura: sem servidor, sem aparelho ou com erro, devolve `null`.
 */
export async function lerModoDeChamadaDoAparelho(): Promise<ModoDoAparelho | null> {
  try {
    const resposta = await apiFetch<Partial<ModoDoAparelho>>('/api/voz/falha', {
      method: 'POST',
      body: JSON.stringify({ causa: 'chamada-de-teste' }),
    });
    if (!resposta || resposta.lido !== true) return null;
    return {
      lido: true,
      modo_de_chamada: resposta.modo_de_chamada === true,
      fone_conectado: resposta.fone_conectado === true,
    };
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(message: string, public status: number, public code = 'API_ERROR') {
    super(message);
    this.name = 'ApiError';
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    const isForm = typeof FormData !== 'undefined' && init?.body instanceof FormData;
    response = await fetch(path, {
      ...init,
      headers: isForm ? { ...init?.headers } : { 'Content-Type': 'application/json', ...init?.headers },
    });
  } catch (erro) {
    // Abortado é diferente de API fora do ar: quem cancelou foi o usuário (ou o
    // prazo). Dizer "API offline" aqui mandaria ele reiniciar o servidor à toa.
    if (erro instanceof DOMException && erro.name === 'AbortError') {
      throw new ApiError('Pedido cancelado. Nada foi concluído — e o que já tinha rodado está no diário.', 0, 'CANCELADO');
    }
    throw new ApiError('A API Python não está acessível. Verifique se o servidor está em execução.', 0, 'API_OFFLINE');
  }
  const payload = await response.json().catch(() => null) as {
    error?: { code?: string; message?: string };
    detail?: string;
  } | null;
  if (!response.ok) {
    throw new ApiError(
      payload?.error?.message ?? payload?.detail ?? `A API respondeu com HTTP ${response.status}.`,
      response.status,
      payload?.error?.code ?? 'HTTP_ERROR',
    );
  }
  return payload as T;
}

export async function getBackendHealth(): Promise<BackendHealth> {
  return apiFetch<BackendHealth>('/api/health');
}

export async function listPythonSkills(): Promise<PythonSkill[]> {
  const response = await apiFetch<{ ok: boolean; skills: PythonSkill[] }>('/api/skills');
  return response.skills;
}

export async function listarLembretes(antecedencia = 30): Promise<LembretesAgenda> {
  return apiFetch<LembretesAgenda>(`/api/agenda/lembretes?antecedencia=${encodeURIComponent(String(antecedencia))}`);
}

export async function listarPlanosPendentes(): Promise<PlanosPendentes> {
  return apiFetch<PlanosPendentes>('/api/host/planos');
}

export async function executePythonSkill(
  skillId: string,
  parameters: Record<string, unknown>,
  options: { dryRun?: boolean; confirmed?: boolean; signal?: AbortSignal } = {},
): Promise<SkillExecution> {
  return apiFetch<SkillExecution>(`/api/skills/${encodeURIComponent(skillId)}/execute`, {
    method: 'POST',
    body: JSON.stringify({ parameters, dryRun: options.dryRun ?? false, confirmed: options.confirmed ?? false }),
    signal: options.signal,
  });
}

export async function uploadUserFile(input: {
  file: File;
  directory: string;
  overwrite: boolean;
  confirmed: boolean;
}): Promise<UploadedFile> {
  const body = new FormData();
  body.append('upload', input.file, input.file.name);
  body.append('directory', input.directory);
  body.append('overwrite', String(input.overwrite));
  body.append('confirmed', String(input.confirmed));
  return apiFetch<UploadedFile>('/api/files/upload', { method: 'POST', body });
}

export async function listReverseArtifacts(): Promise<ReverseArtifactList> {
  return apiFetch<ReverseArtifactList>('/api/reverse/files');
}

export async function uploadReverseArtifact(input: {
  file: File;
  directory: string;
  overwrite: boolean;
  confirmed: boolean;
}): Promise<UploadedFile> {
  const body = new FormData();
  body.append('upload', input.file, input.file.name);
  body.append('directory', input.directory);
  body.append('overwrite', String(input.overwrite));
  body.append('confirmed', String(input.confirmed));
  return apiFetch<UploadedFile>('/api/reverse/upload', { method: 'POST', body });
}

export async function getAIStatus(): Promise<AIStatus> {
  return apiFetch<AIStatus>('/api/ai/status');
}

/** Catálogo de modelos: qual está em uso e o que cada opção custa. */
export async function getModelosIA(): Promise<ModelosIA> {
  const resposta = await apiFetch<{ ok: boolean; result: ModelosIA }>('/api/ai/modelos');
  return resposta.result;
}

/** Troca o modelo no `.env` e recarrega o provedor na hora. */
export async function salvarModeloIA(modelo: string): Promise<ModelosIA> {
  const resposta = await apiFetch<{ ok: boolean; estado: ModelosIA }>('/api/ai/modelo', {
    method: 'POST',
    body: JSON.stringify({ modelo }),
  });
  return resposta.estado;
}

/** Um conector: o que ele alcança, em que nível, e o que falta para funcionar. */
export interface Conector {
  id: string;
  nome: string;
  nivel: string;
  pronto: boolean;
  gratis: string;
  precisa: string;
  como: string;
  onde?: string;
  servidor?: string;
  usuario?: string;
  pasta?: string;
  conversas_exportadas?: number;
}

export interface ConectoresIA {
  conectores: Conector[];
  prontos: number;
  total: number;
  email_configurado: boolean;
  resumo: string;
  nota: string;
  podeEditar?: boolean;
}

export async function getConectores(): Promise<ConectoresIA> {
  const resposta = await apiFetch<{ ok: boolean; result: ConectoresIA; podeEditar: boolean }>('/api/conectores');
  return { ...resposta.result, podeEditar: resposta.podeEditar };
}

export interface ResultadoConector extends ConectoresIA {
  salvo?: boolean;
  apagado?: boolean;
}

/** Liga a caixa de e-mail por IMAP (somente leitura). A senha não volta. */
export async function salvarEmailConector(usuario: string, senha: string, servidor = ''): Promise<ResultadoConector> {
  const resposta = await apiFetch<{ ok: boolean; result: ResultadoConector }>('/api/conectores/email', {
    method: 'POST',
    body: JSON.stringify({ usuario, senha, servidor }),
  });
  return resposta.result;
}

export async function esquecerEmailConector(): Promise<ResultadoConector> {
  const resposta = await apiFetch<{ ok: boolean; result: ResultadoConector }>('/api/conectores/email', { method: 'DELETE' });
  return resposta.result;
}

export interface ProvaConector {
  ok: boolean;
  resumo: string;
}

export async function testarEmailConector(): Promise<ProvaConector> {
  const resposta = await apiFetch<{ ok: boolean; result: ProvaConector }>('/api/conectores/email/testar', { method: 'POST' });
  return resposta.result;
}

/** Um conector por token pessoal (Notion, Linear, Dropbox, Vercel, Supabase). */
export interface ConectorToken {
  id: string;
  nome: string;
  onde: string;
  leitura: string;
  extra: string;
  pronto: boolean;
  mascara: string;
  precisa_endereco: boolean;
  endereco?: string;
}

export interface ConectoresToken {
  tokens: ConectorToken[];
  prontos: number;
  total: number;
  resumo: string;
  nota: string;
  podeEditar?: boolean;
}

export async function getConectoresToken(): Promise<ConectoresToken> {
  const resposta = await apiFetch<{ ok: boolean; result: ConectoresToken; podeEditar: boolean }>('/api/conectores/tokens');
  return { ...resposta.result, podeEditar: resposta.podeEditar };
}

export async function salvarConectorToken(id: string, token: string, endereco = ''): Promise<ConectoresToken> {
  const resposta = await apiFetch<{ ok: boolean; result: ConectoresToken }>(`/api/conectores/tokens/${encodeURIComponent(id)}`, {
    method: 'POST',
    body: JSON.stringify({ token, endereco }),
  });
  return resposta.result;
}

export async function esquecerConectorToken(id: string): Promise<ConectoresToken> {
  const resposta = await apiFetch<{ ok: boolean; result: ConectoresToken }>(`/api/conectores/tokens/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
  return resposta.result;
}

export async function testarConectorToken(id: string): Promise<{ ok: boolean; resumo: string; perfil?: string }> {
  const resposta = await apiFetch<{ ok: boolean; result: { ok: boolean; resumo: string; perfil?: string } }>(
    `/api/conectores/tokens/${encodeURIComponent(id)}/testar`,
    { method: 'POST' },
  );
  return resposta.result;
}

export interface GoogleDriveAccount {
  id: string;
  rotulo: string;
  email_mascarado: string;
  escopos: string[];
}

export interface GoogleDriveVaultState {
  existe: boolean;
  desbloqueado: boolean;
  contas: GoogleDriveAccount[];
  limite: number;
}

export interface GoogleDriveState {
  ok: boolean;
  oauth_configurado: boolean;
  escopo_inicial: string;
  cofre: GoogleDriveVaultState;
}

export interface GoogleDriveInventory {
  ok: boolean;
  conta_id: string;
  inventario: { quantidade: number; truncado: boolean; busca_incompleta: boolean; somente_metadados: boolean };
  organizacao: {
    por_data: 'createdTime';
    destinos: Record<string, number>;
    itens: Array<{ id: string; nome: string; destino_sugerido: string; categoria: string; periodo: string; tamanho: number | null; pais_atuais: string[] }>;
  };
  pastas: Array<{ id: string; nome: string; pais: string[] }>;
  duplicados: {
    criterio: string;
    quantidade_grupos: number;
    quantidade_itens: number;
    grupos: Array<{ checksum_md5: string; tamanho: number; mime_type: string; quantidade: number; arquivos: Array<{ id: string; nome: string; tamanho: number }> }>;
    grupos_truncados: boolean;
    ignorados: Record<string, number>;
  };
  executado: false;
}

export async function inventariarGoogleDrive(contaId: string, maxArquivos = 20_000): Promise<GoogleDriveInventory> {
  const query = new URLSearchParams({ max_arquivos: String(maxArquivos) });
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/inventory?${query}`);
}

export interface GoogleDriveFinanceEntry {
  id: string;
  tipo: 'receita' | 'despesa';
  valor_centavos: number;
  descricao: string;
  categoria: string;
  conta: string;
  data: string;
  criado_em: string;
}

export interface GoogleDriveFinanceLedger {
  schema: 1;
  saldo_inicial_centavos: number;
  data_saldo_inicial: string;
  saldo_inicial_em: string;
  lancamentos: GoogleDriveFinanceEntry[];
}

export interface GoogleDriveFinanceFolder {
  id: string;
  nome: string;
  criada: boolean;
}

export async function criarPastaFinanceiraGoogleDrive(contaId: string): Promise<{ pasta: GoogleDriveFinanceFolder; aviso: string }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/finance/folder`, { method: 'POST' });
}

export async function lerLivroFinanceiroGoogleDrive(contaId: string, pastaId: string): Promise<{ livro: GoogleDriveFinanceLedger | null; md5: string; modificado_em: string; cifrado: false }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/finance/${encodeURIComponent(pastaId)}`);
}

export async function salvarLivroFinanceiroGoogleDrive(
  contaId: string,
  pastaId: string,
  livro: GoogleDriveFinanceLedger,
  md5Esperado: string,
): Promise<{ md5: string; modificado_em: string; aviso: string }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/finance/${encodeURIComponent(pastaId)}`, {
    method: 'PUT',
    body: JSON.stringify({ livro, md5_esperado: md5Esperado }),
  });
}

export interface GoogleDriveGlobalInventory {
  ok: boolean;
  somente_metadados: true;
  executado: false;
  contas: Array<{ conta_id: string; rotulo: string; email_mascarado: string; quantidade: number; truncado: boolean; busca_incompleta: boolean }>;
  inventario: { quantidade: number; truncado: boolean; busca_incompleta: boolean };
  organizacao: { por_data: 'createdTime'; destinos: Record<string, number>; quantidade: number; ignorados: Record<string, number> };
  duplicados: {
    criterio: string;
    quantidade_grupos: number;
    quantidade_itens: number;
    grupos: Array<{ checksum_md5: string; tamanho: number; mime_type: string; quantidade: number; arquivos: Array<{ id: string; nome: string; tamanho: number; conta_id?: string; conta_rotulo?: string; email_mascarado?: string }> }>;
    grupos_truncados: boolean;
    ignorados: Record<string, number>;
    aviso: string;
  };
  aviso: string;
}

export async function inventariarContasGoogleDrive(contaIds: string[]): Promise<GoogleDriveGlobalInventory> {
  return apiFetch('/api/drive/accounts/inventory-all', {
    method: 'POST',
    body: JSON.stringify({ conta_ids: contaIds }),
  });
}

export async function criarPastaSincronizacaoGoogleDrive(contaId: string): Promise<{ ok: boolean; pasta: { id: string; nome: string; criada: boolean }; aviso: string }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/sync-folder`, { method: 'POST' });
}

export async function baixarBackupGoogleDriveVault(): Promise<Uint8Array> {
  const resposta = await fetch('/api/drive/vault/backup', { cache: 'no-store' });
  if (!resposta.ok) throw new Error(`Não consegui abrir o backup cifrado local (${resposta.status}).`);
  return new Uint8Array(await resposta.arrayBuffer());
}

export async function restaurarBackupGoogleDriveVault(bytes: Uint8Array, senha: string): Promise<GoogleDriveState> {
  const form = new FormData();
  form.append('arquivo', new Blob([bytes as BlobPart], { type: 'application/octet-stream' }), 'jarvis-drive-vault.enc');
  form.append('senha', senha);
  form.append('confirmacao', 'RESTAURAR');
  const resposta = await apiFetch<{ ok: boolean; cofre: GoogleDriveState['cofre'] }>('/api/drive/vault/restore', { method: 'POST', body: form });
  return { ok: resposta.ok, oauth_configurado: true, escopo_inicial: 'leitura de conteúdo e gestão de arquivos', cofre: resposta.cofre };
}

export async function baixarSincronizacaoGoogleDrive(contaId: string, pastaId: string, artefato: 'cofre' | 'dados'): Promise<Uint8Array | null> {
  const query = new URLSearchParams({ pasta_id: pastaId });
  const resposta = await fetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/sync/${artefato}?${query}`, { cache: 'no-store' });
  if (resposta.status === 404) return null;
  if (!resposta.ok) {
    let mensagem = `Erro HTTP ${resposta.status}`;
    try { const corpo = await resposta.json(); mensagem = corpo?.error?.message || corpo?.detail || mensagem; } catch { /* resposta não JSON */ }
    throw new Error(mensagem);
  }
  return new Uint8Array(await resposta.arrayBuffer());
}

export async function enviarSincronizacaoGoogleDrive(contaId: string, pastaId: string, artefato: 'cofre' | 'dados', conteudo: Uint8Array): Promise<{ ok: boolean; atualizado_em: string; cifrado: boolean }> {
  const query = new URLSearchParams({ pasta_id: pastaId });
  const resposta = await fetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/sync/${artefato}?${query}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/octet-stream' },
    body: new Blob([conteudo as BlobPart], { type: 'application/octet-stream' }),
  });
  if (!resposta.ok) {
    let mensagem = `Erro HTTP ${resposta.status}`;
    try { const corpo = await resposta.json(); mensagem = corpo?.error?.message || corpo?.detail || mensagem; } catch { /* resposta não JSON */ }
    throw new Error(mensagem);
  }
  return resposta.json();
}

export async function prepararAcaoGoogleDrive(
  contaId: string,
  acao: 'mover' | 'lixeira',
  arquivoId: string,
  pastaDestinoId = '',
): Promise<{ proposta: { ticket: string; acao: 'mover' | 'lixeira'; arquivo_id: string; nome: string; pasta_destino_id: string; pasta_destino_nome: string; expira_segundos: number }; executado: false }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/actions/prepare`, {
    method: 'POST',
    body: JSON.stringify({ acao, arquivo_id: arquivoId, pasta_destino_id: pastaDestinoId }),
  });
}

export async function prepararCopiaGoogleDrive(
  contaOrigemId: string,
  contaDestinoId: string,
  arquivoId: string,
  pastaDestinoId: string,
): Promise<{ proposta: { ticket: string; acao: 'copiar_entre_contas'; arquivo_id: string; nome: string; conta_destino_id: string; pasta_destino_id: string; pasta_destino_nome: string; md5_checksum: string; tamanho: number | null; mime_type: string; expira_segundos: number }; server_side_copy: true; executado: false; aviso: string }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaOrigemId)}/copy/prepare`, {
    method: 'POST',
    body: JSON.stringify({ conta_destino_id: contaDestinoId, arquivo_id: arquivoId, pasta_destino_id: pastaDestinoId }),
  });
}

export async function confirmarAcaoGoogleDrive(ticket: string, acao: 'mover' | 'lixeira' | 'copiar'): Promise<{ resultado: Record<string, unknown>; aviso: string }> {
  const confirmacao = acao === 'mover' ? 'MOVER' : acao === 'copiar' ? 'COPIAR_PARA_OUTRA_CONTA' : 'ENVIAR_A_LIXEIRA';
  return apiFetch('/api/drive/accounts/actions/confirm', {
    method: 'POST',
    body: JSON.stringify({ ticket, confirmacao }),
  });
}

export interface GoogleDriveTrashBatchProposal {
  ticket: string;
  conta_id: string;
  acao: 'lixeira_lote';
  arquivos: Array<{ id: string; nome: string }>;
  expira_segundos: number;
}

export async function prepararLixeiraLoteGoogleDrive(contaId: string, arquivoIds: string[]): Promise<{ proposta: GoogleDriveTrashBatchProposal; executado: false }> {
  return apiFetch(`/api/drive/accounts/${encodeURIComponent(contaId)}/actions/trash-batch/prepare`, {
    method: 'POST',
    body: JSON.stringify({ arquivo_ids: arquivoIds }),
  });
}

export async function confirmarLixeiraLoteGoogleDrive(ticket: string): Promise<{
  ok: boolean;
  executado: true;
  confirmados: Array<{ id: string; nome: string }>;
  falhas: Array<{ id: string; nome: string; erro: string }>;
  aviso: string;
}> {
  return apiFetch('/api/drive/accounts/actions/trash-batch/confirm', {
    method: 'POST',
    body: JSON.stringify({ ticket, confirmacao: 'ENVIAR_A_LIXEIRA' }),
  });
}

export async function getGoogleDriveState(): Promise<GoogleDriveState> {
  return apiFetch('/api/drive/state');
}

export async function criarGoogleDriveVault(senha: string): Promise<GoogleDriveState> {
  await apiFetch('/api/drive/vault/create', { method: 'POST', body: JSON.stringify({ senha }) });
  return getGoogleDriveState();
}

export async function desbloquearGoogleDriveVault(senha: string): Promise<GoogleDriveState> {
  await apiFetch('/api/drive/vault/unlock', { method: 'POST', body: JSON.stringify({ senha }) });
  return getGoogleDriveState();
}

export async function bloquearGoogleDriveVault(): Promise<GoogleDriveState> {
  await apiFetch('/api/drive/vault/lock', { method: 'POST' });
  return getGoogleDriveState();
}

export async function iniciarGoogleDriveOAuth(rotulo: string): Promise<{ url: string; rotulo: string }> {
  return apiFetch('/api/drive/oauth/start', { method: 'POST', body: JSON.stringify({ rotulo }) });
}

export async function importarClienteOAuthGoogleDrive(arquivo: File): Promise<{ ok: true; oauth_configurado: true; salvo_localmente: true }> {
  const dados = new FormData();
  dados.append('arquivo', arquivo, arquivo.name);
  return apiFetch('/api/drive/oauth/configure', { method: 'POST', body: dados });
}

export async function removerGoogleDriveAccount(contaId: string): Promise<GoogleDriveState> {
  await apiFetch('/api/drive/accounts/remove', {
    method: 'POST',
    body: JSON.stringify({ conta_id: contaId, confirmacao: 'REMOVER' }),
  });
  return getGoogleDriveState();
}

export interface GitHubVaultState {
  existe: boolean;
  desbloqueado: boolean;
  app_id: string;
  criptografado: boolean;
}

export interface GitHubState {
  ok: boolean;
  cofre: GitHubVaultState;
  repo_android_inicial: string;
}

export interface GitHubInstallation {
  id: number;
  conta: string;
  tipo_conta: string;
  repositorios: string;
  secrets: string;
  contents: string;
  pull_requests: string;
  workflows: string;
}

export interface GitHubRepository {
  repositorio: string;
  privado: boolean;
  branch_padrao: string;
}

export interface GitHubSecretEntry {
  nome: string;
  atualizado_em: string;
}

export interface GitHubBranch {
  nome: string;
  sha: string;
}

export interface GitHubRepositoryFile {
  caminho: string;
  tamanho: number;
  editavel: boolean;
}

export interface GitHubReadFile extends GitHubRepositoryFile {
  conteudo: string;
  sha: string;
}

export interface GitHubPrFileInput {
  caminho: string;
  conteudo: string;
  sha_esperado?: string;
}

export interface GitHubPrPreparation {
  operacao_id: string;
  repo: string;
  branch_base: string;
  branch_nova: string;
  titulo: string;
  arquivos: Array<{ caminho: string; acao: 'criar' | 'atualizar'; tamanho: number }>;
  expira_em_segundos: number;
  confirmacao_necessaria: boolean;
  rascunho: boolean;
}

export interface GitHubPullRequestResult {
  numero: number;
  url: string;
  branch: string;
  rascunho: boolean;
  arquivos: Array<{ caminho: string; acao: 'criar' | 'atualizar'; tamanho: number }>;
}

export async function getGitHubState(): Promise<GitHubState> {
  return apiFetch<GitHubState>('/api/github/state');
}

export async function criarGitHubVault(senha: string, appId: string, privateKeyPem: string): Promise<GitHubState> {
  const resposta = await apiFetch<{ ok: boolean; cofre: GitHubVaultState }>('/api/github/vault/create', {
    method: 'POST',
    body: JSON.stringify({ senha, app_id: appId, private_key_pem: privateKeyPem }),
  });
  return { ok: resposta.ok, cofre: resposta.cofre, repo_android_inicial: 'vitor120956-max/Victor-Alexandre-' };
}

export async function desbloquearGitHubVault(senha: string): Promise<GitHubState> {
  const resposta = await apiFetch<{ ok: boolean; cofre: GitHubVaultState }>('/api/github/vault/unlock', {
    method: 'POST', body: JSON.stringify({ senha }),
  });
  return { ok: resposta.ok, cofre: resposta.cofre, repo_android_inicial: 'vitor120956-max/Victor-Alexandre-' };
}

export async function bloquearGitHubVault(): Promise<GitHubState> {
  const resposta = await apiFetch<{ ok: boolean; cofre: GitHubVaultState }>('/api/github/vault/lock', { method: 'POST' });
  return { ok: resposta.ok, cofre: resposta.cofre, repo_android_inicial: 'vitor120956-max/Victor-Alexandre-' };
}

export async function testarGitHubApp(): Promise<{ app: { app_id: string; nome: string; slug: string; dono: string; permissao_secrets: string; permissao_conteudo: string; permissao_pull_requests: string; permissao_workflows: string }; instalacoes: GitHubInstallation[] }> {
  return apiFetch('/api/github/app/test', { method: 'POST' });
}

export async function listarGitHubInstallations(): Promise<GitHubInstallation[]> {
  const resposta = await apiFetch<{ ok: boolean; instalacoes: GitHubInstallation[] }>('/api/github/installations');
  return resposta.instalacoes;
}

export async function listarGitHubRepositories(installationId: number): Promise<GitHubRepository[]> {
  const resposta = await apiFetch<{ ok: boolean; repositorios: GitHubRepository[] }>(
    `/api/github/repositories?installation_id=${encodeURIComponent(installationId)}`,
  );
  return resposta.repositorios;
}

export async function listarGitHubBranches(installationId: number, repo: string): Promise<GitHubBranch[]> {
  const query = new URLSearchParams({ installation_id: String(installationId), repo });
  const resposta = await apiFetch<{ ok: boolean; branches: GitHubBranch[] }>(`/api/github/branches?${query}`);
  return resposta.branches;
}

export async function listarArquivosGitHub(installationId: number, repo: string, branch: string): Promise<GitHubRepositoryFile[]> {
  const query = new URLSearchParams({ installation_id: String(installationId), repo, branch });
  const resposta = await apiFetch<{ ok: boolean; arquivos: GitHubRepositoryFile[] }>(`/api/github/files?${query}`);
  return resposta.arquivos;
}

export async function lerArquivoGitHub(installationId: number, repo: string, branch: string, caminho: string): Promise<GitHubReadFile> {
  const query = new URLSearchParams({ installation_id: String(installationId), repo, branch, caminho });
  const resposta = await apiFetch<{ ok: boolean; arquivo: GitHubReadFile }>(`/api/github/file?${query}`);
  return resposta.arquivo;
}

export async function listarGitHubSecrets(installationId: number, repo: string): Promise<GitHubSecretEntry[]> {
  const query = new URLSearchParams({ installation_id: String(installationId), repo });
  const resposta = await apiFetch<{ ok: boolean; repo: string; secrets: GitHubSecretEntry[] }>(`/api/github/secrets?${query}`);
  return resposta.secrets;
}

export interface GitHubSecretOperation {
  operacao_id: string;
  acao: 'definir' | 'apagar';
  repo: string;
  nome: string;
  expira_em_segundos: number;
  confirmacao_necessaria: boolean;
}

export async function prepararGitHubSecret(installationId: number, repo: string, nome: string, valor: string): Promise<GitHubSecretOperation> {
  return apiFetch('/api/github/secrets/prepare', {
    method: 'POST', body: JSON.stringify({ installation_id: installationId, repo, nome, valor }),
  });
}

export async function prepararApagarGitHubSecret(installationId: number, repo: string, nome: string): Promise<GitHubSecretOperation> {
  return apiFetch('/api/github/secrets/delete/prepare', {
    method: 'POST', body: JSON.stringify({ installation_id: installationId, repo, nome }),
  });
}

export async function confirmarGitHubSecret(operacaoId: string): Promise<{ resultado: Record<string, unknown>; confirmada: boolean }> {
  return apiFetch('/api/github/secrets/confirm', {
    method: 'POST', body: JSON.stringify({ operacao_id: operacaoId, confirmacao: 'CONFIRMAR' }),
  });
}

export async function cancelarGitHubSecret(operacaoId: string): Promise<void> {
  await apiFetch('/api/github/secrets/cancel', {
    method: 'POST', body: JSON.stringify({ operacao_id: operacaoId }),
  });
}

export async function prepararGitHubPullRequest(input: {
  installationId: number;
  repo: string;
  branchBase: string;
  titulo: string;
  corpo: string;
  arquivos: GitHubPrFileInput[];
}): Promise<GitHubPrPreparation> {
  return apiFetch('/api/github/pulls/prepare', {
    method: 'POST',
    body: JSON.stringify({
      installation_id: input.installationId,
      repo: input.repo,
      branch_base: input.branchBase,
      titulo: input.titulo,
      corpo: input.corpo,
      arquivos: input.arquivos,
    }),
  });
}

export async function confirmarGitHubPullRequest(operacaoId: string): Promise<GitHubPullRequestResult> {
  const resposta = await apiFetch<{ ok: boolean; pull_request: GitHubPullRequestResult; confirmada: boolean }>(
    '/api/github/pulls/confirm',
    { method: 'POST', body: JSON.stringify({ operacao_id: operacaoId, confirmacao: 'CONFIRMAR' }) },
  );
  return resposta.pull_request;
}

export async function cancelarGitHubPullRequest(operacaoId: string): Promise<void> {
  await apiFetch('/api/github/pulls/cancel', {
    method: 'POST', body: JSON.stringify({ operacao_id: operacaoId }),
  });
}

function erroApiDoDownload(payload: unknown, status: number): ApiError {
  const detalhe = payload as { error?: { code?: string; message?: string }; detail?: string } | null;
  return new ApiError(detalhe?.error?.message ?? detalhe?.detail ?? `A API respondeu com HTTP ${status}.`, status, detalhe?.error?.code ?? 'HTTP_ERROR');
}

export async function baixarBackupGitHub(): Promise<void> {
  let resposta: Response;
  try {
    resposta = await fetch('/api/github/backup', { cache: 'no-store' });
  } catch {
    throw new ApiError('A API Python não está acessível. Verifique se o servidor está em execução.', 0, 'API_OFFLINE');
  }
  if (!resposta.ok) throw erroApiDoDownload(await resposta.json().catch(() => null), resposta.status);
  const url = URL.createObjectURL(await resposta.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = 'jarvis-github-vault.enc';
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
}

export async function restaurarBackupGitHub(arquivo: File, senha: string): Promise<GitHubState> {
  const formulario = new FormData();
  formulario.append('arquivo', arquivo);
  formulario.append('senha', senha);
  formulario.append('confirmacao', 'RESTAURAR');
  const resposta = await apiFetch<{ ok: boolean; cofre: GitHubVaultState }>('/api/github/backup/restore', {
    method: 'POST', body: formulario,
  });
  return { ok: resposta.ok, cofre: resposta.cofre, repo_android_inicial: 'vitor120956-max/Victor-Alexandre-' };
}

/** Troca de provedor (Groq, Google, OpenRouter…). Grava o `.env` e recarrega. */
export async function trocarProvedorIA(provedor: string, modelo?: string): Promise<ModelosIA> {
  const resposta = await apiFetch<{ ok: boolean; estado: ModelosIA }>('/api/ai/provedor', {
    method: 'POST',
    body: JSON.stringify(modelo ? { provedor, modelo } : { provedor }),
  });
  return resposta.estado;
}

/** Pergunta ao provedor quais modelos esta chave vê — a lista real, não o atalho. */
export async function listarModelosDisponiveis(): Promise<ModelosDescobertos> {
  const resposta = await apiFetch<{ ok: boolean; result: ModelosDescobertos }>('/api/ai/modelos-disponiveis');
  return resposta.result;
}

/** Estado das chaves de IA — o que a tela mostra. Nunca traz a chave inteira. */
export interface ChavesIA {
  ok: boolean;
  quantidade: number;
  mascaradas: string[];
  provedor: string;
  /** Id do provedor (`groq`, `google`…), quando o endereço é reconhecido. */
  provedor_id?: string;
  gratis?: string;
  onde?: string;
  base: string;
  modelo: string;
  local: boolean;
  arquivo: string;
  maximo: number;
  /** Só a própria máquina grava; celular na rede local apenas lê. */
  podeEditar: boolean;
}

export interface ChaveTeste {
  indice: number;
  ok: boolean;
  codigo: number;
  motivo: string;
  /** O que o provedor escreveu, traduzido: “tente em 12m34s — limite 100000, usado 100000”. */
  detalhe?: string;
  /** Modelo usado nesta tentativa. */
  modelo?: string;
  /** A primeira tentativa falhou, mas a chave respondeu em outro modelo. */
  chave_valida?: boolean;
  /** Qual modelo respondeu, quando a chave está boa e o modelo atual não. */
  modelo_que_respondeu?: string;
}

export interface ChaveTesteResultado {
  ok: boolean;
  resultados: ChaveTeste[];
  boas: number;
  total: number;
  resumo: string;
  /** Modelo configurado no `.env` no momento do teste. */
  modelo?: string;
  /** Modelo que respondeu quando o atual não respondeu: a troca de um clique. */
  modelo_sugerido?: string | null;
}

/**
 * Máscara da chave, igual à do servidor (`gsk_a…BkXV`). Existe aqui só para a
 * tela nunca precisar do valor inteiro depois de salvar — e para o teste provar
 * que o que circula no navegador não serve para autenticar nada.
 */
export function __mascararParaTeste(chave: string): string {
  const limpa = chave.trim();
  if (limpa.length <= 10) return `${limpa.slice(0, 2)}…${limpa.slice(-2)}`;
  return `${limpa.slice(0, 5)}…${limpa.slice(-4)} (${limpa.length} caracteres)`;
}

export async function getChavesIA(): Promise<ChavesIA> {
  return apiFetch<ChavesIA>('/api/ai/chaves');
}

export async function salvarChavesIA(texto: string, acrescentar = false): Promise<ChavesIA> {
  const resposta = await apiFetch<{ ok: boolean; result: Omit<ChavesIA, 'ok'>; status: AIStatus }>('/api/ai/chaves', {
    method: 'POST',
    body: JSON.stringify({ texto, acrescentar }),
  });
  return { ...resposta.result, ok: resposta.ok };
}

export async function apagarChavesIA(): Promise<ChavesIA> {
  const resposta = await apiFetch<{ ok: boolean; result: Omit<ChavesIA, 'ok'> }>('/api/ai/chaves', { method: 'DELETE' });
  return { ...resposta.result, ok: resposta.ok };
}

export async function testarChavesIA(indice?: number): Promise<ChaveTesteResultado> {
  const resposta = await apiFetch<{ ok: boolean; result: ChaveTesteResultado }>('/api/ai/chaves/testar', {
    method: 'POST',
    body: JSON.stringify(indice ? { indice } : {}),
  });
  return resposta.result;
}

export interface PesquisaFonte {
  titulo: string;
  url: string;
  lida: boolean;
  /** De qual plataforma veio: `duckduckgo`, `wikipedia` ou `youtube`. */
  fonte?: string;
  /** `web`, `enciclopedia` ou `video`. */
  tipo?: string;
}

export interface PesquisaResposta {
  ok: boolean;
  pergunta: string;
  modo: 'ia' | 'sem-ia';
  resposta: string | null;
  fontes: PesquisaFonte[];
  trecho: string;
  avisos: string[];
  limites: string[];
}

export async function requestPesquisa(
  pergunta: string,
  autorizacao = '',
  fonte?: string,
): Promise<{ ok: boolean; result: PesquisaResposta }> {
  return apiFetch('/api/pesquisa/responder', {
    method: 'POST',
    body: JSON.stringify(fonte ? { pergunta, autorizacao, fonte } : { pergunta, autorizacao }),
  });
}

export interface AgenteSkill {
  id: string;
  nome: string;
  categoria: string;
  descricao: string;
  local?: boolean;
}

export interface AgenteResultado {
  ok: boolean;
  pedido: string;
  acao: 'executado' | 'faltando' | 'criado' | 'sugerir' | 'web' | 'nada' | 'confirmar' | 'biblioteca' | 'guardado';
  skill: AgenteSkill | null;
  confianca: number;
  parametros: Record<string, unknown>;
  faltando: string[];
  resposta: string;
  alternativas: Array<{ id: string; nome: string; confianca: number }>;
  fontes: PesquisaFonte[];
  avisos: string[];
  limites: string[];
}

export interface AgenteReceitas {
  locais: Array<{ id: string; nome: string; descricao: string; receita: string; campo: string; criado_em: string }>;
  receitas: Array<{ id: string; nome: string; descricao: string; exemplo: string; campo: string }>;
}

export type PrevisaoTempo = {
  ok: boolean;
  texto: string;
  fonte: string;
  result: {
    cidade: { nome: string; estado: string; pais: string };
    agora: { temperatura: number | null; sensacao: number | null; codigo: number | null };
    hoje: { maxima: number | null; minima: number | null; chuva_probabilidade: number | null };
    lido_em: string;
  };
};

/**
 * A previsão do tempo de verdade — sem modelo, sem chave (0.91.36).
 *
 * “vai chover hoje?” ia para o modelo, que não vê o tempo e podia inventar uma
 * temperatura plausível. Aqui a resposta vem do serviço de previsão e diz isso.
 */
export async function requestTempo(cidade: string, quando: 'hoje' | 'amanha' = 'hoje'): Promise<PrevisaoTempo> {
  const params = new URLSearchParams({ quando });
  if (cidade.trim()) params.set('cidade', cidade.trim());
  return apiFetch<PrevisaoTempo>(`/api/tempo?${params.toString()}`);
}

export type CalendarioResposta = {
  ok: boolean;
  texto: string;
  fonte: string;
  result: {
    feriados: Array<{ data: string; data_br: string; dia_semana: string; nome: string; tipo: string }>;
    hoje: { data_br: string; dia_semana: string; dias_ate_sabado: number; fim_de_semana: string };
  };
};

/**
 * Feriados e o dia de hoje — conta de calendário do servidor (0.91.37).
 *
 * `nome` filtra pelo feriado (“Natal”, “Carnaval”); `ano` lista um ano inteiro.
 * Nada aqui sai para a internet: é o calendário do PC, e o texto diz isso.
 */
export async function requestCalendario(opcoes: { nome?: string; ano?: number; limite?: number } = {}): Promise<CalendarioResposta> {
  const params = new URLSearchParams({ tipo: 'feriados' });
  if (opcoes.nome) params.set('nome', opcoes.nome);
  if (opcoes.ano) params.set('ano', String(opcoes.ano));
  params.set('limite', String(opcoes.limite ?? (opcoes.ano ? 20 : 4)));
  return apiFetch<CalendarioResposta>(`/api/calendario?${params.toString()}`);
}

export type JogoAchado = {
  severidade: string;
  titulo: string;
  o_que_e?: string;
  por_que_importa?: string;
  como_melhorar?: string;
  onde?: string;
};

/** O OBB do jogo — o arquivo onde mora quase todo o peso (0.91.45). */
export type JogoObb = {
  arquivo: string;
  bytes: number;
  /** `ZIP`, ou `opaco (não abre como ZIP)` quando está cifrado/empacotado. */
  formato: string;
  zip: boolean;
  /** `main` ou `patch`, lidos do nome; vazio quando o nome está fora do padrão. */
  tipo: string;
  versaoCodigo: number | null;
  pacote: string;
  entradas: number;
  tamanhoDescompactado: number;
  comprimido: number;
  areas: Record<string, number>;
  maiores: Array<{ nome: string; mb: number }>;
  entropia: number;
  entradasCifradas: number;
  achados: JogoAchado[];
  limitacoes: string[];
  /** O OBB conferido contra o APK da mesma pasta (pacote e versionCode). */
  conferencia: {
    pacote: 'igual' | 'diferente' | 'desconhecido';
    versaoCodigo: 'igual' | 'diferente' | 'desconhecido';
    pacoteDoApk: string;
    versaoDoApk: number | null;
  };
};

export type JogoRelatorio = {
  arquivo: string;
  parte?: string;
  pasta?: string;
  bytes: number;
  pacote: string;
  versao: string;
  versaoCodigo?: number | null;
  minSdk: string;
  targetSdk: string;
  motor: string;
  editor: string;
  versaoDoMotor: string;
  abis: string[];
  dexes: number;
  /** Nomes crus do manifesto (ex.: `android.permission.CAMERA`). */
  permissoes: string[];
  assinatura: { v1: boolean; v2v3: boolean; manifestoMf: boolean };
  entradas: number;
  tamanhoDescompactado: number;
  /** Nome da área → bytes. Ex.: `{ lib: 3145728, assets: 4194304 }`. */
  areas: Record<string, number>;
  /** Os dez maiores arquivos, já com MB calculado pelo servidor. */
  maiores: Array<{ nome: string; mb: number }>;
  achados: JogoAchado[];
  /** Os OBBs da pasta do APK, já conferidos contra ele (0.91.45). */
  obbs?: JogoObb[];
  /** `true` quando só o OBB existe na pasta — o APK ainda não foi enviado. */
  somenteObb?: boolean;
  /** O veredito do iPhone para **este** pacote (0.92.1). */
  iphone?: JogoIphone;
  texto?: string;
};

/**
 * “Dá para levar este pacote ao iPhone de graça?” — decidido pelo servidor a
 * partir do pacote e do motor. Nunca promete `.ipa` grátis: o caminho gratuito
 * é WebGL no Safari, com ícone na tela de início.
 */
export type JogoIphone = {
  e_jogo: boolean;
  possivel: boolean;
  gratis: boolean;
  tipo: 'jogo-android' | 'app-android' | 'app-hibrido' | 'dados' | 'desconhecido';
  veredito: string;
  porque: string;
  passos: string[];
  custo: string;
  limite: string;
  fonte: string;
};

export type JogoParte = {
  nome: string;
  pasta: string;
  bytes: number;
  apks: string[];
  /** OBBs guardados com o APK (main e patch). */
  obbs: string[];
  analisado: boolean;
};

export type JogoLista = {
  pasta: string;
  quantidade: number;
  /** Uma pasta por APK (0.91.41): dois testes não se misturam. */
  partes: JogoParte[];
  jogos: Array<{ nome: string; bytes: number; parte?: string; pasta?: string; analisado?: boolean }>;
};

/**
 * O APK que o dono arrastou no `analisar-jogo.bat`, já copiado para a pasta de
 * jogos do JARVIS (0.91.38). Nada é descompactado: o servidor lê por dentro do
 * ZIP sem escrever nada no disco.
 */
export async function requestJogos(): Promise<JogoLista> {
  const resposta = await apiFetch<{ ok: boolean; result: JogoLista }>('/api/jogo/arquivos');
  if (!resposta.ok || !resposta.result) throw new ApiError('O servidor não listou os jogos.', 200, 'JOGO_LISTA');
  return resposta.result;
}

/**
 * Manda o APK direto da tela para a pasta dele (0.91.42).
 *
 * `confirmed` vai sempre `true` porque quem escolheu o arquivo foi o dono, na
 * própria tela — não há passo intermediário para confirmar.
 */
export async function uploadJogo(file: File): Promise<{ nome: string; parte: string; pasta: string }> {
  const body = new FormData();
  body.append('upload', file, file.name);
  body.append('confirmed', 'true');
  const resposta = await apiFetch<{ ok: boolean; result: { nome: string; parte: string; pasta: string } }>(
    '/api/jogo/upload',
    { method: 'POST', body },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError('O servidor não guardou o APK.', 200, 'JOGO_UPLOAD');
  return resposta.result;
}

/** Relatório do jogo: manifesto, motor, ABIs, tamanho e os ajustes, um por achado. */
export async function requestJogoAnalisar(arquivo: string): Promise<JogoRelatorio> {
  const params = new URLSearchParams({ arquivo, texto: 'true' });
  const resposta = await apiFetch<{ ok: boolean; result: JogoRelatorio }>(`/api/jogo/analisar?${params.toString()}`);
  if (!resposta.ok || !resposta.result) throw new ApiError('O servidor não analisou o jogo.', 200, 'JOGO_ANALISE');
  return resposta.result;
}

export type JogoWebItem = {
  nome: string;
  pasta: string;
  temIndex: boolean;
  arquivos: number;
  bytes: number;
};

export type JogoWebLista = {
  pasta: string;
  quantidade: number;
  jogos: JogoWebItem[];
  /** A porta do servidor do jogo (0.92.1) — é outro processo, não a API. */
  porta: number;
  /** O endereço que se digita no Safari do iPhone, já com a porta. */
  endereco: string;
};

/**
 * Os exports WebGL guardados para testar no iPhone (0.91.39).
 *
 * A lista é do servidor; quem **entrega** o jogo é o `testar-no-iphone.bat`,
 * em outra porta — a API não expõe arquivo nenhum por aqui.
 */
export async function requestJogosWeb(): Promise<JogoWebLista> {
  const resposta = await apiFetch<{ ok: boolean; result: JogoWebLista }>('/api/jogo/web');
  if (!resposta.ok || !resposta.result) throw new ApiError('O servidor não listou os exports web.', 200, 'JOGO_WEB');
  return resposta.result;
}

export async function requestAgenteLocal(
  pedido: string,
  autorizacao: string,
  confirmar = false,
  sinal?: AbortSignal,
  somenteSkill = false,
): Promise<AgenteResultado> {
  // `somenteSkill` é a primeira passada com o cérebro ligado: tenta a skill e
  // não busca na web nem cria skill local. Se nada servir, o chat chama o
  // modelo. Sem isso, com IA configurada nenhuma skill era consultada.
  const resposta = await apiFetch<{ ok: boolean; result: AgenteResultado; error?: { message?: string } }>(
    '/api/agente/executar',
    {
      method: 'POST',
      body: JSON.stringify({ pedido, autorizacao, criar: true, consultarWeb: true, confirmar, somenteSkill }),
      signal: sinal,
    },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError(resposta.error?.message ?? 'O agente local recusou o pedido.', 200, 'AGENTE_ERROR');
  return resposta.result;
}

export async function listarSkillsLocais(): Promise<AgenteReceitas> {
  const resposta = await apiFetch<{ ok: boolean; result: AgenteReceitas }>('/api/agente/skills');
  return resposta.result;
}

export interface AgenteApelido {
  pedido: string;
  chave: string;
  skill_id: string;
  origem: string;
  criado_em: string;
}

export interface AgenteFalha {
  id: string;
  pedido: string;
  chave: string;
  motivo: string;
  tentativas: number;
  criado_em: string;
  visto_em: string;
}

export interface AgenteHistorico {
  quando: string;
  pedido: string;
  acao: string;
  skill: string | null;
  confianca: number;
  resumo: string;
}

export interface AgentePainel {
  locais: Array<{ id: string; nome: string; descricao: string; receita: string; campo: string; criado_em: string }>;
  receitas: Array<{ id: string; nome: string; descricao: string; exemplo: string; campo: string }>;
  apelidos: AgenteApelido[];
  fila: AgenteFalha[];
  historico: AgenteHistorico[];
  respostas: Array<{ pedido: string; criado_em: string; fontes: PesquisaFonte[] }>;
}

export async function painelAgente(): Promise<AgentePainel> {
  const resposta = await apiFetch<{ ok: boolean; result: AgentePainel }>('/api/agente/painel');
  return resposta.result;
}

export async function ensinarAgente(pedido: string, alvo: string): Promise<AgenteApelido> {
  const resposta = await apiFetch<{ ok: boolean; result: AgenteApelido; error?: { message?: string } }>(
    '/api/agente/ensinar',
    { method: 'POST', body: JSON.stringify({ pedido, alvo }) },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError(resposta.error?.message ?? 'Não consegui ensinar essa correlação.', 200, 'AGENTE_ERROR');
  return resposta.result;
}

export async function esquecerAgente(pedido: string): Promise<number> {
  const resposta = await apiFetch<{ ok: boolean; result: { removidos: number } }>(
    `/api/agente/apelidos?pedido=${encodeURIComponent(pedido)}`,
    { method: 'DELETE' },
  );
  return resposta.result.removidos;
}

export async function pesquisarAgente(pedido: string, autorizacao = ''): Promise<AgenteResultado> {
  const resposta = await apiFetch<{ ok: boolean; result: AgenteResultado }>(
    '/api/agente/pesquisar',
    { method: 'POST', body: JSON.stringify({ pedido, autorizacao }) },
  );
  return resposta.result;
}

export async function removerSkillLocal(skillId: string): Promise<void> {
  await apiFetch<{ ok: boolean }>(`/api/agente/skills/${encodeURIComponent(skillId)}`, { method: 'DELETE' });
}

export async function removerFalhaAgente(falhaId: string): Promise<void> {
  await apiFetch<{ ok: boolean }>(`/api/agente/fila/${encodeURIComponent(falhaId)}`, { method: 'DELETE' });
}

/**
 * Manda o gesto reconhecido para o servidor apertar a tecla.
 *
 * 0.99.21 — a câmera e o MediaPipe rodam no navegador; o `apiFetch` é privado
 * deste arquivo, então a chamada nasce aqui em vez de na página.
 */
export async function enviarGesto(
  gesto: string,
  confianca: number,
): Promise<{ ok: boolean; result?: { executou?: boolean; acao?: string; motivo?: string } }> {
  return apiFetch('/api/gestos', {
    method: 'POST',
    body: JSON.stringify({ gesto, confianca }),
  });
}

export interface MiniAgenteRun {
  runId: string;
  state: 'em_andamento' | 'aguardando_aprovacao' | 'concluido' | 'bloqueado' | 'falhou';
  content: string;
  pendingTasks: string[];
  calls: Array<{
    id: string;
    agent: string;
    task: string;
    tool: string;
    state: string;
  }>;
  updatedAt: number;
}

export async function requestAIChat(input: {
  message: string;
  history: Array<{ role: 'user' | 'jarvis'; content: string }>;
  context?: Record<string, unknown>;
}): Promise<{
  ok: boolean;
  content: string;
  provider: string;
  external: boolean;
  orchestration?: MiniAgenteRun;
}> {
  const resposta = await apiFetch<{
    ok: boolean;
    content?: string;
    provider?: string;
    external?: boolean;
    orchestration?: MiniAgenteRun;
    error?: { code?: string; message?: string };
  }>('/api/ai/chat', { method: 'POST', body: JSON.stringify(input) });
  if (!resposta.ok || typeof resposta.content !== 'string') {
    throw new ApiError(resposta.error?.message ?? 'A IA não concluiu uma resposta válida.', 200, resposta.error?.code ?? 'AI_RESPONSE_INVALID');
  }
  return {
    ok: resposta.ok,
    content: resposta.content,
    provider: resposta.provider ?? 'IA',
    external: Boolean(resposta.external),
    ...(resposta.orchestration ? { orchestration: resposta.orchestration } : {}),
  };
}

export async function getMiniAgenteRun(runId: string): Promise<MiniAgenteRun> {
  const resposta = await apiFetch<{ ok: boolean; result: MiniAgenteRun; error?: { message?: string } }>(
    `/api/ai/orquestracao/${encodeURIComponent(runId)}`,
  );
  if (!resposta.ok || !resposta.result) {
    throw new ApiError(resposta.error?.message ?? 'O estado dos miniagentes não está disponível.', 200, 'MINIAGENTE_ERROR');
  }
  return resposta.result;
}

// ---------------------------------------------------------------- estação (executor real)

export interface EstacaoChamada {
  id: string;
  tarefa: string;
  ferramenta: string;
  permissao: string;
  decisao: 'allow' | 'ask' | 'deny';
  estado: 'pendente' | 'executando' | 'ok' | 'erro' | 'interrompido' | 'recusado' | 'negado';
  argumentos: Record<string, unknown>;
  raiz: string;
  projeto: boolean;
  resultado: Record<string, unknown>;
  duracao_ms: number;
  criado_em: string;
  atualizado_em: string;
  executou: boolean;
  ignorada?: boolean;
  motivo_ignorada?: string;
}

export interface EstacaoAutomacao {
  nome: string;
  cron: string;
  comando: string;
  minutos: number;
  ativa: boolean;
  proxima: string;
  ultima: string;
  falhas: number;
  projeto: boolean;
}

export interface EstacaoDesenvolvimento {
  ativo: boolean;
  elevado: boolean | null;
  escopo: 'sessao';
}

export interface EstacaoRepositorioLocal {
  nome: string;
  caminho: string;
  atual: boolean;
}

export interface EstacaoBuscaRepositorios {
  repositorios: EstacaoRepositorioLocal[];
  diretorios_verificados: number;
  busca_limitada: boolean;
}

export interface EstacaoProjetoDesenvolvimento {
  caminho: string;
  automatico: boolean;
  selecionado: boolean;
}

export interface EstacaoEstado {
  raiz: string;
  desenvolvimento: EstacaoDesenvolvimento;
  banco: string;
  politica: Record<string, 'allow' | 'ask' | 'deny'>;
  permissoes: Array<{ nome: string; risco: string; padrao: string; rotulo: string }>;
  ferramentas: Array<{ nome: string; permissao: string; descricao: string; argumentos: string[] }>;
  chamadas: EstacaoChamada[];
  pendentes: EstacaoChamada[];
  automacoes: EstacaoAutomacao[];
  contagem: Record<string, number>;
  versao: string;
  executado: boolean;
}

export async function getEstacaoEstado(): Promise<EstacaoEstado> {
  const resposta = await apiFetch<{ ok: boolean; result: EstacaoEstado }>('/api/estacao/estado');
  return resposta.result;
}

export async function definirModoDesenvolvimentoEstacao(ativo: boolean): Promise<EstacaoDesenvolvimento> {
  const resposta = await apiFetch<{
    ok: boolean;
    result?: EstacaoDesenvolvimento;
    error?: { message?: string };
  }>('/api/estacao/desenvolvimento', {
    method: 'POST',
    body: JSON.stringify({ ativo }),
  });
  if (!resposta.ok || !resposta.result) {
    throw new ApiError(resposta.error?.message ?? 'O modo de desenvolvimento não foi alterado.', 200, 'ESTACAO_ERROR');
  }
  return resposta.result;
}

export async function getProjetoDesenvolvimentoEstacao(): Promise<EstacaoProjetoDesenvolvimento> {
  const resposta = await apiFetch<{
    ok: boolean;
    result: EstacaoProjetoDesenvolvimento;
    error?: { message?: string };
  }>('/api/estacao/desenvolvimento/projeto');
  if (!resposta.ok || !resposta.result) {
    throw new ApiError(resposta.error?.message ?? 'Não foi possível ler o projeto selecionado.', 200, 'ESTACAO_ERROR');
  }
  return resposta.result;
}

export async function buscarRepositoriosDesenvolvimento(consulta = ''): Promise<EstacaoBuscaRepositorios> {
  const resposta = await apiFetch<{
    ok: boolean;
    result?: EstacaoBuscaRepositorios;
    error?: { message?: string };
  }>('/api/estacao/desenvolvimento/repositorios/buscar', {
    method: 'POST',
    body: JSON.stringify({ consulta }),
  });
  if (!resposta.ok || !resposta.result) {
    throw new ApiError(resposta.error?.message ?? 'A busca de repositórios não foi concluída.', 200, 'ESTACAO_ERROR');
  }
  return resposta.result;
}

export async function selecionarRepositorioDesenvolvimento(caminho: string): Promise<EstacaoProjetoDesenvolvimento> {
  const resposta = await apiFetch<{
    ok: boolean;
    result?: EstacaoProjetoDesenvolvimento;
    error?: { message?: string };
  }>('/api/estacao/desenvolvimento/projeto', {
    method: 'POST',
    body: JSON.stringify({ caminho }),
  });
  if (!resposta.ok || !resposta.result) {
    throw new ApiError(resposta.error?.message ?? 'O repositório não foi selecionado.', 200, 'ESTACAO_ERROR');
  }
  return resposta.result;
}

export async function executarEstacao(
  ferramenta: string,
  argumentos: Record<string, unknown>,
  tarefa = '',
): Promise<EstacaoChamada> {
  const resposta = await apiFetch<{ ok: boolean; result: EstacaoChamada; error?: { message?: string } }>(
    '/api/estacao/executar',
    { method: 'POST', body: JSON.stringify({ ferramenta, argumentos, tarefa }) },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError(resposta.error?.message ?? 'O executor recusou a chamada.', 200, 'ESTACAO_ERROR');
  return resposta.result;
}

export async function decidirEstacao(chamadaId: string, aprovado: boolean, nota = ''): Promise<EstacaoChamada> {
  const resposta = await apiFetch<{ ok: boolean; result: EstacaoChamada; error?: { message?: string } }>(
    `/api/estacao/aprovacoes/${encodeURIComponent(chamadaId)}/decidir`,
    { method: 'POST', body: JSON.stringify({ aprovado, nota }) },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError(resposta.error?.message ?? 'A decisão não foi aceita.', 200, 'ESTACAO_ERROR');
  return resposta.result;
}

export async function definirPoliticaEstacao(permissao: string, decisao: string): Promise<Record<string, 'allow' | 'ask' | 'deny'>> {
  const resposta = await apiFetch<{ ok: boolean; result: { politica: Record<string, 'allow' | 'ask' | 'deny'> }; error?: { message?: string } }>(
    '/api/estacao/politica',
    { method: 'PUT', body: JSON.stringify({ permissao, decisao }) },
  );
  if (!resposta.ok) throw new ApiError(resposta.error?.message ?? 'A política não foi aceita.', 200, 'ESTACAO_ERROR');
  return resposta.result.politica;
}

export async function criarAutomacaoEstacao(input: { nome: string; cron: string; comando: string; minutos: number }): Promise<EstacaoChamada> {
  const resposta = await apiFetch<{ ok: boolean; result: EstacaoChamada; error?: { message?: string } }>(
    '/api/estacao/agenda',
    { method: 'POST', body: JSON.stringify(input) },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError(resposta.error?.message ?? 'A agenda recusou a automação.', 200, 'ESTACAO_ERROR');
  return resposta.result;
}

export async function alternarAutomacaoEstacao(nome: string, ativa: boolean): Promise<EstacaoAutomacao> {
  const resposta = await apiFetch<{ ok: boolean; result: EstacaoAutomacao }>(
    `/api/estacao/agenda/${encodeURIComponent(nome)}/alternar?ativa=${ativa}`,
    { method: 'POST' },
  );
  return resposta.result;
}

export async function removerAutomacaoEstacao(nome: string): Promise<void> {
  await apiFetch<{ ok: boolean }>(`/api/estacao/agenda/${encodeURIComponent(nome)}`, { method: 'DELETE' });
}

export async function recuperarEstacao(): Promise<{ interrompidas: number; mensagem: string }> {
  const resposta = await apiFetch<{ ok: boolean; result: { interrompidas: number; mensagem: string } }>(
    '/api/estacao/recuperar', { method: 'POST' },
  );
  return resposta.result;
}

// ---------------------------------------------------------------- 0.92.0
// Guia de conversa, filosofia e psicologia. Tudo leitura + texto: nada aqui
// tem efeito no mundo, então não há confirmação nem trava de ambiente.

export interface GuiaContexto { id: string; nome: string; aberturas: string[] }
export interface GuiaEscola { id: string; ideia: string; pergunta: string }
export interface GuiaConceito { id: string; o_que_e: string }
export interface GuiaCatalogo {
  contextos: GuiaContexto[];
  escolas: GuiaEscola[];
  conceitos: GuiaConceito[];
  recusados: string[];
  nao_e_terapia: string;
  no_lugar?: string;
  ajuda: string;
}

export async function getCatalogoGuia(): Promise<GuiaCatalogo> {
  const resposta = await apiFetch<{ ok: boolean; result: GuiaCatalogo }>('/api/conversa/catalogo');
  return resposta.result;
}

export async function guiaConversa(
  rota: 'abrir' | 'manter' | 'convidar' | 'ler' | 'limites' | 'revisar' | 'filosofia' | 'psicologia',
  corpo: Record<string, unknown> = {},
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  const resposta = await apiFetch<{ ok: boolean; result: Record<string, unknown> }>(
    `/api/conversa/${rota}`,
    { method: 'POST', body: JSON.stringify(corpo), signal },
  );
  return resposta.result;
}


/**
 * Sobe o `.zip` da pasta do export (a que tem `index.html` dentro).
 *
 * Pasta não sobe pelo navegador; o `.zip` é o formato que dá. O servidor acha o
 * `index.html` mesmo quando o zip do Unity vem com uma pasta dentro.
 */
export async function uploadJogoWeb(file: File, nome = ''): Promise<{ nome: string; arquivos: number; bytes: number }> {
  const body = new FormData();
  body.append('upload', file, file.name);
  body.append('confirmed', 'true');
  if (nome.trim()) body.append('nome', nome.trim());
  const resposta = await apiFetch<{ ok: boolean; result: { nome: string; arquivos: number; bytes: number } }>(
    '/api/jogo/web',
    { method: 'POST', body },
  );
  if (!resposta.ok || !resposta.result) throw new ApiError('O servidor não guardou o export.', 200, 'JOGO_WEB_UPLOAD');
  return resposta.result;
}

/* ---------------------------------------------------------------- anatomia */

export interface AnatomiaItem {
  rotulo: string;
  valor: string;
}

export interface AnatomiaSecao {
  id: string;
  titulo: string;
  itens: AnatomiaItem[];
}

export interface AnatomiaResultado {
  ok: boolean;
  alvo: 'local' | 'android' | 'roku';
  titulo: string;
  lido_em: string;
  secoes: AnatomiaSecao[];
  limitacoes: string[];
  nao_faz: string[];
  fontes?: Record<string, string>;
}

export interface AnatomiaAparelho {
  serial: string;
  estado: string;
  model?: string;
  product?: string;
}

export interface AnatomiaAlvo {
  id: 'local' | 'android' | 'roku';
  titulo: string;
  disponivel: boolean;
  motivo: string;
  aparelhos?: AnatomiaAparelho[];
}

export interface AnatomiaFontes {
  ok: boolean;
  alvos: AnatomiaAlvo[];
  flags: Record<string, boolean>;
  lido_em: string;
}

export async function getAnatomiaFontes(): Promise<AnatomiaFontes> {
  const resposta = await apiFetch<{ ok: boolean; result: AnatomiaFontes }>('/api/anatomia/fontes');
  return resposta.result;
}

/**
 * Lê a anatomia de um aparelho — sem alterar nada nele.
 *
 * O `409` do servidor traz a frase que resolve o problema (cabo, variável,
 * IP); ela vai inteira para a tela, porque é isso que o dono precisa ler.
 */
export async function lerAnatomia(
  alvo: 'local' | 'android' | 'roku',
  parametros: { ip?: string; serial?: string } = {},
): Promise<AnatomiaResultado> {
  const consulta = new URLSearchParams();
  if (parametros.ip) consulta.set('ip', parametros.ip);
  if (parametros.serial) consulta.set('serial', parametros.serial);
  const sufixo = consulta.toString() ? `?${consulta}` : '';
  const resposta = await apiFetch<{ ok: boolean; result: AnatomiaResultado }>(`/api/anatomia/${alvo}${sufixo}`);
  return resposta.result;
}

/* ------------------------------------------------- scanner do celular (0.92.3) */

export interface CelularProblema {
  id: string;
  gravidade: 'alta' | 'media' | 'baixa';
  titulo: string;
  medido: string;
  causa: string;
  o_que_fazer: string[];
  limite: string;
}

export interface CelularOtimizacao {
  id: string;
  titulo: string;
  ganho: string;
  como: string[];
  risco: string;
  /** `false` quando o ganho é sensação, não número medido. */
  medido: boolean;
}

export interface CelularDiagnostico {
  ok: boolean;
  alvo: 'android';
  serial: string;
  titulo: string;
  lido_em: string;
  veredito: string;
  problemas: CelularProblema[];
  otimizacoes: CelularOtimizacao[];
  secoes: AnatomiaSecao[];
  limitacoes: string[];
  nao_faz: string[];
  comandos: string[];
}

/**
 * Passa o scanner no celular — só leitura.
 *
 * O `409` traz a frase que resolve (variável, cabo, “Permitir”); ela vai
 * inteira para a tela, porque é o que a pessoa precisa ler.
 */
export interface CelularSintoma {
  id: string;
  titulo: string;
  pergunta: string;
}

export interface CelularSuspeita {
  id: string;
  titulo: string;
  pontos: number;
  porque: string;
  teste: string[];
  o_que_confirma: string;
  medido_no_aparelho: string[];
}

export interface CelularSintomas {
  sintomas_marcados: string[];
  fila: CelularSuspeita[];
  veredito: string;
  como_ler: string;
}

/** As perguntas do relato — a mesma lista que o `scan` aceita em `sintomas`. */
export async function getSintomasCelular(): Promise<CelularSintoma[]> {
  const resposta = await apiFetch<{ ok: boolean; result: { sintomas: CelularSintoma[] } }>(
    '/api/anatomia/android/sintomas',
  );
  return resposta.result.sintomas;
}

/**
 * Passa o scanner no celular — só leitura.
 *
 * `sintomas` é o que a pessoa vê; sem eles a resposta é só a medida. Com eles,
 * a fila de suspeitas sai em ordem e cada uma traz o teste mais barato.
 */
export async function escanearCelular(serial = '', sintomas: string[] = []): Promise<CelularDiagnostico & { sintomas?: CelularSintomas }> {
  const consulta = new URLSearchParams();
  if (serial) consulta.set('serial', serial);
  if (sintomas.length) consulta.set('sintomas', sintomas.join(','));
  const sufixo = consulta.toString() ? `?${consulta}` : '';
  const resposta = await apiFetch<{ ok: boolean; result: CelularDiagnostico & { sintomas?: CelularSintomas } }>(
    `/api/anatomia/android/scan${sufixo}`,
  );
  return resposta.result;
}

/* ------------------------------------------ controle do celular em degraus (0.92.5) */

export interface CelularControleDegrau {
  degrau: number;
  nome: string;
  ganha: string;
  falta: string;
  custa: string;
  jarvis_faz: boolean;
  recusa: string;
  alcancado: boolean;
}

export interface CelularControle {
  ok: boolean;
  degrau_atual: number;
  degrau_maximo_jarvis: number;
  resumo: string;
  /** O que o aparelho publica sobre o próprio bootloader e o `adbd`. */
  aparelho: {
    modelo: string;
    bootloader: string;
    verified_boot: string;
    build: string;
    destravado: boolean;
    root: boolean;
    adbd_depuravel?: boolean;
    root_temporario?: boolean;
    porta_adb_rede?: string;
  };
  /**
   * “Podemos usar root temporário?” — respondido pelo aparelho.
   *
   * `adb root` é o único temporário de verdade (dura até reiniciar, não apaga
   * nada); ele só existe quando o `adbd` é depurável. Root que “não persiste”
   * continua exigindo destravar o bootloader — e destravar apaga o aparelho.
   */
  root_temporario?: {
    possivel: boolean;
    qual: string;
    resumo: string;
    precisa_destravar: boolean;
    apaga_o_aparelho: boolean;
    /** `true` só quando `adb root` atende às três condições **sem custo pago antes**. */
    atende_as_tres?: boolean;
    /** A resposta à pergunta literal: “sem reiniciar, sem apagar, sem quebrar?”. */
    resposta?: string;
    caminhos?: {
      caminho: string;
      duravel: string;
      sem_reiniciar: boolean;
      sem_apagar: boolean;
      sem_quebrar: boolean;
      neste_aparelho: boolean;
      porque: string;
    }[];
    sem_root_agora?: {
      qual: string;
      como: string;
      da_para: string[];
      nao_da: string[];
      apps_que_usam: string;
    };
  };
  degraus: CelularControleDegrau[];
  o_que_o_jarvis_faz_com_esse_acesso: string;
  o_que_nao_faz_e_por_que: string[];
}

/**
 * “100% de acesso”: até onde dá, em degraus, e por que o JARVIS para no 2.
 *
 * Sem aparelho conectado a rota ainda responde — o mapa é o mesmo; só o
 * “degrau atual” fica em 0.
 */
export async function getControleCelular(): Promise<CelularControle> {
  const resposta = await apiFetch<{ ok: boolean; result: CelularControle }>('/api/anatomia/android/controle');
  return resposta.result;
}

/* ------------------------------------------------- varredura completa do celular (0.92.6) */

export interface CelularVarredura {
  ok: boolean;
  alvo: 'android';
  serial: string;
  titulo: string;
  lido_em: string;
  veredito: string;
  secoes: AnatomiaSecao[];
  problemas: CelularProblema[];
  otimizacoes: CelularOtimizacao[];
  /** Presente só quando o dono marcou o que vê — a fila de suspeitas cruzada. */
  sintomas?: CelularSintomas;
  limitacoes: string[];
  sem_root: string[];
  nao_faz: string[];
}

/**
 * Passa o JARVIS por todo o celular numa leitura só — o mesmo que o
 * `ver-tudo-no-celular.bat` faz no console.
 *
 * Devolve **problemas** (do que o scanner mediu) junto com o mapa do aparelho,
 * porque um relatório sem veredito de saúde é o defeito que a 0.92.5 tinha.
 * O `409` traz a frase que resolve (cabo, “Permitir”, variável).
 */
export async function varrerCelular(serial = '', sintomas: string[] = []): Promise<CelularVarredura> {
  const consulta = new URLSearchParams();
  if (serial) consulta.set('serial', serial);
  if (sintomas.length) consulta.set('sintomas', sintomas.join(','));
  const sufixo = consulta.toString() ? `?${consulta}` : '';
  const resposta = await apiFetch<{ ok: boolean; result: CelularVarredura }>(
    `/api/anatomia/android/varredura${sufixo}`,
  );
  return resposta.result;
}
