/**
 * 0.105.66 — hook de controle da sessão do agente de diagnóstico da voz.
 *
 * O agente é um observador: ele não altera o fluxo de voz, só registra
 * eventos. Este hook conecta o singleton (`vozAgenteDiagnostico`) ao React,
 * permitindo ao dono iniciar/finalizar uma sessão de teste e ler o
 * relatório — que responde o que funcionou, o que não funcionou, qual
 * rota cada etapa usou, e onde a rota saiu de contexto ou se perdeu.
 *
 * Escopo PC: o fluxo monitorado é o do navegador (Web Speech API). O
 * caminho CAMCORDER do Android é outro e não passa por aqui.
 */
import { useCallback, useState } from 'react';
import {
  finalizarSessao,
  iniciarSessao,
  limparSessao,
  sessaoAtual,
  type EventoDoAgente,
  type RelatorioDeDiagnostico,
} from '../lib/vozAgenteDiagnostico';

export interface UseAgenteDiagnostico {
  /** Se a sessão de teste está em andamento. */
  ativo: boolean;
  /** Eventos já registrados na sessão atual. */
  eventos: EventoDoAgente[];
  /** Inicia (ou reinicia) a sessão de teste. */
  comecar: () => void;
  /** Encerra a sessão e devolve o relatório analisado. */
  encerrar: () => RelatorioDeDiagnostico;
  /** Limpa os eventos sem produzir relatório. */
  limpar: () => void;
}

export function useAgenteDiagnostico(): UseAgenteDiagnostico {
  const [ativo, setAtivo] = useState(false);
  const [, forçar] = useState(0);
  const atual = sessaoAtual();
  const eventos = ativo ? (atual?.eventos ?? []) : [];

  const comecar = useCallback(() => {
    limparSessao();
    iniciarSessao();
    setAtivo(true);
    forçar((n) => n + 1);
  }, []);

  const encerrar = useCallback((): RelatorioDeDiagnostico => {
    const relatorio = finalizarSessao();
    setAtivo(false);
    forçar((n) => n + 1);
    return relatorio;
  }, []);

  const limpar = useCallback(() => {
    limparSessao();
    setAtivo(false);
    forçar((n) => n + 1);
  }, []);

  return { ativo, eventos, comecar, encerrar, limpar };
}
