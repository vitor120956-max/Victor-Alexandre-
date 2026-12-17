import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { AlertTriangle, Check, FolderPlus, Mic, RefreshCw, ShieldAlert, Wallet, X } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { useSpeechInput } from '../hooks/useSpeechInput';
import { criarPastaFinanceiraGoogleDrive, getGoogleDriveState, lerLivroFinanceiroGoogleDrive, salvarLivroFinanceiroGoogleDrive } from '../lib/api';
import type { GoogleDriveAccount, GoogleDriveFinanceEntry, GoogleDriveFinanceLedger, GoogleDriveState } from '../lib/api';
import { analisarComandoFinanceiro, livroFinanceiroVazio, moedaBRL, resumirFinanceiro } from '../lib/financeiro';
import { createId } from '../lib/utils';
import './financeiro.css';

type FinanceConfig = { contaId: string; pastaId: string };
type PendingAction =
  | { tipo: 'saldo'; valorCentavos: number; viaVoz: boolean }
  | { tipo: 'lancamento'; entrada: Omit<GoogleDriveFinanceEntry, 'id' | 'criado_em'>; viaVoz: boolean };

function dataHoje(): string {
  const hoje = new Date();
  return `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}-${String(hoje.getDate()).padStart(2, '0')}`;
}

function resumoCurto(livro: GoogleDriveFinanceLedger): string {
  const resumo = resumirFinanceiro(livro);
  return `Saldo estimado: ${moedaBRL(resumo.estimado)}. Hoje: receitas ${moedaBRL(resumo.dia.receitas)}, despesas ${moedaBRL(resumo.dia.despesas)}. No mês: receitas ${moedaBRL(resumo.mes.receitas)}, despesas ${moedaBRL(resumo.mes.despesas)}.`;
}

