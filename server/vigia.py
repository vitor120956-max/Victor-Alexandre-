"""O JARVIS que procura o dono — sem ninguém na frente da tela (0.99.8).

O problema medido em 0.99.7: as automações rodavam num `setInterval` de 30
segundos **dentro do navegador**. Aba fechada, nada acontece — e o JARVIS só
existe quando o dono o chama. Um assistente de vida é o contrário: ele procura.

## O que este módulo faz

Um laço no **servidor**, de minuto em minuto:

1. pergunta à agenda o que está vencendo (`agenda.devidos`, que já existe);
2. junta com a leitura do dia (contas, prazos, foco);
3. guarda o que já avisou em disco, para não repetir nem ao reiniciar;
4. deixa o aviso numa fila que a tela lê — e que o celular vai ler quando o
   acesso por ele estiver pronto.

## Por que disco, e não memória

O `app.py` já documenta o motivo: *"reiniciar a API não cria aviso repetido"*.
Um `set` em memória perderia tudo a cada reinício — e o dono levaria o mesmo
aviso três vezes numa tarde, que é o jeito mais rápido de ensinar alguém a
ignorar os avisos.

## Por que não é um `cron` do sistema

O JARVIS já é um processo: um laço com `asyncio` dentro dele não pede instalação,
não pede administrador e morre junto com o programa. `cron`/Agendador de Tarefas
seria mais um lugar para o dono configurar — e ele pediu zero trabalho manual.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, time as hora_do_dia, timedelta
from pathlib import Path
from typing import Any, Callable

from . import agenda as agenda_local
from . import dados as dados_locais

# Um minuto é o passo do laço. Menos que isso é desperdício de CPU para um
# aviso que tem janela de 30 minutos; mais que isso e o "de manhã" chega tarde.
PASSO_SEGUNDOS = 60

# A primeira leitura do dia. Antes das 6h ninguém quer saber da agenda.
HORA_DO_BOM_DIA = hora_do_dia(7, 0)

# Depois disso, o "bom dia" do dia não sai mais — quem liga o PC ao meio-dia
# não quer receber o resumo da manhã como se fosse cedo.
LIMITE_DO_BOM_DIA = hora_do_dia(11, 0)

ARQUIVO_DE_ESTADO = "vigia.json"


class VigiaError(ValueError):
    """O vigia não pôde ser montado."""


def _caminho(raiz: Path | None = None) -> Path:
    base = Path(raiz) if raiz is not None else Path(dados_locais.raiz())
    return base / ARQUIVO_DE_ESTADO


def carregar_estado(raiz: Path | None = None) -> dict[str, Any]:
    """O que já foi avisado, e quando foi a última leitura do dia."""
    caminho = _caminho(raiz)
    if not caminho.is_file():
        return {"avisados": {}, "bom_dia": ""}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"avisados": {}, "bom_dia": ""}
    if not isinstance(dados, dict):
        return {"avisados": {}, "bom_dia": ""}
    avisados = dados.get("avisados")
    return {
        "avisados": avisados if isinstance(avisados, dict) else {},
        "bom_dia": str(dados.get("bom_dia") or ""),
    }


def salvar_estado(estado: dict[str, Any], raiz: Path | None = None) -> None:
    caminho = _caminho(raiz)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _atrasado(lembrete: dict[str, Any]) -> bool:
    """`devidos` diz o atraso em `tipo`; aceitar os dois nomes evita voltar a errar."""
    if "atrasado" in lembrete:
        return bool(lembrete.get("atrasado"))
    return str(lembrete.get("tipo") or "") == "atrasado"


def _poda(avisados: dict[str, Any], *, agora: datetime, dias: int = 7) -> dict[str, Any]:
    """Esquece avisos velhos: a chave de um lembrete antigo não volta.

    Sem isto o arquivo cresce para sempre — um JSON por dia, milhares de chaves
    num ano, e toda leitura fica mais lenta. Sete dias é mais que a maior janela
    de antecedência da agenda.
    """
    limite = (agora - timedelta(days=dias)).isoformat(timespec="seconds")
    return {
        chave: quando
        for chave, quando in avisados.items()
        if isinstance(quando, str) and quando >= limite
    }


def leitura_do_dia(
    *,
    raiz: Path | None = None,
    agora: datetime | None = None,
    antecedencia: int = 30,
) -> dict[str, Any]:
    """O panorama: o que vence, o que atrasou e o que é o dia de hoje.

    É a mesma conta que a tela de panorama usa, e de propósito: uma fonte só.
    Se o aviso do celular dissesse uma coisa e a tela outra, o dono pararia de
    confiar nos dois.
    """
    momento = agora or datetime.now()
    lembretes = agenda_local.devidos(
        raiz=raiz, agora=momento, antecedencia=antecedencia, incluir_atrasados=True
    )
    # O `agenda.devidos` marca o atraso no campo **`tipo`** (`"atrasado"`), e não
    # num booleano. Ler `item["atrasado"]` dava sempre falso: o panorama dizia
    # "0 atrasadas" com a conta vencida na frente.
    atrasados = [item for item in lembretes if _atrasado(item)]
    proximos = [item for item in lembretes if not _atrasado(item)]

    hoje = momento.date().isoformat()
    de_hoje = [
        item
        for item in agenda_local.listar(raiz=raiz, incluir_concluidos=False).get("itens", [])
        if str(item.get("quando") or "").startswith(hoje)
    ] if hasattr(agenda_local, "listar") else []

    partes: list[str] = []
    if atrasados:
        partes.append(
            f"{len(atrasados)} coisa(s) atrasada(s): "
            + "; ".join(str(item.get("titulo") or item.get("texto") or "?") for item in atrasados[:3])
        )
    if proximos:
        partes.append(
            f"{len(proximos)} chegando: "
            + "; ".join(str(item.get("titulo") or item.get("texto") or "?") for item in proximos[:3])
        )
    if de_hoje:
        partes.append(f"{len(de_hoje)} compromisso(s) hoje.")

    return {
        "agora": momento.isoformat(timespec="seconds"),
        "lembretes": lembretes,
        "atrasados": len(atrasados),
        "proximos": len(proximos),
        "de_hoje": len(de_hoje),
        "resumo": " | ".join(partes) if partes else "Nada vencendo agora.",
        "texto": agenda_local.texto_lembretes(lembretes, agora=momento),
    }


def avisos_novos(
    *,
    raiz: Path | None = None,
    agora: datetime | None = None,
    antecedencia: int = 30,
    estado: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """O que merece aviso agora, e o estado já atualizado.

    Devolve o estado em vez de gravar: quem chama decide quando persistir, e um
    teste não precisa de disco para medir a regra.
    """
    momento = agora or datetime.now()
    atual = dict(estado) if estado is not None else carregar_estado(raiz)
    avisados = dict(atual.get("avisados") or {})

    panorama = leitura_do_dia(raiz=raiz, agora=momento, antecedencia=antecedencia)
    novos: list[dict[str, Any]] = []

    for lembrete in panorama["lembretes"]:
        chave = agenda_local.chave_do_lembrete(lembrete)
        if not chave or chave in avisados:
            continue
        avisados[chave] = momento.isoformat(timespec="seconds")
        novos.append(
            {
                "tipo": "lembrete",
                "chave": chave,
                "titulo": str(lembrete.get("titulo") or lembrete.get("texto") or "Compromisso"),
                "quando": str(lembrete.get("quando") or ""),
                "atrasado": _atrasado(lembrete),
                "texto": agenda_local.texto_lembretes([lembrete], agora=momento),
            }
        )

    # O "bom dia": uma vez por dia, na primeira hora em que o JARVIS está de pé
    # dentro da janela. Quem liga o PC às 6h50 recebe às 7h; quem liga às 8h
    # recebe na hora, e não perde o dia.
    hoje = momento.date().isoformat()
    dentro_da_janela = HORA_DO_BOM_DIA <= momento.time() <= LIMITE_DO_BOM_DIA
    if dentro_da_janela and str(atual.get("bom_dia") or "") != hoje:
        atual["bom_dia"] = hoje
        novos.append(
            {
                "tipo": "bom_dia",
                "chave": f"bom-dia|{hoje}",
                "titulo": f"Bom dia — {panorama['resumo']}",
                "quando": momento.isoformat(timespec="seconds"),
                "texto": panorama["texto"] or panorama["resumo"],
            }
        )

    atual["avisados"] = _poda(avisados, agora=momento)
    return {"novos": novos, "estado": atual, "panorama": panorama}


def registrar_aviso(aviso: dict[str, Any], *, raiz: Path | None = None) -> None:
    """Empilha o aviso para a tela (e, quando houver, para o celular).

    Fila em arquivo, e não em memória, pelo mesmo motivo do estado: a tela pode
    ser aberta depois do aviso, e o aviso tem de estar lá esperando.
    """
    caminho = _caminho(raiz).with_name("avisos.json")
    fila: list[dict[str, Any]] = []
    if caminho.is_file():
        try:
            lido = json.loads(caminho.read_text(encoding="utf-8"))
            if isinstance(lido, list):
                fila = [item for item in lido if isinstance(item, dict)]
        except (OSError, ValueError):
            fila = []
    fila.append(aviso)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(fila[-200:], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def avisos_pendentes(*, raiz: Path | None = None) -> list[dict[str, Any]]:
    caminho = _caminho(raiz).with_name("avisos.json")
    if not caminho.is_file():
        return []
    try:
        lido = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [item for item in lido if isinstance(item, dict)] if isinstance(lido, list) else []


def limpar_avisos(*, raiz: Path | None = None) -> None:
    """A tela já mostrou: a fila esvazia."""
    caminho = _caminho(raiz).with_name("avisos.json")
    try:
        caminho.unlink(missing_ok=True)
    except OSError:
        pass


def _um_passo(
    *,
    raiz: Path | None = None,
    agora: datetime | None = None,
    antecedencia: int = 30,
    ao_avisar: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    """Uma rodada: calcula, empilha e entrega. Separado do laço para ser testável."""
    resultado = avisos_novos(raiz=raiz, agora=agora, antecedencia=antecedencia)
    for aviso in resultado["novos"]:
        registrar_aviso(aviso, raiz=raiz)
        if ao_avisar is not None:
            try:
                ao_avisar(aviso)
            except Exception:  # noqa: BLE001 - avisar não pode derrubar o vigia
                pass
    salvar_estado(resultado["estado"], raiz=raiz)
    return resultado["novos"]


async def vigiar(
    *,
    raiz: Path | None = None,
    passo: int = PASSO_SEGUNDOS,
    ao_avisar: Callable[[dict[str, Any]], None] | None = None,
    parar: asyncio.Event | None = None,
) -> None:
    """O laço do servidor. Roda enquanto a API estiver de pé.

    Erro aqui **não** derruba nada: o vigia é um serviço de conveniência, e a
    última coisa que o dono precisa é a API caindo porque a agenda tinha um
    registro estragado.
    """
    while parar is None or not parar.is_set():
        try:
            _um_passo(raiz=raiz, ao_avisar=ao_avisar)
        except Exception:  # noqa: BLE001
            pass
        try:
            await asyncio.sleep(passo)
        except asyncio.CancelledError:
            return
