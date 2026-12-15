import { useEffect, useState } from 'react';
import { Code2, ExternalLink, FilePlus2, GitBranch, GitPullRequest, RefreshCw, ShieldCheck, X } from 'lucide-react';
import {
  cancelarGitHubPullRequest,
  confirmarGitHubPullRequest,
  listarArquivosGitHub,
  listarGitHubBranches,
  lerArquivoGitHub,
  prepararGitHubPullRequest,
} from '../lib/api';
import type { GitHubBranch, GitHubPrPreparation, GitHubRepositoryFile } from '../lib/api';

interface GitHubRepoPanelProps {
  installationId: number;
  repo: string;
  defaultBranch: string;
}

interface ArquivoPreparado {
  caminho: string;
  conteudo: string;
  sha_esperado?: string;
  conteudo_original: string;
}

interface RevisaoPendente {
  preparo: GitHubPrPreparation;
  corpo: string;
  arquivos: ArquivoPreparado[];
}

export function GitHubRepoPanel({ installationId, repo, defaultBranch }: GitHubRepoPanelProps) {
  const [branches, setBranches] = useState<GitHubBranch[]>([]);
  const [branchBase, setBranchBase] = useState('');
  const [arquivosRemotos, setArquivosRemotos] = useState<GitHubRepositoryFile[]>([]);
  const [filtro, setFiltro] = useState('');
  const [caminho, setCaminho] = useState('');
  const [conteudo, setConteudo] = useState('');
  const [shaArquivo, setShaArquivo] = useState('');
  const [conteudoOriginal, setConteudoOriginal] = useState('');
  const [arquivosPreparados, setArquivosPreparados] = useState<ArquivoPreparado[]>([]);
  const [titulo, setTitulo] = useState('');
  const [corpo, setCorpo] = useState('');
  const [revisao, setRevisao] = useState<RevisaoPendente | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState('');
  const [aviso, setAviso] = useState('');
  const [urlPr, setUrlPr] = useState('');

  useEffect(() => {
    let ativo = true;
    setBranches([]);
    setBranchBase('');
    setArquivosRemotos([]);
    setArquivosPreparados([]);
    setRevisao(null);
    setCaminho('');
    setConteudo('');
    setShaArquivo('');
    setConteudoOriginal('');
    setErro('');
    setAviso('');
    setUrlPr('');
    setOcupado(true);
    void listarGitHubBranches(installationId, repo)
      .then((lista) => {
        if (!ativo) return;
        setBranches(lista);
        const padrao = lista.find((item) => item.nome === defaultBranch)?.nome;
        setBranchBase(padrao || lista[0]?.nome || '');
        if (lista.length === 0) setErro('A instalação não devolveu branches para este repositório.');
      })
      .catch((falha) => {
        if (ativo) setErro(falha instanceof Error ? falha.message : 'Não consegui carregar as branches.');
      })
      .finally(() => { if (ativo) setOcupado(false); });
    return () => { ativo = false; };
  }, [installationId, repo, defaultBranch]);

  useEffect(() => {
    let ativo = true;
    setArquivosRemotos([]);
    setArquivosPreparados([]);
    setCaminho('');
    setConteudo('');
    setShaArquivo('');
    setConteudoOriginal('');
    setErro('');
    setAviso('');
    if (!branchBase) return () => { ativo = false; };
    setOcupado(true);
    void listarArquivosGitHub(installationId, repo, branchBase)
      .then((lista) => { if (ativo) setArquivosRemotos(lista); })
      .catch((falha) => { if (ativo) setErro(falha instanceof Error ? falha.message : 'Não consegui listar os arquivos.'); })
      .finally(() => { if (ativo) setOcupado(false); });
    return () => { ativo = false; };
  }, [installationId, repo, branchBase]);

  const selecionarCaminho = (valor: string) => {
    setCaminho(valor);
    const preparado = arquivosPreparados.find((item) => item.caminho.toLowerCase() === valor.trim().toLowerCase());
    if (preparado) {
      setConteudo(preparado.conteudo);
      setShaArquivo(preparado.sha_esperado || '');
      setConteudoOriginal(preparado.conteudo_original);
    } else if (valor.trim().toLowerCase() !== caminho.trim().toLowerCase()) {
      setShaArquivo('');
      setConteudoOriginal('');
    }
  };

  const lerArquivo = async () => {
    if (!branchBase || !caminho.trim()) return;
    setOcupado(true);
    setErro('');
    setAviso('');
    try {
      const existente = arquivosPreparados.find((item) => item.caminho.toLowerCase() === caminho.trim().toLowerCase());
      if (existente) {
        setCaminho(existente.caminho);
        setConteudo(existente.conteudo);
        setShaArquivo(existente.sha_esperado || '');
        setConteudoOriginal(existente.conteudo_original);
      } else {
        const arquivo = await lerArquivoGitHub(installationId, repo, branchBase, caminho.trim());
        setCaminho(arquivo.caminho);
        setConteudo(arquivo.conteudo);
        setShaArquivo(arquivo.sha);
        setConteudoOriginal(arquivo.conteudo);
      }
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não consegui ler este arquivo.');
    } finally {
      setOcupado(false);
    }
  };

  const prepararArquivo = () => {
    const path = caminho.trim();
    if (!path) {
      setErro('Informe o caminho do arquivo, por exemplo src/app.ts.');
      return;
    }
    const jaExiste = arquivosPreparados.some((item) => item.caminho.toLowerCase() === path.toLowerCase());
    if (!jaExiste && arquivosPreparados.length >= 10) {
      setErro('A proposta aceita no máximo 10 arquivos.');
      return;
    }
    const preparado: ArquivoPreparado = {
      caminho: path,
      conteudo,
      ...(shaArquivo ? { sha_esperado: shaArquivo } : {}),
      conteudo_original: conteudoOriginal,
    };
    setArquivosPreparados((atuais) => [
      ...atuais.filter((item) => item.caminho.toLowerCase() !== path.toLowerCase()),
      preparado,
    ].sort((a, b) => a.caminho.localeCompare(b.caminho)));
    setErro('');
    setAviso(`${path} adicionado à proposta local. Ainda não foi enviado nem alterado no GitHub.`);
  };

  const revisarPullRequest = async () => {
    if (!titulo.trim() || arquivosPreparados.length === 0) {
      setErro('Informe o título e prepare pelo menos um arquivo.');
      return;
    }
    setOcupado(true);
    setErro('');
    setAviso('');
    setUrlPr('');
    try {
      const preparo = await prepararGitHubPullRequest({
        installationId,
        repo,
        branchBase,
        titulo: titulo.trim(),
        corpo,
        arquivos: arquivosPreparados.map(({ caminho: path, conteudo: texto, sha_esperado }) => ({
          caminho: path,
          conteudo: texto,
          ...(sha_esperado ? { sha_esperado } : {}),
        })),
      });
      setRevisao({
        preparo,
        corpo,
        arquivos: arquivosPreparados.map((item) => ({ ...item })),
      });
      setAviso('Proposta validada. Revise o conteúdo e o resumo abaixo; nada foi gravado no GitHub.');
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não consegui validar a proposta.');
    } finally {
      setOcupado(false);
    }
  };

  const cancelarRevisao = async () => {
    if (!revisao) return;
    setOcupado(true);
    try {
      await cancelarGitHubPullRequest(revisao.preparo.operacao_id);
      setAviso('Proposta cancelada. Nenhuma branch, commit ou pull request foi criado.');
    } catch {
      setAviso('Proposta removida desta tela; a confirmação pendente expira automaticamente em até dois minutos. Nenhuma escrita foi solicitada.');
    } finally {
      setRevisao(null);
      setOcupado(false);
    }
  };

  const confirmarRevisao = async () => {
    if (!revisao) return;
    const resumo = revisao.preparo.arquivos.map((item) => `• ${item.acao}: ${item.caminho} (${item.tamanho} bytes)`).join('\n');
    const confirmou = window.confirm(
      `CONFIRMAÇÃO INDIVIDUAL — CRIAR PULL REQUEST EM RASCUNHO\n\n` +
      `Repositório: ${revisao.preparo.repo}\nBase: ${revisao.preparo.branch_base}\nNova branch: ${revisao.preparo.branch_nova}\nTítulo: ${revisao.preparo.titulo}\n\n` +
      `${resumo}\n\n` +
      `O JARVIS criará uma branch e um commit e abrirá um PR em rascunho. Não fará merge nem alterará a branch base. ` +
      `Workflows e verificações automáticas configuradas no GitHub ainda podem ser iniciados. Após conferir os conteúdos na revisão, continuar?`,
    );
    if (!confirmou) return;

    setOcupado(true);
    setErro('');
    setAviso('');
    try {
      const resultado = await confirmarGitHubPullRequest(revisao.preparo.operacao_id);
      setArquivosPreparados([]);
      setConteudo('');
      setConteudoOriginal('');
      setShaArquivo('');
      setTitulo('');
      setCorpo('');
      setRevisao(null);
      setUrlPr(resultado.url);
      setAviso(`PR #${resultado.numero} criado em rascunho. O JARVIS não fez merge.`);
    } catch (falha) {
      setRevisao(null);
      setErro(`${falha instanceof Error ? falha.message : 'Não consegui concluir a operação.'} Confira no GitHub se branch ou PR foi criado antes de preparar outra vez.`);
    } finally {
      setOcupado(false);
    }
  };

  const removerArquivo = (path: string) => {
    setArquivosPreparados((atuais) => atuais.filter((item) => item.caminho !== path));
    if (caminho.toLowerCase() === path.toLowerCase()) {
      setCaminho('');
      setConteudo('');
      setConteudoOriginal('');
      setShaArquivo('');
    }
  };

  const mudarBranch = (branch: string) => {
    if (branch === branchBase) return;
    if (arquivosPreparados.length && !window.confirm('Mudar a branch base descarta os arquivos preparados localmente. Continuar?')) return;
    setBranchBase(branch);
  };

  const arquivosSugeridos = arquivosRemotos
    .filter((item) => item.editavel && item.caminho.toLowerCase().includes(filtro.trim().toLowerCase()))
    .slice(0, 100);
  const arquivoAtivo = arquivosPreparados.find((item) => item.caminho.toLowerCase() === caminho.trim().toLowerCase());
  const editorPendente = Boolean(caminho.trim()) && (
    !arquivoAtivo
    || arquivoAtivo.conteudo !== conteudo
    || (arquivoAtivo.sha_esperado || '') !== shaArquivo
  );

  return (
    <section className="github-code-card" aria-label="Leitura de código e pull requests">
      <div className="github-code-heading">
        <div><strong><Code2 size={14} /> Código e pull requests</strong><small>O JARVIS só prepara um PR em rascunho; não altera a branch base nem faz merge.</small></div>
        <span className="github-code-scope">Contents · Workflows · Pull requests</span>
      </div>
      <p className="github-code-note">
        Leia arquivos de texto UTF-8 até 256 KB. A proposta aceita até 10 arquivos e 1 MB no total; caminhos de credenciais,
        `.env` e chaves privadas são recusados. O conteúdo fica apenas na memória local enquanto você prepara a proposta.
      </p>
      <div className="github-repo-controls github-code-controls">
        <label className="field"><span>Branch base</span><select value={branchBase} disabled={ocupado || Boolean(revisao) || branches.length === 0} onChange={(event) => mudarBranch(event.target.value)}>
          {branches.map((branch) => <option key={branch.nome} value={branch.nome}>{branch.nome}</option>)}
        </select></label>
        <label className="field"><span>Filtrar caminhos sugeridos</span><input value={filtro} onChange={(event) => setFiltro(event.target.value)} disabled={Boolean(revisao)} placeholder="Ex.: src/ ou README" /></label>
      </div>
      {!revisao ? (
        <>
          <div className="github-file-editor">
            <div className="github-file-path-row">
              <label className="field"><span>Caminho do arquivo (digite ou escolha uma sugestão)</span><input list="github-file-suggestions" value={caminho} onChange={(event) => selecionarCaminho(event.target.value)} maxLength={400} autoComplete="off" placeholder="src/app.ts" disabled={ocupado} /></label>
              <datalist id="github-file-suggestions">{arquivosSugeridos.map((item) => <option key={item.caminho} value={item.caminho}>{item.caminho} · {Math.ceil(item.tamanho / 1024)} KB</option>)}</datalist>
              <button className="button button-secondary" disabled={ocupado || !branchBase || !caminho.trim()} onClick={() => void lerArquivo()}><RefreshCw size={14} /> Ler</button>
              <button className="button button-ghost" disabled={ocupado || !caminho.trim()} onClick={() => { setConteudo(''); setConteudoOriginal(''); setShaArquivo(''); }}><FilePlus2 size={14} /> Novo</button>
            </div>
            <label className="field"><span>Conteúdo UTF-8</span><textarea className="github-code-textarea" value={conteudo} onChange={(event) => setConteudo(event.target.value)} spellCheck={false} autoComplete="off" rows={10} maxLength={262144} placeholder="Leia um arquivo ou comece um novo." disabled={ocupado} /></label>
            {shaArquivo && <small className="github-code-version"><ShieldCheck size={12} /> A edição será validada contra a versão lida; mudanças remotas serão recusadas.</small>}
            {editorPendente && <small className="github-code-pending">Este arquivo ainda não está na proposta ou mudou depois de ser preparado. Adicione/atualize-o antes de revisar o PR.</small>}
            <button className="button button-secondary" disabled={ocupado || !caminho.trim()} onClick={prepararArquivo}><FilePlus2 size={14} /> Adicionar/atualizar na proposta</button>
          </div>
          {arquivosPreparados.length > 0 && <div className="github-pr-staged"><strong>Arquivos preparados localmente ({arquivosPreparados.length}/10)</strong><ul>{arquivosPreparados.map((item) => <li key={item.caminho}><code>{item.caminho}</code><button className="button button-ghost" aria-label={`Remover ${item.caminho}`} onClick={() => removerArquivo(item.caminho)}><X size={13} /></button></li>)}</ul></div>}
          <label className="field"><span>Título do pull request</span><input value={titulo} onChange={(event) => setTitulo(event.target.value)} maxLength={120} placeholder="Descreva a mudança" disabled={ocupado} /></label>
          <label className="field"><span>Descrição (opcional)</span><textarea value={corpo} onChange={(event) => setCorpo(event.target.value)} rows={3} maxLength={4000} placeholder="Contexto para quem revisará o PR" disabled={ocupado} /></label>
          <button className="button button-primary" disabled={ocupado || editorPendente || !branchBase || !titulo.trim() || arquivosPreparados.length === 0} onClick={() => void revisarPullRequest()}><GitPullRequest size={15} /> {ocupado ? 'Validando…' : 'Preparar para revisão'}</button>
        </>
      ) : (
        <div className="github-pr-review" aria-label="Revisão da proposta">
          <div className="github-pr-review-heading"><strong><ShieldCheck size={15} /> Revisão antes de qualquer escrita</strong><span>Validade: até {revisao.preparo.expira_em_segundos} s desde a preparação</span></div>
          <dl>
            <div><dt>Repositório</dt><dd><code>{revisao.preparo.repo}</code></dd></div>
            <div><dt>Branch base</dt><dd><code>{revisao.preparo.branch_base}</code></dd></div>
            <div><dt>Branch nova</dt><dd><code>{revisao.preparo.branch_nova}</code></dd></div>
            <div><dt>Título</dt><dd>{revisao.preparo.titulo}</dd></div>
            <div><dt>Descrição</dt><dd>{revisao.corpo || 'Sem descrição.'}</dd></div>
          </dl>
          <strong className="github-pr-review-label">Arquivos e conteúdo proposto</strong>
          <div className="github-pr-review-files">
            {revisao.preparo.arquivos.map((item) => {
              const arquivo = revisao.arquivos.find((atual) => atual.caminho === item.caminho);
              return <article key={item.caminho}>
                <header><code>{item.caminho}</code><span>{item.acao} · {item.tamanho} bytes</span></header>
                {arquivo?.sha_esperado && <details><summary>Conteúdo original</summary><pre><code>{arquivo.conteudo_original}</code></pre></details>}
                <details open><summary>Conteúdo proposto</summary><pre><code>{arquivo?.conteudo ?? ''}</code></pre></details>
              </article>;
            })}
          </div>
          <div className="github-pr-warning"><ShieldCheck size={14} /> A confirmação cria somente uma branch e um commit e abre um PR em rascunho. Não faz merge nem altera a branch base. Workflows/verificações existentes ainda podem iniciar.</div>
          <div className="github-pr-review-actions">
            <button className="button button-ghost" disabled={ocupado} onClick={() => void cancelarRevisao()}><X size={14} /> Cancelar proposta</button>
            <button className="button button-primary" disabled={ocupado} onClick={() => void confirmarRevisao()}><GitPullRequest size={14} /> {ocupado ? 'Confirmando…' : 'Confirmar individualmente e criar PR'}</button>
          </div>
        </div>
      )}
      {erro && <div className="github-inline-error" role="alert">{erro}</div>}
      {aviso && <div className="github-inline-success" role="status">{aviso}</div>}
      {urlPr && <a className="github-pr-link" href={urlPr} target="_blank" rel="noreferrer"><ExternalLink size={14} /> Abrir PR no GitHub</a>}
      {branches.length > 0 && <small className="github-code-branch-count"><GitBranch size={12} /> {branches.length} branches disponíveis · {arquivosRemotos.length} caminhos listados</small>}
    </section>
  );
}
