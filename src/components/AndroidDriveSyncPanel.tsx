import { useEffect, useState } from 'react';
import { Database, FolderOpen, RefreshCw, Upload } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { criptografarSyncDrive, descriptografarSyncDrive } from '../lib/driveSyncCrypto';
import { androidDriveNomePasta, androidDriveTemPasta, criarPastaSincronizacaoAndroidDrive, escolherPastaAndroidDrive, gravarArquivoAndroidDrive, lerArquivoAndroidDrive } from '../lib/androidDriveStorage';
import type { WorkspaceBackup } from '../types';

export function AndroidDriveSyncPanel() {
  const { getWorkspaceBackup, restoreWorkspaceBackup } = useApp();
  const [pastaConectada, setPastaConectada] = useState(androidDriveTemPasta());
  const [nomePasta, setNomePasta] = useState(androidDriveNomePasta());
  const [senha, setSenha] = useState('');
  const [senhaConfirmacao, setSenhaConfirmacao] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState('');
  const [aviso, setAviso] = useState('');

  useEffect(() => {
    const atualizada = (event: Event) => {
      const detalhe = (event as CustomEvent<{ message?: string }>).detail;
      setPastaConectada(androidDriveTemPasta());
      setNomePasta(androidDriveNomePasta());
      setErro('');
      setAviso(detalhe?.message || 'Pasta selecionada pelo Android.');
    };
    window.addEventListener('jarvis-drive-folder-changed', atualizada);
    return () => window.removeEventListener('jarvis-drive-folder-changed', atualizada);
  }, []);

  const escolherPasta = () => {
    setErro('');
    setAviso('');
    try {
      escolherPastaAndroidDrive();
    } catch (cause) {
      setErro(cause instanceof Error ? cause.message : 'Não consegui abrir o seletor de pastas.');
    }
  };

  const criarPasta = () => {
    if (!window.confirm('Escolha uma pasta do Google Drive onde o JARVIS poderá criar ou reutilizar JARVIS-SYNC-TEST. Se já houver uma pasta com esse nome nesse local, ela será reutilizada.')) return;
    setErro('');
    setAviso('');
    try {
      criarPastaSincronizacaoAndroidDrive();
    } catch (cause) {
      setErro(cause instanceof Error ? cause.message : 'Não consegui abrir o seletor de pastas.');
    }
  };

  const enviar = async () => {
    if (senha.length < 6 || senha !== senhaConfirmacao) {
      setErro(senha.length < 6 ? 'Use uma frase-senha com pelo menos 6 caracteres.' : 'As duas frases-senha não coincidem.');
      return;
    }
    if (!window.confirm('Enviar uma cópia cifrada das tarefas, notas, conversas, automações, preferências, atividades e foco para a pasta Drive selecionada? Se já houver uma cópia, ela será substituída e herdará as permissões dessa pasta. Confirme que a pasta não está compartilhada com outras pessoas.')) return;
    setOcupado(true);
    setErro('');
    setAviso('');
    try {
      const cifrado = await criptografarSyncDrive(getWorkspaceBackup(), senha);
      gravarArquivoAndroidDrive('jarvis-shared-data.enc', cifrado);
      setAviso('Cópia cifrada gravada no Drive. Repita a mesma frase-senha no PC e guarde-a fora do Drive.');
    } catch (cause) {
      setErro(cause instanceof Error ? cause.message : 'Não consegui cifrar ou gravar os dados.');
    } finally {
      setOcupado(false);
    }
  };

  const restaurar = async () => {
    if (senha.length < 6) {
      setErro('Informe a frase-senha usada para criar a cópia (mínimo de 6 caracteres).');
      return;
    }
    setOcupado(true);
    setErro('');
    setAviso('');
    try {
      const arquivo = lerArquivoAndroidDrive('jarvis-shared-data.enc');
      if (!arquivo) throw new Error('Não há cópia do JARVIS nessa pasta. Envie primeiro pelo PC ou por outro aparelho.');
      const dados = await descriptografarSyncDrive<WorkspaceBackup>(arquivo, senha);
      if (!window.confirm('Substituir os dados deste JARVIS pelos dados cifrados do Drive? Isso substitui tarefas, notas, conversas, automações e preferências deste aparelho.')) return;
      restoreWorkspaceBackup(dados);
      setAviso('Cópia descriptografada e aplicada neste aparelho.');
    } catch (cause) {
      setErro(cause instanceof Error ? cause.message : 'Não consegui restaurar os dados do Drive.');
    } finally {
      setOcupado(false);
    }
  };

  return (
    <div className="github-setup-note drive-sync-panel">
      <strong>Drive neste celular · cópia cifrada manual</strong>
      <p>Use uma pasta existente ou peça ao JARVIS para criar JARVIS-SYNC-TEST dentro da pasta do Drive que você selecionar. O seletor Android permite escolher a conta e o local pai; o JARVIS recebe permissão somente nessa área e não recebe senha nem token Google. No PC, escolha a mesma conta e a pasta criada em Configurações → Google Drive.</p>
      <p>{pastaConectada ? `Pasta vinculada: ${nomePasta || 'Drive selecionado'}.` : 'Nenhuma pasta foi autorizada neste aparelho.'} A sincronização é manual, não mescla alterações e não mantém uma cópia offline atualizada automaticamente.</p>
      <div className="modelos-acoes">
        <button className="button button-secondary" onClick={escolherPasta} disabled={ocupado}><FolderOpen size={14} /> {pastaConectada ? 'Usar pasta existente / trocar' : 'Usar pasta existente'}</button>
        <button className="button button-ghost" onClick={criarPasta} disabled={ocupado}><FolderOpen size={14} /> Criar JARVIS-SYNC-TEST</button>
      </div>
      <label className="field"><span>Frase-senha de sincronização (mínimo 6 caracteres)</span><input type="password" value={senha} onChange={(event) => setSenha(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>
      <label className="field"><span>Repita a frase-senha para enviar</span><input type="password" value={senhaConfirmacao} onChange={(event) => setSenhaConfirmacao(event.target.value)} autoComplete="new-password" maxLength={1024} /></label>
      <div className="modelos-acoes">
        <button className="button button-secondary" onClick={() => void enviar()} disabled={ocupado || !pastaConectada || senha.length < 6 || senha !== senhaConfirmacao}><Upload size={14} /> {ocupado ? 'Cifrando…' : 'Enviar cópia cifrada'}</button>
        <button className="button button-ghost" onClick={() => void restaurar()} disabled={ocupado || !pastaConectada || senha.length < 6}><RefreshCw size={14} /> {ocupado ? 'Lendo…' : 'Restaurar do Drive'}</button>
      </div>
      {erro && <div className="github-inline-error" role="alert">{erro}</div>}
      {aviso && <div className="github-inline-note" role="status"><Database size={14} /> {aviso}</div>}
      <p className="modelos-nota">Para PC e celular usarem a mesma cópia, selecione exatamente a mesma pasta do Drive nos dois. Os dados cifrados não incluem o cofre OAuth, credenciais de IA nem o histórico do servidor Python.</p>
    </div>
  );
}
