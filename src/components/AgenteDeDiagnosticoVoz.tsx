/**
 * 0.105.66 — painel do agente de diagnóstico da voz (PC).
 *
 * Enquanto o dono testa o JARVIS, este painel mostra, em tempo real, as
 * etapas que o agente registrou e, ao encerrar a sessão, o relatório
 * analisado: o que funcionou, o que não funcionou, qual rota cada etapa
 * usou, e onde a rota saiu de contexto ou se perdeu — ou seja, quando o
 * que foi executado não correspondeu à ordem pedida (falada ou digitada).
 *
 * Escopo PC: o fluxo monitorado é o do navegador (Web Speech API). O
 * caminho CAMCORDER do celular é outro e não passa por este agente.
 */
import { useState } from 'react';
import { useAgenteDiagnostico } from '../hooks/useAgenteDiagnostico';
import { classNames } from '../lib/utils';
import { type EventoDoAgente, type RelatorioDeDiagnostico } from '../lib/vozAgenteDiagnostico';


const LABEL_ESTADO: Record<string, string> = {
  ok: 'funcionou',
  falhou: 'falhou',
  perdeu: 'perdeu',
  'fora-contexto': 'fora de contexto',
  aguardando: 'aguardando',
};

function EtapaBadge({ ev }: { ev: EventoDoAgente }) {
  return (
    <li className={classNames('agente-ev', `agente-ev--${ev.estado}`)}>
      <span className="agente-ev__t">{ev.t} ms</span>
      <span className="agente-ev__etapa">{ev.etapa}</span>
      <span className="agente-ev__rota">{ev.rota}</span>
      <span className="agente-ev__estado">{LABEL_ESTADO[ev.estado] ?? ev.estado}</span>
      {ev.texto && <span className="agente-ev__texto">"{ev.texto}"</span>}
      {ev.detalhe && <span className="agente-ev__detalhe">{ev.detalhe}</span>}
    </li>
  );
}

function ResumoDoRelatorio({ r }: { r: RelatorioDeDiagnostico }) {
  return (
    <div className="agente-relatorio">
      <p className="agente-resumo"><strong>Resumo:</strong> {r.resumo}</p>
      <div className="agente-cols">
        <div className="agente-col">
          <h4>O que funcionou</h4>
          <ul>
            {r.oQueFuncionou.length === 0 && <li className="agente-vazio">nenhuma etapa</li>}
            {r.oQueFuncionou.map((ev) => (
              <li key={ev.id}>
                <strong>{ev.etapa}</strong> · {ev.rota}
                {ev.texto ? ` — "${ev.texto}"` : ''}
              </li>
            ))}
          </ul>
        </div>
        <div className="agente-col">
          <h4>O que não funcionou</h4>
          <ul>
            {r.oQueNaoFuncionou.length === 0 && <li className="agente-vazio">tudo funcionou</li>}
            {r.oQueNaoFuncionou.map((ev) => (
              <li key={ev.id}>
                <strong>{ev.etapa}</strong> · {ev.rota}
                {ev.detalhe ? ` — ${ev.detalhe}` : ''}
              </li>
            ))}
          </ul>
        </div>
        <div className="agente-col">
          <h4>Rota por etapa</h4>
          <ul>
            {Object.entries(r.rotaPorEtapa).map(([etapa, rota]) => (
              <li key={etapa}><strong>{etapa}</strong> → {rota}</li>
            ))}
            {Object.keys(r.rotaPorEtapa).length === 0 && <li className="agente-vazio">sem etapas</li>}
          </ul>
        </div>
      </div>
      {(r.foraDeContexto.length > 0 || !r.ordem.ordemSeguida) && (
        <div className="agente-alerta">
          {r.foraDeContexto.length > 0 && (
            <p><strong>Fora de contexto:</strong> {r.foraDeContexto.map((ev) => ev.detalhe).join('; ')}</p>
          )}
          <p>
            <strong>Ordem:</strong>{' '}
            {r.ordem.desordenado
              ? `execução fora da sequência: "${r.ordem.desordenado.texto}"`
              : r.ordem.perdidos.length
                ? `pedido(s) perdido(s): ${r.ordem.perdidos.map((p) => `"${p.texto}"`).join(', ')}`
                : `ordem de ${r.ordem.pedidos.length} pedido(s) seguida`}
          </p>
        </div>
      )}
    </div>
  );
}

export function AgenteDeDiagnosticoVoz() {
  const { ativo, eventos, comecar, encerrar, limpar } = useAgenteDiagnostico();
  const [relatorio, setRelatorio] = useState<RelatorioDeDiagnostico | null>(null);

  return (
    <section className="agente-diagnostico" aria-label="Agente de diagnóstico da voz">
      <header className="agente-diagnostico__header">
        <strong>AGENTE DE DIAGNÓSTICO DA VOZ</strong>
        <span className="agente-diagnostico__hint">
          {ativo
            ? 'Sessão em andamento: fale e digite seus pedidos; o agente registra cada etapa.'
            : 'Ligue para registrar o fluxo de voz e comando durante o teste.'}
        </span>
      </header>
      <div className="agente-diagnostico__controles">
        <button type="button" onClick={comecar} disabled={ativo}>
          {ativo ? 'Testando…' : 'Começar sessão'}
        </button>
        <button type="button" onClick={() => setRelatorio(encerrar())} disabled={!ativo}>
          Encerrar e analisar
        </button>
        <button type="button" onClick={() => { limpar(); setRelatorio(null); }} disabled={!ativo && !relatorio}>
          Limpar
        </button>
      </div>

      {ativo && (
        <div className="agente-diagnostico__eventos">
          <h4>Etapas registradas ({eventos.length})</h4>
          <ol>
            {eventos.length === 0 && <li className="agente-vazio">ainda sem eventos — faça um pedido</li>}
            {eventos.map((ev) => <EtapaBadge key={ev.id} ev={ev} />)}
          </ol>
        </div>
      )}

      {relatorio && <ResumoDoRelatorio r={relatorio} />}
    </section>
  );
}
