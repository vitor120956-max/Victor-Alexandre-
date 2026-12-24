import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, BrainCircuit, Check, CircleHelp, LoaderCircle, LockKeyhole, Play, RefreshCw, ShieldCheck, Sparkles } from 'lucide-react';
import { useApp } from '../context/AppContext';
import {
  executarConselho,
  getConselhoCatalogo,
} from '../lib/api';
import type {
  ConselhoCatalogo,
  ConselhoParticipante,
  ConselhoResultado,
} from '../lib/api';
import '../conselho-ia.css';

type Modo = 'paralelo_avaliador' | 'redator_critico';
const chaveDo = (p: ConselhoParticipante) => `${p.provedor}::${p.modelo}`;

export function ConselhoIAPage() {
  const { backendOnline } = useApp();
  const [catalogo, setCatalogo] = useState<ConselhoCatalogo | null>(null);
  const [modo, setModo] = useState<Modo>('paralelo_avaliador');
  const [pedido, setPedido] = useState('');
  const [selecionados, setSelecionados] = useState<ConselhoParticipante[]>([]);
  const [avaliador, setAvaliador] = useState('');
  const [resultado, setResultado] = useState<ConselhoResultado | null>(null);
  const [confirmacaoRemota, setConfirmacaoRemota] = useState(false);
  const [carregandoCatalogo, setCarregandoCatalogo] = useState(false);
  const [executando, setExecutando] = useState(false);
  const [erro, setErro] = useState('');

  const carregar = useCallback(async () => {
    if (!backendOnline) return;
    setCarregandoCatalogo(true);
    try {
      const dados = await getConselhoCatalogo();
      setCatalogo(dados);
      setErro('');
      setSelecionados((atuais) => {
        const prontos = dados.provedores.flatMap((provedor) =>
          provedor.pronto
            ? provedor.modelos.map((modelo) => ({ provedor: provedor.id, modelo: modelo.id }))
            : [],
        );
        const sobreviventes = atuais.filter((atual) => prontos.some((opcao) => chaveDo(opcao) === chaveDo(atual)));
        if (sobreviventes.length >= 2) return sobreviventes.slice(0, 4);
        const iniciais: ConselhoParticipante[] = [];
        for (const opcao of [...sobreviventes, ...prontos]) {
          if (!iniciais.some((item) => chaveDo(item) === chaveDo(opcao))) iniciais.push(opcao);
          if (iniciais.length === 3) break;
        }
        return iniciais;
      });
    } catch (problema) {
      setErro(problema instanceof Error ? problema.message : 'Não foi possível ler o catálogo do Conselho.');
    } finally {
      setCarregandoCatalogo(false);
    }
  }, [backendOnline]);

  useEffect(() => { void carregar(); }, [carregar]);

  const opcoes = useMemo(() => catalogo?.provedores.flatMap((provedor) =>
    provedor.modelos.map((modelo) => ({ provedor, modelo, participante: { provedor: provedor.id, modelo: modelo.id } })),
  ) ?? [], [catalogo]);
  const remotos = useMemo(() => [...new Set(selecionados
    .filter((participante) => !catalogo?.provedores.find((provedor) => provedor.id === participante.provedor)?.local)
    .map((participante) => catalogo?.provedores.find((provedor) => provedor.id === participante.provedor)?.nome ?? participante.provedor))], [catalogo, selecionados]);
  const limite = modo === 'redator_critico' ? 3 : 4;
  const quantidadeValida = modo === 'redator_critico' ? selecionados.length === 3 : selecionados.length >= 2 && selecionados.length <= limite;
  const avaliadorValido = modo !== 'paralelo_avaliador' || selecionados.some((item) => chaveDo(item) === avaliador);

  const alternar = (participante: ConselhoParticipante) => {
    setResultado(null);
    setConfirmacaoRemota(false);
    setSelecionados((atuais) => {
      const chave = chaveDo(participante);
      if (atuais.some((item) => chaveDo(item) === chave)) {
        const restantes = atuais.filter((item) => chaveDo(item) !== chave);
        if (avaliador === chave) setAvaliador('');
        return restantes;
      }
      if (atuais.length >= limite) return atuais;
      return [...atuais, participante];
    });
  };

  const executar = async (confirmar: boolean) => {
    if (!pedido.trim() || !quantidadeValida || !avaliadorValido || executando) return;
    setExecutando(true);
    setErro('');
    try {
      const resposta = await executarConselho({
        pedido: pedido.trim(),
        modo,
        participantes: selecionados,
        ...(modo === 'paralelo_avaliador'
          ? { avaliador: selecionados.find((item) => chaveDo(item) === avaliador) }
          : {}),
        confirmar_remoto: confirmar,
      });
      setResultado(resposta);
      setConfirmacaoRemota(false);
    } catch (problema) {
      if (problema instanceof Error && 'code' in problema && problema.code === 'CONFIRMACAO_REMOTA') {
        setConfirmacaoRemota(true);
      } else {
        setErro(problema instanceof Error ? problema.message : 'A execução do Conselho falhou.');
        setConfirmacaoRemota(false);
      }
    } finally {
      setExecutando(false);
    }
  };

  const iniciar = () => {
    setResultado(null);
    if (remotos.length) setConfirmacaoRemota(true);
    else void executar(false);
  };

  return (
    <main className="page-container conselho-ia-page">
      <header className="page-heading">
        <div>
          <span className="eyebrow">ORQUESTRAÇÃO MULTI-MODELO</span>
          <h1>Conselho <span>de IAs</span></h1>
          <p>Escolha modelos, compare perspectivas e revise a síntese. O Conselho só gera texto; não executa ações.</p>
        </div>
        <button className="button button-secondary" onClick={() => void carregar()} disabled={!backendOnline || carregandoCatalogo}>
          {carregandoCatalogo ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />} Atualizar modelos
        </button>
      </header>

      <div className="conselho-ia-grid">
        <section className="conselho-ia-card">
          <div className="conselho-ia-card-title"><BrainCircuit size={18} /><div><h2>Configurar rodada</h2><p>Modelos locais aparecem primeiro; remoto só após sua confirmação.</p></div></div>
          <label className="conselho-ia-label" htmlFor="conselho-pedido">O que quer que as IAs analisem?</label>
          <textarea id="conselho-pedido" className="conselho-ia-pedido" maxLength={4000} value={pedido} onChange={(event) => { setPedido(event.target.value); setResultado(null); }} placeholder="Escreva somente a pergunta ou tarefa. Memória, histórico e arquivos não são anexados." />
          <div className="conselho-ia-count">{pedido.length}/4000 · não cole senhas, chaves ou dados que não deseja enviar</div>

          <fieldset className="conselho-ia-modos">
            <legend>Modo de trabalho</legend>
            <label className={modo === 'paralelo_avaliador' ? 'ativo' : ''}>
              <input type="radio" name="conselho-modo" checked={modo === 'paralelo_avaliador'} onChange={() => { setModo('paralelo_avaliador'); setResultado(null); setConfirmacaoRemota(false); }} />
              <span><strong>Paralelo + avaliador</strong><small>Modelos respondem separados; um escolhido compara e sintetiza.</small></span>
            </label>
            <label className={modo === 'redator_critico' ? 'ativo' : ''}>
              <input type="radio" name="conselho-modo" checked={modo === 'redator_critico'} onChange={() => { setModo('redator_critico'); setResultado(null); setConfirmacaoRemota(false); }} />
              <span><strong>Redator → crítico → síntese</strong><small>Três modelos distintos trabalham em sequência.</small></span>
            </label>
          </fieldset>

          <div className="conselho-ia-modelos-head"><div><h3>Participantes</h3><p>{modo === 'redator_critico' ? 'Marque exatamente três modelos; a ordem define os papéis.' : 'Marque de dois a quatro. O avaliador pode ser um deles.'}</p></div><span>{selecionados.length}/{limite}</span></div>
          <div className="conselho-ia-model-list">
            {opcoes.map(({ provedor, modelo, participante }) => {
              const posicao = selecionados.findIndex((item) => chaveDo(item) === chaveDo(participante)) + 1;
              const marcado = posicao > 0;
              const rotuloOrdem = modo === 'redator_critico'
                ? ['REDATOR', 'CRÍTICO', 'SÍNTESE'][posicao - 1]
                : `#${posicao}`;
              return (
                <label key={chaveDo(participante)} className={`conselho-ia-model ${marcado ? 'marcado' : ''} ${!provedor.pronto ? 'indisponivel' : ''}`}>
                  <input type="checkbox" checked={marcado} disabled={!provedor.pronto || (!marcado && selecionados.length >= limite)} onChange={() => alternar(participante)} />
                  <span className="conselho-ia-check">{marcado && <Check size={13} />}</span>
                  <span className="conselho-ia-model-copy"><strong>{modelo.nome}</strong><small>{provedor.nome} · {provedor.local ? 'local' : provedor.pronto ? 'remoto configurado' : 'sem chave configurada'}</small></span>
                  {marcado && <em className="conselho-ia-order" title={`Participante ${posicao}${modo === 'redator_critico' ? `: ${rotuloOrdem.toLowerCase()}` : ''}`}>{rotuloOrdem}</em>}
                  {provedor.local ? <em className="conselho-ia-badge local">LOCAL</em> : <em className="conselho-ia-badge remoto">API</em>}
                </label>
              );
            })}
            {!opcoes.length && <p className="conselho-ia-empty">{carregandoCatalogo ? 'Lendo configurações…' : 'Configure pelo menos um modelo em Configurações → Modelos de IA.'}</p>}
          </div>

          {modo === 'paralelo_avaliador' && (
            <label className="conselho-ia-label conselho-ia-evaluator">Avaliador da síntese
              <select value={avaliador} onChange={(event) => setAvaliador(event.target.value)}>
                <option value="">Escolha entre os participantes</option>
                {selecionados.map((item) => {
                  const provedor = catalogo?.provedores.find((p) => p.id === item.provedor);
                  return <option key={chaveDo(item)} value={chaveDo(item)}>{provedor?.nome ?? item.provedor} · {item.modelo}</option>;
                })}
              </select>
            </label>
          )}

          {remotos.length > 0 && (
            <div className="conselho-ia-privacy"><LockKeyhole size={16} /><p>Selecionou API remota: <strong>{remotos.join(', ')}</strong>. O JARVIS pede confirmação antes de transmitir. Cota e preço dependem da conta do provedor.</p></div>
          )}
          {!remotos.length && selecionados.length > 0 && (
            <div className="conselho-ia-privacy local"><ShieldCheck size={16} /><p>Esta rodada usa somente modelos locais configurados; nenhum pedido vai à nuvem.</p></div>
          )}

          {confirmacaoRemota && (
            <div className="conselho-ia-confirm" role="alertdialog" aria-label="Confirmar envio remoto">
              <div><AlertTriangle size={17} /><strong>Confirmar envio aos provedores?</strong></div>
              <p>Os provedores selecionados receberão o pedido. Na avaliação/crítica, também receberão texto produzido por outros modelos. Não são anexados histórico, memória ou arquivos. O custo não é estimado pelo JARVIS.</p>
              <div className="conselho-ia-confirm-actions">
                <button className="button button-secondary" onClick={() => setConfirmacaoRemota(false)} disabled={executando}>Cancelar</button>
                <button className="button button-primary" onClick={() => void executar(true)} disabled={executando}>{executando ? <LoaderCircle className="spin" size={15} /> : <Check size={15} />} Confirmar e enviar</button>
              </div>
            </div>
          )}

          {erro && <div className="conselho-ia-error" role="alert"><AlertTriangle size={16} />{erro}</div>}
          <button className="button button-primary conselho-ia-run" onClick={iniciar} disabled={!backendOnline || !pedido.trim() || !quantidadeValida || !avaliadorValido || executando || confirmacaoRemota}>
            {executando ? <LoaderCircle className="spin" size={16} /> : remotos.length ? <LockKeyhole size={16} /> : <Play size={16} />}
            {executando ? 'Consultando…' : remotos.length ? 'Revisar confirmação remota' : 'Executar Conselho local'}
          </button>
          {!backendOnline && <p className="conselho-ia-error">Conecte o servidor JARVIS para carregar modelos.</p>}
        </section>

        <section className="conselho-ia-card conselho-ia-results">
          <div className="conselho-ia-card-title"><Sparkles size={18} /><div><h2>Resultado</h2><p>Respostas são sugestões não verificadas; revise antes de agir.</p></div></div>
          {!resultado && <div className="conselho-ia-empty large"><CircleHelp size={22} /><p>O Conselho ainda não foi executado.</p><small>Nenhum prompt sai do JARVIS até você pedir e confirmar quando houver modelos remotos.</small></div>}
          {resultado && (
            <>
              {resultado.respostas?.map((resposta, index) => (
                <article className="conselho-ia-response" key={`${resposta.provedor}-${resposta.modelo}`}>
                  <div><span>MODELO {index + 1}</span><strong>{resposta.provedor} · {resposta.modelo}</strong></div>
                  <p>{resposta.resposta}</p>
                </article>
              ))}
              {resultado.etapas?.map((etapa) => (
                <article className="conselho-ia-response" key={etapa.papel}>
                  <div><span>{etapa.papel.toUpperCase()}</span><strong>{etapa.provedor} · {etapa.modelo}</strong></div>
                  <p>{etapa.texto}</p>
                </article>
              ))}
              <article className="conselho-ia-synthesis"><div><Sparkles size={15} /><strong>Síntese</strong></div><p>{resultado.sintese}</p></article>
              <p className="conselho-ia-result-note">{resultado.aviso}</p>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
