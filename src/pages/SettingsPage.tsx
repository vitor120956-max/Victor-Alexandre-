import { useCallback, useEffect, useRef, useState } from 'react';
import { Bell, BrainCircuit, Check, Database, FolderOpen, Globe, Inbox, Link2, Download, Eye, EyeOff, KeyRound, Mic2, Palette, RotateCcw, ShieldCheck, Trash2, UserRound, Volume2, Zap } from 'lucide-react';
import { Modal } from '../components/Modal';
import { AndroidDriveSyncPanel } from '../components/AndroidDriveSyncPanel';
import { androidDriveDisponivel } from '../lib/androidDriveStorage';
import { GitHubRepoPanel } from '../components/GitHubRepoPanel';
import { RelatorioDeVoz } from '../components/RelatorioDeVoz';
import { useApp } from '../context/AppContext';
import { apagarChavesIA, bloquearGoogleDriveVault, bloquearGitHubVault, baixarBackupGitHub, cancelarGitHubSecret, confirmarGitHubSecret, criarGoogleDriveVault, criarGitHubVault, desbloquearGoogleDriveVault, desbloquearGitHubVault, esquecerConectorToken, esquecerEmailConector, getChavesIA, getConectores, getConectoresToken, getGoogleDriveState, getGitHubState, getModelosIA, iniciarGoogleDriveOAuth, importarClienteOAuthGoogleDrive, inventariarGoogleDrive, inventariarContasGoogleDrive, criarPastaSincronizacaoGoogleDrive, prepararAcaoGoogleDrive, prepararCopiaGoogleDrive, confirmarAcaoGoogleDrive, prepararLixeiraLoteGoogleDrive, confirmarLixeiraLoteGoogleDrive, baixarBackupGoogleDriveVault, baixarSincronizacaoGoogleDrive, enviarSincronizacaoGoogleDrive, restaurarBackupGoogleDriveVault, listarGitHubRepositories, listarGitHubSecrets, listarModelosDisponiveis, prepararApagarGitHubSecret, prepararGitHubSecret, removerGoogleDriveAccount, restaurarBackupGitHub, salvarChavesIA, salvarConectorToken, salvarEmailConector, salvarModeloIA, testarChavesIA, testarConectorToken, testarEmailConector, testarGitHubApp, trocarProvedorIA } from '../lib/api';
import type { ChaveTesteResultado, ChavesIA, ConectoresIA, ConectoresToken, GoogleDriveAccount, GoogleDriveGlobalInventory, GoogleDriveInventory, GoogleDriveState, GoogleDriveTrashBatchProposal, GitHubInstallation, GitHubRepository, GitHubSecretEntry, GitHubState, ModelosDescobertos, ModelosIA } from '../lib/api';
import type { Preferences, WorkspaceBackup } from '../types';
import { criptografarSyncDrive, descriptografarSyncDrive } from '../lib/driveSyncCrypto';

const MIN_SENHA_COFRE = 6;
const MAX_DUPLICADOS_POR_LOTE = 1000;
const MAX_DUPLICADOS_VISIVEIS = 2000;

const DRIVE_SLOTS_PRINCIPAIS = [
  { rotulo: 'pessoal', nome: 'Conta pessoal', objetivo: 'Inventário e futura organização por tipo e período.' },
  { rotulo: 'jarvis_memoria', nome: 'JARVIS · memória e processos', objetivo: 'Memória e dados operacionais do assistente.' },
  { rotulo: 'jarvis_arquivos', nome: 'JARVIS · arquivos e histórico', objetivo: 'Arquivos, históricos e backups rotacionados.' },
] as const;

function nomeSlotGoogleDrive(rotulo: string): string {
  const principal = DRIVE_SLOTS_PRINCIPAIS.find((slot) => slot.rotulo === rotulo);
  if (principal) return principal.nome;
  const adicional = /^conta_(\d+)$/.exec(rotulo);
  return adicional ? `Conta adicional ${adicional[1]}` : 'Conta Google';
}

function slotsGoogleDrive(cofre: GoogleDriveState['cofre']) {
  const conectados = new Set(cofre.contas.map((conta) => conta.rotulo));
  const adicionaisConectados = [...conectados]
    .filter((rotulo) => /^conta_\d+$/.test(rotulo))
    .map((rotulo) => ({ rotulo, nome: nomeSlotGoogleDrive(rotulo), objetivo: 'Conta Google adicional.' }))
    .sort((a, b) => Number(a.rotulo.slice(6)) - Number(b.rotulo.slice(6)));
  const proximoNumero = Array.from({ length: Math.max(0, cofre.limite - 3) }, (_, indice) => indice + 4)
    .find((numero) => !conectados.has(`conta_${numero}`));
  return [
    ...DRIVE_SLOTS_PRINCIPAIS,
    ...adicionaisConectados,
    ...(proximoNumero === undefined ? [] : [{
      rotulo: `conta_${proximoNumero}`,
      nome: `Conta adicional ${proximoNumero}`,
      objetivo: 'Autorize outra conta Google. Os arquivos não serão alterados.',
    }]),
  ];
}

type GoogleDriveDuplicateGroup = GoogleDriveInventory['duplicados']['grupos'][number];
type GoogleDriveDuplicateFile = GoogleDriveDuplicateGroup['arquivos'][number];
type GoogleDriveDuplicateEntry = { grupo: GoogleDriveDuplicateGroup; arquivo: GoogleDriveDuplicateFile };

function gruposDuplicadosVisiveis(inventario: GoogleDriveInventory): Array<{ grupo: GoogleDriveDuplicateGroup; arquivos: GoogleDriveDuplicateFile[] }> {
  const resultado: Array<{ grupo: GoogleDriveDuplicateGroup; arquivos: GoogleDriveDuplicateFile[] }> = [];
  let restantes = MAX_DUPLICADOS_VISIVEIS;
  for (const grupo of inventario.duplicados.grupos) {
    if (restantes <= 0) break;
    const arquivos = grupo.arquivos.slice(0, restantes);
    if (arquivos.length) resultado.push({ grupo, arquivos });
    restantes -= arquivos.length;
  }
  return resultado;
}

function entradasDuplicadosVisiveis(inventario: GoogleDriveInventory): GoogleDriveDuplicateEntry[] {
  return gruposDuplicadosVisiveis(inventario).flatMap(({ grupo, arquivos }) => arquivos.map((arquivo) => ({ grupo, arquivo })));
}

function removerArquivoDoInventario(inventario: GoogleDriveInventory, arquivoId: string): GoogleDriveInventory {
  const itemOrganizado = inventario.organizacao.itens.find((item) => item.id === arquivoId);
  const destinos = { ...inventario.organizacao.destinos };
  if (itemOrganizado) {
    const totalDestino = destinos[itemOrganizado.destino_sugerido] || 0;
    if (totalDestino <= 1) delete destinos[itemOrganizado.destino_sugerido];
    else destinos[itemOrganizado.destino_sugerido] = totalDestino - 1;
  }
  const grupos = inventario.duplicados.grupos.flatMap((grupo) => {
    const arquivos = grupo.arquivos.filter((arquivo) => arquivo.id !== arquivoId);
    return arquivos.length >= 2 ? [{ ...grupo, arquivos, quantidade: arquivos.length }] : [];
  });
  return {
    ...inventario,
    inventario: { ...inventario.inventario, quantidade: Math.max(0, inventario.inventario.quantidade - 1) },
    organizacao: {
      ...inventario.organizacao,
      destinos,
      itens: inventario.organizacao.itens.filter((item) => item.id !== arquivoId),
    },
    duplicados: {
      ...inventario.duplicados,
      grupos,
      quantidade_grupos: grupos.length,
      quantidade_itens: grupos.reduce((total, grupo) => total + grupo.quantidade, 0),
    },
  };
}

