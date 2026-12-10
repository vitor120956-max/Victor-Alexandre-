import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CalendarClock, CheckCircle2, Clock, RefreshCw, Sunrise } from 'lucide-react';
import '../vigia.css';

/**
 * O panorama do dia — o que o JARVIS viu **sozinho**.
 *
 * 0.99.8 — pedido do dono: *"me avise sozinho (te procura de manhã, me cutuca no
 * prazo) e uma tela de panorama"*. As duas coisas são o mesmo dado lido de
 * lugares diferentes: o laço do servidor grava a fila de avisos, e esta tela
 * mostra os avisos e a leitura do dia. Uma fonte só, para o aviso do celular e a
 * tela nunca discordarem.
 */

type Lembrete = {
  id?: string;
  titulo?: string;
  quando?: string;
  atrasado?: boolean;
  tipo?: string;
};

type Aviso = {
  tipo?: string;
  chave?: string;
  titulo?: string;
  quando?: string;
  atrasado?: boolean;
  texto?: string;
};

type Panorama = {
  ok?: boolean;
  agora?: string;
  resumo?: string;
  texto?: string;
  atrasados?: number;
  proximos?: number;
  de_hoje?: number;
  lembretes?: Lembrete[];
};

function horaCurta(iso: string): string {
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  return data.toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function PanoramaPage() {
  const [panorama, setPanorama] = useState<Panorama | null>(null);
  const [avisos, setAvisos] = useState<Aviso[]>([]);
  const [erro, setErro] = useState('');
  const [carregando, setCarregando] = useState(false);
  const [marcados, setMarcados] = useState(false);

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro('');
    try {
      const resposta = await fetch('/api/vigia/avisos');
      if (!resposta.ok) throw new Error(`A API respondeu ${resposta.status}.`);
      const dados = (await resposta.json()) as { avisos?: Aviso[]; panorama?: Panorama };
      setAvisos(Array.isArray(dados.avisos) ? dados.avisos : []);
      setPanorama(dados.panorama ?? null);
      setMarcados(false);
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não consegui falar com a API.');
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    void carregar();
    // O vigia roda de minuto em minuto no servidor; a tela acompanha de dois em
    // dois. Menos que isso é tráfego para nada: o dado muda no máximo 1×/min.
    const relogio = window.setInterval(() => void carregar(), 120_000);
    return () => window.clearInterval(relogio);
  }, [carregar]);

  // Mostrar é o que marca como lido. Antes disso o aviso fica na fila — quem
  // abre a tela à noite não perde o aviso da manhã.
  const marcarLidos = useCallback(async () => {
    if (!avisos.length || marcados) return;
    try {
      await fetch('/api/vigia/avisos/lidos', { method: 'POST' });
      setMarcados(true);
    } catch {
      // Marcar como lido é conveniência: falhar aqui não esconde nada do dono.
    }
  }, [avisos.length, marcados]);

  const lembretes = panorama?.lembretes ?? [];
  const atrasados = lembretes.filter((item) => item.atrasado);
  const proximos = lembretes.filter((item) => !item.atrasado);

  return (
    <div className="panorama">
      <header className="panorama-topo">
        <div>
          <h1><Sunrise size={22} /> Panorama do dia</h1>
          <p>
            O que o JARVIS viu sozinho — ele confere a agenda de minuto em minuto, com
            esta tela fechada.
          </p>
        </div>
        <button className="button" onClick={() => void carregar()} disabled={carregando}>
          <RefreshCw size={16} /> {carregando ? 'Olhando…' : 'Atualizar'}
        </button>
      </header>

      {erro && (
        <p className="panorama-erro"><AlertTriangle size={16} /> {erro}</p>
      )}

      {avisos.length > 0 && !marcados && (
        <section className="panorama-avisos">
          <header>
            <h2><CalendarClock size={18} /> Ele procurou você ({avisos.length})</h2>
            <button className="button button-ghost" onClick={() => void marcarLidos()}>
              <CheckCircle2 size={16} /> Marcar como visto
            </button>
          </header>
          <ul>
            {avisos.map((aviso) => (
              <li key={aviso.chave ?? `${aviso.tipo}-${aviso.titulo}`} className={aviso.atrasado ? 'atrasado' : ''}>
                <strong>{aviso.titulo}</strong>
                {aviso.texto && <p>{aviso.texto}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panorama-resumo">
        <h2>Hoje</h2>
        {panorama ? (
          <>
            <p className="panorama-frase">{panorama.resumo || 'Nada vencendo agora.'}</p>
            <div className="panorama-numeros">
              <span className={atrasados.length ? 'numero alerta' : 'numero'}>
                <Clock size={16} /> {panorama.atrasados ?? 0} atrasada(s)
              </span>
              <span className="numero">{panorama.proximos ?? 0} chegando</span>
              <span className="numero">{panorama.de_hoje ?? 0} hoje</span>
            </div>
          </>
        ) : (
          <p className="panorama-frase">Sem leitura ainda — o vigia começa no próximo minuto.</p>
        )}
      </section>

      {atrasados.length > 0 && (
        <section className="panorama-lista atrasado">
          <h2>Atrasado</h2>
          <ul>
            {atrasados.map((item) => (
              <li key={`${item.id}-${item.quando}`}>
                <strong>{item.titulo || 'Compromisso'}</strong>
                {item.quando && <small>{horaCurta(item.quando)}</small>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {proximos.length > 0 && (
        <section className="panorama-lista">
          <h2>Chegando</h2>
          <ul>
            {proximos.map((item) => (
              <li key={`${item.id}-${item.quando}`}>
                <strong>{item.titulo || 'Compromisso'}</strong>
                {item.quando && <small>{horaCurta(item.quando)}</small>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {panorama && !lembretes.length && (
        <p className="panorama-vazio">
          Nada vencendo. Quando um prazo chegar, ele avisa aqui — e vai avisar no celular
          quando o acesso por ele estiver pronto.
        </p>
      )}
    </div>
  );
}