export function FinanceiroPage() {
  const { falarTexto, preferences } = useApp();
  const location = useLocation();
  const navigate = useNavigate();
  const [config, setConfig] = useLocalStorage<FinanceConfig>('jarvis:financeiro:drive:v1', { contaId: '', pastaId: '' });
  const [drive, setDrive] = useState<GoogleDriveState | null>(null);
  const [ledger, setLedger] = useState<GoogleDriveFinanceLedger | null>(null);
  const [md5, setMd5] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [command, setCommand] = useState('');
  const [voiceCommand, setVoiceCommand] = useState(false);
  const [queuedVoiceCommand, setQueuedVoiceCommand] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingAction | null>(null);
  const voice = useSpeechInput();

  useEffect(() => {
    let ativo = true;
    void getGoogleDriveState().then((estado) => { if (ativo) setDrive(estado); })
      .catch((e: unknown) => { if (ativo) setError(e instanceof Error ? e.message : 'Não consegui ler o estado do Drive.'); })
      .finally(() => { if (ativo) setLoading(false); });
    return () => { ativo = false; };
  }, []);

  const contaPessoal = drive?.cofre.contas.find((conta) => conta.rotulo === 'pessoal');
  const driveAutorizado = Boolean(contaPessoal?.escopos.includes('https://www.googleapis.com/auth/drive'));
  const configurado = Boolean(contaPessoal && config.contaId === contaPessoal.id && config.pastaId);
  const resumo = useMemo(() => ledger ? resumirFinanceiro(ledger) : null, [ledger]);

  const carregarLivro = async (conta: GoogleDriveAccount, pastaId: string) => {
    const remoto = await lerLivroFinanceiroGoogleDrive(conta.id, pastaId);
    const proximo = remoto.livro ?? livroFinanceiroVazio();
    setLedger(proximo);
    setMd5(remoto.md5);
    setConfig({ contaId: conta.id, pastaId });
    setNotice(remoto.livro ? `Livro financeiro aberto · atualizado em ${remoto.modificado_em || 'data não informada'}.` : 'Pasta pronta. O saldo começa em R$ 0,00; o livro será criado no primeiro lançamento confirmado.');
  };

  useEffect(() => {
    if (loading || !configurado || !driveAutorizado || !drive?.cofre.desbloqueado || !contaPessoal || ledger) return;
    let ativo = true;
    setBusy(true);
    void lerLivroFinanceiroGoogleDrive(contaPessoal.id, config.pastaId)
      .then((remoto) => {
        if (!ativo) return;
        setLedger(remoto.livro ?? livroFinanceiroVazio());
        setMd5(remoto.md5);
        setNotice(remoto.livro ? `Livro financeiro aberto · atualizado em ${remoto.modificado_em || 'data não informada'}.` : 'Pasta pronta. O saldo começa em R$ 0,00; o livro será criado no primeiro lançamento confirmado.');
      })
      .catch((e: unknown) => { if (ativo) setError(e instanceof Error ? e.message : 'Não consegui abrir o livro financeiro.'); })
      .finally(() => { if (ativo) setBusy(false); });
    return () => { ativo = false; };
  }, [config.pastaId, configurado, contaPessoal?.id, drive?.cofre.desbloqueado, driveAutorizado, ledger, loading]);

  const configurarPasta = async () => {
    if (!contaPessoal || !driveAutorizado) {
      setError('Conecte a conta marcada “Conta pessoal” com acesso ao Drive em Configurações. Não vou escolher outra conta.');
      return;
    }
    const consentiu = window.confirm(
      `Criar ou selecionar JARVIS-FINANCEIRO na raiz do Meu Drive da conta ${contaPessoal.email_mascarado}? O livro será salvo como texto simples, sem criptografia, e herdará as permissões da pasta. O JARVIS não vai tornar o conteúdo público nem alterar compartilhamentos. Continuar?`,
    );
    if (!consentiu) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const resultado = await criarPastaFinanceiraGoogleDrive(contaPessoal.id);
      if (!resultado.pasta.criada && !window.confirm('Já existe uma pasta JARVIS-FINANCEIRO na raiz. Usar essa pasta? O conteúdo existente do livro será lido, sem ser alterado nesta etapa.')) return;
      await carregarLivro(contaPessoal, resultado.pasta.id);
      setNotice(resultado.aviso + (resultado.pasta.criada ? ' Pasta criada.' : ' Pasta existente selecionada.'));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Não consegui criar ou selecionar a pasta financeira.');
    } finally {
      setBusy(false);
    }
  };

  const recarregar = async () => {
    if (!contaPessoal || !configurado) return;
    setBusy(true);
    setError('');
    try { await carregarLivro(contaPessoal, config.pastaId); }
    catch (e) { setError(e instanceof Error ? e.message : 'Não consegui atualizar o livro financeiro.'); }
    finally { setBusy(false); }
  };

  const salvar = async (acao: PendingAction, forcarVoz: boolean) => {
    if (!contaPessoal || !configurado || !ledger || busy) return;
    const agora = new Date();
    let atualizado: GoogleDriveFinanceLedger;
    if (acao.tipo === 'saldo') {
      atualizado = { ...ledger, saldo_inicial_centavos: acao.valorCentavos, data_saldo_inicial: dataHoje(), saldo_inicial_em: agora.toISOString() };
    } else {
      const entrada: GoogleDriveFinanceEntry = { ...acao.entrada, id: createId('fin'), criado_em: agora.toISOString() };
      atualizado = { ...ledger, lancamentos: [...ledger.lancamentos, entrada] };
    }
    setBusy(true);
    setError('');
    try {
      const resultado = await salvarLivroFinanceiroGoogleDrive(contaPessoal.id, config.pastaId, atualizado, md5);
      setLedger(atualizado);
      setMd5(resultado.md5);
      setPending(null);
      const fala = resumoCurto(atualizado);
      setNotice(`${acao.tipo === 'saldo' ? 'Saldo inicial atualizado.' : 'Lançamento salvo.'} ${fala}`);
      if (forcarVoz || preferences.voiceResponse) falarTexto(fala, forcarVoz);
    } catch (e) {
      const mensagem = e instanceof Error ? e.message : 'Não consegui salvar o lançamento.';
      setError(mensagem);
      if (mensagem.includes('mudou no Drive')) setNotice('Por segurança, não sobrescrevi outra versão. Atualize o livro e confira os lançamentos antes de tentar novamente.');
    } finally { setBusy(false); }
  };

  const processarComando = (texto: string, viaVoz: boolean) => {
    setCommand(texto);
    setError('');
    const parsed = analisarComandoFinanceiro(texto);
    if (!parsed) {
      const dica = 'Não entendi o lançamento. Tente “saldo atual é R$ 1.200,00”, “adicionar salário R$ 3.500,00”, “gastei R$ 42,50 em mercado” ou “quanto gastei hoje/no mês”.';
      setNotice(dica);
      if (viaVoz) falarTexto(dica, true);
      return;
    }
    if (parsed.tipo === 'cancelar') {
      setPending(null);
      setNotice('Lançamento cancelado; nada foi gravado.');
      if (viaVoz) falarTexto('Cancelado. Nada foi gravado.', true);
      return;
    }
    if (parsed.tipo === 'confirmar') {
      if (!pending) { setNotice('Não há lançamento aguardando confirmação.'); return; }
      void salvar(pending, viaVoz || pending.viaVoz);
      return;
    }
    if (parsed.tipo === 'relatorio') {
      const base = ledger ?? livroFinanceiroVazio();
      const r = resumirFinanceiro(base);
      const parte = parsed.periodo === 'dia' ? r.dia : r.mes;
      const periodo = parsed.periodo === 'dia' ? 'Hoje' : 'Neste mês';
      const fala = `${periodo}: receitas ${moedaBRL(parte.receitas)}, despesas ${moedaBRL(parte.despesas)}. ${resumoCurto(base)}`;
      setPending(null);
      setNotice(fala);
      if (viaVoz || preferences.voiceResponse) falarTexto(fala, viaVoz);
      return;
    }
    if (!configurado) {
      const aviso = 'Configure primeiro a pasta JARVIS-FINANCEIRO da Conta pessoal. Nenhum dado foi salvo.';
      setNotice(aviso);
      if (viaVoz) falarTexto(aviso, true);
      return;
    }
    if (parsed.tipo === 'saldo') {
      const proxima: PendingAction = { tipo: 'saldo', valorCentavos: parsed.valorCentavos, viaVoz };
      setPending(proxima);
      const revisao = `Confirme: definir o saldo de referência como ${moedaBRL(parsed.valorCentavos)} a partir de hoje? O saldo estimado depois será calculado com os próximos lançamentos.`;
      setNotice(revisao);
      if (viaVoz) falarTexto(revisao, true);
      return;
    }
    const proxima: PendingAction = {
      tipo: 'lancamento',
      entrada: { tipo: parsed.tipo, valor_centavos: parsed.valorCentavos, descricao: parsed.descricao, categoria: parsed.categoria, conta: 'Principal', data: parsed.data },
      viaVoz,
    };
    setPending(proxima);
    const revisao = `Confirme: ${parsed.tipo === 'receita' ? 'receita' : 'despesa'} de ${moedaBRL(parsed.valorCentavos)}, ${parsed.descricao}, data ${parsed.data}. ${resumoCurto(ledger ?? livroFinanceiroVazio())}`;
    setNotice(revisao);
    if (viaVoz) falarTexto(revisao, true);
  };

  useEffect(() => {
    const state = location.state as { financeCommand?: unknown; viaVoz?: unknown } | null;
    if (typeof state?.financeCommand !== 'string') return;
    const texto = state.financeCommand;
    setCommand(texto);
    setVoiceCommand(state.viaVoz === true);
    if (state.viaVoz === true) setQueuedVoiceCommand(texto);
    setNotice(configurado && ledger
      ? 'Comando recebido da conversa. Revise os dados e pressione Preparar; nenhum lançamento será salvo sem confirmação.'
      : 'Comando recebido da conversa. Configure primeiro a Conta pessoal e a pasta financeira; depois revise com Preparar. Nada foi salvo.');
    // Remover o state evita repetir o comando ao voltar no histórico do navegador.
    navigate(location.pathname, { replace: true, state: null });
  }, [location.key, location.pathname, location.state, navigate, configurado, ledger]);

  useEffect(() => {
    if (!queuedVoiceCommand || !configurado || !ledger || busy) return;
    const texto = queuedVoiceCommand;
    setQueuedVoiceCommand(null);
    setVoiceCommand(false);
    processarComando(texto, true);
  }, [queuedVoiceCommand, configurado, ledger, busy]);

  const enviarTexto = (event: FormEvent) => {
    event.preventDefault();
    if (!command.trim() || busy) return;
    processarComando(command, voiceCommand);
    setVoiceCommand(false);
  };

  const iniciarVoz = () => {
    if (voice.listening) { voice.stop(); return; }
    voice.toggle((text) => processarComando(text, true));
  };

  const entradasRecentes = [...(ledger?.lancamentos ?? [])].slice(-8).reverse();
  const mesAtual = new Date().toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });

  return (
    <div className="finance-page">
      <header className="page-heading">
        <div><span className="eyebrow">CONTROLE MANUAL · DRIVE</span><h1>Financeiro<span>.</span></h1><p>Registre receitas e despesas por voz ou texto; o saldo é uma estimativa baseada somente nos dados lançados.</p></div>
        {configurado && <button className="button button-ghost" onClick={() => void recarregar()} disabled={busy}><RefreshCw size={16} /> Atualizar livro</button>}
      </header>

      <section className="panel finance-warning">
        <AlertTriangle size={19} /><div><strong>Arquivo sem criptografia</strong><p>O livro ficará como texto simples em JARVIS-FINANCEIRO na raiz do Drive pessoal e herdará as permissões da conta/pasta. Quem tiver acesso à conta ou ao arquivo poderá ler valores e descrições. O JARVIS não altera compartilhamento nem consulta seu banco.</p></div>
      </section>

      {loading ? <div className="panel">Lendo contas conectadas…</div> : !contaPessoal ? <section className="panel finance-setup"><h2>Conecte a Conta pessoal</h2><p>O slot pessoal não está conectado ao cofre do JARVIS. Não vou escolher outra conta automaticamente.</p><Link className="button button-secondary" to="/configuracoes">Abrir Configurações do Drive</Link></section> : !driveAutorizado || !drive?.cofre.desbloqueado ? <section className="panel finance-setup"><h2>Desbloqueie a Conta pessoal</h2><p>Para ler e gravar o livro, desbloqueie o cofre e confirme que a Conta pessoal tem escopo Drive completo.</p><Link className="button button-secondary" to="/configuracoes">Abrir Configurações do Drive</Link></section> : !configurado ? <section className="panel finance-setup"><span className="finance-icon"><FolderPlus size={22} /></span><h2>Configurar pasta financeira na raiz</h2><p>Conta selecionada automaticamente: <strong>Conta pessoal · {contaPessoal.email_mascarado}</strong>. A pasta JARVIS-FINANCEIRO será criada ou selecionada na raiz do Meu Drive. Depois disso, os comandos financeiros reutilizarão essa conta e pasta.</p><button className="button button-primary" onClick={() => void configurarPasta()} disabled={busy}><FolderPlus size={16} />{busy ? 'Configurando…' : 'Criar/selecionar pasta financeira'}</button></section> : <>
        {ledger && resumo && <section className="finance-summary-grid">
          <article className="panel finance-stat"><span>Saldo estimado</span><strong>{moedaBRL(resumo.estimado)}</strong><small>Desde o saldo de referência de {moedaBRL(ledger.saldo_inicial_centavos)}</small></article>
          <article className="panel finance-stat"><span>Receitas hoje</span><strong>{moedaBRL(resumo.dia.receitas)}</strong><small>Despesas hoje: {moedaBRL(resumo.dia.despesas)}</small></article>
          <article className="panel finance-stat"><span>Este mês · {mesAtual}</span><strong>+{moedaBRL(resumo.mes.receitas)}</strong><small>Despesas: {moedaBRL(resumo.mes.despesas)}</small></article>
        </section>}
        <section className="panel finance-command-panel">
          <div className="finance-panel-heading"><span className="finance-icon"><Wallet size={20} /></span><div><h2>Fale ou digite um comando</h2><p>A renda não é recorrente automaticamente: lance o salário quando receber.</p></div></div>
          <form className="finance-command-form" onSubmit={enviarTexto}>
            <input value={command} onChange={(event) => setCommand(event.target.value)} placeholder="Ex.: adicionar salário R$ 3.500,00" aria-label="Comando financeiro" disabled={busy} />
            <button className={`button ${voice.listening ? 'button-danger' : 'button-secondary'}`} type="button" onClick={iniciarVoz} disabled={busy} aria-label={voice.listening ? 'Parar escuta' : 'Falar comando financeiro'}><Mic size={16} />{voice.listening ? 'Parar' : 'Falar'}</button>
            <button className="button button-primary" type="submit" disabled={busy || !command.trim()}>Preparar</button>
          </form>
          {voice.error && <p className="finance-error">Microfone: {voice.error}</p>}
          <p className="finance-examples">Exemplos: “saldo atual é R$ 1.200,00”; “adicionar salário R$ 3.500,00”; “gastei R$ 42,50 em mercado”; “quanto gastei hoje”; “quanto gastei no mês”. Datas sem indicação são hoje; “ontem” seleciona o dia anterior.</p>
          {pending && <div className="finance-pending" role="status"><strong>Revisão antes de gravar</strong><p>{notice}</p><div className="finance-actions"><button className="button button-ghost" onClick={() => { setPending(null); setNotice('Cancelado; nada foi gravado.'); }} disabled={busy}><X size={15} /> Cancelar</button><button className="button button-primary" onClick={() => void salvar(pending, pending.viaVoz)} disabled={busy}><Check size={15} />{busy ? 'Salvando…' : 'Confirmar e salvar'}</button></div></div>}
        </section>
        {notice && !pending && <section className="panel finance-notice" role="status">{notice}</section>}
        {error && <section className="panel finance-error" role="alert"><strong>Não consegui concluir</strong><p>{error}</p>{error.includes('mudou no Drive') && <button className="button button-secondary" onClick={() => void recarregar()} disabled={busy}>Atualizar versão do Drive</button>}</section>}
        {ledger && <section className="panel finance-history"><div className="finance-panel-heading"><div><h2>Últimos lançamentos</h2><p>Arquivo em texto simples · uma conta financeira: Principal.</p></div></div>{entradasRecentes.length ? <ul>{entradasRecentes.map((item) => <li key={item.id}><span><strong>{item.descricao}</strong><small>{item.data} · {item.categoria}</small></span><b className={item.tipo === 'receita' ? 'finance-income' : 'finance-expense'}>{item.tipo === 'receita' ? '+' : '−'}{moedaBRL(item.valor_centavos)}</b></li>)}</ul> : <p>Ainda não há lançamentos. O saldo-base é R$ 0,00 até você informar o saldo atual.</p>}</section>}
      </>}
      {notice && !pending && !configurado && <section className="panel finance-notice" role="status">{notice}</section>}
      {error && !configurado && <section className="panel finance-error" role="alert"><ShieldAlert size={17} />{error}</section>}
    </div>
  );
}