export function SettingsPage() {
  const { preferences, updatePreferences, exportBackup, getWorkspaceBackup, restoreWorkspaceBackup, resetWorkspace, pushToast, aiStatus, backendOnline, backendVersion, refreshBackend, testarVoz } = useApp();
  const [resetOpen, setResetOpen] = useState(false);

  // --- chaves de IA -------------------------------------------------------
  // A chave vive só no .env do servidor: ela é enviada uma vez, gravada, e o
  // campo é limpo. Nada de guardar em localStorage nem exibir de volta.
  const [chaves, setChaves] = useState<ChavesIA | null>(null);
  const [chavesAbertas, setChavesAbertas] = useState(false);
  const [textoChaves, setTextoChaves] = useState('');
  const [mostrarTexto, setMostrarTexto] = useState(false);
  const [acrescentar, setAcrescentar] = useState(false);
  const [salvandoChaves, setSalvandoChaves] = useState(false);
  const [teste, setTeste] = useState<ChaveTesteResultado | null>(null);
  const campoChaves = useRef<HTMLTextAreaElement | null>(null);

  // --- modelo de IA -------------------------------------------------------
  // “e sobre os modelos, como funcionam?”: cada opção vem com o que ela custa,
  // e a escolha é gravada no `.env` sem ninguém decorar nome de modelo.
  const [modelos, setModelos] = useState<ModelosIA | null>(null);
  const [modeloEscolhido, setModeloEscolhido] = useState('');
  const [modeloLivre, setModeloLivre] = useState('');
  const [salvandoModelo, setSalvandoModelo] = useState(false);

  // --- conectores ----------------------------------------------------------
  // 0.81.0 — “quero o JARVIS com acesso ao Gmail e ao WhatsApp”. O cartão diz
  // o nível de cada um em vez de prometer: e-mail por IMAP somente leitura,
  // sites pela sessão do navegador, WhatsApp por link + conversa exportada.
  const [conectores, setConectores] = useState<ConectoresIA | null>(null);
  const [emailUsuario, setEmailUsuario] = useState('');
  const [emailSenha, setEmailSenha] = useState('');
  const [emailServidor, setEmailServidor] = useState('');
  const [salvandoEmail, setSalvandoEmail] = useState(false);

  // Conectores por token (Notion, Linear, Dropbox, Vercel, Supabase): o mesmo
  // resultado de OAuth sem registrar aplicativo — a chave é criada no painel do
  // serviço e colada aqui. Ela fica só no .env desta máquina.
  const [tokensConector, setTokensConector] = useState<ConectoresToken | null>(null);
  const [tokenAtivo, setTokenAtivo] = useState('');
  const [tokenTexto, setTokenTexto] = useState('');
  const [tokenEndereco, setTokenEndereco] = useState('');
  const [salvandoToken, setSalvandoToken] = useState(false);

  // Google Drive: até 20 contas, refresh tokens apenas no cofre local cifrado.
  const [driveState, setDriveState] = useState<GoogleDriveState | null>(null);
  const [driveSenha, setDriveSenha] = useState('');
  const [driveSenhaConfirmacao, setDriveSenhaConfirmacao] = useState('');
  const [driveOcupado, setDriveOcupado] = useState(false);
  const [driveErro, setDriveErro] = useState('');
  const [driveAviso, setDriveAviso] = useState('');
  const [driveInventarios, setDriveInventarios] = useState<Record<string, GoogleDriveInventory>>({});
  const [driveDuplicadosSelecionados, setDriveDuplicadosSelecionados] = useState<Record<string, string[]>>({});
  const [drivePropostaLixeiraLote, setDrivePropostaLixeiraLote] = useState<{ conta: GoogleDriveAccount; proposta: GoogleDriveTrashBatchProposal } | null>(null);
  const driveUltimoDuplicadoSelecionado = useRef<Record<string, string>>({});
  const driveShiftDuplicado = useRef(false);
  const [driveInventarioGlobal, setDriveInventarioGlobal] = useState<GoogleDriveGlobalInventory | null>(null);
  const [drivePastaDestino, setDrivePastaDestino] = useState<Record<string, string>>({});
  const [driveContaCopiaDestino, setDriveContaCopiaDestino] = useState<Record<string, string>>({});
  const [drivePastaCopiaDestino, setDrivePastaCopiaDestino] = useState<Record<string, string>>({});
  const [driveSyncContaId, setDriveSyncContaId] = useState('');
  const [driveSyncPastaId, setDriveSyncPastaId] = useState('');
  const [driveSyncPastaCriada, setDriveSyncPastaCriada] = useState<{ contaId: string; id: string; nome: string } | null>(null);
  const [driveSyncSenha, setDriveSyncSenha] = useState('');
  const [driveSyncSenhaConfirmacao, setDriveSyncSenhaConfirmacao] = useState('');
  const [driveOAuthJson, setDriveOAuthJson] = useState<File | null>(null);
  const driveOAuthJsonInput = useRef<HTMLInputElement | null>(null);

  // GitHub App própria: a chave privada entra direto no JARVIS local e é
  // armazenada apenas dentro do cofre cifrado. Senha/chave nunca vão ao localStorage.
  const [githubState, setGithubState] = useState<GitHubState | null>(null);
  const [githubErro, setGithubErro] = useState('');
  const [githubAviso, setGithubAviso] = useState('');
  const [githubOcupado, setGithubOcupado] = useState(false);
  const [githubSenha, setGithubSenha] = useState('');
  const [githubSenhaConfirmacao, setGithubSenhaConfirmacao] = useState('');
  const [githubAppId, setGithubAppId] = useState('');
  const [githubChavePrivada, setGithubChavePrivada] = useState('');
  const [githubMostrarChave, setGithubMostrarChave] = useState(false);
  const [githubAppInfo, setGithubAppInfo] = useState<{ nome: string; dono: string; permissao_secrets: string; permissao_conteudo: string; permissao_pull_requests: string; permissao_workflows: string } | null>(null);
  const [githubInstallations, setGithubInstallations] = useState<GitHubInstallation[]>([]);
  const [githubInstallationId, setGithubInstallationId] = useState<number | null>(null);
  const [githubRepos, setGithubRepos] = useState<GitHubRepository[]>([]);
  const [githubRepo, setGithubRepo] = useState('vitor120956-max/Victor-Alexandre-');
  const [githubSecrets, setGithubSecrets] = useState<GitHubSecretEntry[]>([]);
  const [githubSecretName, setGithubSecretName] = useState('ANDROID_KEYSTORE_BASE64');
  const [githubSecretValue, setGithubSecretValue] = useState('');
  const [githubBackupFile, setGithubBackupFile] = useState<File | null>(null);
  const [githubBackupPassword, setGithubBackupPassword] = useState('');

  const recarregarTokens = useCallback(async () => {
    if (!backendOnline) {
      setTokensConector(null);
      return;
    }
    try {
      setTokensConector(await getConectoresToken());
    } catch {
      setTokensConector(null);
    }
  }, [backendOnline]);

  useEffect(() => { void recarregarTokens(); }, [recarregarTokens]);

  const recarregarEstadoDrive = useCallback(async () => {
    if (!backendOnline) {
      setDriveState(null);
      return;
    }
    try {
      setDriveState(await getGoogleDriveState());
      setDriveErro('');
    } catch (erro) {
      setDriveState(null);
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui ler o estado local do Google Drive.');
    }
  }, [backendOnline]);

  useEffect(() => { void recarregarEstadoDrive(); }, [recarregarEstadoDrive]);
  useEffect(() => {
    const url = new URL(window.location.href);
    const resultado = url.searchParams.get('drive-oauth');
    if (!resultado) return;
    setDriveAviso(resultado === 'conectado'
      ? 'Conta Google autorizada. Leitura, movimentação e lixeira ficam disponíveis somente quando você pede e confirma cada ação.'
      : resultado === 'cancelado'
        ? 'Autorização cancelada; nenhuma conta foi conectada.'
        : 'A autorização não foi concluída. Confira o cliente OAuth/redirect e tente novamente.');
    url.searchParams.delete('drive-oauth');
    url.searchParams.delete('slot');
    window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
  }, []);
  useEffect(() => {
    window.addEventListener('focus', recarregarEstadoDrive);
    return () => window.removeEventListener('focus', recarregarEstadoDrive);
  }, [recarregarEstadoDrive]);

  const criarOuDesbloquearDriveVault = async () => {
    if (driveSenha.length < MIN_SENHA_COFRE) {
      setDriveErro('Use uma frase-senha de pelo menos 6 caracteres.');
      return;
    }
    if (!driveState?.cofre.existe && driveSenha !== driveSenhaConfirmacao) {
      setDriveErro('As duas frases-senha não coincidem.');
      return;
    }
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const estado = driveState?.cofre.existe
        ? await desbloquearGoogleDriveVault(driveSenha)
        : await criarGoogleDriveVault(driveSenha);
      setDriveState(estado);
      setDriveSenha('');
      setDriveSenhaConfirmacao('');
      setDriveAviso(estado.cofre.existe ? 'Cofre local desbloqueado. A senha não foi armazenada.' : 'Cofre local criado e desbloqueado. Guarde a frase-senha fora do Drive; ela não pode ser recuperada.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui abrir o cofre local.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const bloquearDriveVault = async () => {
    setDriveOcupado(true);
    try {
      setDriveState(await bloquearGoogleDriveVault());
      setDriveSenha('');
      setDriveSenhaConfirmacao('');
      setDriveAviso('Cofre Google Drive bloqueado.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui bloquear o cofre.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const importarConfiguracaoOAuthDrive = async () => {
    if (!driveOAuthJson) {
      setDriveErro('Escolha o JSON OAuth baixado do Google Cloud.');
      return;
    }
    if (driveOAuthJson.size > 64 * 1024) {
      setDriveErro('O JSON OAuth precisa ter até 64 KB.');
      return;
    }
    if (!driveOAuthJson.name.toLowerCase().endsWith('.json')) {
      setDriveErro('Escolha o arquivo JSON OAuth baixado do Google Cloud.');
      return;
    }
    if (!window.confirm('Importar este JSON somente para configurar o OAuth local do JARVIS? O Client ID e o Client Secret serão gravados no perfil local deste usuário do Windows, fora da pasta do projeto/Drive. O arquivo não será enviado ao Google, exibido, nem apagado. Nenhuma conta ou arquivo do Drive será acessado nesta etapa.')) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      await importarClienteOAuthGoogleDrive(driveOAuthJson);
      setDriveState(await getGoogleDriveState());
      setDriveOAuthJson(null);
      if (driveOAuthJsonInput.current) driveOAuthJsonInput.current.value = '';
      setDriveAviso('Configuração OAuth salva no perfil local deste usuário, fora da pasta do projeto. Nenhuma conta foi conectada e nenhum arquivo do Drive foi acessado. Você pode apagar o JSON baixado depois de conferir que não precisa mais dele.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui importar o JSON OAuth. O arquivo não foi exibido.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const conectarContaDrive = async (rotulo: string) => {
    const nomeEspaco = nomeSlotGoogleDrive(rotulo);
    if (!window.confirm(`Vincular a conta Google que você escolher na próxima tela ao espaço “${nomeEspaco}”? O Google pedirá acesso ao conteúdo e à gestão de arquivos do Drive. O JARVIS só lerá ou alterará arquivos quando você pedir; cada movimentação será mostrada antes e cada envio à lixeira exigirá sua confirmação.`)) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const resultado = await iniciarGoogleDriveOAuth(rotulo);
      window.location.assign(resultado.url);
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui iniciar o consentimento do Google.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const desconectarContaDrive = async (conta: GoogleDriveAccount) => {
    if (!window.confirm(`Remover ${conta.email_mascarado} do espaço “${nomeSlotGoogleDrive(conta.rotulo)}” deste JARVIS? Isso apaga o refresh token cifrado localmente, mas não apaga arquivos nem revoga sozinho a permissão na Conta Google.`)) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      setDriveState(await removerGoogleDriveAccount(conta.id));
      setDriveInventarios((atuais) => { const proximo = { ...atuais }; delete proximo[conta.id]; return proximo; });
      setDriveAviso('Conta removida do cofre local. Se quiser revogar o acesso OAuth, faça isso também nas permissões da Conta Google.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui remover a conta deste JARVIS.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const inventariarContaDrive = async (conta: GoogleDriveAccount) => {
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const resultado = await inventariarGoogleDrive(conta.id);
      setDriveInventarios((atuais) => ({ ...atuais, [conta.id]: resultado }));
      setDriveDuplicadosSelecionados((atuais) => ({ ...atuais, [conta.id]: [] }));
      driveUltimoDuplicadoSelecionado.current[conta.id] = '';
      setDriveAviso(`Inventário somente leitura concluído para ${conta.email_mascarado}. Nenhum conteúdo foi baixado ou alterado.`);
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui inventariar essa conta do Drive.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const analisarContasDrive = async () => {
    const contaIds = driveState?.cofre.contas.map((conta) => conta.id) || [];
    if (contaIds.length < 2) {
      setDriveErro('Conecte pelo menos duas contas Google antes da análise conjunta.');
      return;
    }
    setDriveOcupado(true);
    setDriveErro('');
    setDriveAviso('');
    try {
      const resultado = await inventariarContasGoogleDrive(contaIds);
      setDriveInventarioGlobal(resultado);
      setDriveAviso(`Análise somente leitura concluída: ${resultado.inventario.quantidade.toLocaleString('pt-BR')} itens em ${resultado.contas.length} contas. Nada foi alterado.`);
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui analisar as contas conectadas.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const criarPastaSincronizacaoDrive = async () => {
    if (!driveSyncContaId) {
      setDriveErro('Selecione primeiro a conta Google onde o JARVIS poderá criar a pasta.');
      return;
    }
    if (!window.confirm('Criar ou reutilizar a pasta JARVIS-SYNC-TEST na raiz do Meu Drive desta conta? Isso cria somente a pasta; nenhum arquivo será enviado.')) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const resultado = await criarPastaSincronizacaoGoogleDrive(driveSyncContaId);
      setDriveSyncPastaId(resultado.pasta.id);
      setDriveSyncPastaCriada({ contaId: driveSyncContaId, ...resultado.pasta });
      setDriveAviso(resultado.pasta.criada
        ? 'Pasta JARVIS-SYNC-TEST criada na raiz do Meu Drive. Nenhum arquivo foi enviado.'
        : 'A pasta JARVIS-SYNC-TEST já existia na raiz e foi selecionada. Nenhum arquivo foi alterado.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui criar ou localizar a pasta JARVIS-SYNC-TEST.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const sincronizarDadosJarvisDrive = async () => {
    if (!driveSyncContaId || !driveSyncPastaId || driveSyncSenha.length < 6) {
      setDriveErro('Selecione uma conta e uma pasta do Drive e use uma frase-senha de sincronização com pelo menos 6 caracteres.');
      return;
    }
    if (driveSyncSenha !== driveSyncSenhaConfirmacao) {
      setDriveErro('As duas frases-senha de sincronização não coincidem.');
      return;
    }
    if (!window.confirm('Enviar tarefas, notas, automações, conversas, preferências, atividades e sessão de foco ao espaço privado de dados do JARVIS no Drive? O arquivo existente será substituído e herdará as permissões da pasta. Confirme que a pasta não está compartilhada com terceiros. Os dados serão cifrados neste navegador antes do envio; anote a frase-senha separadamente.')) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const cifrado = await criptografarSyncDrive(getWorkspaceBackup(), driveSyncSenha);
      const resultado = await enviarSincronizacaoGoogleDrive(driveSyncContaId, driveSyncPastaId, 'dados', cifrado);
      setDriveAviso(`Dados JARVIS cifrados enviados ao Drive em ${resultado.atualizado_em || 'agora'}. Guarde a frase-senha fora do Drive.`);
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Falha ao cifrar ou enviar os dados JARVIS.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const restaurarDadosJarvisDrive = async () => {
    if (!driveSyncContaId || !driveSyncPastaId || driveSyncSenha.length < 6) {
      setDriveErro('Selecione a mesma conta e pasta do Drive e informe a frase-senha usada na sincronização (mínimo de 6 caracteres).');
      return;
    }
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const blob = await baixarSincronizacaoGoogleDrive(driveSyncContaId, driveSyncPastaId, 'dados');
      if (!blob) throw new Error('Ainda não existe um backup de dados JARVIS neste Drive.');
      const dados = await descriptografarSyncDrive<WorkspaceBackup>(blob, driveSyncSenha);
      if (!window.confirm('Substituir tarefas, notas, automações, conversas, preferências, atividades e sessão de foco deste dispositivo pelos dados do Drive? A operação não pode ser desfeita.')) return;
      restoreWorkspaceBackup(dados);
      setDriveAviso('Dados JARVIS descriptografados e aplicados neste dispositivo.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Falha ao baixar ou restaurar os dados JARVIS.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const sincronizarCofreDrive = async () => {
    if (!driveSyncContaId || !driveSyncPastaId) { setDriveErro('Selecione a conta e a pasta Drive para guardar o cofre.'); return; }
    if (!window.confirm('Enviar o arquivo do cofre OAuth já cifrado ao espaço privado do JARVIS no Drive? Isso substituirá a cópia na pasta selecionada e herdará as permissões dela. Confirme que a pasta é privada. A senha do cofre não será enviada.')) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const blob = await baixarBackupGoogleDriveVault();
      const resultado = await enviarSincronizacaoGoogleDrive(driveSyncContaId, driveSyncPastaId, 'cofre', blob);
      setDriveAviso(`Cópia cifrada do cofre enviada ao Drive em ${resultado.atualizado_em || 'agora'}. A senha não foi incluída.`);
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Falha ao sincronizar o cofre cifrado.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const restaurarCofreDrive = async () => {
    if (!driveSyncContaId || !driveSyncPastaId || driveSenha.length < MIN_SENHA_COFRE) { setDriveErro('Selecione a conta e pasta Drive e informe a senha atual do cofre.'); return; }
    if (!window.confirm('Baixar o cofre cifrado do Drive e substituir o cofre local atual? A senha será usada apenas pela API local para validar o arquivo; a cópia do Drive não será removida.')) return;
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const blob = await baixarSincronizacaoGoogleDrive(driveSyncContaId, driveSyncPastaId, 'cofre');
      if (!blob) throw new Error('Ainda não existe um cofre compartilhado neste Drive.');
      const estado = await restaurarBackupGoogleDriveVault(blob, driveSenha);
      setDriveState(estado);
      setDriveInventarios({});
      setDriveAviso('Cofre cifrado restaurado e desbloqueado neste dispositivo. Será necessário reautorizar contas se o Google revogou seus refresh tokens.');
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Falha ao restaurar o cofre cifrado.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const prepararAcaoArquivoDrive = async (
    conta: GoogleDriveAccount,
    arquivo: { id: string; nome: string },
    acao: 'mover' | 'lixeira',
    pastaDestinoId = '',
  ) => {
    if (acao === 'mover' && !pastaDestinoId) {
      setDriveErro('Escolha a pasta de destino antes de preparar a movimentação.');
      return;
    }
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const { proposta } = await prepararAcaoGoogleDrive(conta.id, acao, arquivo.id, pastaDestinoId);
      const texto = acao === 'mover'
        ? `Proposta: mover “${proposta.nome}” para a pasta “${proposta.pasta_destino_nome}”. Confirmar esta movimentação?`
        : `Proposta: enviar “${proposta.nome}” à lixeira da conta ${conta.email_mascarado}? O arquivo não será apagado permanentemente. Confirmar?`;
      if (!window.confirm(texto)) {
        setDriveAviso('Ação cancelada. Nenhum arquivo foi alterado.');
        return;
      }
      const resultado = await confirmarAcaoGoogleDrive(proposta.ticket, acao);
      setDriveAviso(resultado.aviso);
      if (acao === 'lixeira') {
        setDriveInventarios((atuais) => {
          const inventarioAtual = atuais[conta.id];
          return inventarioAtual ? { ...atuais, [conta.id]: removerArquivoDoInventario(inventarioAtual, arquivo.id) } : atuais;
        });
        setDriveDuplicadosSelecionados((atuais) => ({
          ...atuais,
          [conta.id]: (atuais[conta.id] || []).filter((id) => id !== arquivo.id),
        }));
      } else {
        setDriveInventarios((atuais) => { const proximo = { ...atuais }; delete proximo[conta.id]; return proximo; });
      }
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui concluir a ação confirmada.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const prepararCopiaEntreContasDrive = async (
    contaOrigem: GoogleDriveAccount,
    arquivo: { id: string; nome: string },
  ) => {
    const contaDestinoId = driveContaCopiaDestino[contaOrigem.id] || '';
    const pastaDestinoId = drivePastaCopiaDestino[contaOrigem.id] || '';
    const contaDestino = driveState?.cofre.contas.find((item) => item.id === contaDestinoId);
    if (!contaDestino || contaDestino.id === contaOrigem.id || !pastaDestinoId) {
      setDriveErro('Escolha uma conta Google diferente e uma pasta inventariada nessa conta antes de preparar a cópia.');
      return;
    }
    setDriveOcupado(true);
    setDriveErro('');
    try {
      const { proposta } = await prepararCopiaGoogleDrive(contaOrigem.id, contaDestino.id, arquivo.id, pastaDestinoId);
      const tamanho = proposta.tamanho === null ? 'não informado' : `${proposta.tamanho.toLocaleString('pt-BR')} bytes`;
      const revisar = [
        `Revisão — cópia entre contas (a origem será mantida)`,
        `Arquivo: ${proposta.nome}`,
        `De: ${contaOrigem.email_mascarado}`,
        `Para: ${contaDestino.email_mascarado} · ${proposta.pasta_destino_nome}`,
        `Tipo: ${proposta.mime_type} · ${tamanho}`,
        `MD5: ${proposta.md5_checksum || 'não disponível'}`,
        '',
        'O Google fará a cópia server-side. O arquivo não será baixado para o PC. Confirmar agora?',
      ].join('\n');
      if (!window.confirm(revisar)) {
        setDriveAviso('Cópia cancelada na revisão. Nenhum arquivo foi alterado.');
        return;
      }
      const resultado = await confirmarAcaoGoogleDrive(proposta.ticket, 'copiar');
      setDriveAviso(resultado.aviso);
      setDriveInventarios((atuais) => {
        const proximos = { ...atuais };
        delete proximos[contaDestino.id];
        return proximos;
      });
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui preparar ou concluir a cópia confirmada.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const alterarSelecaoDuplicadoDrive = (
    contaId: string,
    arquivoId: string,
    selecionado: boolean,
    estenderSequencia = false,
  ) => {
    const inventario = driveInventarios[contaId];
    if (!inventario) return;
    const entradas = entradasDuplicadosVisiveis(inventario);
    const indiceAlvo = entradas.findIndex((item) => item.arquivo.id === arquivoId);
    if (indiceAlvo < 0) return;

    const atuais = new Set(driveDuplicadosSelecionados[contaId] || []);
    const ancoraId = driveUltimoDuplicadoSelecionado.current[contaId];
    const indiceAncora = estenderSequencia ? entradas.findIndex((item) => item.arquivo.id === ancoraId) : -1;
    const inicio = indiceAncora >= 0 ? Math.min(indiceAncora, indiceAlvo) : indiceAlvo;
    const fim = indiceAncora >= 0 ? Math.max(indiceAncora, indiceAlvo) : indiceAlvo;
    let limiteAtingido = false;
    let copiaPreservada = false;

    for (let indice = inicio; indice <= fim; indice += 1) {
      const { grupo, arquivo } = entradas[indice];
      if (!selecionado) {
        atuais.delete(arquivo.id);
        continue;
      }
      if (atuais.has(arquivo.id)) continue;
      if (atuais.size >= MAX_DUPLICADOS_POR_LOTE) {
        limiteAtingido = true;
        break;
      }
      const marcadosNoGrupo = grupo.arquivos.filter((item) => atuais.has(item.id)).length;
      if (marcadosNoGrupo + 1 >= grupo.arquivos.length) {
        copiaPreservada = true;
        continue;
      }
      atuais.add(arquivo.id);
    }

    driveUltimoDuplicadoSelecionado.current[contaId] = arquivoId;
    const ordemVisivel = entradas.map((item) => item.arquivo.id).filter((id) => atuais.has(id));
    setDriveDuplicadosSelecionados((estado) => ({ ...estado, [contaId]: ordemVisivel }));
    setDriveErro(limiteAtingido
      ? `Limite de ${MAX_DUPLICADOS_POR_LOTE} itens atingido; os demais não foram marcados.`
      : copiaPreservada ? 'Mantive uma cópia sem marcar em cada grupo.' : '');
  };

  const prepararLoteDuplicadosParaLixeira = async (conta: GoogleDriveAccount) => {
    const inventario = driveInventarios[conta.id];
    const ids = driveDuplicadosSelecionados[conta.id] || [];
    if (!inventario || ids.length < 2) {
      setDriveErro('Marque pelo menos duas cópias duplicadas para preparar o lote.');
      return;
    }
    if (ids.length > MAX_DUPLICADOS_POR_LOTE) {
      setDriveErro(`O limite é ${MAX_DUPLICADOS_POR_LOTE} itens por lote.`);
      return;
    }
    const selecionados = new Set(ids);
    if (inventario.duplicados.grupos.some((grupo) => grupo.arquivos.every((arquivo) => selecionados.has(arquivo.id)))) {
      setDriveErro('Mantenha ao menos uma cópia em cada grupo de duplicados.');
      return;
    }
    setDriveOcupado(true);
    setDriveErro('');
    setDriveAviso('');
    try {
      const { proposta } = await prepararLixeiraLoteGoogleDrive(conta.id, ids);
      setDrivePropostaLixeiraLote({ conta, proposta });
    } catch (erro) {
      setDriveErro(erro instanceof Error ? erro.message : 'Não consegui preparar a revisão do lote.');
    } finally {
      setDriveOcupado(false);
    }
  };

  const confirmarLoteDuplicadosParaLixeira = async () => {
    if (!drivePropostaLixeiraLote) return;
    const { conta, proposta } = drivePropostaLixeiraLote;
    setDriveOcupado(true);
    setDriveErro('');
    setDriveAviso('');
    try {
      const resultado = await confirmarLixeiraLoteGoogleDrive(proposta.ticket);
      const idsConfirmados = new Set(resultado.confirmados.map((item) => item.id));
      setDriveInventarios((atuais) => {
        const inventarioAtual = atuais[conta.id];
        if (!inventarioAtual) return atuais;
        const atualizado = resultado.confirmados.reduce(
          (estado, item) => removerArquivoDoInventario(estado, item.id),
          inventarioAtual,
        );
        return { ...atuais, [conta.id]: atualizado };
      });
      setDriveDuplicadosSelecionados((atuais) => ({
        ...atuais,
        [conta.id]: (atuais[conta.id] || []).filter((id) => !idsConfirmados.has(id)),
      }));
      setDrivePropostaLixeiraLote(null);
      if (resultado.falhas.length) {
        setDriveErro(`${resultado.aviso} Atualize o inventário antes de repetir os itens com falha ou resultado incerto. ${resultado.falhas.slice(0, 5).map((item) => `${item.nome}: ${item.erro}`).join(' · ')}`);
      } else {
        setDriveAviso(`${resultado.aviso} A conta e o inventário permaneceram abertos; uma cópia de cada grupo foi preservada.`);
      }
    } catch (erro) {
      setDrivePropostaLixeiraLote(null);
      setDriveErro(`Não consegui confirmar o resultado do lote. Atualize o inventário antes de tentar novamente. ${erro instanceof Error ? erro.message : ''}`);
    } finally {
      setDriveOcupado(false);
    }
  };

  const recarregarEstadoGitHub = useCallback(async () => {
    if (!backendOnline) {
      setGithubState(null);
      return;
    }
    try {
      const estado = await getGitHubState();
      setGithubState(estado);
      if (!estado.cofre.desbloqueado) {
        setGithubAppInfo(null);
        setGithubInstallations([]);
        setGithubInstallationId(null);
        setGithubRepos([]);
        setGithubSecrets([]);
      }
      setGithubErro('');
    } catch (erro) {
      setGithubState(null);
      setGithubErro(erro instanceof Error ? erro.message : 'O JARVIS GitHub só pode ser configurado neste computador.');
    }
  }, [backendOnline]);

  useEffect(() => { void recarregarEstadoGitHub(); }, [recarregarEstadoGitHub]);

  const carregarReposGitHub = async (installationId: number) => {
    const lista = await listarGitHubRepositories(installationId);
    setGithubRepos(lista);
    const alvo = githubState?.repo_android_inicial || 'vitor120956-max/Victor-Alexandre-';
    setGithubRepo((atual) => lista.find((item) => item.repositorio.toLowerCase() === atual.toLowerCase())?.repositorio
      || lista.find((item) => item.repositorio.toLowerCase() === alvo.toLowerCase())?.repositorio
      || lista[0]?.repositorio
      || '');
    return lista;
  };

  const recarregarSecretsGitHub = useCallback(async () => {
    if (!githubState?.cofre.desbloqueado || !githubInstallationId || !githubRepo) {
      setGithubSecrets([]);
      return;
    }
    try {
      setGithubSecrets(await listarGitHubSecrets(githubInstallationId, githubRepo));
      setGithubErro('');
    } catch (erro) {
      setGithubSecrets([]);
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui listar os nomes dos secrets.');
    }
  }, [githubState?.cofre.desbloqueado, githubInstallationId, githubRepo]);

  useEffect(() => { void recarregarSecretsGitHub(); }, [recarregarSecretsGitHub]);

  const criarCofreGitHub = async () => {
    if (githubSenha.length < MIN_SENHA_COFRE || githubSenha !== githubSenhaConfirmacao) {
      setGithubErro(githubSenha !== githubSenhaConfirmacao ? 'As duas senhas do cofre não coincidem.' : 'Use uma senha/frase de pelo menos 6 caracteres.');
      return;
    }
    setGithubOcupado(true);
    setGithubErro('');
    try {
      const estado = await criarGitHubVault(githubSenha, githubAppId, githubChavePrivada);
      setGithubState(estado);
      setGithubSenha('');
      setGithubSenhaConfirmacao('');
      setGithubAppId('');
      setGithubChavePrivada('');
      setGithubMostrarChave(false);
      setGithubAviso('Cofre criado e desbloqueado. Guarde a senha fora do e-mail; ela não pode ser recuperada pelo JARVIS.');
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui criar o cofre local.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const desbloquearCofreGitHub = async () => {
    setGithubOcupado(true);
    setGithubErro('');
    try {
      const estado = await desbloquearGitHubVault(githubSenha);
      setGithubState(estado);
      setGithubSenha('');
      setGithubAviso('Cofre desbloqueado apenas na memória deste servidor.');
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Senha incorreta ou cofre indisponível.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const bloquearCofreGitHub = async () => {
    setGithubOcupado(true);
    try {
      const estado = await bloquearGitHubVault();
      setGithubState(estado);
      setGithubAppInfo(null);
      setGithubInstallations([]);
      setGithubInstallationId(null);
      setGithubRepos([]);
      setGithubSecrets([]);
      setGithubSecretValue('');
      setGithubAviso('Cofre bloqueado; a chave privada e operações pendentes foram descartadas da sessão.');
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui bloquear o cofre.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const verificarAppGitHub = async () => {
    setGithubOcupado(true);
    setGithubErro('');
    try {
      const resultado = await testarGitHubApp();
      setGithubAppInfo(resultado.app);
      setGithubInstallations(resultado.instalacoes);
      const proprietario = githubState?.repo_android_inicial.split('/')[0]?.toLowerCase();
      const instalacao = resultado.instalacoes.find((item) => item.conta.toLowerCase() === proprietario) || resultado.instalacoes[0];
      if (!instalacao) {
        setGithubInstallationId(null);
        setGithubRepos([]);
        setGithubErro('A App foi autenticada, mas ainda não há instalação. Instale-a na conta do GitHub e escolha todos os repositórios.');
      } else {
        setGithubInstallationId(instalacao.id);
        await carregarReposGitHub(instalacao.id);
        setGithubAviso(`App verificada: ${resultado.app.nome || resultado.app.slug} · ${resultado.instalacoes.length} instalação(ões).`);
      }
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui verificar a GitHub App.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const selecionarInstalacaoGitHub = async (installationId: number) => {
    setGithubInstallationId(installationId);
    setGithubSecrets([]);
    setGithubOcupado(true);
    setGithubErro('');
    try {
      await carregarReposGitHub(installationId);
    } catch (erro) {
      setGithubRepos([]);
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui listar os repositórios da instalação.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const gravarSecretGitHub = async () => {
    if (!githubInstallationId || !githubRepo || !githubSecretName.trim() || !githubSecretValue) {
      setGithubErro('Escolha instalação, repositório, nome e valor antes de preparar o secret.');
      return;
    }
    const nome = githubSecretName.trim().toUpperCase();
    if (!window.confirm(`Preparar ${nome} para ${githubRepo}? O valor será enviado ao JARVIS local para cifragem e ainda NÃO será alterado no GitHub.`)) return;
    setGithubOcupado(true);
    setGithubErro('');
    let operacaoId = '';
    try {
      const preparada = await prepararGitHubSecret(githubInstallationId, githubRepo, nome, githubSecretValue);
      operacaoId = preparada.operacao_id;
      const confirmou = window.confirm(`CONFIRMAÇÃO FINAL\n\n${preparada.acao.toUpperCase()} o secret ${preparada.nome} em ${preparada.repo}?\n\nO GitHub receberá apenas o valor cifrado. Essa alteração não poderá ser desfeita automaticamente.`);
      if (!confirmou) {
        await cancelarGitHubSecret(operacaoId).catch(() => undefined);
        setGithubSecretValue('');
        setGithubAviso('Operação cancelada; nenhum secret foi alterado.');
        return;
      }
      await confirmarGitHubSecret(operacaoId);
      setGithubSecretValue('');
      setGithubAviso(`${nome} foi enviado ao GitHub cifrado. O valor não é recuperável pela API.`);
      await recarregarSecretsGitHub();
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui gravar o secret. Verifique a lista antes de tentar novamente.');
      if (operacaoId) await cancelarGitHubSecret(operacaoId).catch(() => undefined);
    } finally {
      setGithubOcupado(false);
    }
  };

  const apagarSecretGitHub = async (nome: string) => {
    if (!githubInstallationId || !githubRepo) return;
    if (!window.confirm(`Preparar a remoção de ${nome} em ${githubRepo}? Nenhuma alteração ocorrerá até a segunda confirmação.`)) return;
    setGithubOcupado(true);
    setGithubErro('');
    let operacaoId = '';
    try {
      const preparada = await prepararApagarGitHubSecret(githubInstallationId, githubRepo, nome);
      operacaoId = preparada.operacao_id;
      if (!window.confirm(`CONFIRMAÇÃO FINAL\n\nApagar ${preparada.nome} de ${preparada.repo}?`)) {
        await cancelarGitHubSecret(operacaoId).catch(() => undefined);
        setGithubAviso('Remoção cancelada; o secret continua no GitHub.');
        return;
      }
      await confirmarGitHubSecret(operacaoId);
      setGithubAviso(`${nome} removido de ${githubRepo}.`);
      await recarregarSecretsGitHub();
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui remover o secret.');
      if (operacaoId) await cancelarGitHubSecret(operacaoId).catch(() => undefined);
    } finally {
      setGithubOcupado(false);
    }
  };

  const baixarCofreGitHub = async () => {
    if (!window.confirm('Baixar agora o arquivo criptografado do cofre? Ele contém a chave privada cifrada, mas NÃO inclui a senha de abertura. Guarde os dois separadamente.')) return;
    setGithubOcupado(true);
    setGithubErro('');
    try {
      await baixarBackupGitHub();
      setGithubAviso('Backup criptografado baixado para este dispositivo. A senha não foi incluída.');
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui baixar o backup.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const restaurarCofreGitHub = async () => {
    if (!githubBackupFile || !githubBackupPassword) {
      setGithubErro('Escolha um arquivo de backup criptografado e digite a senha correspondente.');
      return;
    }
    if (!window.confirm('O backup restaurado substituirá o cofre local atual e desbloqueará a identidade contida nele. Continuar?')) return;
    setGithubOcupado(true);
    setGithubErro('');
    try {
      const estado = await restaurarBackupGitHub(githubBackupFile, githubBackupPassword);
      setGithubState(estado);
      setGithubBackupFile(null);
      setGithubBackupPassword('');
      setGithubAppInfo(null);
      setGithubInstallations([]);
      setGithubInstallationId(null);
      setGithubRepos([]);
      setGithubSecrets([]);
      setGithubAviso('Backup restaurado e cofre desbloqueado.');
    } catch (erro) {
      setGithubErro(erro instanceof Error ? erro.message : 'Não consegui restaurar o backup.');
    } finally {
      setGithubOcupado(false);
    }
  };

  const ligarToken = async () => {
    if (!tokenAtivo) return;
    setSalvandoToken(true);
    try {
      setTokensConector(await salvarConectorToken(tokenAtivo, tokenTexto, tokenEndereco));
      setTokenTexto('');
      const nome = tokensConector?.tokens.find((item) => item.id === tokenAtivo)?.nome || tokenAtivo;
      pushToast('Conector ligado', `${nome} guardado no .env. Clique em Testar para provar.`, 'success');
    } catch (erro) {
      pushToast('Não deu para ligar', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoToken(false);
    }
  };

  const recarregarConectores = useCallback(async () => {
    if (!backendOnline) {
      setConectores(null);
      return;
    }
    try {
      setConectores(await getConectores());
    } catch {
      setConectores(null);
    }
  }, [backendOnline]);

  useEffect(() => { void recarregarConectores(); }, [recarregarConectores]);

  const salvarEmail = async () => {
    setSalvandoEmail(true);
    try {
      const dados = await salvarEmailConector(emailUsuario, emailSenha, emailServidor);
      setConectores(dados);
      setEmailSenha('');
      pushToast('Caixa ligada', 'O JARVIS já pode triar seus e-mails, somente leitura.', 'success');
    } catch (erro) {
      pushToast('Não deu para ligar a caixa', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoEmail(false);
    }
  };

  const testarEmail = async () => {
    try {
      const prova = await testarEmailConector();
      pushToast('Caixa respondeu', prova.resumo, 'success');
      await recarregarConectores();
    } catch (erro) {
      pushToast('A caixa não respondeu', erro instanceof Error ? erro.message : undefined, 'warning');
    }
  };

  const esquecerEmail = async () => {
    try {
      setConectores(await esquecerEmailConector());
      pushToast('Caixa desconectada', 'Usuário e senha saíram do .env.', 'info');
    } catch (erro) {
      pushToast('Não deu para desconectar', erro instanceof Error ? erro.message : undefined, 'warning');
    }
  };

  // --- provedor ------------------------------------------------------------
  // 0.80.0 — “não dá para usar DeepSeek ou Claude de graça?” A resposta honesta
  // é uma lista: Groq, Google e os :free do OpenRouter são grátis; DeepSeek
  // direto e Claude são pagos. Quem decide é quem paga a conta — e vê o preço
  // aqui, antes de colar a chave.
  const [salvandoProvedor, setSalvandoProvedor] = useState(false);
  const [descobertos, setDescobertos] = useState<ModelosDescobertos | null>(null);
  const [buscandoModelos, setBuscandoModelos] = useState(false);

  const recarregarModelos = useCallback(async () => {
    if (!backendOnline) {
      setModelos(null);
      return;
    }
    try {
      const dados = await getModelosIA();
      setModelos(dados);
      setModeloEscolhido(dados.modelo || dados.padrao);
      setModeloLivre(dados.modelo && !dados.opcoes.some((item) => item.id === dados.modelo) ? dados.modelo : '');
    } catch {
      setModelos(null);
    }
  }, [backendOnline]);

  useEffect(() => { void recarregarModelos(); }, [recarregarModelos]);

  const usarProvedor = async (alvo: string) => {
    setSalvandoProvedor(true);
    try {
      const dados = await trocarProvedorIA(alvo);
      setModelos(dados);
      setModeloEscolhido(dados.modelo || dados.padrao);
      setModeloLivre('');
      setDescobertos(null);
      setTeste(null);
      await refreshBackend();
      const nome = dados.provedores?.find((item) => item.id === alvo)?.nome || alvo;
      pushToast('Provedor trocado', `Agora é ${nome}, com o modelo ${dados.modelo}.`, 'success');
    } catch (erro) {
      pushToast('Não deu para trocar o provedor', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoProvedor(false);
    }
  };

  const verModelosDaChave = async () => {
    setBuscandoModelos(true);
    try {
      const dados = await listarModelosDisponiveis();
      setDescobertos(dados);
      pushToast('Lista da sua chave', dados.resumo, 'success');
    } catch (erro) {
      setDescobertos(null);
      pushToast('Não deu para listar os modelos', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setBuscandoModelos(false);
    }
  };

  const usarModeloEspecifico = async (alvo: string) => {
    setSalvandoModelo(true);
    try {
      const dados = await salvarModeloIA(alvo);
      setModelos(dados);
      setModeloEscolhido(dados.modelo);
      setModeloLivre('');
      await refreshBackend();
      pushToast('Modelo trocado', `Agora respondendo com ${dados.modelo}.`, 'success');
    } catch (erro) {
      pushToast('Não deu para trocar o modelo', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoModelo(false);
    }
  };

  const usarModelo = async () => {
    const alvo = (modeloLivre.trim() || modeloEscolhido).trim();
    if (!alvo) {
      pushToast('Escolha um modelo', 'Selecione na lista ou digite o nome exato.', 'warning');
      return;
    }
    setSalvandoModelo(true);
    try {
      const dados = await salvarModeloIA(alvo);
      setModelos(dados);
      setModeloEscolhido(dados.modelo);
      setModeloLivre('');
      await refreshBackend();
      pushToast('Modelo trocado', `Agora respondendo com ${dados.modelo}. Vale na próxima mensagem.`, 'success');
    } catch (erro) {
      pushToast('Não deu para trocar o modelo', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoModelo(false);
    }
  };

  const recarregarChaves = useCallback(async () => {
    if (!backendOnline) {
      setChaves(null);
      return;
    }
    try {
      setChaves(await getChavesIA());
    } catch {
      setChaves(null);
    }
  }, [backendOnline]);

  useEffect(() => { void recarregarChaves(); }, [recarregarChaves]);

  useEffect(() => {
    if (chavesAbertas) campoChaves.current?.focus();
  }, [chavesAbertas]);

  const fecharChaves = () => {
    setChavesAbertas(false);
    setTextoChaves('');       // o texto colado não fica na memória da tela
    setMostrarTexto(false);
    setTeste(null);
  };

  const salvarChaves = async (eTestar: boolean) => {
    if (!textoChaves.trim()) {
      pushToast('Cole a chave primeiro', 'O campo está vazio.', 'warning');
      return;
    }
    setSalvandoChaves(true);
    setTeste(null);
    try {
      const estado = await salvarChavesIA(textoChaves, acrescentar);
      setChaves(estado);
      setTextoChaves('');
      pushToast(
        `${estado.quantidade} chave(s) guardada(s)`,
        estado.local ? 'Modelo local: chave não é usada.' : `Provedor ${estado.provedor || '—'} já respondendo, sem reiniciar.`,
        'success',
      );
      await refreshBackend();
      if (eTestar) {
        const resultado = await testarChavesIA();
        setTeste(resultado);
        pushToast(resultado.resumo, resultado.ok ? 'O cérebro está de pé.' : 'Veja chave por chave.', resultado.ok ? 'success' : 'warning');
      }
    } catch (erro) {
      pushToast('Não deu para gravar a chave', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoChaves(false);
    }
  };

  const testarAgora = async (indice?: number) => {
    setSalvandoChaves(true);
    try {
      const resultado = await testarChavesIA(indice);
      setTeste(resultado);
      pushToast(resultado.resumo, undefined, resultado.ok ? 'success' : 'warning');
    } catch (erro) {
      pushToast('O teste não rodou', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoChaves(false);
    }
  };

  const apagarTudo = async () => {
    setSalvandoChaves(true);
    try {
      const estado = await apagarChavesIA();
      setChaves(estado);
      setTeste(null);
      await refreshBackend();
      pushToast('Chaves apagadas', 'As skills locais continuam funcionando.', 'success');
    } catch (erro) {
      pushToast('Não deu para apagar', erro instanceof Error ? erro.message : undefined, 'warning');
    } finally {
      setSalvandoChaves(false);
    }
  };

  return (
    <div className="settings-page">
      <header className="page-heading"><div><span className="eyebrow">PREFERÊNCIAS DO NÚCLEO</span><h1>Configurações<span>.</span></h1><p>Ajuste o JARVIS ao seu jeito de trabalhar.</p></div><span className="saved-indicator"><Check size={14} /> Salvamento automático</span></header>
      <div className="settings-layout">
        <div className="settings-main">
          <section className="panel settings-section">
            <div className="settings-section-heading"><span><UserRound size={19} /></span><div><h2>Perfil</h2><p>Como o assistente deve se dirigir a você.</p></div></div>
            <label className="field settings-name-field"><span>Seu nome</span><input value={preferences.name} onChange={(event) => updatePreferences({ name: event.target.value.slice(0, 40) })} placeholder="Como quer ser chamado?" /></label>
          </section>
          <section className="panel settings-section ai-settings-section">
            <div className="settings-section-heading"><span><BrainCircuit size={19} /></span><div><h2>Inteligência generativa</h2><p>Provedor externo configurado exclusivamente no servidor.</p></div></div>
            <div className="ai-provider-status"><div><span className={aiStatus.configured && backendOnline ? 'skill-status active' : 'skill-status'}><i />{backendOnline ? aiStatus.configured ? 'CONFIGURADA' : 'NÃO CONFIGURADA' : 'API OFFLINE'}</span><strong>{backendOnline && aiStatus.configured ? aiStatus.provider : 'Comandos locais continuam disponíveis'}</strong></div>{backendOnline && aiStatus.configured && aiStatus.model && <code>{aiStatus.model}</code>}</div>
            <div className="setting-row"><div><strong>Usar IA para perguntas abertas</strong><p>Somente pedidos fora das skills locais são enviados ao provedor.</p></div><button className={`switch ${preferences.aiEnabled && aiStatus.configured ? 'switch-on' : ''}`} role="switch" aria-checked={preferences.aiEnabled && aiStatus.configured} disabled={!aiStatus.configured} onClick={() => updatePreferences({ aiEnabled: !preferences.aiEnabled })}><span /></button></div>
            <div className="setting-row"><div><strong>Compartilhar tarefas e notas como contexto</strong><p>Desativado por padrão. O histórico recente da conversa ainda é enviado nas chamadas de IA.</p></div><button className={`switch ${preferences.shareContextWithAI ? 'switch-on' : ''}`} role="switch" aria-checked={preferences.shareContextWithAI} disabled={!aiStatus.configured || !preferences.aiEnabled} onClick={() => updatePreferences({ shareContextWithAI: !preferences.shareContextWithAI })}><span /></button></div>
            <div className="chaves-card" id="chaves-de-ia">
              <h3 className="chaves-titulo"><KeyRound size={13} /> Chaves de IA</h3>
              <div className="chaves-topo">
                <div>
                  <strong>
                    {!backendOnline
                      ? 'API desligada'
                      : chaves && chaves.quantidade > 0
                        ? `${chaves.quantidade} chave${chaves.quantidade > 1 ? 's' : ''} guardada${chaves.quantidade > 1 ? 's' : ''}`
                        : 'Nenhuma chave guardada'}
                  </strong>
                  <p>
                    {chaves && chaves.quantidade > 0
                      ? `${chaves.provedor || 'Provedor'} · ${chaves.modelo || 'modelo não definido'}`
                      : 'Cole aqui as chaves do provedor. Elas ficam só no .env desta máquina.'}
                  </p>
                </div>
                <div className="chaves-botoes">
                  <button
                    className="button button-primary"
                    onClick={() => setChavesAbertas(true)}
                    disabled={!backendOnline || chaves?.podeEditar === false}
                    title={chaves?.podeEditar === false ? 'Só a própria máquina grava chave' : 'Colar as chaves'}
                  >
                    <KeyRound size={15} /> Colar chaves
                  </button>
                  {chaves && chaves.quantidade > 0 && (
                    <button className="button button-secondary" onClick={() => void testarAgora()} disabled={salvandoChaves}>
                      <Zap size={15} /> Testar
                    </button>
                  )}
                </div>
              </div>

              {chaves && chaves.quantidade > 0 && (
                <ul className="chaves-lista">
                  {chaves.mascaradas.map((mascarada, indice) => (
                    <li key={mascarada}>
                      <span>{indice + 1}</span>
                      <code>{mascarada}</code>
                    </li>
                  ))}
                </ul>
              )}

              {/* 0.79.0 — cota: o que o provedor respondeu por último em cada
                  chave. Sem isso, o aviso vermelho não tinha onde ser conferido. */}
              {aiStatus.saude && aiStatus.saude.situacao !== 'local' && aiStatus.saude.situacao !== 'sem_chave' && (
                <div className={`chaves-cota chaves-cota-${aiStatus.saude.situacao}`}>
                  <strong>{aiStatus.saude.resumo}</strong>
                  <ul>
                    {aiStatus.saude.chaves.map((item) => (
                      <li key={item.numero} className={`chave-${item.estado}`}>
                        <span>{item.estado === 'ok' ? <Check size={13} /> : '×'}</span>
                        chave {item.numero}:{' '}
                        {item.estado === 'no_limite'
                          ? `no limite do minuto (HTTP ${item.codigo})${item.retry_after ? `, tente em ${Math.round(item.retry_after)}s` : ''}`
                          : item.estado === 'recusada'
                            ? `recusada (HTTP ${item.codigo}) — troque esta chave`
                            : item.aperto === 'pedidos'
                              ? `restam ${item.restam_pedidos} de ${item.limite_pedidos} pedidos neste minuto`
                              : item.aperto === 'tokens'
                                ? `restam ${item.restam_tokens} de ${item.limite_tokens} tokens neste minuto`
                                : 'respondendo'}
                      </li>
                    ))}
                  </ul>
                  {aiStatus.saude.situacao !== 'ok' && <p>{aiStatus.saude.aviso}</p>}
                </div>
              )}

              {chaves && chaves.podeEditar === false && (
                <p className="ai-config-note">Esta tela está aberta em outro aparelho. A chave só é gravada na própria máquina.</p>
              )}

              {teste && (
                <div className="chaves-resultado">
                  {/* 0.79.2 — o resumo agora diz QUAL das três coisas aconteceu:
                      chave inválida, cota da conta, ou só o modelo fora do ar. */}
                  <strong>{teste.resumo}</strong>
                  {teste.modelo_sugerido && (
                    <button
                      className="button button-primary chaves-trocar-modelo"
                      onClick={() => void usarModeloEspecifico(teste.modelo_sugerido as string)}
                      disabled={salvandoModelo}
                    >
                      <Zap size={14} /> Usar {teste.modelo_sugerido}
                    </button>
                  )}
                  <ul>
                    {teste.resultados.map((item) => (
                      <li key={item.indice} className={item.ok ? 'chave-ok' : 'chave-falhou'}>
                        <span>{item.ok && !item.modelo_que_respondeu ? <Check size={13} /> : item.ok ? '!' : '×'}</span>
                        <div>
                          chave {item.indice}: {item.motivo}
                          {/* A frase do provedor: “tente em 12m34s — limite 100000, usado 100000”.
                              Sem ela, “HTTP 429” não diz se espera 30 s ou 8 h. */}
                          {item.detalhe ? <small className="chave-detalhe">{item.detalhe}</small> : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {/* 0.79.1 — o modelo é a segunda metade de “o cérebro”: a chave
                abre a porta, o modelo é quem responde. */}
            <div className="modelos-card" id="modelos-de-ia">
              <h3 className="chaves-titulo"><BrainCircuit size={13} /> Modelos de IA</h3>
              {modelos && !modelos.local && modelos.provedores && modelos.provedores.length > 0 && (
                <div className="provedores-bloco">
                  <div className="provedores-cabeca">
                    <span><Globe size={13} /> Provedor</span>
                    <strong>{modelos.provedor_nome || modelos.provedor || '—'}</strong>
                    {modelos.gratis && <em className={`provedor-selo ${modelos.gratis.startsWith('sim') ? 'selo-gratis' : 'selo-pago'}`}>{modelos.gratis}</em>}
                  </div>
                  <div className="provedores-lista">
                    {modelos.provedores.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className={`provedor-chip ${item.atual ? 'provedor-atual' : ''}`}
                        onClick={() => void usarProvedor(item.id)}
                        disabled={salvandoProvedor || item.atual || !backendOnline || chaves?.podeEditar === false}
                        title={item.nota}
                      >
                        <strong>{item.nome}</strong>
                        <span className={item.gratis.startsWith('sim') ? 'selo-gratis' : 'selo-pago'}>{item.gratis}</span>
                      </button>
                    ))}
                  </div>
                  <p className="provedores-nota">
                    {modelos.provedores.find((item) => item.id === modelos.provedor_id)?.resumo
                      || 'Escolha acima. A chave é do provedor: ao trocar, as chaves do anterior ficam guardadas.'}
                  </p>
                </div>
              )}
              <p className="modelos-resumo">
                {modelos?.local
                  ? 'Modelo local: não há catálogo — o modelo é o arquivo .gguf que o llama-server carrega.'
                  : 'A chave abre a porta; o modelo é quem responde. Grande entende melhor e gasta mais cota; pequeno responde rápido e rende muito mais. Cada modelo tem a sua cota: quando um estoura, trocar de modelo renova.'}
              </p>
              {modelos && !modelos.local && (
                <>
                  <label className="field">
                    <span>Modelo do provedor</span>
                    <select value={modeloEscolhido} onChange={(event) => setModeloEscolhido(event.target.value)}>
                      {modelos.opcoes.map((opcao) => (
                        <option key={opcao.id} value={opcao.id}>{opcao.nome} — {opcao.perfil}</option>
                      ))}
                      {modeloEscolhido && !modelos.opcoes.some((item) => item.id === modeloEscolhido) && (
                        <option value={modeloEscolhido}>{modeloEscolhido} (fora da lista)</option>
                      )}
                    </select>
                  </label>
                  <p className="modelos-detalhe">
                    {modelos.opcoes.find((item) => item.id === modeloEscolhido)?.quando
                      || 'Modelo fora da lista: confira o nome no painel do provedor.'}
                  </p>
                </>
              )}
              <label className="field">
                <span>Ou o nome exato do modelo {modelos?.local ? '(arquivo .gguf)' : ''}</span>
                <input
                  value={modeloLivre}
                  onChange={(event) => setModeloLivre(event.target.value)}
                  placeholder={modelos?.modelo || 'ex.: llama-3.3-70b-versatile'}
                  maxLength={120}
                />
              </label>
              <div className="modelos-acoes">
                <button className="button button-primary" onClick={() => void usarModelo()} disabled={!backendOnline || salvandoModelo}>
                  <Zap size={15} /> {salvandoModelo ? 'Gravando…' : 'Usar este modelo'}
                </button>
                {!modelos?.local && (
                  <button className="button button-secondary" onClick={() => void verModelosDaChave()} disabled={!backendOnline || buscandoModelos || (chaves?.quantidade ?? 0) === 0}>
                    <Database size={15} /> {buscandoModelos ? 'Consultando…' : 'Ver modelos da minha chave'}
                  </button>
                )}
                <button className="button button-secondary" onClick={() => { setModeloLivre(''); setModeloEscolhido(modelos?.padrao || ''); }} disabled={salvandoModelo}>
                  <RotateCcw size={15} /> Voltar ao padrão
                </button>
              </div>
              {descobertos && descobertos.modelos.length > 0 && (
                <div className="modelos-descobertos">
                  <strong>{descobertos.resumo}</strong>
                  <p className="modelos-nota">Clique para usar. “:free” é o que não cobra nada.</p>
                  <div className="descobertos-lista">
                    {descobertos.modelos.slice(0, 40).map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className={`descoberto-chip ${item.id === modelos?.modelo ? 'provedor-atual' : ''}`}
                        onClick={() => { setModeloLivre(item.id); setModeloEscolhido(item.id); }}
                        title={item.gratis ? 'Grátis' : 'Cobra por token'}
                      >
                        <code>{item.id}</code>
                        {item.gratis && <span className="selo-gratis">grátis</span>}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <p className="modelos-nota">
                A cota de cada modelo é do provedor e muda. Se um nome sair do ar, o botão <strong>Testar</strong> das chaves mostra o erro na hora.
              </p>
            </div>

            {/* 0.81.0 — conectores: Gmail, WhatsApp e sites. Cada um com o nível
                declarado, porque prometer “acesso total” e entregar link é o
                tipo de mentira que já custou versão neste projeto. */}
            <div className="conectores-card" id="conectores">
              <h3 className="chaves-titulo"><Link2 size={13} /> Conectores</h3>
              <p className="modelos-resumo">
                {conectores?.resumo || 'Lendo o estado dos conectores…'}
              </p>
              {conectores && (
                <>
                  <ul className="conectores-lista">
                    {conectores.conectores.map((item) => (
                      <li key={item.id} className={item.pronto ? 'conector-pronto' : 'conector-parado'}>
                        <div className="conector-cabeca">
                          <strong>{item.nome}</strong>
                          <span className={`provedor-selo ${item.pronto ? 'selo-gratis' : 'selo-pago'}`}>{item.nivel}</span>
                          <em className="conector-custo">grátis: {item.gratis}</em>
                        </div>
                        <p>{item.como}</p>
                        <small>{item.pronto ? item.precisa : `Falta: ${item.precisa}`}</small>
                      </li>
                    ))}
                  </ul>

                  <div className="conector-email">
                    <h4><Inbox size={13} /> Sua caixa de e-mail {conectores.email_configurado ? '(ligada)' : '(desligada)'}</h4>
                    <p className="modelos-nota">
                      Senha de app, não a senha normal. No Gmail: <code>myaccount.google.com/apppasswords</code>
                      {' '}(precisa de verificação em duas etapas ligada). O JARVIS entra por IMAP em modo
                      somente leitura: nada é marcado como lido, apagado ou enviado.
                    </p>
                    <div className="conector-campos">
                      <label className="field">
                        <span>E-mail</span>
                        <input
                          value={emailUsuario}
                          onChange={(event) => setEmailUsuario(event.target.value)}
                          placeholder={conectores.conectores.find((item) => item.id === 'email')?.usuario || 'seuemail@gmail.com'}
                          autoComplete="off"
                          maxLength={200}
                        />
                      </label>
                      <label className="field">
                        <span>Senha de app</span>
                        <input
                          type="password"
                          value={emailSenha}
                          onChange={(event) => setEmailSenha(event.target.value)}
                          placeholder="16 letras, sem espaços"
                          autoComplete="off"
                          maxLength={200}
                        />
                      </label>
                      <label className="field">
                        <span>Servidor (opcional)</span>
                        <input
                          value={emailServidor}
                          onChange={(event) => setEmailServidor(event.target.value)}
                          placeholder={conectores.conectores.find((item) => item.id === 'email')?.servidor || 'imap.gmail.com'}
                          autoComplete="off"
                          maxLength={120}
                        />
                      </label>
                    </div>
                    <div className="modelos-acoes">
                      <button
                        className="button button-primary"
                        onClick={() => void salvarEmail()}
                        disabled={!backendOnline || salvandoEmail || conectores.podeEditar === false || emailUsuario.length < 5 || emailSenha.length < 8}
                      >
                        <Link2 size={15} /> {salvandoEmail ? 'Ligando…' : 'Ligar a caixa'}
                      </button>
                      {conectores.email_configurado && (
                        <>
                          <button className="button button-secondary" onClick={() => void testarEmail()}>
                            <Zap size={15} /> Testar
                          </button>
                          <button className="button button-ghost" onClick={() => void esquecerEmail()}>
                            <Trash2 size={15} /> Desconectar
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                  {/* 0.82.0 — “conectores igual ao do Arena”: por token pessoal,
                      que é o mesmo resultado de OAuth sem registrar aplicativo. */}
                  {tokensConector && (
                    <div className="conectores-tokens">
                      <h4><Link2 size={13} /> Serviços com token pessoal</h4>
                      <p className="modelos-nota">{tokensConector.nota}</p>
                      <ul className="tokens-lista">
                        {tokensConector.tokens.map((item) => (
                          <li key={item.id} className={item.pronto ? 'conector-pronto' : ''}>
                            <div className="conector-cabeca">
                              <strong>{item.nome}</strong>
                              <span className={`provedor-selo ${item.pronto ? 'selo-gratis' : 'selo-pago'}`}>
                                {item.pronto ? item.mascara : 'sem token'}
                              </span>
                            </div>
                            <small>{item.onde}</small>
                            <div className="tokens-acoes">
                              <button
                                className="button button-ghost"
                                onClick={() => { setTokenAtivo(item.id); setTokenEndereco(''); }}
                              >
                                {item.pronto ? 'Trocar token' : 'Colar token'}
                              </button>
                              {item.pronto && (
                                <>
                                  <button
                                    className="button button-secondary"
                                    onClick={() => void testarConectorToken(item.id).then((prova) => pushToast(`${item.nome} respondeu`, prova.resumo, 'success')).catch((erro) => pushToast(`${item.nome} recusou`, erro instanceof Error ? erro.message : undefined, 'warning'))}
                                  >
                                    <Zap size={14} /> Testar
                                  </button>
                                  <button
                                    className="button button-ghost"
                                    onClick={() => void esquecerConectorToken(item.id).then(setTokensConector).catch(() => undefined)}
                                  >
                                    <Trash2 size={14} /> Esquecer
                                  </button>
                                </>
                              )}
                            </div>
                          </li>
                        ))}
                      </ul>
                      {tokenAtivo && (
                        <div className="tokens-colar">
                          <label className="field">
                            <span>Token do {tokensConector.tokens.find((item) => item.id === tokenAtivo)?.nome}</span>
                            <input
                              type="password"
                              value={tokenTexto}
                              onChange={(event) => setTokenTexto(event.target.value)}
                              placeholder="cole aqui, não aparece na tela"
                              autoComplete="off"
                              maxLength={400}
                            />
                          </label>
                          {tokensConector.tokens.find((item) => item.id === tokenAtivo)?.precisa_endereco && (
                            <label className="field">
                              <span>Endereço do projeto</span>
                              <input
                                value={tokenEndereco}
                                onChange={(event) => setTokenEndereco(event.target.value)}
                                placeholder="https://xxxx.supabase.co"
                                autoComplete="off"
                                maxLength={200}
                              />
                            </label>
                          )}
                          <div className="modelos-acoes">
                            <button
                              className="button button-primary"
                              onClick={() => void ligarToken()}
                              disabled={salvandoToken || tokenTexto.length < 8 || (tokensConector.tokens.find((item) => item.id === tokenAtivo)?.precisa_endereco === true && tokenEndereco.length < 12)}
                            >
                              <Check size={15} /> {salvandoToken ? 'Gravando…' : 'Guardar token'}
                            </button>
                            <button className="button button-ghost" onClick={() => { setTokenAtivo(''); setTokenTexto(''); }}>
                              Cancelar
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                  <p className="modelos-nota">{conectores.nota}</p>
                </>
              )}
            </div>
          </section>
          <section className="panel settings-section github-settings-section drive-accounts-section">
            <div className="settings-section-heading">
              <span><Database size={19} /></span>
              <div><h2>Google Drive · até 20 contas</h2><p>Conecte contas Google adicionais por consentimento oficial, até o limite local de 20.</p></div>
            </div>
            {androidDriveDisponivel() ? (
              <AndroidDriveSyncPanel />
            ) : !backendOnline ? (
              <div className="github-inline-note">API offline. Conecte a API do JARVIS neste computador para autorizar o Drive ou sincronizar pelo servidor.</div>
            ) : !driveState ? (
              <div className="github-inline-note">{driveErro || 'Verificando o cofre local do Drive…'}</div>
            ) : (
              <>
                <p className="modelos-nota">O Google solicitará acesso ao conteúdo e à gestão do Drive. O inventário continua somente leitura até você pedir uma ação: antes de mover, o JARVIS mostra o arquivo e o destino; para apagar, ele só pode enviar o item à lixeira e pede sua confirmação explícita. Nenhuma alteração é automática.</p>
                {driveErro && <div className="github-inline-error" role="alert">{driveErro}</div>}
                {driveAviso && <div className="github-inline-note" role="status">{driveAviso}</div>}
                {!driveState.oauth_configurado && (
                  <div className="github-vault-setup">
                    <div className="github-inline-note">OAuth ainda não configurado. Para evitar copiar segredos, selecione o JSON OAuth que você baixou do Google Cloud. O JARVIS envia o arquivo somente à API local, guarda as credenciais no perfil local do Windows e não mostra o Client Secret nem conecta uma conta nesta etapa.</div>
                    <label className="field"><span>JSON OAuth do Google Cloud (Aplicativo da Web)</span><input ref={driveOAuthJsonInput} type="file" accept=".json,application/json" onChange={(event) => setDriveOAuthJson(event.target.files?.[0] || null)} disabled={driveOcupado} /></label>
                    <div className="modelos-acoes"><button className="button button-secondary" onClick={() => void importarConfiguracaoOAuthDrive()} disabled={driveOcupado || !driveOAuthJson}><KeyRound size={14} /> {driveOcupado ? 'Importando localmente…' : 'Configurar OAuth local'}</button></div>
                    <p className="modelos-nota">As credenciais ficam no perfil local do Windows (AppData Local), fora desta pasta do JARVIS, que pode estar no pendrive ou sincronizada. O JSON precisa conter o callback `http://127.0.0.1:8000/api/drive/oauth/callback`. Importar credenciais não autoriza nenhuma conta nem altera o Drive.</p>
                  </div>
                )}
                {!driveState.cofre.existe || !driveState.cofre.desbloqueado ? (
                  <div className="github-vault-setup">
                    <div className="github-setup-note">
                      <strong>{driveState.cofre.existe ? 'Desbloquear cofre local do Drive' : 'Criar cofre local do Drive'}</strong>
                      <p>Refresh tokens ficam cifrados localmente com AES-256-GCM. A senha não é enviada ao Google e não é recuperável.</p>
                      <label className="field"><span>Frase-senha local (mínimo 6 caracteres; recomenda-se maior)</span><input type="password" value={driveSenha} onChange={(event) => setDriveSenha(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>
                      {!driveState.cofre.existe && <label className="field"><span>Repita a frase-senha</span><input type="password" value={driveSenhaConfirmacao} onChange={(event) => setDriveSenhaConfirmacao(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>}
                      {driveSenha.length > 0 && driveSenha.length < MIN_SENHA_COFRE && <div className="github-inline-error" role="alert">Digite pelo menos 6 caracteres para habilitar o botão.</div>}
                      {!driveState.cofre.existe && driveSenhaConfirmacao.length > 0 && driveSenha !== driveSenhaConfirmacao && <div className="github-inline-error" role="alert">As duas frases-senha estão diferentes. Digite a mesma nos dois campos.</div>}
                      <button className="button button-primary" onClick={() => void criarOuDesbloquearDriveVault()} disabled={driveOcupado || driveSenha.length < MIN_SENHA_COFRE || (!driveState.cofre.existe && driveSenha !== driveSenhaConfirmacao)}><KeyRound size={14} /> {driveOcupado ? 'Aguarde…' : driveState.cofre.existe ? 'Desbloquear cofre' : 'Criar cofre cifrado'}</button>
                    </div>
                  </div>
                ) : (
                  <div className="conectores-card">
                    <div className="settings-section-heading"><div><strong>Cofre local desbloqueado</strong><p>{driveState.cofre.contas.length} de {driveState.cofre.limite} contas conectadas.</p></div><button className="button button-ghost" onClick={() => void bloquearDriveVault()} disabled={driveOcupado}>Bloquear</button></div>
                    {driveState.cofre.contas.length >= 2 && <div className="github-setup-note drive-sync-panel">
                      <strong>Inventariar contas antes de consolidar</strong>
                      <p>Compara metadados das contas conectadas, agrupa documentos, imagens e arquivos por tipo/data de envio (createdTime) e encontra duplicados binários exatos (MD5 + tamanho + tipo). Google Docs/Sheets/Slides sem hash ficam sinalizados como não verificados. Esta etapa é só leitura: não copia, move nem apaga nada.</p>
                      <button className="button button-secondary" onClick={() => void analisarContasDrive()} disabled={driveOcupado}>{driveOcupado ? 'Analisando…' : 'Analisar todas as contas conectadas'}</button>
                      {driveInventarioGlobal && <div className="drive-inventory-result">
                        <strong>{driveInventarioGlobal.inventario.quantidade.toLocaleString('pt-BR')} itens · {driveInventarioGlobal.contas.length} contas · {driveInventarioGlobal.duplicados.quantidade_grupos} grupo(s) de duplicados exatos</strong>
                        <p>{driveInventarioGlobal.aviso} {driveInventarioGlobal.inventario.truncado || driveInventarioGlobal.inventario.busca_incompleta ? 'A listagem pode estar incompleta; não use como base de migração até resolver isso.' : ''}</p>
                        <ul>{Object.entries(driveInventarioGlobal.organizacao.destinos).map(([destino, quantidade]) => <li key={destino}>{destino}: {quantidade.toLocaleString('pt-BR')}</li>)}</ul>
                        {driveInventarioGlobal.duplicados.grupos.slice(0, 10).map((grupo) => <p key={`${grupo.checksum_md5}-${grupo.mime_type}`}><strong>Duplicado exato ({grupo.quantidade}):</strong> {grupo.arquivos.map((arquivo) => `${arquivo.nome} — ${arquivo.conta_rotulo || 'conta'} ${arquivo.email_mascarado || ''}`).join(' · ')}</p>)}
                        {driveInventarioGlobal.duplicados.grupos_truncados && <p>Há mais grupos de duplicados; a prévia mostra os primeiros 100, com 10 nesta tela.</p>}
                        <p>Não movi nada. A migração só poderá ser preparada depois de conferir esta análise; arquivos sem hash não são declarados únicos.</p>
                      </div>}
                    </div>}
                    <div className="github-setup-note drive-sync-panel">
                      <strong>Cópia cifrada manual entre dispositivos</strong>
                      <p>O JARVIS guarda apenas dois arquivos cifrados na pasta que você escolher. A cópia do workspace é cifrada neste navegador; o arquivo do cofre OAuth já chega cifrado. É cópia manual, não sincronização contínua nem mesclagem automática. Cada envio pede confirmação; restaurar dados substitui o estado local. Mantenha as frases-senha fora do Drive.</p>
                      <label className="field"><span>Conta Google usada para sincronizar</span><select value={driveSyncContaId} onChange={(event) => { setDriveSyncContaId(event.target.value); setDriveSyncPastaId(''); }}><option value="">Escolha uma conta vinculada</option>{driveState.cofre.contas.filter((conta) => conta.escopos.includes('https://www.googleapis.com/auth/drive')).map((conta) => <option key={conta.id} value={conta.id}>{nomeSlotGoogleDrive(conta.rotulo)} · {conta.email_mascarado}</option>)}</select></label>
                      <label className="field"><span>Pasta compartilhada do Drive</span><select value={driveSyncPastaId} onChange={(event) => setDriveSyncPastaId(event.target.value)} disabled={!driveSyncContaId}><option value="">{driveInventarios[driveSyncContaId]?.pastas.length ? 'Escolha a mesma pasta no Android' : 'Rode o inventário da conta e escolha uma pasta'}</option>{(driveInventarios[driveSyncContaId]?.pastas || []).map((pasta) => <option key={pasta.id} value={pasta.id}>{pasta.nome} · {pasta.id.slice(0, 8)}</option>)}{driveSyncPastaCriada?.contaId === driveSyncContaId && !driveInventarios[driveSyncContaId]?.pastas.some((pasta) => pasta.id === driveSyncPastaCriada.id) && <option value={driveSyncPastaCriada.id}>{driveSyncPastaCriada.nome} · criada agora</option>}</select></label>
                      <div className="modelos-acoes"><button className="button button-secondary" onClick={() => void criarPastaSincronizacaoDrive()} disabled={driveOcupado || !driveSyncContaId}><FolderOpen size={14} /> Criar/reutilizar JARVIS-SYNC-TEST</button></div>
                      {driveSyncContaId && !driveInventarios[driveSyncContaId] && <p className="modelos-nota">Use “Criar/reutilizar” para criar a pasta na raiz do Meu Drive ou rode o inventário para selecionar uma existente. No Android, escolha exatamente essa pasta pelo seletor Google Drive.</p>}
                      {driveState.cofre.contas.length > 0 && !driveState.cofre.contas.some((conta) => conta.escopos.includes('https://www.googleapis.com/auth/drive')) && <p className="modelos-nota">Nenhuma conta tem o escopo amplo necessário. Desconecte uma conta antiga e autorize-a novamente.</p>}
                      <label className="field"><span>Frase-senha de sincronização (mínimo 6 caracteres)</span><input type="password" value={driveSyncSenha} onChange={(event) => setDriveSyncSenha(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>
                      <label className="field"><span>Repita a frase-senha para conferir</span><input type="password" value={driveSyncSenhaConfirmacao} onChange={(event) => setDriveSyncSenhaConfirmacao(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>
                      <div className="modelos-acoes"><button className="button button-secondary" onClick={() => void sincronizarDadosJarvisDrive()} disabled={driveOcupado || !driveSyncContaId || !driveSyncPastaId || driveSyncSenha.length < 6 || driveSyncSenha !== driveSyncSenhaConfirmacao}>Enviar dados JARVIS cifrados</button><button className="button button-secondary" onClick={() => void restaurarDadosJarvisDrive()} disabled={driveOcupado || !driveSyncContaId || !driveSyncPastaId || driveSyncSenha.length < 6}>Restaurar dados do Drive</button></div>
                      <div className="modelos-acoes"><button className="button button-ghost" onClick={() => void sincronizarCofreDrive()} disabled={driveOcupado || !driveSyncContaId || !driveSyncPastaId}>Enviar cofre OAuth cifrado</button><button className="button button-ghost" onClick={() => void restaurarCofreDrive()} disabled={driveOcupado || !driveSyncContaId || !driveSyncPastaId || driveSenha.length < MIN_SENHA_COFRE}>Restaurar cofre OAuth</button></div>
                      <p className="modelos-nota">O cofre usa sua própria senha, nunca enviada junto ao arquivo. O JARVIS Android autônomo acessa apenas a pasta que você selecionar no seletor seguro do Android; no PC, selecione aqui exatamente a mesma pasta. O consentimento Android não entrega tokens Google ao JARVIS.</p>
                    </div>
                    <div className="github-setup-note drive-sync-panel">
                      <strong>Como os espaços das contas são escolhidos</strong>
                      <p>Os cartões “Conta pessoal”, “JARVIS · memória e processos” e “JARVIS · arquivos e histórico” são posições escolhidas no momento da autorização; o JARVIS não classifica contas pelo conteúdo. Se uma conta aparece como “Conta adicional 4”, ela foi autorizada nesse cartão. Para preencher os espaços JARVIS, autorize as outras contas pelos botões dentro dos cartões correspondentes. Cada e-mail Google só pode ocupar um cartão deste cofre; desconectar remove a autorização salva no JARVIS, não os arquivos do Drive.</p>
                    </div>
                    <ul className="conectores-lista">
                      {slotsGoogleDrive(driveState.cofre).map((slot) => {
                        const conta = driveState.cofre.contas.find((item) => item.rotulo === slot.rotulo);
                        const inventario = conta ? driveInventarios[conta.id] : undefined;
                        return <li key={slot.rotulo}>
                          <div><strong>{slot.nome}</strong><p>{conta ? `${conta.email_mascarado} · ${conta.escopos.includes('https://www.googleapis.com/auth/drive') ? 'Drive autorizado' : 'reconecte para autorizar leitura e gestão'}` : slot.objetivo}</p></div>
                          <div className="modelos-acoes">
                            {conta ? <>
                              <button className="button button-secondary" onClick={() => void inventariarContaDrive(conta)} disabled={driveOcupado || !conta.escopos.includes('https://www.googleapis.com/auth/drive')}><Database size={14} /> Inventário somente leitura</button>
                              <button className="button button-ghost" onClick={() => void desconectarContaDrive(conta)} disabled={driveOcupado}><Trash2 size={14} /> Desconectar</button>
                            </> : <button className="button button-secondary" onClick={() => void conectarContaDrive(slot.rotulo)} disabled={driveOcupado || !driveState.oauth_configurado || driveState.cofre.contas.length >= driveState.cofre.limite}><Link2 size={14} /> Autorizar conta</button>}
                          </div>
                          {conta && !conta.escopos.includes('https://www.googleapis.com/auth/drive') && <p className="modelos-nota">Esta conta foi autorizada antes para metadados. Para ampliar o acesso, desconecte-a explicitamente e autorize-a novamente pelo Google.</p>}
                          {conta && inventario && <div className="github-setup-note drive-inventory-result">
                            <strong>Prévia: {inventario.inventario.quantidade.toLocaleString('pt-BR')} arquivos</strong>
                            <p>{inventario.inventario.truncado ? 'A lista foi limitada; rode novamente com outro teto antes de concluir um inventário completo.' : 'Inventário completo'}. {inventario.inventario.busca_incompleta ? 'O Google marcou a busca como incompleta.' : ''} Nada foi movido nem excluído.</p>
                            <p>Destinos sugeridos por categoria e mês (prévia somente leitura):</p>
                            <ul>{Object.entries(inventario.organizacao.destinos).map(([destino, quantidade]) => <li key={destino}>{destino}: {quantidade.toLocaleString('pt-BR')}</li>)}</ul>
                            {inventario.pastas.length > 0 && <label className="field"><span>Pasta para movimentações solicitadas</span><select value={drivePastaDestino[conta.id] || ''} onChange={(event) => setDrivePastaDestino((atuais) => ({ ...atuais, [conta.id]: event.target.value }))}><option value="">Escolha uma pasta do Drive</option>{inventario.pastas.map((pasta) => <option key={pasta.id} value={pasta.id}>{pasta.nome}</option>)}</select></label>}
                            {driveState && driveState.cofre.contas.filter((destino) => destino.id !== conta.id && destino.escopos.includes('https://www.googleapis.com/auth/drive')).length > 0 && <div className="drive-sync-panel github-setup-note">
                              <strong>Cópia server-side para outra conta</strong>
                              <p>Escolha explicitamente a conta e a pasta. O Google precisa permitir que a conta de destino acesse o arquivo de origem; se não permitir, compartilhe-o no Google Drive e prepare novamente. A origem permanece intacta.</p>
                              <label className="field"><span>Conta de destino</span><select value={driveContaCopiaDestino[conta.id] || ''} onChange={(event) => { const id = event.target.value; setDriveContaCopiaDestino((atuais) => ({ ...atuais, [conta.id]: id })); setDrivePastaCopiaDestino((atuais) => ({ ...atuais, [conta.id]: '' })); }}><option value="">Selecione outra conta conectada</option>{driveState.cofre.contas.filter((destino) => destino.id !== conta.id && destino.escopos.includes('https://www.googleapis.com/auth/drive')).map((destino) => <option key={destino.id} value={destino.id}>{nomeSlotGoogleDrive(destino.rotulo)} · {destino.email_mascarado}</option>)}</select></label>
                              {(() => { const id = driveContaCopiaDestino[conta.id] || ''; const invDestino = driveInventarios[id]; return <label className="field"><span>Pasta de destino</span><select value={drivePastaCopiaDestino[conta.id] || ''} onChange={(event) => setDrivePastaCopiaDestino((atuais) => ({ ...atuais, [conta.id]: event.target.value }))} disabled={!id || !invDestino}><option value="">{id ? (invDestino ? 'Selecione uma pasta inventariada' : 'Faça inventário da conta de destino') : 'Selecione a conta primeiro'}</option>{(invDestino?.pastas || []).map((pasta) => <option key={pasta.id} value={pasta.id}>{pasta.nome}</option>)}</select></label>; })()}
                              {driveContaCopiaDestino[conta.id] && !driveInventarios[driveContaCopiaDestino[conta.id]] && <p>Para listar pastas, volte ao cartão da conta de destino e rode “Inventário somente leitura”.</p>}
                            </div>}
                            <p>Arquivos no inventário: {inventario.organizacao.itens.length} exibidos, ordenados pela sugestão. Ler conteúdo ou mover exige sua ação; cada movimento mostra o arquivo e o destino antes de confirmar.</p>
                            <ul>{inventario.organizacao.itens.slice(0, 20).map((arquivo) => <li key={arquivo.id}><strong>{arquivo.nome}</strong> · {arquivo.destino_sugerido}<div className="modelos-acoes"><button className="button button-ghost" onClick={() => window.open(`/api/drive/accounts/${encodeURIComponent(conta.id)}/files/${encodeURIComponent(arquivo.id)}/content`, '_blank', 'noopener,noreferrer')} disabled={driveOcupado}>Ler/baixar conteúdo</button><button className="button button-secondary" onClick={() => void prepararAcaoArquivoDrive(conta, arquivo, 'mover', drivePastaDestino[conta.id] || '')} disabled={driveOcupado || !drivePastaDestino[conta.id]}>Preparar movimentação</button><button className="button button-secondary" onClick={() => void prepararCopiaEntreContasDrive(conta, arquivo)} disabled={driveOcupado || !driveContaCopiaDestino[conta.id] || !drivePastaCopiaDestino[conta.id]}>Revisar cópia para outra conta</button></div></li>)}</ul>
                            {inventario.organizacao.itens.length > 20 && <p>A lista mostra os primeiros 20 itens de até 200 resultados. Revise e rode outro inventário antes de continuar.</p>}
                            <p>Duplicados exatos: {inventario.duplicados.quantidade_grupos} grupo(s), {inventario.duplicados.quantidade_itens} arquivo(s) candidato(s). Só hash MD5, tamanho e MIME idênticos entram na lista; documentos nativos sem hash são ignorados ({inventario.duplicados.ignorados.sem_hash}).</p>
                            {inventario.duplicados.grupos.length > 0 && <>
                              <ul>{gruposDuplicadosVisiveis(inventario).map(({ grupo, arquivos }) => <li key={`${grupo.checksum_md5}-${grupo.mime_type}`}>
                                <strong>{grupo.arquivos.map((arquivo) => arquivo.nome).join(' · ')} ({grupo.quantidade} cópias)</strong>
                                <ul>{arquivos.map((arquivo) => {
                                  const idsSelecionados = driveDuplicadosSelecionados[conta.id] || [];
                                  const marcado = idsSelecionados.includes(arquivo.id);
                                  return <li key={arquivo.id}>
                                    <label className="drive-duplicate-check">
                                      <input
                                        type="checkbox"
                                        checked={marcado}
                                        disabled={driveOcupado || (!marcado && idsSelecionados.length >= MAX_DUPLICADOS_POR_LOTE)}
                                        onClick={(event) => { driveShiftDuplicado.current = event.shiftKey; }}
                                        onChange={(event) => {
                                          alterarSelecaoDuplicadoDrive(conta.id, arquivo.id, event.target.checked, driveShiftDuplicado.current);
                                          driveShiftDuplicado.current = false;
                                        }}
                                      />
                                      <span>Selecionar para o lote: {arquivo.nome}</span>
                                    </label>
                                    <button className="button button-ghost" onClick={() => void prepararAcaoArquivoDrive(conta, arquivo, 'lixeira')} disabled={driveOcupado}>Enviar esta cópia à lixeira…</button>
                                  </li>;
                                })}</ul>
                              </li>)}</ul>
                              <div className="modelos-acoes">
                                <span>{(driveDuplicadosSelecionados[conta.id] || []).length}/{MAX_DUPLICADOS_POR_LOTE} selecionados</span>
                                <button className="button button-secondary" onClick={() => void prepararLoteDuplicadosParaLixeira(conta)} disabled={driveOcupado || (driveDuplicadosSelecionados[conta.id] || []).length < 2}>Revisar lote para lixeira</button>
                              </div>
                              <p>Use <strong>Shift + clique</strong> para selecionar uma sequência visível. O limite é 1.000 itens por lote; uma cópia de cada grupo é preservada. A tela de revisão lista todos antes da confirmação final.</p>
                            </>}
                            {inventario.duplicados.grupos_truncados && <p>Há mais grupos; o inventário completo relata até 100 grupos para esta prévia.</p>}
                          </div>}
                        </li>;
                      })}
                    </ul>
                  </div>
                )}
                <div className="modelos-acoes">
                  <button className="button button-ghost" onClick={() => void recarregarEstadoDrive()} disabled={driveOcupado}><RotateCcw size={14} /> Atualizar estado</button>
                </div>
              </>
            )}
          </section>
          <section className="panel settings-section github-settings-section">
            <div className="settings-section-heading">
              <span><KeyRound size={19} /></span>
              <div><h2>GitHub App do JARVIS</h2><p>Acesso local a Actions Secrets e propostas de código por pull request.</p></div>
            </div>
            {!backendOnline ? (
              <div className="github-inline-note">API offline. Inicie o JARVIS neste computador para acessar o cofre GitHub local.</div>
            ) : !githubState && !githubErro ? (
              <div className="github-inline-note">Verificando o estado local do cofre…</div>
            ) : githubErro && !githubState ? (
              <div className="github-inline-error" role="alert">{githubErro}<small>As credenciais do GitHub só podem ser configuradas no próprio computador que executa o JARVIS.</small></div>
            ) : !githubState?.cofre.existe ? (
              <div className="github-vault-setup">
                <div className="github-setup-note">
                  <strong>Antes de guardar a chave</strong>
                  <ol>
                    <li><a href="https://github.com/settings/apps/new" target="_blank" rel="noreferrer">Crie uma GitHub App</a> na conta <code>vitor120956-max</code>, com instalação apenas nessa conta.</li>
                    <li>Em permissões de repositório, selecione somente <code>Secrets: read and write</code>, <code>Contents: read and write</code>, <code>Pull requests: read and write</code> e <code>Workflows: read and write</code>; Metadata é obrigatório e somente leitura. Não habilite Actions, administração, permissões de organização/conta/empresa ou outros recursos.</li>
                    <li>Desative webhooks, gere uma chave privada e instale a App em <strong>todos os repositórios</strong> da conta.</li>
                    <li>Cole o App ID e o PEM abaixo. Crie uma frase-senha local de 6+ caracteres e guarde-a separadamente; uma frase maior é mais segura; ela não pode ser recuperada.</li>
                  </ol>
                </div>
                <label className="field"><span>App ID</span><input value={githubAppId} onChange={(event) => setGithubAppId(event.target.value)} autoComplete="off" inputMode="numeric" maxLength={20} placeholder="Somente números" /></label>
                <label className="field"><span>Chave privada PEM</span><textarea value={githubChavePrivada} onChange={(event) => setGithubChavePrivada(event.target.value)} className={githubMostrarChave ? 'github-key-visible' : 'github-key-hidden'} autoComplete="off" spellCheck={false} rows={5} placeholder="-----BEGIN RSA PRIVATE KEY-----" /></label>
                <div className="github-actions-row"><button className="button button-ghost" onClick={() => setGithubMostrarChave((atual) => !atual)}>{githubMostrarChave ? 'Ocultar chave' : 'Mostrar chave'}</button></div>
                <div className="field-row github-password-row">
                  <label className="field"><span>Frase-senha do cofre</span><input type="password" value={githubSenha} onChange={(event) => setGithubSenha(event.target.value)} autoComplete="new-password" maxLength={1024} placeholder="Pelo menos 6 caracteres" /></label>
                  <label className="field"><span>Repita a frase-senha</span><input type="password" value={githubSenhaConfirmacao} onChange={(event) => setGithubSenhaConfirmacao(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>
                </div>
                {githubSenha.length > 0 && githubSenha.length < MIN_SENHA_COFRE && <div className="github-inline-error" role="alert">Digite pelo menos 6 caracteres para habilitar o botão.</div>}
                {githubSenhaConfirmacao.length > 0 && githubSenha !== githubSenhaConfirmacao && <div className="github-inline-error" role="alert">As duas frases-senha estão diferentes. Digite a mesma nos dois campos.</div>}
                <button className="button button-primary" disabled={githubOcupado || !githubAppId || !githubChavePrivada || githubSenha.length < MIN_SENHA_COFRE || githubSenha !== githubSenhaConfirmacao} onClick={() => void criarCofreGitHub()}>
                  <KeyRound size={15} /> {githubOcupado ? 'Cifrando…' : 'Criar cofre local cifrado'}
                </button>
              </div>
            ) : !githubState.cofre.desbloqueado ? (
              <div className="github-vault-setup">
                <div className="github-inline-note">O cofre existe e está bloqueado. Após reiniciar o servidor, desbloqueie-o novamente; a senha não fica no navegador nem no disco.</div>
                <label className="field"><span>Senha/frase do cofre</span><input type="password" value={githubSenha} onChange={(event) => setGithubSenha(event.target.value)} autoComplete="current-password" maxLength={1024} onKeyDown={(event) => { if (event.key === 'Enter') void desbloquearCofreGitHub(); }} /></label>
                <button className="button button-primary" disabled={githubOcupado || !githubSenha} onClick={() => void desbloquearCofreGitHub()}><KeyRound size={15} /> {githubOcupado ? 'Desbloqueando…' : 'Desbloquear cofre'}</button>
              </div>
            ) : (
              <div className="github-vault-management">
                <div className="github-vault-status">
                  <span className="skill-status active"><i /> COFRE DESBLOQUEADO</span>
                  <span>App ID <code>{githubState.cofre.app_id}</code></span>
                  <button className="button button-ghost" disabled={githubOcupado} onClick={() => void bloquearCofreGitHub()}>Bloquear</button>
                </div>
                <p className="github-inline-note">Tokens temporários em memória ficam limitados a <code>Secrets</code>, <code>Contents</code>, <code>Pull requests</code> e <code>Workflows</code>. O JARVIS não faz merge nem administração de organização/conta; cada proposta de código só cria branch, commit e PR em rascunho após confirmação. O GitHub não devolve valores de secrets.</p>
                <div className="github-actions-row">
                  <button className="button button-secondary" disabled={githubOcupado} onClick={() => void verificarAppGitHub()}><Check size={15} /> {githubOcupado ? 'Verificando…' : 'Verificar App e instalações'}</button>
                  {githubAppInfo && <span className="github-app-proof">{githubAppInfo.nome || 'GitHub App'} · {githubAppInfo.dono} · Secrets {githubAppInfo.permissao_secrets} · Contents {githubAppInfo.permissao_conteudo} · PRs {githubAppInfo.permissao_pull_requests} · Workflows {githubAppInfo.permissao_workflows}</span>}
                </div>
                {githubInstallations.length > 0 && (
                  <div className="github-repo-controls">
                    <label className="field"><span>Instalação / conta</span><select value={githubInstallationId ?? ''} disabled={githubOcupado} onChange={(event) => void selecionarInstalacaoGitHub(Number(event.target.value))}>
                      {githubInstallations.map((instalacao) => <option key={instalacao.id} value={instalacao.id}>{instalacao.conta} · {instalacao.repositorios === 'all' ? 'todos os repositórios' : 'repositórios selecionados'} · Secrets/Contents/PRs/Workflows: {instalacao.secrets}/{instalacao.contents}/{instalacao.pull_requests}/{instalacao.workflows}</option>)}
                    </select></label>
                    <label className="field"><span>Repositório</span><select value={githubRepo} disabled={githubOcupado || githubRepos.length === 0} onChange={(event) => setGithubRepo(event.target.value)}>
                      {githubRepos.map((repo) => <option key={repo.repositorio} value={repo.repositorio}>{repo.repositorio}{repo.privado ? ' · privado' : ' · público'}</option>)}
                    </select></label>
                  </div>
                )}
                {githubInstallations.length > 0 && githubRepos.length === 0 && <div className="github-inline-error">Nenhum repositório visível. Confirme se a instalação foi configurada para todos os repositórios da conta.</div>}
                {githubRepo && <p className="github-scope-note"><ShieldCheck size={14} /> Os secrets Android <code>ANDROID_KEYSTORE_BASE64</code> e <code>ANDROID_KEYSTORE_PASSWORD</code> ficam restritos a <code>vitor120956-max/Victor-Alexandre-</code>.</p>}
                <div className="github-secrets-card">
                  <div className="github-secrets-heading"><div><strong>Secrets de {githubRepo || 'repositório'}</strong><small>Somente nomes e datas; valores não podem ser lidos de volta.</small></div><button className="button button-ghost" disabled={githubOcupado || !githubInstallationId || !githubRepo} onClick={() => void recarregarSecretsGitHub()}>Atualizar lista</button></div>
                  {githubSecrets.length === 0 ? <p className="github-empty-secrets">Nenhum secret visível ou lista ainda não carregada.</p> : <ul className="github-secret-list">{githubSecrets.map((item) => <li key={item.nome}><button className="github-secret-name" onClick={() => setGithubSecretName(item.nome)}>{item.nome}</button><small>{item.atualizado_em ? `Atualizado ${new Date(item.atualizado_em).toLocaleDateString('pt-BR')}` : 'Data indisponível'}</small><button className="button button-ghost" disabled={githubOcupado} onClick={() => void apagarSecretGitHub(item.nome)}>Apagar</button></li>)}</ul>}
                  <div className="github-secret-editor">
                    <label className="field"><span>Nome do secret</span><input value={githubSecretName} onChange={(event) => setGithubSecretName(event.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, '').slice(0, 100))} autoComplete="off" spellCheck={false} placeholder="ANDROID_KEYSTORE_BASE64" /></label>
                    <label className="field"><span>Valor do secret (não será exibido nem salvo no navegador)</span><input type="password" value={githubSecretValue} onChange={(event) => setGithubSecretValue(event.target.value)} autoComplete="new-password" spellCheck={false} placeholder="Cole o valor somente quando estiver pronto" /></label>
                    <button className="button button-primary" disabled={githubOcupado || !githubInstallationId || !githubRepo || !githubSecretName.trim() || !githubSecretValue} onClick={() => void gravarSecretGitHub()}><KeyRound size={15} /> {githubOcupado ? 'Aguardando confirmação…' : 'Preparar e confirmar alteração'}</button>
                  </div>
                </div>
                {githubInstallationId && githubRepo && <GitHubRepoPanel
                  key={`${githubInstallationId}:${githubRepo}`}
                  installationId={githubInstallationId}
                  repo={githubRepo}
                  defaultBranch={githubRepos.find((item) => item.repositorio === githubRepo)?.branch_padrao || 'main'}
                />}
              </div>
            )}
            {githubErro && githubState && <div className="github-inline-error" role="alert">{githubErro}</div>}
            {githubAviso && <div className="github-inline-success" role="status">{githubAviso}</div>}
            {githubState && (
              <div className="github-backup-tools">
                {githubState.cofre.existe && <button className="button button-secondary" disabled={githubOcupado} onClick={() => void baixarCofreGitHub()}><Download size={15} /> Baixar backup criptografado</button>}
                <details className="github-restore-details">
                  <summary>Restaurar arquivo criptografado</summary>
                  <p>O arquivo não contém a senha. Restaurar substituirá o cofre existente após uma confirmação explícita.</p>
                  <label className="field"><span>Arquivo do cofre (.enc)</span><input type="file" accept=".enc,application/octet-stream" onChange={(event) => setGithubBackupFile(event.target.files?.[0] || null)} /></label>
                  <label className="field"><span>Senha do backup</span><input type="password" value={githubBackupPassword} onChange={(event) => setGithubBackupPassword(event.target.value)} autoComplete="off" maxLength={1024} /></label>
                  <button className="button button-ghost" disabled={githubOcupado || !githubBackupFile || !githubBackupPassword} onClick={() => void restaurarCofreGitHub()}>Restaurar backup</button>
                </details>
                <small>Backup disponível como arquivo local cifrado. Envio por Gmail ainda não está conectado; nada será enviado sem pedido explícito e confirmação.</small>
              </div>
            )}
          </section>
          <section className="panel settings-section">
            <div className="settings-section-heading"><span><Mic2 size={19} /></span><div><h2>Voz e respostas</h2><p>Controle quando o JARVIS fala em voz alta.</p></div></div>
            <div className="setting-row"><div><strong>Responder por voz</strong><p>As respostas da conversa serão faladas após seus comandos.</p></div><button className={`switch ${preferences.voiceResponse ? 'switch-on' : ''}`} role="switch" aria-checked={preferences.voiceResponse} onClick={() => updatePreferences({ voiceResponse: !preferences.voiceResponse })}><span /></button></div>
            <label className="field"><span>Perfil vocal original</span><select value={preferences.voiceStyle ?? 'calmo-observador'} onChange={(event) => updatePreferences({ voiceStyle: event.target.value as Preferences['voiceStyle'] })}><option value="calmo-observador">Calmo e observador</option><option value="neutro">Neutro</option></select><small>Adapta ritmo e tom de uma voz de síntese disponível; não replica a voz de ator ou personagem.</small></label>
            <div className="setting-row voice-rate-row"><div><strong>Velocidade da fala</strong><p>Ajuste entre mais pausada e mais rápida.</p></div><div className="rate-control"><input type="range" min="0.7" max="1.4" step="0.1" value={preferences.voiceRate} onChange={(event) => updatePreferences({ voiceRate: Number(event.target.value) })} aria-label="Velocidade da fala" /><span>{preferences.voiceRate.toFixed(1)}×</span></div></div>
            <button className="button button-secondary test-voice-button" onClick={testarVoz}><Volume2 size={16} /> Testar a voz</button>
            <RelatorioDeVoz classe="chat-voice-report" />
          </section>
          <section className="panel settings-section">
            <div className="settings-section-heading"><span><Palette size={19} /></span><div><h2>Aparência</h2><p>Escolha o sinal visual do seu núcleo.</p></div></div>
            <div className="setting-row"><div><strong>Cor de destaque</strong><p>Aplicada a botões, estados ativos e ao núcleo.</p></div><div className="accent-options">{(['mint', 'cyan', 'amber'] as Preferences['accent'][]).map((accent) => <button key={accent} className={`accent-option accent-${accent} ${preferences.accent === accent ? 'selected' : ''}`} onClick={() => updatePreferences({ accent })} aria-label={`Usar cor ${accent}`}><span />{preferences.accent === accent && <Check size={13} />}</button>)}</div></div>
            <div className="setting-row"><div><strong>Reduzir movimento</strong><p>Desativa rotações e animações não essenciais.</p></div><button className={`switch ${preferences.reduceMotion ? 'switch-on' : ''}`} role="switch" aria-checked={preferences.reduceMotion} onClick={() => updatePreferences({ reduceMotion: !preferences.reduceMotion })}><span /></button></div>
          </section>
          <section className="panel settings-section">
            <div className="settings-section-heading"><span><Bell size={19} /></span><div><h2>Notificações</h2><p>Alertas do navegador para foco e automações.</p></div></div>
            <div className="setting-row"><div><strong>Notificações do sistema</strong><p>Opcional. Os avisos dentro do app continuam funcionando.</p></div><button className={`switch ${preferences.notifications ? 'switch-on' : ''}`} role="switch" aria-checked={preferences.notifications} onClick={() => updatePreferences({ notifications: !preferences.notifications })}><span /></button></div>
          </section>
        </div>
        <aside className="settings-aside">
          <section className="panel data-card"><span className="settings-aside-icon"><Database size={21} /></span><h2>Seus dados</h2><p>Leve uma cópia das tarefas, notas, conversas, rotinas e preferências.</p><button className="button button-secondary" onClick={exportBackup}><Download size={16} /> Exportar backup</button><small>Arquivo JSON · gerado localmente</small></section>
          <section className="panel security-settings"><ShieldCheck size={20} /><div><strong>Modo local-first</strong><p>Skills locais não exigem chave. A IA externa é opcional e recebe contexto pessoal somente com sua autorização.</p></div></section>
          <section className="panel about-card"><div><span>VERSÃO</span><strong>{backendVersion ?? (backendOnline ? '—' : 'API OFFLINE')}</strong></div><div><span>NÚCLEO</span><strong>React + Python</strong></div><div><span>IDIOMA</span><strong>Português (BR)</strong></div></section>
          <button className="reset-button" onClick={() => setResetOpen(true)}><RotateCcw size={16} /> Restaurar dados de exemplo</button>
        </aside>
      </div>
      <Modal open={chavesAbertas} onClose={fecharChaves} title="Colar as chaves" eyebrow="FICAM SÓ NO .ENV DESTA MÁQUINA">
        <div className="chaves-colar">
          <p>
            Cole o bloco inteiro, com ou sem os rótulos — o JARVIS pega só o que é chave
            (<code>gsk_…</code>, <code>sk-…</code>, <code>AIza…</code>). Uma por linha ou separadas por vírgula.
          </p>
          {chaves?.provedor_id && (
            <p className="chaves-aviso chaves-aviso-onde">
              Provedor em uso: <strong>{chaves.provedor}</strong>
              {chaves.gratis ? ` (${chaves.gratis})` : ''}. A chave dele sai em <code>{chaves.onde}</code>.
              {' '}Se você colar chave de outro provedor, o JARVIS troca o endereço sozinho.
            </p>
          )}
          <div className="chaves-campo">
            <textarea
              ref={campoChaves}
              value={textoChaves}
              onChange={(event) => setTextoChaves(event.target.value)}
              placeholder={'gsk_...\ngsk_...\ngsk_...'}
              spellCheck={false}
              autoComplete="off"
              className={mostrarTexto ? '' : 'chaves-oculto'}
              rows={5}
            />
            <button type="button" className="chaves-olho" onClick={() => setMostrarTexto((v) => !v)} title={mostrarTexto ? 'Esconder' : 'Mostrar'}>
              {mostrarTexto ? <EyeOff size={15} /> : <Eye size={15} />}
            </button>
          </div>
          <label className="chaves-check">
            <input type="checkbox" checked={acrescentar} onChange={(event) => setAcrescentar(event.target.checked)} />
            Manter as que já estão (acrescentar em vez de trocar)
          </label>
          {/* 0.79.2 — a verdade que faltava: no Groq a cota é por CONTA, não por
              chave. Quatro chaves do mesmo login não são quatro cotas, e foi
              exatamente isso que fez as quatro falharem juntas no print. */}
          <p className="chaves-aviso">
            A chave é enviada uma vez para o servidor local e gravada no <code>.env</code>. Depois de salvar,
            o campo é limpo e a chave nunca mais é mostrada — nem aqui, nem no chat. Como você já compartilhou
            essas chaves em algum lugar, o certo é gerar novas no painel do provedor.
          </p>
          <p className="chaves-aviso chaves-aviso-conta">
            <strong>No Groq a cota é por conta, não por chave.</strong> Várias chaves criadas no mesmo login
            dividem o mesmo limite — elas servem para trocar quando uma falha, não para somar cota. Cada
            <em> modelo </em> tem a sua cota própria: trocar de modelo no cartão abaixo é o que renova.
          </p>
          <div className="modal-actions">
            <button className="button button-ghost" onClick={fecharChaves}>Cancelar</button>
            {chaves && chaves.quantidade > 0 && (
              <button className="button button-ghost chaves-apagar" onClick={() => void apagarTudo()} disabled={salvandoChaves}>
                <Trash2 size={15} /> Apagar todas
              </button>
            )}
            <button className="button button-secondary" onClick={() => void salvarChaves(false)} disabled={salvandoChaves}>
              Só salvar
            </button>
            <button className="button button-primary" onClick={() => void salvarChaves(true)} disabled={salvandoChaves}>
              {salvandoChaves ? 'Salvando…' : 'Salvar e testar'}
            </button>
          </div>
        </div>
      </Modal>
      <Modal open={resetOpen} onClose={() => setResetOpen(false)} title="Restaurar o núcleo?" eyebrow="AÇÃO DESTRUTIVA">
        <div className="reset-confirm"><p>Suas tarefas, notas, conversas e preferências atuais serão substituídas pelos dados iniciais. Essa ação não pode ser desfeita.</p><p>Recomendamos exportar um backup antes de continuar.</p><div className="modal-actions"><button className="button button-ghost" onClick={() => setResetOpen(false)}>Cancelar</button><button className="button button-danger" onClick={() => { resetWorkspace(); setResetOpen(false); }}>Sim, restaurar</button></div></div>
      </Modal>
      <Modal
        open={Boolean(drivePropostaLixeiraLote)}
        onClose={() => { if (!driveOcupado) setDrivePropostaLixeiraLote(null); }}
        title="Revisar lote da lixeira"
        eyebrow="CONFIRMAÇÃO DO GOOGLE DRIVE"
      >
        {drivePropostaLixeiraLote && <div className="drive-trash-batch-review">
          <p><strong>{drivePropostaLixeiraLote.proposta.arquivos.length} itens</strong> da conta {drivePropostaLixeiraLote.conta.email_mascarado}. Confira a lista completa antes de confirmar. O JARVIS envia comandos de metadados ao Google; não baixa o conteúdo dos arquivos para o PC.</p>
          <ol className="drive-trash-batch-list">{drivePropostaLixeiraLote.proposta.arquivos.map((arquivo, indice) => <li key={arquivo.id}><span>{indice + 1}. {arquivo.nome}</span><small>ID {arquivo.id}</small></li>)}</ol>
          <p>A confirmação move os itens listados para a lixeira do Google, que é reversível. Não há exclusão permanente; ao menos uma cópia de cada grupo foi mantida.</p>
          <div className="modal-actions">
            <button className="button button-ghost" onClick={() => setDrivePropostaLixeiraLote(null)} disabled={driveOcupado}>Cancelar</button>
            <button className="button button-danger" onClick={() => void confirmarLoteDuplicadosParaLixeira()} disabled={driveOcupado}>{driveOcupado ? 'Enviando lote…' : `Confirmar lixeira (${drivePropostaLixeiraLote.proposta.arquivos.length})`}</button>
          </div>
        </div>}
      </Modal>
    </div>
  );
}
