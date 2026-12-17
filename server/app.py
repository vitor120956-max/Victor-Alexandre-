"""Aplicação FastAPI do núcleo JARVIS."""
from __future__ import annotations

import asyncio
import ipaddress
from concurrent.futures import ThreadPoolExecutor
import json
import mimetypes
import re
import secrets
import os
import threading
import tempfile
import time
import traceback
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Literal
from urllib.parse import quote, urlparse

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import atualizacao as atualizacao_local
from . import interface_web
from . import gestos as gestos_mod
from . import modelos as modelos_mod
from . import provedores as provedores_mod
from . import conectores as conectores_mod
from . import conectores_tokens as tokens_mod
from . import chaves as chaves_mod
from . import github_actions as github_actions_mod
from . import github_vault as github_vault_mod
from . import google_drive_accounts as google_drive_accounts_mod
from . import google_drive_finance as google_drive_finance_mod
from . import drive_organizer as drive_organizer_mod
from . import conserto
from . import dados as dados_locais
from . import repositorios_locais as repositorios_locais_mod
from .agente_local import (
    RECEITAS,
    AgenteError,
    atender as agente_atender,
    carregar_locais,
    ensinar_por_nome,
    esquecer,
    painel as agente_painel,
    pesquisar_e_guardar,
    remover_falha,
    remover_local,
)
from .ai import AIProvider, AIRequest, AIUnavailable, OpenAICompatibleProvider
from .estacao_runtime import EstacaoRuntime, EstacaoRuntimeError
from .miniagentes import MiniAgenteOrquestrador, pedido_de_desenvolvimento
from .pesquisa import responder as pesquisa_responder
from .reverse import ARTIFACT_EXTENSIONS, MAX_ARTIFACT_BYTES, artifact_file, list_artifacts, reverse_root
from . import acoes as acoes_mod
from . import conversas_drive as conversas_drive_mod
from . import agenda as agenda_local
from . import conversa as conversa_mod
from . import tempo as tempo_mod
from . import calendario as calendario_mod
from . import anatomia as anatomia_mod
from . import diagnostico_celular as diagnostico_celular_mod
from . import varredura as varredura_mod
from . import jogo as jogo_mod
from . import jogo_web as jogo_web_mod
from . import sistema as sistema_mod
from . import tela_pc as tela_pc_mod
from . import tokens
from .sistema import SistemaError, token_host as sistema_token_host
from .skill_registry import SkillError, SkillRegistry, build_registry, precisa_confirmar
from . import vigia as vigia_local
from .workspace import MAX_DOCUMENT_BYTES, VISIBLE_EXTENSIONS, download_url, regular_file, safe_path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_BODY_BYTES = 2_000_000
MAX_UPLOAD_BODY_BYTES = MAX_DOCUMENT_BYTES + 1_000_000


# 0.103.1 — causas que o aparelho não explica: o navegador não deu microfone,
# a página não é contexto seguro, a permissão foi negada ou o serviço de voz
# ficou sem rede. Nenhuma delas pede a leitura do `dumpsys audio`.
# 0.105.0 — `voz-sem-suporte` é a fala num navegador sem `speechSynthesis`: o
# aparelho não explica nada. `voz-muda` (a fala não saiu) lê o volume de mídia.
_CAUSAS_SEM_LEITURA = frozenset(
    {"sem-suporte", "inseguro", "sem-permissao", "sem-rede", "voz-sem-suporte"}
)


class VozFalhaInput(BaseModel):
    """O que a tela manda quando o microfone falha (0.103.1)."""

    model_config = ConfigDict(extra="ignore")

    codigo: str = Field(default="", max_length=60)
    causa: str = Field(default="", max_length=40)
    nivel: float = Field(default=0.0, ge=0.0, le=1.0)
    pico: float = Field(default=0.0, ge=0.0, le=1.0)
    medido: bool = False


# 0.104.0 — o jogo no celular: reconhecer o app da frente da tela e adaptar os
# controles a ele (a tecla do PC vira toque no botão do jogo).
class JogoAprenderInput(BaseModel):
    """Quanto tempo esperar o toque do dono no aparelho."""

    model_config = ConfigDict(extra="forbid")

    espera: int = Field(default=25, ge=5, le=60)


class JogoPontoInput(BaseModel):
    """Um ponto da tela, em fração (0 a 1)."""

    model_config = ConfigDict(extra="forbid")

    fx: float = Field(ge=0.0, le=1.0)
    fy: float = Field(ge=0.0, le=1.0)


class JogoSalvarInput(BaseModel):
    """A tecla que passa a tocar o ponto (`fx`, `fy`) do jogo `pacote`.

    0.105.0 — `tipo` é `"botao"` (o padrão) ou `"analogico"`; no analógico,
    `destino` é o ponto até onde o dedo desliza a partir do centro.
    """

    model_config = ConfigDict(extra="forbid")

    pacote: str = Field(default="", max_length=130)
    tecla: str = Field(default="", max_length=40)
    fx: float | None = Field(default=None, ge=0.0, le=1.0)
    fy: float | None = Field(default=None, ge=0.0, le=1.0)
    nome: str | None = Field(default=None, max_length=60)
    tipo: Literal["botao", "analogico"] | None = None
    destino: JogoPontoInput | None = None


class JogoTeclaDoLayoutInput(BaseModel):
    """Uma tecla do layout que o JARVIS montou (e que o dono revisou)."""

    model_config = ConfigDict(extra="forbid")

    tecla: str = Field(min_length=1, max_length=40)
    tipo: Literal["botao", "analogico"] = "botao"
    fx: float = Field(ge=0.0, le=1.0)
    fy: float = Field(ge=0.0, le=1.0)
    destino: JogoPontoInput | None = None
    substitui: str = Field(default="", max_length=40)


class JogoMontarInput(BaseModel):
    """As teclas que passam a valer para o jogo — o layout aplicado."""

    model_config = ConfigDict(extra="forbid")

    pacote: str = Field(min_length=3, max_length=130)
    teclas: list[JogoTeclaDoLayoutInput] = Field(min_length=1, max_length=40)
    nome: str | None = Field(default=None, max_length=60)


class JogoEsquecerInput(BaseModel):
    """Sem `tecla`, apaga o jogo inteiro."""

    model_config = ConfigDict(extra="forbid")

    pacote: str = Field(min_length=3, max_length=130)
    tecla: str = Field(default="", max_length=40)


class JogoTeclaInput(BaseModel):
    """Um toque pedido pela tela (o botão “Testar” de cada tecla)."""

    model_config = ConfigDict(extra="forbid")

    pacote: str = Field(default="", max_length=130)
    tecla: str = Field(min_length=1, max_length=40)
    acao: Literal["apertar", "soltar", "tocar"] = "tocar"


class CelularConversaSalvarInput(BaseModel):
    """Transcrição selecionada no Android; só grava após a confirmação nativa."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    request_id: str = Field(alias="requestId", min_length=36, max_length=36)
    app_name: str = Field(default="", alias="appName", max_length=100)
    chat_title: str = Field(default="", alias="chatTitle", max_length=140)
    text: str = Field(min_length=1, max_length=conversas_drive_mod.LIMITE_TEXTO)
    truncated: bool = False
    confirmed: bool = False


class PesquisaRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    pergunta: str = Field(min_length=3, max_length=400)
    autorizacao: str = Field(default="")
    limite: int = Field(default=6, ge=1, le=10)
    paginas: int = Field(default=2, ge=0, le=3)
    # Sem chave de API: a fonte é escolhida aqui, não no provedor.
    fonte: str = Field(default="auto", pattern="^(auto|duckduckgo|wikipedia|youtube)$")


class ChavesRequest(BaseModel):
    """O que chega da tela: o texto colado, com ou sem rótulo em volta."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    texto: str = Field(min_length=4, max_length=20_000)
    acrescentar: bool = False


class ChavesTesteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    # 1-based; vazio testa todas.
    indice: int | None = Field(default=None, ge=1, le=20)


class ConectorEmailRequest(BaseModel):
    """A caixa de e-mail do dono: usuário, senha de app e, se preciso, servidor."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    usuario: str = Field(min_length=5, max_length=200)
    senha: str = Field(min_length=8, max_length=200)
    servidor: str = Field(default="", max_length=120)
    pasta: str = Field(default="", max_length=80)


class ConectorTokenRequest(BaseModel):
    """Token pessoal de um serviço (Notion, Linear, Dropbox, Vercel, Supabase)."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    token: str = Field(min_length=8, max_length=400)
    endereco: str = Field(default="", max_length=200)


class GitHubVaultCriarRequest(BaseModel):
    """Dados enviados uma vez à própria máquina; credencial nunca é devolvida."""

    model_config = ConfigDict(extra="forbid")

    senha: str
    app_id: str = Field(default="", max_length=20)
    # Sem limite Pydantic: erros de validação não podem ecoar a chave privada.
    private_key_pem: str = ""


class GitHubVaultSenhaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # O validador do cofre produz erro seguro, sem incluir a senha na resposta.
    senha: str


class GoogleDriveVaultSenhaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    senha: str


class GoogleDriveOAuthStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rotulo: str = Field(min_length=1, max_length=32)


class GoogleDriveAccountRemoveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conta_id: str = Field(min_length=36, max_length=36, pattern=r"^[a-f0-9-]{36}$")
    confirmacao: Literal["REMOVER"]


class GoogleDriveGlobalInventoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conta_ids: list[str] = Field(min_length=2, max_length=3)

    @field_validator("conta_ids")
    @classmethod
    def contas_unicas(cls, valores: list[str]) -> list[str]:
        if len(set(valores)) != len(valores):
            raise ValueError("Selecione cada conta Google uma vez.")
        if any(not re.fullmatch(r"[a-f0-9-]{36}", valor) for valor in valores):
            raise ValueError("Uma conta selecionada não tem identificador válido.")
        return valores


class GoogleDriveActionPrepareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    acao: Literal["mover", "lixeira"]
    arquivo_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    pasta_destino_id: str = Field(default="", max_length=256, pattern=r"^[A-Za-z0-9_-]*$")


class GoogleDriveActionConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket: str = Field(min_length=32, max_length=256)
    confirmacao: Literal["MOVER", "ENVIAR_A_LIXEIRA", "COPIAR_PARA_OUTRA_CONTA"]


class GoogleDriveCrossAccountCopyPrepareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conta_destino_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    pasta_destino_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    arquivo_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")


class GoogleDriveFinanceLedgerWriteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    md5_esperado: str = Field(default="", max_length=32, pattern=r"^[a-fA-F0-9]*$")
    livro: dict[str, Any]


class GoogleDriveTrashBatchPrepareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    arquivo_ids: list[str] = Field(min_length=2, max_length=1000)

    @field_validator("arquivo_ids")
    @classmethod
    def ids_unicos_validos(cls, valores: list[str]) -> list[str]:
        if len(set(valores)) != len(valores):
            raise ValueError("Cada arquivo pode aparecer uma única vez no lote.")
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", valor) for valor in valores):
            raise ValueError("O lote contém um identificador de arquivo inválido.")
        return valores


class GoogleDriveTrashBatchConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket: str = Field(min_length=32, max_length=256)
    confirmacao: Literal["ENVIAR_A_LIXEIRA"]


class GitHubSecretPrepareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    installation_id: int = Field(gt=0)
    repo: str = Field(min_length=3, max_length=210)
    nome: str = Field(min_length=1, max_length=100)
    # O limite em bytes é validado pelo módulo sem refletir o valor na resposta.
    valor: str = ""


class GitHubSecretDeletePrepareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    installation_id: int = Field(gt=0)
    repo: str = Field(min_length=3, max_length=210)
    nome: str = Field(min_length=1, max_length=100)


class GitHubSecretConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacao_id: str = Field(min_length=20, max_length=80)
    confirmacao: Literal["CONFIRMAR"]


class GitHubSecretCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacao_id: str = Field(min_length=20, max_length=80)


class GitHubPrFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caminho: str = Field(min_length=1, max_length=400)
    conteudo: str = Field(max_length=262_144)
    sha_esperado: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{40,64}$")


class GitHubPrPrepareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    installation_id: int = Field(gt=0)
    repo: str = Field(min_length=3, max_length=210)
    branch_base: str = Field(min_length=1, max_length=120)
    titulo: str = Field(min_length=5, max_length=120)
    corpo: str = Field(default="", max_length=4_000)
    arquivos: list[GitHubPrFileInput] = Field(min_length=1, max_length=10)


class GitHubPrConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacao_id: str = Field(min_length=20, max_length=80)
    confirmacao: Literal["CONFIRMAR"]


class ProvedorRequest(BaseModel):
    """Trocar a casa: `groq`, `google`, `openrouter`, `deepseek`…"""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    provedor: str = Field(min_length=2, max_length=40)
    modelo: str | None = Field(default=None, max_length=120)


class ModeloRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    modelo: str = Field(min_length=1, max_length=120)


class AgenteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    pedido: str = Field(min_length=3, max_length=2_000)
    autorizacao: str = Field(default="")
    criar: bool = True
    consultar_web: bool = Field(default=True, alias="consultarWeb")
    confirmar: bool = False
    # Primeira passada do chat com o cérebro ligado: só skill, sem web e sem
    # criar skill local. Se nada servir, quem responde é o modelo (0.79.0).
    somente_skill: bool = Field(default=False, alias="somenteSkill")


class EnsinarRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    pedido: str = Field(min_length=3, max_length=400)
    alvo: str = Field(min_length=2, max_length=120)


class PesquisarRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    pedido: str = Field(min_length=3, max_length=400)
    autorizacao: str = Field(default="")


class ExecuteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    parameters: dict[str, Any] = Field(default_factory=dict)
    dry_run: bool = Field(default=False, alias="dryRun")
    confirmed: bool = False


class EstacaoExecutarRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ferramenta: str = Field(min_length=2, max_length=40)
    argumentos: dict[str, Any] = Field(default_factory=dict)
    tarefa: str = Field(default="", max_length=200)


class EstacaoDecidirRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aprovado: bool
    nota: str = Field(default="", max_length=400)


class EstacaoPoliticaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permissao: str = Field(min_length=3, max_length=40)
    decisao: str = Field(min_length=3, max_length=8)


class EstacaoDesenvolvimentoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ativo: bool


class EstacaoBuscarRepositorioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consulta: str = Field(default="", max_length=80)


class EstacaoSelecionarRepositorioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caminho: str = Field(min_length=1, max_length=4_000)


class EstacaoAutomacaoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=1, max_length=40)
    cron: str = Field(min_length=9, max_length=80)
    comando: str = Field(min_length=1, max_length=8_000)
    minutos: int = Field(default=10, ge=1, le=60)


def _avisar_versao_nova(parar: threading.Event) -> threading.Thread:
    """Uma checagem só, ao subir — e só se a checagem automática estiver ligada.

    Baixa apenas o `manifest.json` (~57 KB) e compara hash por hash. O aviso
    também aparece no topo da tela; aqui é para quem olha o terminal e para o
    caso de a tela estar fechada. Nada é baixado nem aplicado: só o aviso.
    """

    def laco() -> None:
        if parar.wait(8) or not atualizacao_local.ligado():
            return
        try:
            dados = atualizacao_local.verificar()
        except Exception:  # noqa: BLE001 - sem rede, segue sem aviso
            return
        if not dados.get("disponivel"):
            return
        print(
            f"JARVIS atualizacao: versao {dados.get('remota')} disponivel "
            f"({dados.get('a_baixar')} arquivo(s), {dados.get('bytes')} bytes, "
            f"a sua e {dados.get('local')}). Abra a tela ou rode atualizar.bat."
        )

    thread = threading.Thread(target=laco, daemon=True, name="atualizacao-aviso")
    thread.start()
    return thread


def _estacao_lifespan(runtime: EstacaoRuntime):
    @asynccontextmanager
    async def lifespan(_app: FastAPI):  # type: ignore[no-untyped-def]
        runtime.recuperar()
        parar = threading.Event()

        def laco() -> None:
            while not parar.wait(30):
                try:
                    runtime.tick()
                except Exception:  # noqa: BLE001 - o agendador não pode derrubar a API
                    continue

        thread = threading.Thread(target=laco, daemon=True, name="estacao-agenda")
        thread.start()
        _avisar_versao_nova(parar)

        # 0.99.30 — o JARVIS que procura o dono.
        #
        # Até aqui, "aviso" era um `setInterval` no navegador: aba fechada, nada
        # acontece. Este laço vive no **servidor**, então o aviso das 7h sai com
        # o navegador fechado — que é o ponto de um assistente e não de uma tela.
        # Thread e não `asyncio`: o vigia é síncrono e curto (ler dois JSON e
        # comparar), e rodar aqui fora evita competir com as rotas da API.
        def laco_do_vigia() -> None:
            while not parar.wait(vigia_local.PASSO_SEGUNDOS):
                try:
                    novos = vigia_local._um_passo()
                    if novos:
                        print(f"  [vigia] {len(novos)} aviso(s) novo(s) esperando na tela.")
                except Exception:  # noqa: BLE001 - o vigia nunca derruba a API
                    continue

        vigia_thread = threading.Thread(target=laco_do_vigia, daemon=True, name="jarvis-vigia")
        vigia_thread.start()

        # 0.99.30 — a conexão que cai quando a tela apaga.
        #
        # O dono conectou e, ao apagar a tela, a conexão caiu. Não é defeito
        # nosso: o `adbd` do Android encerra a sessão sem fio por economia. Mas
        # reconectar só acontecia se ele pedisse — e ninguém devia descobrir a
        # queda no momento em que precisa espelhar. Este laço olha a cada 30 s e
        # religa sozinho. Fica quieto se nunca houve conexão: sem isso, quem
        # nunca pareou veria erro de conexão sem ter pedido nada.
        from . import sem_fio as sem_fio_mod  # noqa: PLC0415

        sem_fio_mod._garantir_vigia_de_conexao()
        try:
            yield
        finally:
            parar.set()

    return lifespan


def _estacao_erro(mensagem: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": "ESTACAO_ERROR", "message": mensagem}}


async def _tecla_da_pagina(jogo_celular_mod: Any, linha: bytes) -> None:
    """Uma linha do fluxo de teclas da página em foco.

    Linha vazia, JSON quebrado ou ação desconhecida são ignorados de propósito:
    o fluxo não pode morrer por um byte errado. Erro de jogo (a conexão caiu, a
    tecla não existe) também não derruba o fluxo — o estado da sessão, que a
    página lê, é que conta o que aconteceu.
    """
    if not linha.strip():
        return
    try:
        evento = json.loads(linha)
    except ValueError:
        return
    if not isinstance(evento, dict):
        return
    acao = str(evento.get("acao") or "")
    if acao == "foco":
        jogo_celular_mod.relatar_foco_da_pagina(True)
        return
    tecla = str(evento.get("tecla") or "")[:40]
    pacote = str(evento.get("pacote") or "")[:130]
    try:
        if acao == "apertar":
            await asyncio.to_thread(jogo_celular_mod.apertar, pacote, tecla)
        elif acao == "soltar":
            await asyncio.to_thread(jogo_celular_mod.soltar, pacote, tecla)
        elif acao == "tocar":
            await asyncio.to_thread(jogo_celular_mod.tocar, pacote, tecla)
    except jogo_celular_mod.JogoError:
        pass


class RateLimiter:
    def __init__(self) -> None:
        self.buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        bucket = self.buckets[key]
        while bucket and bucket[0] <= now - window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


# Quem está na própria máquina: 127.0.0.1 e ::1. O "testclient" é o cliente
# de teste do Starlette, que não tem IP real — só existe em teste.
ENDERECOS_LOCAIS = {"127.0.0.1", "::1", "localhost", "testclient"}

def _veio_da_propria_maquina(request: Request) -> bool:
    return bool(request.client) and request.client.host in ENDERECOS_LOCAIS


def _erro_estacao_nao_local(request: Request) -> JSONResponse | None:
    if _veio_da_propria_maquina(request):
        return None
    return JSONResponse(
        status_code=403,
        content={
            "ok": False,
            "error": {
                "code": "ESTACAO_LOCAL_ONLY",
                "message": "Esta ação da Estação só pode ser feita neste computador.",
            },
        },
    )


def _estacao_chamadas_visiveis(request: Request, chamadas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Chamadas vinculadas a repositórios locais só aparecem nesta máquina."""
    if _veio_da_propria_maquina(request):
        return chamadas
    return [chamada for chamada in chamadas if not chamada.get("projeto")]


def _veio_da_rede_privada(request: Request) -> bool:
    """A gravação móvel não fica exposta a conexões vindas da internet pública."""
    if not request.client:
        return False
    host = request.client.host.split("%", 1)[0]
    if host == "testclient":
        return True
    try:
        endereco = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(endereco, ipaddress.IPv6Address) and endereco.ipv4_mapped:
        endereco = endereco.ipv4_mapped
    return endereco.is_private or endereco.is_loopback or endereco.is_link_local


def _mesma_origem(request: Request) -> bool:
    """Recusa página de fora tentando disparar a API (CSRF).

    O navegador sempre manda `Origin` quando a página é de outro site. Se a
    origem não for local nem o próprio host da API, a requisição não passa.
    """
    cabecalho = request.headers.get("origin") or request.headers.get("referer") or ""
    if not cabecalho:
        return True
    try:
        nome = (urlparse(cabecalho).hostname or "").lower()
    except ValueError:
        return False
    if not nome:
        return False
    if nome in ENDERECOS_LOCAIS:
        return True
    proprio = (request.headers.get("host") or "").split(":")[0].lower()
    return bool(proprio) and nome == proprio

def _autorizacao_do_dono(
    request: Request,
    definition: Any,
    parametros: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Modo dono: completa o token de host e o plano quando o pedido é daqui.

    A regra mora em `sistema.confiar_no_pedido`: desde a 0.74.0 vale para a
    própria máquina por padrão, e `JARVIS_HOST_EXIGIR_TOKEN_LOCAL=1` devolve o
    pedido de token até em 127.0.0.1. Requisição de outra máquina nunca preenche.
    """
    if not sistema_mod.confiar_no_pedido(_veio_da_propria_maquina(request)):
        return parametros, False
    dados = dict(parametros)
    preencheu = False
    try:
        campos = set((definition.input_model.model_json_schema().get("properties") or {}))
    except Exception:  # schema quebrado não vira bypass
        return parametros, False
    if "autorizacao" in campos:
        token = sistema_token_host()
        atual = str(dados.get("autorizacao") or "").strip()
        # No modo dono, quem está na própria máquina não digita token — e não deve
        # ser punido quando o valor chega torto (o chat já mandou a frase inteira
        # no campo, por exemplo). Só o que **não parece token** é trocado: cada
        # camada (sistema, elevação, evolução) tem o seu arquivo de token, então
        # um valor com formato válido segue para a validação de quem o conhece.
        if token and (not atual or not tokens.parece_token(atual)):
            dados["autorizacao"] = token
            preencheu = True
    if definition.id == "sistema.executar" and not str(dados.get("confirmacao") or "").strip():
        pendentes = sistema_mod.planos_pendentes()
        if len(pendentes) == 1:
            dados["confirmacao"] = pendentes[0]["confirmacao"]
            preencheu = True
    return dados, preencheu


def _rotulo_dono() -> str:
    """Como o banner explica o token — sem prometer o que a configuração não faz."""
    if sistema_mod.exigir_token_local():
        return "token exigido até nesta máquina (JARVIS_HOST_EXIGIR_TOKEN_LOCAL=1)"
    if sistema_mod.confiar_local():
        return "LIGADO (sem digitar token nesta máquina)"
    return "automático na própria máquina (127.0.0.1 não digita token)"


def pasta_da_interface(base: Path | None = None) -> Path | None:
    """Onde está a interface já compilada: `dist` (build local) ou `web-dist` (embutida no Git).

    A decisão inteira mora em `server/interface_web.py`, com a ordem: variável de
    ambiente → **versão carimbada no build** → data do `index.html` → `dist`.
    Aqui fica só o nome que o resto do projeto já conhece.

    O porquê do carimbo: a regra por data consertou um caso real (`dist` velho
    escondendo `web-dist` novo), mas data mente em cópia por pendrive e em
    backup restaurado — e o relato de “atualizei e a tela continua a antiga”
    continuou aparecendo. Versão está escrita dentro do arquivo.
    """
    return interface_web.escolher(base)


def create_app(
    *,
    ai_provider: AIProvider | None = None,
    registry: SkillRegistry | None = None,
    estacao: EstacaoRuntime | None = None,
    agente_root: Path | None = None,
) -> FastAPI:
    load_dotenv(PROJECT_ROOT / ".env")
    dados_locais.apontar()
    provider = ai_provider or OpenAICompatibleProvider()
    files_root_value = os.getenv("JARVIS_FILES_ROOT", "").strip()
    files_root = Path(files_root_value).expanduser() if files_root_value else PROJECT_ROOT / "storage" / "user-files"
    skill_registry = registry or build_registry(files_root, ai_provider=provider)
    estacao_runtime = estacao or EstacaoRuntime(root=skill_registry.files_root, project_root=PROJECT_ROOT)
    pasta_agente = Path(agente_root) if agente_root else PROJECT_ROOT / "storage"
    # A camada de host exige prova de acesso: o token aparece aqui, no terminal de
    # quem subiu a API, e nunca numa resposta HTTP.
    if os.getenv("JARVIS_HOST_TOKEN_SILENCIOSO", "0") != "1":
        _token_host = sistema_token_host()
        if _token_host:
            print(
                "JARVIS modo host: token em storage/host-token.txt -> "
                f"{_token_host[:4]}…{_token_host[-4:]} "
                f"(rede={'ligada' if os.getenv('JARVIS_HOST_REDE') == '1' else 'desligada'}, "
                f"instalar={'ligado' if os.getenv('JARVIS_HOST_INSTALAR') == '1' else 'desligado'}, "
                f"root={'ligado' if os.getenv('JARVIS_HOST_ROOT') == '1' else 'desligado'}, "
                f"pc={'ligado' if os.getenv('JARVIS_HOST_PC') == '1' else 'desligado'}, "
                f"celular={'ligado' if os.getenv('JARVIS_HOST_CELULAR') == '1' else 'desligado'}, "
                f"dono={_rotulo_dono()})"
            )

    application = FastAPI(
        title="JARVIS Skills API",
        description="Skills Python validadas, executor da Estação e camada opcional de IA externa.",
        version=atualizacao_local.VERSAO,
        lifespan=_estacao_lifespan(estacao_runtime),
    )
    application.state.estacao = estacao_runtime
    application.state.miniagentes = MiniAgenteOrquestrador(provider, estacao_runtime)
    application.state.rate_limiter = RateLimiter()
    # O arquivo é ciphertext local; a senha não é persistida. Desbloqueio e
    # operações pendentes existem só na memória deste processo.
    application.state.github_vault = github_vault_mod.GitHubVault(
        github_vault_mod.caminho_padrao(dados_locais.raiz())
    )
    application.state.github_client = None
    application.state.github_pending = {}
    application.state.github_pending_timers = {}
    application.state.github_lock = threading.RLock()
    application.state.google_drive_vault = google_drive_accounts_mod.GoogleDriveVault(
        google_drive_accounts_mod.caminho_cofre(dados_locais.raiz())
    )
    application.state.google_drive_action_proposals = google_drive_accounts_mod.GoogleDriveActionProposals()
    application.state.google_drive_shared_store = google_drive_accounts_mod.GoogleDriveSharedStore()
    application.state.google_drive_finance_store = google_drive_finance_mod.GoogleDriveFinanceStore()
    oauth_local = google_drive_accounts_mod.carregar_cliente_oauth_local(
        google_drive_accounts_mod.caminho_config_oauth_local()
    )
    if oauth_local:
        oauth_client_id, oauth_client_secret = oauth_local
        oauth_redirect_uri = google_drive_accounts_mod.REDIRECT_URI_PADRAO
    else:
        # .env segue disponível como fallback explícito para instalações administradas.
        oauth_client_id = (os.getenv("JARVIS_GOOGLE_OAUTH_CLIENT_ID") or "").strip()
        oauth_client_secret = (os.getenv("JARVIS_GOOGLE_OAUTH_CLIENT_SECRET") or "").strip()
        oauth_redirect_uri = (os.getenv("JARVIS_GOOGLE_OAUTH_REDIRECT_URI") or "").strip() or google_drive_accounts_mod.REDIRECT_URI_PADRAO
    application.state.google_drive_oauth = google_drive_accounts_mod.GoogleDriveOAuth(
        application.state.google_drive_vault,
        client_id=oauth_client_id,
        client_secret=oauth_client_secret,
        redirect_uri=oauth_redirect_uri,
    )
    application.state.google_drive_lock = threading.RLock()
    interface = pasta_da_interface()

    @application.middleware("http")
    async def protect_api(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.url.path.startswith("/api/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            oauth_callback = request.url.path == "/api/drive/oauth/callback"
            if not oauth_callback and not _mesma_origem(request):
                return JSONResponse(
                    status_code=403,
                    content={
                        "ok": False,
                        "error": {
                            "code": "ORIGEM_RECUSADA",
                            "message": "Requisição de outra origem. O JARVIS só aceita pedidos da própria tela.",
                        },
                    },
                )
        if request.url.path.startswith("/api/"):
            content_length = request.headers.get("content-length")
            # 0.91.42 — o APK do jogo tem teto próprio (600 MB). Sem esta linha,
            # a rota aceitava 600 MB e o middleware cortava em 2 MB: todo upload
            # de verdade voltava 413, e a aba “Meu jogo” não funcionava.
            if request.url.path == "/api/jogo/upload":
                body_limit = jogo_mod.MAXIMO_BYTES + 1_000_000
            elif request.url.path in {"/api/files/upload", "/api/reverse/upload"}:
                body_limit = MAX_UPLOAD_BODY_BYTES
            elif request.url.path.startswith("/api/drive/accounts/") and "/sync/" in request.url.path:
                body_limit = google_drive_accounts_mod.MAX_SYNC_BYTES
            else:
                body_limit = MAX_BODY_BYTES
            try:
                too_large = bool(content_length and int(content_length) > body_limit)
            except ValueError:
                too_large = True
            if too_large:
                # 0.91.43 — dizer o teto e para onde ir, em vez de “excede o
                # limite”. Quem chama a API direto lia uma frase sem número e
                # sem saída; a tela da Reversa já explica isso (artefatos.ts).
                if request.url.path == "/api/reverse/upload":
                    limite, destino = MAX_ARTIFACT_BYTES, (
                        f"O arquivo passa de {MAX_ARTIFACT_BYTES / 1e6:.0f} MB, o teto da engenharia "
                        "reversa. Para o APK do jogo, use a aba “Meu jogo” (até "
                        f"{jogo_mod.rotulo_bytes(jogo_mod.MAXIMO_BYTES)})."
                    )
                elif request.url.path == "/api/jogo/upload":
                    limite, destino = jogo_mod.MAXIMO_BYTES, (
                        f"O arquivo passa de {jogo_mod.rotulo_bytes(jogo_mod.MAXIMO_BYTES)}, o teto da "
                        "aba “Meu jogo”. Acima disso, divida os dados em main + patch (até 2 GB "
                        "cada) ou use Play Asset Delivery com o AAB."
                    )
                elif request.url.path == "/api/files/upload":
                    limite, destino = MAX_DOCUMENT_BYTES, (
                        f"O arquivo passa de {MAX_DOCUMENT_BYTES / 1e6:.0f} MB, o teto dos documentos."
                    )
                else:
                    limite, destino = MAX_BODY_BYTES, "A requisição excede o limite de tamanho."
                return JSONResponse(
                    status_code=413,
                    content={
                        "ok": False,
                        "error": {
                            "code": "BODY_TOO_LARGE",
                            "message": destino,
                            "limitBytes": limite,
                        },
                    },
                )
            if request.method == "POST":
                is_ai = request.url.path == "/api/ai/chat"
                key = f"{request.client.host if request.client else 'unknown'}:{'ai' if is_ai else 'skill'}"
                if not application.state.rate_limiter.allow(key, 12 if is_ai else 40):
                    return JSONResponse(status_code=429, content={"ok": False, "error": {"code": "RATE_LIMIT", "message": "Muitas execuções em pouco tempo. Aguarde um minuto."}})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(RequestValidationError)
    async def validar_pedido_api(request: Request, erro: RequestValidationError) -> Response:
        if request.url.path.startswith("/api/github/"):
            # Erros Pydantic padrão podem devolver `input`, inclusive PEM/senha.
            # Para o namespace sensível, resposta fixa sem qualquer valor recebido.
            return JSONResponse(
                status_code=422,
                content={"ok": False, "error": {"code": "GITHUB_INVALID_REQUEST", "message": "Pedido inválido. Verifique os campos e tente novamente."}},
            )
        return await request_validation_exception_handler(request, erro)

    @application.get("/api/celular/conexao")
    def celular_conexao_estado() -> dict[str, Any]:
        """Como está a conexão sem fio — e se ela caiu por causa da tela apagada.

        0.99.30 — o dono apagou a tela (para parar o toque fantasma do próprio
        aparelho) e a conexão caiu junto. O laço do servidor religa sozinho a
        cada 30 s; esta rota só conta o que ele viu por último.
        """
        from . import sem_fio as sem_fio_mod  # noqa: PLC0415

        return {"ok": True, **sem_fio_mod.conexao_guardada()}

    @application.post("/api/celular/memoria/conversa")
    def celular_memoria_conversa(
        request: Request,
        payload: CelularConversaSalvarInput,
    ) -> Any:
        """Grava apenas a transcrição escolhida e confirmada no Android.

        A origem fica limitada à rede privada; o corpo nunca é incluído na
        resposta ou nos logs. O destino é a pasta local já sincronizada pelo
        Google Drive para computador — nenhum OAuth, compartilhamento ou IA.
        """
        if not _veio_da_rede_privada(request):
            return JSONResponse(
                status_code=403,
                content={"ok": False, "error": {"code": "REDE_RECUSADA", "message": "A gravação só é aceita pela rede privada do PC."}},
            )
        if not payload.confirmed:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirme no painel do JARVIS Android antes de salvar."}},
            )
        try:
            resultado = conversas_drive_mod.salvar_transcricao(
                texto=payload.text,
                aplicativo=payload.app_name,
                titulo_conversa=payload.chat_title,
                request_id=payload.request_id,
                truncada=payload.truncated,
            )
        except conversas_drive_mod.ConversaDriveError as exc:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "error": {"code": "DRIVE_MEMORY_UNAVAILABLE", "message": str(exc)}},
            )
        return {"ok": True, "result": resultado}

    @application.get("/api/celular/pareamento")
    def celular_pareamento_estado() -> dict[str, Any]:
        """Como está o pareamento do QR — a tela pergunta e mostra.

        0.99.30 — sem isto, a tela gerava o QR e ficava esperando o dono dizer
        "pareou", enquanto o celular ficava em "Pareando dispositivo…". Agora o
        próprio servidor procura e esta rota conta o andamento.
        """
        from . import sem_fio as sem_fio_mod  # noqa: PLC0415

        return {"ok": True, **sem_fio_mod.pareamento_pendente()}

    # ── 0.104.0 — o jogo no celular ─────────────────────────────────────────
    @application.get("/api/celular/jogo")
    def celular_jogo_estado() -> dict[str, Any]:
        """O app na frente da tela do celular, os controles aprendidos e a sessão.

        Nunca estoura: sem aparelho, sem `adb` ou com o `adb` lento, responde
        `ok: False` com o motivo — e a lista de jogos, que não depende do
        aparelho, continua vindo.
        """
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        return jogo_celular_mod.relatar()

    @application.get("/api/celular/jogo/tela")
    def celular_jogo_tela(request: Request) -> Response:
        """Uma foto da tela do celular, na rotação de agora — é onde a mira do
        ponto é desenhada, e é o mesmo espaço em que o toque é injetado.

        0.104.0 — a foto mostra o que estiver na tela do aparelho (conversa,
        banco...), então ela é servida **só ao próprio PC**. Um GET não passa
        por `_mesma_origem` no middleware (o navegador não manda `Origin` num
        `<img>`): a proteção é aqui — o pedido tem de vir desta máquina e não
        de uma página de outro site. O painel do jogo roda no PC; aberto de
        outro aparelho, a tela diz o motivo em vez de mostrar a foto.
        """
        if not _veio_da_propria_maquina(request) or not _mesma_origem(request):
            raise HTTPException(
                status_code=403,
                detail="A foto da tela do celular só pode ser vista no próprio PC.",
            )
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        try:
            imagem, _tamanho = jogo_celular_mod.capturar_tela()
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return Response(content=imagem, media_type="image/png")

    @application.post("/api/celular/jogo/aprender")
    async def celular_jogo_aprender(payload: JogoAprenderInput) -> dict[str, Any]:
        """Espera o dono tocar (e segurar um segundo) num botão do jogo.

        É uma requisição longa de propósito: o aparelho só publica o toque
        enquanto o dedo está na tela, e o JARVIS precisa ler `dumpsys input`
        várias vezes até o dedo parar.
        """
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(jogo_celular_mod.aprender, espera=float(payload.espera)),
                timeout=payload.espera + 25,
            )
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except asyncio.TimeoutError as exc:
            raise HTTPException(status_code=504, detail="O aparelho não respondeu a tempo.") from exc

    @application.post("/api/celular/jogo/salvar")
    def celular_jogo_salvar(payload: JogoSalvarInput) -> dict[str, Any]:
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        if (payload.fx is None) != (payload.fy is None):
            raise HTTPException(status_code=400, detail="O ponto precisa dos dois lados: x e y.")
        try:
            return jogo_celular_mod.salvar_tecla(
                payload.pacote,
                payload.tecla,
                payload.fx,
                payload.fy,
                nome=payload.nome,
                tipo=payload.tipo,
                destino=payload.destino.model_dump() if payload.destino else None,
            )
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/celular/jogo/layout")
    async def celular_jogo_layout() -> dict[str, Any]:
        """Lê a tela do celular e diz o layout que o JARVIS montaria.

        0.105.0 — o dono: *"a ideia é o jarvis ver o layout q o jogo dá e ele
        mesmo montar as configurações"*. Só **propõe**: a tela mostra a
        proposta em cima da foto, o dono muda o que quiser, e é o
        `/montar` que grava.
        """
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(jogo_celular_mod.propor_layout), timeout=45
            )
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except asyncio.TimeoutError as exc:
            raise HTTPException(status_code=504, detail="O aparelho não respondeu a tempo.") from exc

    @application.post("/api/celular/jogo/montar")
    def celular_jogo_montar(payload: JogoMontarInput) -> dict[str, Any]:
        """Grava as teclas do layout. As teclas que não estão na lista ficam."""
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        teclas = [item.model_dump() for item in payload.teclas]
        try:
            return jogo_celular_mod.montar(payload.pacote, teclas, nome=payload.nome)
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/celular/jogo/esquecer")
    def celular_jogo_esquecer(payload: JogoEsquecerInput) -> dict[str, Any]:
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        if payload.tecla:
            return {"ok": True, "removida": jogo_celular_mod.esquecer_tecla(payload.pacote, payload.tecla)}
        return {"ok": True, "removido": jogo_celular_mod.esquecer_jogo(payload.pacote)}

    @application.post("/api/celular/jogo/ligar")
    async def celular_jogo_ligar() -> dict[str, Any]:
        """Abre a conexão de toque e o gancho de teclado. Leva segundos: fora do laço."""
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        try:
            return await asyncio.to_thread(jogo_celular_mod.ligar)
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/api/celular/jogo/desligar")
    async def celular_jogo_desligar() -> dict[str, Any]:
        """Solta os dedos, tira o gancho e devolve o teclado do PC ao dono."""
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        return await asyncio.to_thread(jogo_celular_mod.desligar)

    @application.post("/api/celular/jogo/tecla")
    async def celular_jogo_tecla(payload: JogoTeclaInput) -> dict[str, Any]:
        """Um toque pedido pela tela (o botão “Testar” de cada tecla)."""
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        acao = {"apertar": jogo_celular_mod.apertar, "soltar": jogo_celular_mod.soltar, "tocar": jogo_celular_mod.tocar}[payload.acao]
        try:
            return await asyncio.to_thread(acao, payload.pacote, payload.tecla)
        except jogo_celular_mod.JogoError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/api/celular/jogo/teclado")
    async def celular_jogo_teclado() -> dict[str, Any]:
        """O dono aperta uma tecla e o JARVIS diz qual ouviu (10 s de espera)."""
        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        try:
            return await asyncio.wait_for(asyncio.to_thread(jogo_celular_mod.testar_teclado), timeout=25)
        except asyncio.TimeoutError as exc:
            raise HTTPException(status_code=504, detail="O teclado não respondeu a tempo.") from exc

    @application.post("/api/celular/jogo/teclas")
    async def celular_jogo_teclas(request: Request) -> dict[str, Any]:
        """As teclas do jogo quando a página do JARVIS está em foco.

        Um POST por tecla esbarraria no limite de 40 POST por minuto por IP — um
        jogo de luta vira 429 na primeira troca de golpes. Por isso a página abre
        **uma** requisição longa quando ganha foco e escreve uma linha JSON por
        tecla (`apertar`, `soltar`, `tocar` e um `foco` de 3 em 3 s). Quando ela
        perde o foco, fecha a requisição e o teclado volta a ser do dono.
        """
        from starlette.requests import ClientDisconnect  # noqa: PLC0415

        from . import jogo_no_celular as jogo_celular_mod  # noqa: PLC0415

        jogo_celular_mod.relatar_foco_da_pagina(True)
        parcial = b""
        linhas = 0
        try:
            async for pedaco in request.stream():
                parcial += pedaco
                while b"\n" in parcial:
                    linha, parcial = parcial.split(b"\n", 1)
                    await _tecla_da_pagina(jogo_celular_mod, linha)
                    linhas += 1
                if len(parcial) > 4096:
                    raise HTTPException(status_code=400, detail="Linha grande demais no fluxo de teclas.")
            if parcial.strip():
                # A última linha pode não ter o `\n`: a página sempre escreve, mas
                # um cliente que esqueça não pode perder a tecla.
                await _tecla_da_pagina(jogo_celular_mod, parcial)
                linhas += 1
        except ClientDisconnect:
            pass
        finally:
            jogo_celular_mod.relatar_foco_da_pagina(False)
        return {"ok": True, "linhas": linhas}

    # A leitura do `dumpsys audio` custa um `adb shell`: uma falha repetida em
    # segundos reaproveita a última leitura em vez de chamar o aparelho de novo.
    # 0.105.0 — o cache é por foco: o relatório da fala e o do microfone leem a
    # mesma foto do aparelho, mas cada um conta uma história diferente.
    _voz_falha_ultima: dict[str, Any] = {"em": -1_000.0, "corpo": None, "foco": ""}

    @application.post("/api/voz/falha")
    async def voz_falha(payload: VozFalhaInput) -> dict[str, Any]:
        """O microfone falhou no aparelho: lê o áudio dele (só leitura) e conta.

        0.103.1 — o dono tocou no botão de voz do celular, a escuta terminou
        sem texto e ele ficou sem saber por quê. A tela já mediu o microfone;
        aqui o JARVIS lê o `dumpsys audio` do aparelho ligado ao `adb` — o
        mesmo diagnóstico da skill `celular.audio`, sem escrever nada nele.

        Sem aparelho, sem `adb` ou com o `adb` lento, responde `lido: False`:
        o relatório que a tela já montou continua valendo sozinho.
        """
        from . import celular as celular_mod  # noqa: PLC0415

        if payload.causa in _CAUSAS_SEM_LEITURA:
            return {"ok": True, "lido": False, "resumo": "", "passos": [], "linhas": []}
        # `voz-muda` é a fala que não saiu: o que interessa é o volume de mídia.
        foco = "voz" if payload.causa == "voz-muda" else "microfone"
        # 0.105.0 — `chamada-de-teste` é o teste do modo chamada: o que interessa
        # é o modo do áudio **durante** o teste. A leitura não pode vir do cache
        # de 15 s (seria o modo de antes do teste) nem entrar nele (o teste
        # seguinte leria o modo do teste anterior).
        leitura_nova = payload.causa == "chamada-de-teste"
        if leitura_nova:
            foco = "chamada"
        agora = time.monotonic()
        cache = _voz_falha_ultima
        if not leitura_nova and agora - cache["em"] < 15 and cache["corpo"] and cache["foco"] == foco:
            return dict(cache["corpo"])
        try:
            leitura = await asyncio.wait_for(
                asyncio.to_thread(
                    celular_mod.diagnostico_de_audio_do_celular, foco=foco
                ),
                timeout=20,
            )
        except Exception:  # noqa: BLE001 - o `adb` pode não existir, demorar ou falhar
            return {"ok": True, "lido": False, "resumo": "", "passos": [], "linhas": []}
        if not leitura.get("ok"):
            return {"ok": True, "lido": False, "resumo": "", "passos": [], "linhas": []}
        corpo = {
            "ok": True,
            "lido": True,
            "resumo": str(leitura.get("resumo") or ""),
            "passos": [str(passo) for passo in (leitura.get("passos") or [])],
            "linhas": [str(linha) for linha in (leitura.get("linhas") or [])][:4],
            "modo_de_chamada": bool(leitura.get("modo_de_chamada")),
            "fone_conectado": bool(leitura.get("fone_conectado")),
        }
        if not leitura_nova:
            cache["em"] = agora
            cache["corpo"] = corpo
            cache["foco"] = foco
        return dict(corpo)

    @application.get("/api/vigia/avisos")
    def vigia_avisos() -> dict[str, Any]:
        """O que o JARVIS achou que você precisa saber — **sozinho**, 24h por dia.

        A tela chama isto ao abrir e de tempos em tempos. Mostrar é o que marca
        como lido: até ser mostrado, o aviso fica na fila, inclusive se você
        aberto a tela só à noite. É a diferença entre um aviso e um registro.
        """
        pendentes = vigia_local.avisos_pendentes()
        return {
            "ok": True,
            "total": len(pendentes),
            "avisos": pendentes,
            "panorama": vigia_local.leitura_do_dia(),
        }

    @application.post("/api/vigia/avisos/lidos")
    def vigia_avisos_lidos() -> dict[str, Any]:
        """A tela mostrou e você viu: a fila esvazia."""
        vigia_local.limpar_avisos()
        return {"ok": True}

    @application.get("/api/vigia/panorama")
    def vigia_panorama() -> dict[str, Any]:
        """Só a leitura do dia, para a tela de panorama."""
        return {"ok": True, **vigia_local.leitura_do_dia()}

    @application.get("/api/agenda/lembretes")
    def agenda_lembretes(
        antecedencia: int = Query(default=30, ge=0, le=43_200),
        incluir_atrasados: bool = True,
    ) -> dict[str, Any]:
        """O que precisa de atenção agora — só leitura, sem marcar nada.

        A tela consulta de tempos em tempos e decide o que já mostrou, pela
        chave `id|quando|tipo`. Assim duas abas abertas não sujam o arquivo, e
        reiniciar a API não cria aviso repetido.
        """
        try:
            lembretes = agenda_local.devidos(
                antecedencia=antecedencia,
                incluir_atrasados=incluir_atrasados,
            )
        except agenda_local.AgendaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "AGENDA_RECUSADA", "message": str(exc)}},
            )
        return {
            "ok": True,
            "total": len(lembretes),
            "lembretes": lembretes,
            "texto": agenda_local.texto_lembretes(lembretes),
            "antecedencia": antecedencia,
            "agora": datetime.now().isoformat(timespec="seconds"),
        }

    @application.get("/api/host/planos")
    def host_planos(request: Request) -> dict[str, Any]:
        """Planos de instalação/desinstalação prontos e ainda válidos.

        O código de uso único só sai para quem está na própria máquina; de fora
        a tela vê que existe plano, mas não o código.
        """
        planos = sistema_mod.planos_pendentes()
        local = _veio_da_propria_maquina(request)
        if not local:
            for plano in planos:
                plano.pop("confirmacao", None)
        return {
            "ok": True,
            "planos": planos,
            "total": len(planos),
            "local": local,
            "instalar": os.getenv("JARVIS_HOST_INSTALAR", "0").strip() == "1",
            "confiarLocal": sistema_mod.confiar_no_pedido(local),
        }

    @application.get("/api/health")
    def health(request: Request) -> dict[str, Any]:
        return {
            "ok": True,
            "service": "jarvis-python-api",
            "version": atualizacao_local.VERSAO,
            "time": datetime.now(timezone.utc).isoformat(),
            "skills": len(skill_registry.list()),
            # Respondido por origem: o front esconde o campo de token quando é True.
            "confiarLocal": sistema_mod.confiar_no_pedido(_veio_da_propria_maquina(request)),
            "confiarLocalPorVariavel": sistema_mod.confiar_local(),
            "exigirTokenLocal": sistema_mod.exigir_token_local(),
            "interface": interface.name if interface else "ausente",
            # 0.79.1: “atualizei e a tela continua a antiga” virou diagnóstico.
            # O carimbo do build diz qual tela está sendo servida — e se ela é
            # mais velha que este servidor.
            "interfaceVersao": interface_web.versao_da_pasta(interface) if interface else None,
            # 0.99.30 — "velha" deixou de ser só o número: o caso real foi o
            # `versao.json` novo com o JavaScript velho dentro, e a API dizia
            # que estava tudo bem. `interface_web.estado()` compara o conteúdo.
            "interfaceVelha": bool(
                interface_web.estado(
                    versao_servidor=atualizacao_local.VERSAO, servida=interface
                ).get("desatualizada")
            )
            if interface
            else False,
        }

    @application.get("/api/interface/estado")
    def interface_estado() -> dict[str, Any]:
        """Qual tela está sendo servida, de onde, e se bate com o servidor.

        É a resposta em JSON do que o `conferir-versao.bat` mostra na tela. Não
        lê nada do usuário: só o carimbo dos builds e o nome das pastas.
        """
        return {
            "ok": True,
            "result": interface_web.estado(versao_servidor=atualizacao_local.VERSAO, servida=interface),
        }

    @application.get("/api/tempo")
    def tempo_previsao(
        cidade: str = Query(default="", max_length=120),
        quando: str = Query(default="hoje", pattern="^(hoje|amanha)$"),
    ) -> Any:
        """Previsão do tempo de verdade — fonte pública, sem chave, sem modelo.

        Existe porque, até a 0.91.35, “vai chover hoje?” ia para o modelo — que
        não vê o tempo e podia inventar uma temperatura plausível. Aqui a
        resposta vem do Open-Meteo e **diz isso na tela**, com a hora da leitura.
        Se a fonte não responder, a resposta é um erro explicado; nunca um
        palpite (0.91.36).
        """
        try:
            dados = tempo_mod.previsao(cidade or None)
        except tempo_mod.TempoError as exc:
            return JSONResponse(
                status_code=502,
                content={
                    "ok": False,
                    "error": {
                        "code": "TEMPO_INDISPONIVEL",
                        "message": f"{exc} Nada foi inventado: sem a fonte, não há previsão.",
                    },
                },
            )
        return {
            "ok": True,
            "texto": tempo_mod.formatar(dados, quando=quando),
            "result": dados,
            "fonte": tempo_mod.FONTE,
        }

    @application.get("/api/calendario")
    def calendario_rota(
        tipo: str = Query(default="feriados", pattern="^(dia|feriados)$"),
        nome: str = Query(default="", max_length=60),
        ano: int | None = Query(default=None, ge=1900, le=2100),
        limite: int = Query(default=4, ge=1, le=40),
    ) -> Any:
        """Que dia é hoje, quanto falta para o sábado e os próximos feriados.

        Tudo conta de calendário feita na máquina — sem internet, sem chave e
        sem modelo. Os feriados móveis saem da Páscoa calculada, não de tabela
        (0.91.37).
        """
        try:
            if tipo == "dia":
                dados = calendario_mod.resumo_do_dia()
                return {
                    "ok": True,
                    "texto": calendario_mod.formatar_dia(dados),
                    "result": dados,
                    "fonte": calendario_mod.FONTE,
                }
            lista = calendario_mod.proximos(
                limite=limite, nome=nome, ano=calendario_mod.ano_do_pedido(ano) if ano else None
            )
        except ValueError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CALENDARIO_INVALIDO", "message": str(exc)}},
            )
        itens = [
            {
                "data": item["data"].isoformat(),
                "data_br": item["data"].strftime("%d/%m/%Y"),
                "dia_semana": calendario_mod.dia_da_semana(item["data"]),
                "nome": item["nome"],
                "tipo": item["tipo"],
            }
            for item in lista
        ]
        return {
            "ok": True,
            "texto": calendario_mod.formatar_feriados(lista, nome=nome),
            "result": {"feriados": itens, "hoje": calendario_mod.resumo_do_dia()},
            "fonte": calendario_mod.FONTE,
        }

    @application.get("/api/skills")
    def list_skills() -> dict[str, Any]:
        return {"ok": True, "skills": skill_registry.list()}

    @application.post("/api/skills/{skill_id}/execute")
    async def execute_skill(skill_id: str, payload: ExecuteRequest, request: Request) -> dict[str, Any]:
        try:
            definition = skill_registry.get(skill_id)
        except SkillError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        # 0.99.6 — a confirmação é da **ação**, não da skill. Ver
        # `precisa_confirmar`: gerar o QR de pareamento não grava nada, e pedir
        # confirmação ali deixava o dono sem QR nenhum.
        if precisa_confirmar(definition, payload.parameters) and not payload.dry_run and not payload.confirmed:
            return {
                "ok": False,
                "error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirme a gravação antes de executar esta skill."},
            }
        parametros = payload.parameters
        preencheu = False
        if not payload.dry_run:
            parametros, preencheu = _autorizacao_do_dono(request, definition, payload.parameters)
        started = time.perf_counter()
        try:
            result = await skill_registry.execute(skill_id, parametros, payload.dry_run)
        except SkillError as exc:
            return {"ok": False, "error": {"code": "SKILL_ERROR", "message": str(exc)}}
        except Exception as exc:
            # Detalhes de infraestrutura e entradas do usuário não vazam na resposta
            # HTTP — mas ficam no diário local (`storage/erros.jsonl`), que é o que
            # permite `conserto.diagnosticar` saber onde quebrou sem você copiar
            # traceback do terminal.
            print(f"Skill {skill_id} falhou com {type(exc).__name__}")
            try:
                conserto.anotar(
                    tipo=type(exc).__name__,
                    mensagem=str(exc),
                    rastro="".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
                    skill=skill_id,
                )
            except Exception:  # o diário nunca derruba o pedido
                pass
            return {"ok": False, "error": {"code": "INTERNAL_ERROR", "message": "A skill falhou. Nenhum detalhe interno foi exposto."}}
        resposta = {
            "ok": True,
            "skill": skill_id,
            "dryRun": payload.dry_run,
            "result": result,
            "durationMs": round((time.perf_counter() - started) * 1000, 2),
            "executedAt": datetime.now(timezone.utc).isoformat(),
        }
        if preencheu:
            resposta["autorizadoPor"] = "modo-dono-local"
        return resposta

    @application.post("/api/files/upload")
    async def upload_user_file(
        upload: UploadFile = File(...),
        directory: str = Form(default=""),
        overwrite: bool = Form(default=False),
        confirmed: bool = Form(default=False),
    ) -> Any:
        if not confirmed:
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirme a gravação do upload na área isolada."}})
        filename = (upload.filename or "").strip().replace("\\", "/")
        if not filename or filename != PurePosixPath(filename).name or filename.startswith("."):
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "INVALID_FILENAME", "message": "Use um nome de arquivo visível, sem pastas."}})
        if Path(filename).suffix.lower() not in VISIBLE_EXTENSIONS:
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "INVALID_FORMAT", "message": "Formato não permitido. Use TXT, MD, JSON, CSV, LOG, DOCX, XLSX, PPTX ou PDF."}})
        temporary_name = ""
        try:
            clean_directory = directory.strip().rstrip("/")
            relative = f"{clean_directory}/{filename}" if clean_directory else filename
            target = safe_path(skill_registry.files_root, relative)
            if target.exists() and (not target.is_file() or target.is_symlink()):
                raise ValueError("O destino existe, mas não é um arquivo regular.")
            if target.exists() and not overwrite:
                return JSONResponse(status_code=409, content={"ok": False, "error": {"code": "FILE_EXISTS", "message": "O arquivo já existe. Ative a sobrescrita somente se quiser substituí-lo."}})
            target.parent.mkdir(parents=True, exist_ok=True)
            total = 0
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".upload", delete=False) as temporary:
                temporary_name = temporary.name
                while chunk := await upload.read(1_000_000):
                    total += len(chunk)
                    if total > MAX_DOCUMENT_BYTES:
                        raise ValueError("SIZE_LIMIT")
                    temporary.write(chunk)
            if total == 0:
                raise ValueError("O arquivo enviado está vazio.")
            if target.exists() and not overwrite:
                raise ValueError("O destino apareceu durante o upload. Repita a validação antes de sobrescrever.")
            Path(temporary_name).replace(target)
            relative = target.relative_to(skill_registry.files_root).as_posix()
            return {"ok": True, "path": relative, "bytes": total, "downloadUrl": download_url(relative)}
        except ValueError as exc:
            if str(exc) == "SIZE_LIMIT":
                return JSONResponse(status_code=413, content={"ok": False, "error": {"code": "FILE_TOO_LARGE", "message": "O arquivo excede o limite de 25 MB."}})
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "UPLOAD_ERROR", "message": str(exc)}})
        finally:
            await upload.close()
            if temporary_name:
                Path(temporary_name).unlink(missing_ok=True)

    @application.get("/api/celular/qr.png")
    def ver_qr_do_pareamento(token: str = Query(default="", max_length=200)) -> Any:
        """O QR de pareamento, servido como imagem para o dono escanear.

        0.98.2 — o QR contém a **senha** de pareamento da sessão. No celular a
        requisição não vem de `127.0.0.1`, então o modo dono não se aplica: sem
        token, qualquer aparelho da rede leria a senha e poderia parear.
        """
        try:
            esperado = sistema_token_host()
        except Exception:  # noqa: BLE001
            raise HTTPException(status_code=403, detail="QR indisponível.") from None
        if not token or not secrets.compare_digest(str(token), str(esperado)):
            raise HTTPException(status_code=401, detail="Token do host necessário para ver o QR.")
        from . import dados as dados_locais  # noqa: PLC0415

        caminho = dados_locais.raiz() / "celular" / "qr-pareamento.png"
        if not caminho.exists():
            raise HTTPException(status_code=404, detail="Nenhum QR gerado. Peça “gera o QR de pareamento”.")
        return FileResponse(caminho, media_type="image/png", filename="qr-pareamento.png")

    @application.get("/api/tela/tela-do-pc.png")
    def ver_tela_do_pc(request: Request, token: str = Query(default="", max_length=200)) -> Any:
        """A tela do PC no celular — **só com o token do host**.

        0.98.0 — a tela do PC tem senha, extrato e conversa. O celular não vem de
        `127.0.0.1`, então o modo dono não se aplica: sem esta conferência, a
        captura ficaria aberta para qualquer aparelho da rede.
        """
        try:
            esperado = sistema_token_host()
        except Exception:  # noqa: BLE001 - sem token configurado não se serve nada
            raise HTTPException(status_code=403, detail="Captura de tela indisponível.") from None
        if not token or not secrets.compare_digest(str(token), str(esperado)):
            raise HTTPException(status_code=401, detail="Token do host necessário para ver a tela.")
        from . import dados as dados_locais  # noqa: PLC0415

        caminho = dados_locais.raiz() / "tela" / tela_pc_mod.NOME_ARQUIVO
        if not caminho.exists():
            raise HTTPException(status_code=404, detail="Nenhuma captura ainda. Peça “tira um print do PC”.")
        return FileResponse(caminho, media_type="image/png", filename=tela_pc_mod.NOME_ARQUIVO)

    @application.get("/api/files/download")
    def download_user_file(path: str = Query(min_length=1, max_length=160)) -> FileResponse:
        try:
            source = regular_file(skill_registry.files_root, path, VISIBLE_EXTENSIONS, MAX_DOCUMENT_BYTES)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        media_type = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
        return FileResponse(source, media_type=media_type, filename=source.name)


    @application.get("/api/reverse/files")
    def list_reverse_files() -> dict[str, Any]:
        return {"ok": True, **list_artifacts(skill_registry.files_root)}

    @application.post("/api/reverse/upload")
    async def upload_reverse_file(
        upload: UploadFile = File(...),
        directory: str = Form(default=""),
        overwrite: bool = Form(default=False),
        confirmed: bool = Form(default=False),
    ) -> Any:
        if not confirmed:
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirme a gravação do artefato na área de engenharia reversa."}})
        filename = (upload.filename or "").strip().replace("\\", "/")
        if not filename or filename != PurePosixPath(filename).name or filename.startswith("."):
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "INVALID_FILENAME", "message": "Use um nome de artefato visível, sem pastas."}})
        if Path(filename).suffix.lower() not in ARTIFACT_EXTENSIONS:
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "INVALID_FORMAT", "message": "Formato não permitido na área de engenharia reversa."}})
        temporary_name = ""
        try:
            root = reverse_root(skill_registry.files_root)
            clean_directory = directory.strip().rstrip("/")
            relative = f"{clean_directory}/{filename}" if clean_directory else filename
            target = safe_path(root, relative)
            if target.exists() and (not target.is_file() or target.is_symlink()):
                raise ValueError("O destino existe, mas não é um arquivo regular.")
            if target.exists() and not overwrite:
                return JSONResponse(status_code=409, content={"ok": False, "error": {"code": "FILE_EXISTS", "message": "O artefato já existe. Ative a sobrescrita somente se quiser substituí-lo."}})
            target.parent.mkdir(parents=True, exist_ok=True)
            total = 0
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".upload", delete=False) as temporary:
                temporary_name = temporary.name
                while chunk := await upload.read(1_000_000):
                    total += len(chunk)
                    if total > MAX_ARTIFACT_BYTES:
                        raise ValueError("SIZE_LIMIT")
                    temporary.write(chunk)
            if total == 0:
                raise ValueError("O artefato enviado está vazio.")
            if target.exists() and not overwrite:
                raise ValueError("O destino apareceu durante o upload. Repita a validação antes de sobrescrever.")
            Path(temporary_name).replace(target)
            relative = target.relative_to(root).as_posix()
            return {"ok": True, "path": relative, "bytes": total, "downloadUrl": f"/api/reverse/download?path={quote(relative, safe='')}"}
        except ValueError as exc:
            if str(exc) == "SIZE_LIMIT":
                return JSONResponse(status_code=413, content={"ok": False, "error": {"code": "FILE_TOO_LARGE", "message": "O artefato excede o limite de 25 MB."}})
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "UPLOAD_ERROR", "message": str(exc)}})
        finally:
            await upload.close()
            if temporary_name:
                Path(temporary_name).unlink(missing_ok=True)

    @application.get("/api/reverse/download")
    def download_reverse_file(path: str = Query(min_length=1, max_length=200)) -> FileResponse:
        try:
            source = artifact_file(skill_registry.files_root, path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return FileResponse(source, media_type="application/octet-stream", filename=source.name)

    # ------------------------------------------------------------ o jogo (0.91.38)
    #
    # O dono está fazendo um jogo em APK e pediu que o JARVIS “analise e
    # melhore”. O que dá para fazer de verdade com o pacote pronto: ler o
    # manifesto binário, achar o motor, medir o que pesa e apontar o ajuste
    # certo em cada achado. Nada é descompactado, descompilado ou executado.

    @application.get("/api/anatomia/fontes")
    def anatomia_fontes() -> dict[str, Any]:
        """O que dá para ler agora — e por que não dá, quando não dá.

        A leitura é sempre de fora para dentro: nada aqui escreve no aparelho.
        """
        return {"ok": True, "result": anatomia_mod.fontes()}

    @application.get("/api/anatomia/local")
    def anatomia_local() -> Any:
        """Anatomia da máquina que executa a API."""
        return {"ok": True, "result": anatomia_mod.ler_local()}

    @application.get("/api/anatomia/android")
    def anatomia_android(serial: str = Query(default="", max_length=64)) -> Any:
        """Anatomia de um Android na USB. Só `shell` de leitura, nunca `su`."""
        try:
            return {"ok": True, "result": anatomia_mod.ler_android(serial)}
        except anatomia_mod.AnatomiaError as exc:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "error": {"code": "ANATOMIA_ANDROID", "message": str(exc)}},
            )

    @application.get("/api/anatomia/roku")
    def anatomia_roku(ip: str = Query(default="", max_length=64)) -> Any:
        """Anatomia de uma TV Roku na rede local (ECP, porta 8060). Somente GET."""
        try:
            return {"ok": True, "result": anatomia_mod.ler_roku(ip)}
        except anatomia_mod.AnatomiaError as exc:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "error": {"code": "ANATOMIA_ROKU", "message": str(exc)}},
            )

    def _props_de_anatomia() -> dict[str, Any]:
        """As propriedades do aparelho que `controle` precisa — lidas, não deduzidas.

        0.92.7 — antes esta função montava um dicionário a partir dos **rótulos
        da tela** e deixava `verifiedbootstate` vazio para sempre: o cartão
        dizia que o bootloader não estava destravado em qualquer aparelho,
        inclusive num com root. Agora vem de `relatorio["propriedades"]`, e a
        rota não reinterpreta texto.

        Se a leitura falhar, o mapa de degraus ainda vale com o “degrau atual”
        em 0 — nunca derruba a rota.
        """
        relatorio = anatomia_mod.ler_android()
        return dict(relatorio.get("propriedades", {}))

    @application.get("/api/anatomia/android/controle")
    def anatomia_android_controle() -> Any:
        """“100% de acesso”: o mapa em degraus, com o que falta e o que custa.

        0.92.5 — o dono pediu acesso total. A resposta mede o degrau atual, diz
        até onde o JARVIS vai (2: cabo + rede) e por que não faz root nem flash.
        """
        try:
            props: dict[str, Any] = {}
            if varredura_mod.celular.ligado():
                try:
                    props = anatomia_mod.ler_android().get("secoes", []) and _props_de_anatomia()
                except Exception:  # noqa: BLE001 - sem aparelho, o mapa ainda vale
                    props = {}
            return {"ok": True, "result": varredura_mod.controle(aparelho=props)}
        except varredura_mod.VarreduraError as exc:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "error": {"code": "CONTROLE_CELULAR", "message": str(exc)}},
            )

    @application.get("/api/anatomia/android/varredura")
    def anatomia_android_varredura(
        serial: str = Query(default="", max_length=64),
        sintomas: str = Query(default="", max_length=200),
    ) -> Any:
        """“Passar o JARVIS por todo o celular”: um relatório, só leitura.

        0.92.5 — o dono conectou o cabo e perguntou por onde começar. Esta rota
        junta anatomia, scanner e mapa de pastas numa passada só.

        0.92.9 — aceita `sintomas` (ids separados por vírgula). Sem eles a
        varredura media e calava sobre o que o dono já sabia descrever.
        """
        marcados = [parte.strip() for parte in sintomas.split(",") if parte.strip()]
        try:
            return {"ok": True, "result": varredura_mod.varrer(serial, sintomas=marcados)}
        except varredura_mod.VarreduraError as exc:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "error": {"code": "VARREDURA_CELULAR", "message": str(exc)}},
            )

    @application.get("/api/anatomia/android/sintomas")
    def anatomia_android_sintomas() -> Any:
        """As perguntas do relato — a tela mostra e o `scan` aceita os ids."""
        return {"ok": True, "result": {"sintomas": diagnostico_celular_mod.sintomas()}}

    @application.get("/api/anatomia/android/scan")
    def anatomia_android_scan(
        serial: str = Query(default="", max_length=64),
        sintomas: str = Query(
            default="",
            max_length=200,
            description="Ids separados por vírgula: tela-prende, frame-lento, se-mexe-sozinho, "
            "so-para-apagar-tela, esquenta.",
        ),
    ) -> Any:
        """Scanner do celular: mede e diz o que está errado — sem alterar nada.

        0.92.3 — o dono pediu “passar um scanner” no aparelho para achar o que o
        deixa lento. A resposta é a mesma leitura de `anatomia`, só que julgada:
        cada achado traz a medida, a causa, o que fazer e o limite.
        """
        marcados = [parte.strip() for parte in sintomas.split(",") if parte.strip()]
        try:
            return {
                "ok": True,
                "result": diagnostico_celular_mod.diagnosticar_por_sintoma(marcados, serial),
            }
        except diagnostico_celular_mod.DiagnosticoError as exc:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "error": {"code": "SCANNER_CELULAR", "message": str(exc)}},
            )

    @application.get("/api/anatomia/{alvo}")
    def anatomia_alvo(alvo: str) -> Any:
        """Qualquer outro alvo é 404 — sem adivinhar o que o endereço quis dizer."""
        return JSONResponse(
            status_code=404,
            content={
                "ok": False,
                "error": {
                    "code": "ANATOMIA_ALVO",
                    "message": f"“{alvo}” não é um alvo. Use local, android ou roku.",
                },
            },
        )

    @application.get("/api/jogo/web")
    def jogo_web_lista() -> dict[str, Any]:
        """Os exports HTML5 já guardados para testar no iPhone.

        O servidor que entrega o jogo é outro processo (`testar-no-iphone.bat`),
        em outra porta: esta rota só lista o que existe na pasta.
        """
        return {"ok": True, "result": jogo_web_mod.listar(skill_registry.files_root)}

    @application.post("/api/jogo/web")
    async def jogo_web_enviar(
        upload: UploadFile = File(...),
        nome: str = Form(default=""),
        confirmed: bool = Form(default=False),
    ) -> Any:
        """Recebe o `.zip` do export WebGL e guarda para servir no iPhone.

        0.92.1 — o dono perguntou como levar o jogo ao iPhone pela própria tela.
        O `.zip` é o formato que o navegador consegue mandar (pasta não sobe), e
        o `jogo_web.importar` já achata o zip do Unity e procura o `index.html`.
        """
        if not confirmed:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirme o envio do export."}},
            )
        filename = (upload.filename or "").strip().replace("\\", "/")
        if not filename or filename != PurePosixPath(filename).name or filename.startswith("."):
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "INVALID_FILENAME", "message": "Use o nome do arquivo, sem pastas."}},
            )
        if Path(filename).suffix.lower() != ".zip":
            return JSONResponse(
                status_code=400,
                content={
                    "ok": False,
                    "error": {
                        "code": "INVALID_FORMAT",
                        "message": "Envie o `.zip` da pasta do export (a que tem o index.html dentro).",
                    },
                },
            )
        temporario = ""
        try:
            base = jogo_web_mod.raiz(skill_registry.files_root)
            base.mkdir(parents=True, exist_ok=True)
            total = 0
            with tempfile.NamedTemporaryFile(dir=base, suffix=".zip", delete=False) as arquivo:
                temporario = arquivo.name
                while chunk := await upload.read(1_000_000):
                    total += len(chunk)
                    if total > jogo_web_mod.MAXIMO_BYTES:
                        raise ValueError("SIZE_LIMIT")
                    arquivo.write(chunk)
            if total == 0:
                raise ValueError("O arquivo enviado está vazio.")
            resultado = jogo_web_mod.importar(Path(temporario), skill_registry.files_root, nome=(nome.strip() or None))
            return {"ok": True, "result": {**resultado, "bytesEnviados": total}}
        except ValueError as exc:
            if str(exc) == "SIZE_LIMIT":
                return JSONResponse(
                    status_code=413,
                    content={
                        "ok": False,
                        "error": {
                            "code": "SIZE_LIMIT",
                            "message": (
                                "O export passa de "
                                f"{jogo_web_mod.MAXIMO_BYTES // 1_000_000} MB. "
                                "Se o jogo for grande assim, use o `testar-no-iphone.bat` com a pasta no disco."
                            ),
                        },
                    },
                )
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "IMPORT_INVALIDO", "message": str(exc)}},
            )
        except jogo_web_mod.JogoWebError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "EXPORT_INVALIDO", "message": str(exc)}},
            )
        except OSError as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": {"code": "EXPORT_NAO_GRAVADO", "message": f"não consegui gravar o export: {exc}"}},
            )
        finally:
            Path(temporario).unlink(missing_ok=True)

    @application.get("/api/jogo/arquivos")
    def jogo_arquivos() -> dict[str, Any]:
        return {"ok": True, "result": jogo_mod.listar(skill_registry.files_root)}

    @application.post("/api/jogo/upload")
    async def jogo_upload(
        upload: UploadFile = File(...),
        overwrite: bool = Form(default=False),
        confirmed: bool = Form(default=False),
    ) -> Any:
        if not confirmed:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirme o envio do APK do jogo."}},
            )
        filename = (upload.filename or "").strip().replace("\\", "/")
        if not filename or filename != PurePosixPath(filename).name or filename.startswith("."):
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "INVALID_FILENAME", "message": "Use o nome do arquivo, sem pastas."}},
            )
        if Path(filename).suffix.lower() not in jogo_mod.EXTENSOES_ACEITAS:
            return JSONResponse(
                status_code=400,
                content={
                    "ok": False,
                    "error": {
                        "code": "INVALID_FORMAT",
                        "message": "Envie o APK (ou AAB/APKS/XAPK) do jogo — ou o OBB dele (.obb).",
                    },
                },
            )
        temporary_name = ""
        try:
            base = jogo_mod.raiz(skill_registry.files_root)
            # 0.91.41 — o APK não fica solto: entra na pasta do jogo dele
            # (`jogos/<nome>/apk`), e a análise é gravada ali do lado.
            # 0.91.45 — o OBB não ganha pasta pelo nome próprio: ele entra na
            # pasta do APK do mesmo pacote (é o que permite conferir um com o
            # outro). Sem APK ainda, a pasta é criada pelo pacote do nome.
            if Path(filename).suffix.lower() in jogo_mod.EXTENSOES_OBB:
                destino_pasta, candidato = jogo_mod.parte_do_obb(skill_registry.files_root, filename)
                alvo = destino_pasta / filename
                if alvo.is_file() and alvo.stat().st_size > 0 and not overwrite:
                    return JSONResponse(
                        status_code=409,
                        content={
                            "ok": False,
                            "error": {
                                "code": "FILE_EXISTS",
                                "message": f"Esse OBB já está em jogos/{candidato}/. Marque a substituição para trocar.",
                            },
                        },
                    )
            else:
                # 0.91.45 — se o OBB chegou primeiro, a pasta dele já existe com
                # o nome do pacote. O APK entra nela em vez de criar outra e
                # deixar o par separado. O manifesto é lido do próprio upload,
                # antes do streaming (e o arquivo volta ao começo).
                pacote = ""
                try:
                    await upload.seek(0)
                    pacote = jogo_mod.pacote_do_zip(upload.file)
                    await upload.seek(0)
                except (OSError, ValueError):
                    pacote = ""
                achada = jogo_mod.parte_do_obb_orfao(skill_registry.files_root, pacote)
                parte = jogo_mod._slug(Path(filename).stem)
                if achada is not None:
                    destino_pasta, candidato = achada
                else:
                    candidato = parte
                    contador = 1
                    while True:
                        destino_pasta = base / candidato
                        if not destino_pasta.exists() or (destino_pasta / filename).is_file():
                            break
                        candidato = f"{parte}-{contador}"
                        contador += 1
                alvo = destino_pasta / filename
                if alvo.is_file() and alvo.stat().st_size > 0 and not overwrite:
                    return JSONResponse(
                        status_code=409,
                        content={
                            "ok": False,
                            "error": {
                                "code": "FILE_EXISTS",
                                "message": f"Esse APK já está em jogos/{candidato}/. Marque a substituição para trocar.",
                            },
                        },
                    )
            destino_pasta.mkdir(parents=True, exist_ok=True)
            target = safe_path(destino_pasta, filename)
            # 0.91.44 — 2 GB de teto só é honesto se o disco couber. O envio
            # passa duas vezes pelo disco (temporário do pedido + a pasta do
            # jogo), então a conta é feita antes de escrever o primeiro byte, e
            # repetida a cada 64 MB enquanto o arquivo chega.
            previsto = upload.size or 0
            livre = jogo_mod.espaco_livre(target.parent)
            if previsto and livre is not None and livre < previsto + jogo_mod.MARGEM_DISCO:
                raise ValueError("DISK_FULL")
            total = 0
            conferido = 0
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".upload", delete=False) as temporary:
                temporary_name = temporary.name
                while chunk := await upload.read(1_000_000):
                    total += len(chunk)
                    if total > jogo_mod.MAXIMO_BYTES:
                        raise ValueError("SIZE_LIMIT")
                    if total - conferido >= 64_000_000:
                        conferido = total
                        livre = jogo_mod.espaco_livre(target.parent)
                        if livre is not None and livre < jogo_mod.MARGEM_DISCO:
                            raise ValueError("DISK_FULL")
                    temporary.write(chunk)
            if total == 0:
                raise ValueError("O arquivo enviado está vazio.")
            Path(temporary_name).replace(target)
            # 0.91.45 — relatar o que ficou na pasta: o APK (que já traz o OBB
            # conferido) ou o OBB sozinho, quando o APK ainda não chegou.
            relatorio = jogo_mod.relatar_parte(destino_pasta, parte=candidato)
            jogo_mod._gravar_analise(destino_pasta, relatorio)
            return {
                "ok": True,
                "result": {
                    "nome": filename,
                    "bytes": total,
                    "parte": candidato,
                    "pasta": str(destino_pasta),
                    "relatorio": relatorio,
                },
            }
        except ValueError as exc:
            if str(exc) == "SIZE_LIMIT":
                return JSONResponse(
                    status_code=413,
                    content={
                        "ok": False,
                        "error": {
                            "code": "FILE_TOO_LARGE",
                            "message": (
                                f"O arquivo passa de {jogo_mod.rotulo_bytes(jogo_mod.MAXIMO_BYTES)}, o teto "
                                "da aba “Meu jogo”. Acima disso, divida os dados em main + patch "
                                "(até 2 GB cada) ou use Play Asset Delivery com o AAB."
                            ),
                            "limitBytes": jogo_mod.MAXIMO_BYTES,
                        },
                    },
                )
            if str(exc) == "DISK_FULL":
                livre = jogo_mod.espaco_livre(skill_registry.files_root)
                return JSONResponse(
                    status_code=507,
                    content={
                        "ok": False,
                        "error": {
                            "code": "DISK_FULL",
                            "message": (
                                "Não há espaço no disco para este APK"
                                + (f": o disco tem {jogo_mod.rotulo_bytes(livre)} livres" if livre is not None else "")
                                + f", e o envio precisa de {jogo_mod.rotulo_bytes(jogo_mod.MARGEM_DISCO)} "
                                "de folga. Nada foi guardado — libere espaço e envie de novo."
                            ),
                        },
                    },
                )
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "UPLOAD_ERROR", "message": str(exc)}})
        finally:
            await upload.close()
            if temporary_name:
                Path(temporary_name).unlink(missing_ok=True)

    @application.get("/api/jogo/analisar")
    def jogo_analisar(
        arquivo: str = Query(min_length=1, max_length=180),
        texto: bool = True,
    ) -> Any:
        try:
            caminho = jogo_mod.arquivo(skill_registry.files_root, arquivo)
            base = jogo_mod.raiz(skill_registry.files_root)
            parte = caminho.parent.name if caminho.parent != base else ""
            relatorio = jogo_mod.relatar(
                caminho, parte=parte, pasta=str(caminho.parent) if parte else ""
            )
            if parte:
                # Deixa a análise registrada ao lado do APK: pedir de novo pelo
                # chat (ou comparar depois) não depende de refazer a leitura.
                jogo_mod._gravar_analise(caminho.parent, relatorio)
        except jogo_mod.JogoError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "JOGO_INVALIDO", "message": str(exc)}},
            )
        except OSError as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": {"code": "JOGO_NAO_LIDO", "message": f"não consegui ler o arquivo: {exc}"}},
            )
        if not texto:
            relatorio.pop("texto", None)
        return {"ok": True, "result": relatorio}

    # ------------------------------------------------------------ chaves de IA
    #
    # A tela daqui é a resposta a "não é melhor botar um botão onde eu só coloco
    # as chaves?". Gravar chave é ato do dono, na própria máquina: quem chega
    # pela rede local lê o estado, mas não escreve.

    def _so_da_maquina(request: Request) -> None:
        if not _veio_da_propria_maquina(request):
            raise HTTPException(status_code=403, detail="Chave só é gravada da própria máquina.")

    # --------------------------------------------------------- Google Drive OAuth local
    # OAuth grants start read-only (metadata only). Refresh tokens are held in a
    # separate encrypted vault and are never returned to the browser/model.
    def _drive_guard(request: Request) -> None:
        _so_da_maquina(request)
        if not _mesma_origem(request):
            raise HTTPException(status_code=403, detail="Operação Google Drive recusada por origem diferente.")

    def _drive_erro(exc: Exception, *, status: int = 400, code: str = "DRIVE_OAUTH_FAILED") -> JSONResponse:
        return JSONResponse(status_code=status, content={"ok": False, "error": {"code": code, "message": str(exc)}})

    @application.get("/api/drive/state")
    def google_drive_state(request: Request) -> dict[str, Any]:
        _drive_guard(request)
        return {
            "ok": True,
            "oauth_configurado": application.state.google_drive_oauth.configurado,
            "escopo_inicial": "leitura de conteúdo e gestão de arquivos; cada alteração exige confirmação separada",
            "cofre": application.state.google_drive_vault.estado(),
        }

    @application.post("/api/drive/oauth/configure")
    async def google_drive_oauth_configure(request: Request, arquivo: UploadFile = File(...)) -> Any:
        """Importa o JSON OAuth escolhido e guarda credenciais no perfil local do usuário."""
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-oauth-configure", 3, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas tentativas. Aguarde antes de repetir."), status=429, code="DRIVE_OAUTH_CONFIGURE_RATE_LIMIT")
        try:
            if not (arquivo.filename or "").lower().endswith(".json"):
                raise google_drive_accounts_mod.DriveOAuthError("Selecione o arquivo JSON OAuth baixado do Google.")
            conteudo = await arquivo.read(64 * 1024 + 1)
            client_id, client_secret = google_drive_accounts_mod.extrair_cliente_oauth_json(conteudo)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=400, code="DRIVE_OAUTH_CONFIGURE_INVALID")
        except Exception:
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Não consegui ler o arquivo JSON selecionado."), status=400, code="DRIVE_OAUTH_CONFIGURE_READ_FAILED")
        finally:
            await arquivo.close()

        oauth_atual = application.state.google_drive_oauth
        contas = application.state.google_drive_vault.estado()["contas"]
        if contas and oauth_atual.client_id != client_id:
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Este cofre já possui contas vinculadas a outro cliente OAuth. Não troque o cliente automaticamente."), status=409, code="DRIVE_OAUTH_CONFIGURE_HAS_ACCOUNTS")
        try:
            with application.state.google_drive_lock:
                google_drive_accounts_mod.gravar_cliente_oauth_local(
                    google_drive_accounts_mod.caminho_config_oauth_local(), client_id, client_secret
                )
                application.state.google_drive_oauth = google_drive_accounts_mod.GoogleDriveOAuth(
                    application.state.google_drive_vault,
                    client_id=client_id,
                    client_secret=client_secret,
                    redirect_uri=google_drive_accounts_mod.REDIRECT_URI_PADRAO,
                )
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=500, code="DRIVE_OAUTH_CONFIGURE_SAVE_FAILED")
        return {"ok": True, "oauth_configurado": True, "salvo_localmente": True}

    @application.post("/api/drive/vault/create")
    def google_drive_vault_create(request: Request, payload: GoogleDriveVaultSenhaRequest) -> Any:
        _drive_guard(request)
        try:
            estado = application.state.google_drive_vault.criar(payload.senha)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=409 if "já existe" in str(exc).lower() else 400, code="DRIVE_VAULT_CREATE_FAILED")
        return {"ok": True, "cofre": estado}

    @application.post("/api/drive/vault/unlock")
    def google_drive_vault_unlock(request: Request, payload: GoogleDriveVaultSenhaRequest) -> Any:
        _drive_guard(request)
        limite = application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-vault-password", 5, 300
        )
        if not limite:
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas tentativas. Aguarde antes de repetir."), status=429, code="DRIVE_VAULT_RATE_LIMIT")
        try:
            estado = application.state.google_drive_vault.desbloquear(payload.senha)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=400, code="DRIVE_VAULT_UNLOCK_FAILED")
        return {"ok": True, "cofre": estado}

    @application.post("/api/drive/vault/lock")
    def google_drive_vault_lock(request: Request) -> dict[str, Any]:
        _drive_guard(request)
        return {"ok": True, "cofre": application.state.google_drive_vault.bloquear()}

    @application.get("/api/drive/vault/backup")
    def google_drive_vault_backup(request: Request) -> Any:
        _drive_guard(request)
        try:
            blob = application.state.google_drive_vault.backup_criptografado()
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=404, code="DRIVE_VAULT_BACKUP_UNAVAILABLE")
        return Response(content=blob, media_type="application/octet-stream", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @application.post("/api/drive/vault/restore")
    async def google_drive_vault_restore(
        request: Request,
        arquivo: UploadFile = File(...),
        senha: str = Form(...),
        confirmacao: str = Form(...),
    ) -> Any:
        _drive_guard(request)
        if confirmacao != "RESTAURAR":
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Confirme a substituição do cofre digitando RESTAURAR."), code="DRIVE_VAULT_RESTORE_CONFIRMATION_REQUIRED")
        try:
            blob = await arquivo.read(google_drive_accounts_mod.MAX_VAULT_BYTES + 1)
        finally:
            await arquivo.close()
        if len(blob) > google_drive_accounts_mod.MAX_VAULT_BYTES:
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("O backup excede o limite permitido."), status=413, code="DRIVE_VAULT_BACKUP_TOO_LARGE")
        try:
            estado = application.state.google_drive_vault.restaurar_backup(blob, senha)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=400, code="DRIVE_VAULT_RESTORE_FAILED")
        return {"ok": True, "cofre": estado, "restaurado": True}

    @application.post("/api/drive/oauth/start")
    def google_drive_oauth_start(request: Request, payload: GoogleDriveOAuthStartRequest) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-oauth-start", 20, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas tentativas. Aguarde antes de repetir."), status=429, code="DRIVE_OAUTH_RATE_LIMIT")
        try:
            resultado = application.state.google_drive_oauth.iniciar(payload.rotulo)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=409, code="DRIVE_OAUTH_START_FAILED")
        # state/PKCE ficam também guardados no servidor; não são credenciais de conta.
        return {"ok": True, "url": resultado["url"], "rotulo": resultado["rotulo"]}

    @application.post("/api/drive/oauth/callback")
    def google_drive_oauth_callback(
        request: Request,
        state: str = Form(default="", max_length=256),
        code: str = Form(default="", max_length=4096),
        error: str = Form(default="", max_length=120),
    ) -> Any:
        if not _veio_da_propria_maquina(request):
            raise HTTPException(status_code=403, detail="O retorno OAuth só é aceito neste computador.")
        oauth = application.state.google_drive_oauth
        if error:
            oauth.cancelar(state)
            return RedirectResponse(url="/configuracoes?drive-oauth=cancelado", status_code=303)
        try:
            resultado = oauth.concluir(state=state, code=code)
        except google_drive_accounts_mod.DriveOAuthError:
            return RedirectResponse(url="/configuracoes?drive-oauth=erro", status_code=303)
        # O código chega no corpo POST para não deixar código/state em access logs;
        # e-mail e tokens nunca entram na URL de retorno.
        rotulo = resultado["conta"]["rotulo"]
        return RedirectResponse(url=f"/configuracoes?drive-oauth=conectado&slot={quote(rotulo)}", status_code=303)

    @application.post("/api/drive/accounts/remove")
    def google_drive_account_remove(request: Request, payload: GoogleDriveAccountRemoveRequest) -> Any:
        _drive_guard(request)
        try:
            estado = application.state.google_drive_vault.remover(payload.conta_id)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=400, code="DRIVE_ACCOUNT_REMOVE_FAILED")
        return {"ok": True, "cofre": estado, "aviso": "Token local removido. Para revogar totalmente o consentimento, remova o acesso também na Conta Google."}

    @application.post("/api/drive/accounts/{conta_id}/sync-folder")
    def google_drive_create_sync_folder(request: Request, conta_id: str) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-sync-folder:{conta_id}", 5, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas tentativas de criar a pasta. Aguarde antes de repetir."), status=429, code="DRIVE_SYNC_FOLDER_RATE_LIMIT")
        try:
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            pasta = google_drive_accounts_mod.criar_ou_obter_pasta_sincronizacao(token)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 502, code="DRIVE_SYNC_FOLDER_FAILED")
        return {"ok": True, "pasta": pasta, "aviso": "A pasta fica na raiz do Meu Drive; nenhum arquivo foi enviado."}

    def _validar_conta_pessoal_financeira(conta_id: str) -> None:
        contas = application.state.google_drive_vault.estado().get("contas") or []
        conta = next((item for item in contas if isinstance(item, dict) and item.get("id") == conta_id), None)
        if not conta or conta.get("rotulo") != "pessoal":
            raise google_drive_accounts_mod.DriveOAuthError("O financeiro está configurado para usar somente o slot Conta pessoal; escolha essa conta em Configurações.")

    @application.post("/api/drive/accounts/{conta_id}/finance/folder")
    def google_drive_finance_folder_create(request: Request, conta_id: str) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-finance-folder:{conta_id}", 3, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas tentativas de configurar a pasta financeira. Aguarde."), status=429, code="DRIVE_FINANCE_RATE_LIMIT")
        try:
            _validar_conta_pessoal_financeira(conta_id)
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            pasta = application.state.google_drive_finance_store.criar_ou_obter_pasta_raiz(token)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_FINANCE_FOLDER_FAILED")
        return {
            "ok": True,
            "pasta": pasta,
            "aviso": "A pasta fica na raiz do Meu Drive da Conta pessoal. O livro será texto simples e herdará as permissões da pasta; o JARVIS não alterou o compartilhamento.",
        }

    @application.get("/api/drive/accounts/{conta_id}/finance/{pasta_id}")
    def google_drive_finance_get(request: Request, conta_id: str, pasta_id: str) -> Any:
        _drive_guard(request)
        try:
            _validar_conta_pessoal_financeira(conta_id)
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            resultado = application.state.google_drive_finance_store.baixar(token, pasta_id)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_FINANCE_READ_FAILED")
        return {"ok": True, **resultado, "cifrado": False}

    @application.put("/api/drive/accounts/{conta_id}/finance/{pasta_id}")
    def google_drive_finance_put(request: Request, conta_id: str, pasta_id: str, payload: GoogleDriveFinanceLedgerWriteRequest) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-finance-save:{conta_id}", 30, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitos salvamentos financeiros. Aguarde antes de repetir."), status=429, code="DRIVE_FINANCE_SAVE_RATE_LIMIT")
        try:
            _validar_conta_pessoal_financeira(conta_id)
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            resultado = application.state.google_drive_finance_store.salvar(token, pasta_id, payload.livro, md5_esperado=payload.md5_esperado)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            status = 409 if "mudou no Drive" in str(exc) else 423 if "Desbloqueie" in str(exc) else 400
            return _drive_erro(exc, status=status, code="DRIVE_FINANCE_SAVE_FAILED")
        return {"ok": True, **resultado, "cifrado": False, "aviso": "Livro salvo como texto simples no Drive; não alterei as permissões da pasta."}

    @application.get("/api/drive/accounts/{conta_id}/inventory")
    def google_drive_inventory(
        request: Request,
        conta_id: str,
        max_arquivos: int = Query(default=20_000, ge=1, le=100_000),
    ) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-inventory:{conta_id}", 3, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas varreduras. Aguarde antes de repetir."), status=429, code="DRIVE_INVENTORY_RATE_LIMIT")
        try:
            access_token = application.state.google_drive_oauth.trocar_token(conta_id)
            inventario = google_drive_accounts_mod.inventariar_metadados(access_token, max_arquivos=max_arquivos)
            plano = drive_organizer_mod.plano_organizacao(inventario["arquivos"])
            duplicados = drive_organizer_mod.duplicados_exatos(inventario["arquivos"])
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 502, code="DRIVE_INVENTORY_FAILED")
        # Devolve apenas o resumo e no máximo 100 grupos para revisão visual.
        # Não entrega tokens, não baixa conteúdo e não altera arquivos no Drive.
        grupos = duplicados["grupos"]
        return {
            "ok": True,
            "conta_id": conta_id,
            "inventario": {
                "quantidade": inventario["quantidade"],
                "truncado": inventario["truncado"],
                "busca_incompleta": inventario["busca_incompleta"],
                "somente_metadados": True,
            },
            "organizacao": {
                "por_data": plano["por_data"],
                "destinos": plano["destinos"],
                "itens": plano["itens"][:200],
            },
            "pastas": [
                {"id": str(item.get("id") or ""), "nome": str(item.get("name") or "Pasta"), "pais": list(item.get("parents") or [])}
                for item in inventario["arquivos"]
                if item.get("mimeType") == drive_organizer_mod.GOOGLE_FOLDER and item.get("trashed") is not True
            ][:500],
            "duplicados": {
                "criterio": duplicados["criterio"],
                "quantidade_grupos": duplicados["quantidade_grupos"],
                "quantidade_itens": duplicados["quantidade_itens_duplicados"],
                "grupos": grupos[:100],
                "grupos_truncados": len(grupos) > 100,
                "ignorados": duplicados["ignorados"],
            },
            "executado": False,
        }

    @application.post("/api/drive/accounts/inventory-all")
    def google_drive_global_inventory(request: Request, payload: GoogleDriveGlobalInventoryRequest) -> Any:
        """Prévia somente leitura em até três contas: classifica e acha duplicados exatos."""
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-global-inventory", 2, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas análises. Aguarde alguns minutos antes de repetir."), status=429, code="DRIVE_GLOBAL_INVENTORY_RATE_LIMIT")

        contas_estado = application.state.google_drive_vault.estado().get("contas") or []
        contas = {str(conta.get("id") or ""): conta for conta in contas_estado if isinstance(conta, dict)}
        ausentes = [conta_id for conta_id in payload.conta_ids if conta_id not in contas]
        if ausentes:
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Uma conta selecionada não está conectada neste cofre."), status=400, code="DRIVE_GLOBAL_INVENTORY_ACCOUNT_UNKNOWN")

        arquivos_todos: list[dict[str, Any]] = []
        resumos: list[dict[str, Any]] = []
        try:
            for conta_id in payload.conta_ids:
                conta = contas[conta_id]
                token = application.state.google_drive_oauth.trocar_token(conta_id)
                inventario = google_drive_accounts_mod.inventariar_metadados(token, max_arquivos=20_000)
                arquivos = inventario["arquivos"]
                rotulo = str(conta.get("rotulo") or "Conta Google")
                email = str(conta.get("email_mascarado") or "")
                for arquivo in arquivos:
                    item = dict(arquivo)
                    item["_conta_id"] = conta_id
                    item["_conta_rotulo"] = rotulo
                    item["_email_mascarado"] = email
                    arquivos_todos.append(item)
                resumos.append({
                    "conta_id": conta_id,
                    "rotulo": rotulo,
                    "email_mascarado": email,
                    "quantidade": inventario["quantidade"],
                    "truncado": inventario["truncado"],
                    "busca_incompleta": inventario["busca_incompleta"],
                })
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 502, code="DRIVE_GLOBAL_INVENTORY_FAILED")

        plano = drive_organizer_mod.plano_organizacao(arquivos_todos, por_data="createdTime")
        duplicados = drive_organizer_mod.duplicados_exatos(arquivos_todos)
        return {
            "ok": True,
            "somente_metadados": True,
            "executado": False,
            "contas": resumos,
            "inventario": {
                "quantidade": len(arquivos_todos),
                "truncado": any(item["truncado"] for item in resumos),
                "busca_incompleta": any(item["busca_incompleta"] for item in resumos),
            },
            "organizacao": {
                "por_data": "createdTime",
                "destinos": plano["destinos"],
                "quantidade": plano["quantidade"],
                "ignorados": plano["ignorados"],
            },
            "duplicados": {
                "criterio": duplicados["criterio"],
                "quantidade_grupos": duplicados["quantidade_grupos"],
                "quantidade_itens": duplicados["quantidade_itens_duplicados"],
                "grupos": duplicados["grupos"][:100],
                "grupos_truncados": len(duplicados["grupos"]) > 100,
                "ignorados": duplicados["ignorados"],
                "aviso": duplicados["aviso"],
            },
            "aviso": "Prévia somente leitura: nenhum arquivo foi copiado, movido, renomeado ou apagado. Google Docs nativos sem MD5 não entram na detecção exata.",
        }

    @application.get("/api/drive/accounts/{conta_id}/sync/{artefato}")
    def google_drive_sync_download(
        request: Request,
        conta_id: str,
        artefato: str,
        pasta_id: str = Query(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]{1,256}$"),
    ) -> Any:
        _drive_guard(request)
        nomes = {
            "cofre": google_drive_accounts_mod.ARQUIVO_COFRE_COMPARTILHADO,
            "dados": google_drive_accounts_mod.ARQUIVO_DADOS_COMPARTILHADOS,
        }
        nome = nomes.get(artefato)
        if not nome:
            raise HTTPException(status_code=404, detail="Artefato de sincronização desconhecido.")
        try:
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            pasta = google_drive_accounts_mod.obter_metadados_arquivo(token, pasta_id)
            if pasta.get("trashed") is True or pasta.get("mimeType") != drive_organizer_mod.GOOGLE_FOLDER:
                raise google_drive_accounts_mod.DriveOAuthError("A pasta compartilhada selecionada não é válida.")
            conteudo = application.state.google_drive_shared_store.baixar(token, nome, pasta_id)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 502, code="DRIVE_SYNC_DOWNLOAD_FAILED")
        if conteudo is None:
            return JSONResponse(status_code=404, content={"ok": False, "error": {"code": "DRIVE_SYNC_NOT_FOUND", "message": "Ainda não há cópia compartilhada neste Drive."}})
        return Response(content=conteudo, media_type="application/octet-stream", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @application.put("/api/drive/accounts/{conta_id}/sync/{artefato}")
    async def google_drive_sync_upload(
        request: Request,
        conta_id: str,
        artefato: str,
        pasta_id: str = Query(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]{1,256}$"),
    ) -> Any:
        _drive_guard(request)
        nomes = {
            "cofre": google_drive_accounts_mod.ARQUIVO_COFRE_COMPARTILHADO,
            "dados": google_drive_accounts_mod.ARQUIVO_DADOS_COMPARTILHADOS,
        }
        nome = nomes.get(artefato)
        if not nome:
            raise HTTPException(status_code=404, detail="Artefato de sincronização desconhecido.")
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-sync:{conta_id}:{artefato}", 10, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas sincronizações. Aguarde antes de repetir."), status=429, code="DRIVE_SYNC_RATE_LIMIT")
        buffer = bytearray()
        async for bloco in request.stream():
            if len(buffer) + len(bloco) > google_drive_accounts_mod.MAX_SYNC_BYTES:
                raise HTTPException(status_code=413, detail="O arquivo cifrado está vazio ou excede 8 MiB.")
            buffer.extend(bloco)
        conteudo = bytes(buffer)
        if not conteudo:
            raise HTTPException(status_code=413, detail="O arquivo cifrado está vazio ou excede 8 MiB.")
        try:
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            pasta = google_drive_accounts_mod.obter_metadados_arquivo(token, pasta_id)
            if pasta.get("trashed") is True or pasta.get("mimeType") != drive_organizer_mod.GOOGLE_FOLDER:
                raise google_drive_accounts_mod.DriveOAuthError("A pasta compartilhada selecionada não é válida.")
            registro = application.state.google_drive_shared_store.salvar(token, nome, pasta_id, conteudo)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 502, code="DRIVE_SYNC_UPLOAD_FAILED")
        return {"ok": True, "artefato": artefato, "arquivo_id": registro["id"], "atualizado_em": registro["modified_time"], "cifrado": True}

    @application.get("/api/drive/accounts/{conta_id}/files/{arquivo_id}/content")
    def google_drive_file_content(request: Request, conta_id: str, arquivo_id: str) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-content:{conta_id}", 10, 60
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas leituras. Aguarde um pouco."), status=429, code="DRIVE_CONTENT_RATE_LIMIT")
        try:
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            resultado = google_drive_accounts_mod.baixar_conteudo_arquivo(token, arquivo_id)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 502, code="DRIVE_CONTENT_FAILED")
        nome = str(resultado["nome"]).replace("\\r", " ").replace("\\n", " ").replace('"', "'")[:180]
        return Response(
            content=resultado["bytes"],
            media_type=resultado["mime_type"],
            headers={"Content-Disposition": f'attachment; filename="{nome}"', "Cache-Control": "no-store"},
        )

    @application.post("/api/drive/accounts/{conta_id}/actions/prepare")
    def google_drive_action_prepare(
        request: Request, conta_id: str, payload: GoogleDriveActionPrepareRequest
    ) -> Any:
        _drive_guard(request)
        if not application.state.rate_limiter.allow(
            f"{request.client.host if request.client else 'unknown'}:drive-action-prepare", 20, 300
        ):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas propostas. Aguarde antes de repetir."), status=429, code="DRIVE_ACTION_RATE_LIMIT")
        try:
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            origem = google_drive_accounts_mod.obter_metadados_arquivo(token, payload.arquivo_id)
            if origem.get("trashed") is True or origem.get("mimeType") == drive_organizer_mod.GOOGLE_FOLDER:
                raise google_drive_accounts_mod.DriveOAuthError("Escolha um arquivo ativo, não uma pasta ou item já na lixeira.")
            destino: dict[str, Any] | None = None
            if payload.acao == "mover":
                if not payload.pasta_destino_id:
                    raise google_drive_accounts_mod.DriveOAuthError("Escolha a pasta de destino para preparar a movimentação.")
                destino = google_drive_accounts_mod.obter_metadados_arquivo(token, payload.pasta_destino_id)
                if destino.get("trashed") is True or destino.get("mimeType") != drive_organizer_mod.GOOGLE_FOLDER:
                    raise google_drive_accounts_mod.DriveOAuthError("A pasta de destino não é válida.")
            elif payload.pasta_destino_id:
                raise google_drive_accounts_mod.DriveOAuthError("A ação para a lixeira não recebe pasta de destino.")
            proposta = application.state.google_drive_action_proposals.criar(
                conta_id=conta_id,
                acao=payload.acao,
                arquivo_id=payload.arquivo_id,
                nome=str(origem.get("name") or "Arquivo"),
                pasta_destino_id=payload.pasta_destino_id,
                pasta_destino_nome=str((destino or {}).get("name") or ""),
            )
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_ACTION_PREPARE_FAILED")
        return {"ok": True, "proposta": proposta, "executado": False}

    @application.post("/api/drive/accounts/{conta_id}/copy/prepare")
    def google_drive_cross_account_copy_prepare(
        request: Request, conta_id: str, payload: GoogleDriveCrossAccountCopyPrepareRequest
    ) -> Any:
        _drive_guard(request)
        if conta_id == payload.conta_destino_id:
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("A conta destino precisa ser diferente da conta origem."), status=400, code="DRIVE_COPY_TARGET_SAME_ACCOUNT")
        host = request.client.host if request.client else "unknown"
        if not application.state.rate_limiter.allow(f"{host}:drive-copy-prepare", 10, 300):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitas propostas de cópia. Aguarde alguns minutos."), status=429, code="DRIVE_COPY_RATE_LIMIT")
        try:
            token_origem = application.state.google_drive_oauth.trocar_token(conta_id)
            token_destino = application.state.google_drive_oauth.trocar_token(payload.conta_destino_id)
            origem = google_drive_accounts_mod.obter_metadados_arquivo(token_origem, payload.arquivo_id)
            if origem.get("trashed") is True or origem.get("mimeType") == drive_organizer_mod.GOOGLE_FOLDER:
                raise google_drive_accounts_mod.DriveOAuthError("Escolha um arquivo ativo, não uma pasta ou item já na lixeira.")
            pasta = google_drive_accounts_mod.obter_metadados_arquivo(token_destino, payload.pasta_destino_id)
            if pasta.get("trashed") is True or pasta.get("mimeType") != drive_organizer_mod.GOOGLE_FOLDER:
                raise google_drive_accounts_mod.DriveOAuthError("A pasta da conta destino não é válida.")
            try:
                visivel_no_destino = google_drive_accounts_mod.obter_metadados_arquivo(token_destino, payload.arquivo_id)
            except google_drive_accounts_mod.DriveOAuthError as exc:
                raise google_drive_accounts_mod.DriveOAuthError(
                    "A conta destino ainda não tem acesso ao arquivo. Nada foi compartilhado ou alterado; compartilhe o arquivo/pasta com a conta destino e prepare novamente."
                ) from exc
            if visivel_no_destino.get("trashed") is True or visivel_no_destino.get("mimeType") == drive_organizer_mod.GOOGLE_FOLDER:
                raise google_drive_accounts_mod.DriveOAuthError("A conta destino não consegue copiar esse arquivo ativo.")
            proposta = application.state.google_drive_action_proposals.criar_copia_entre_contas(
                conta_id=conta_id,
                conta_destino_id=payload.conta_destino_id,
                arquivo_id=payload.arquivo_id,
                nome=str(origem.get("name") or "Arquivo"),
                pasta_destino_id=payload.pasta_destino_id,
                pasta_destino_nome=str(pasta.get("name") or "Pasta destino"),
                md5_checksum=str(origem.get("md5Checksum") or ""),
                tamanho=int(origem["size"]) if str(origem.get("size") or "").isdigit() else None,
                mime_type=str(origem.get("mimeType") or ""),
            )
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_COPY_PREPARE_FAILED")
        return {
            "ok": True,
            "proposta": proposta,
            "origem": {"conta_id": conta_id, "nome": proposta["nome"], "mime_type": proposta["mime_type"], "tamanho": proposta["tamanho"], "md5_checksum": proposta["md5_checksum"]},
            "destino": {"conta_id": payload.conta_destino_id, "pasta_id": proposta["pasta_destino_id"], "pasta_nome": proposta["pasta_destino_nome"]},
            "server_side_copy": True,
            "executado": False,
            "aviso": "A cópia será feita pela API Google Drive sem baixar conteúdo para o PC; só é possível se a conta destino já tiver acesso ao arquivo. A origem será mantida.",
        }

    @application.post("/api/drive/accounts/actions/confirm")
    def google_drive_action_confirm(request: Request, payload: GoogleDriveActionConfirmRequest) -> Any:
        _drive_guard(request)
        try:
            proposta = application.state.google_drive_action_proposals.consumir(payload.ticket, payload.confirmacao)
            token_origem = application.state.google_drive_oauth.trocar_token(proposta["conta_id"])
            if proposta["acao"] == "copiar_entre_contas":
                token_destino = application.state.google_drive_oauth.trocar_token(proposta["conta_destino_id"])
                atual = google_drive_accounts_mod.obter_metadados_arquivo(token_origem, proposta["arquivo_id"])
                tamanho_atual = int(atual["size"]) if str(atual.get("size") or "").isdigit() else None
                if (
                    atual.get("trashed") is True
                    or atual.get("mimeType") == drive_organizer_mod.GOOGLE_FOLDER
                    or str(atual.get("name") or "Arquivo") != proposta["nome"]
                    or str(atual.get("md5Checksum") or "") != proposta["md5_checksum"]
                    or tamanho_atual != proposta["tamanho"]
                    or str(atual.get("mimeType") or "") != proposta["mime_type"]
                ):
                    raise google_drive_accounts_mod.DriveOAuthError("O arquivo mudou desde a revisão. Nenhuma cópia foi criada; atualize o inventário e prepare novamente.")
                resultado = google_drive_accounts_mod.copiar_arquivo_entre_contas_drive(
                    token_destino, proposta["arquivo_id"], proposta["pasta_destino_id"]
                )
                verificacao = resultado.get("verificacao")
                mensagem = "Cópia criada dentro do Google Drive; o arquivo de origem foi mantido."
                if verificacao == "md5_tamanho_mime":
                    mensagem += " MD5, tamanho e tipo conferem nos metadados retornados pelo Google."
                elif verificacao == "divergente":
                    mensagem += " Atenção: os metadados da cópia divergem da origem; confira o inventário antes de tentar novamente."
                else:
                    mensagem += " O Google não forneceu hash comparável; foram confirmados apenas os metadados disponíveis."
            else:
                if proposta["acao"] == "mover":
                    resultado = google_drive_accounts_mod.mover_arquivo_drive(
                        token_origem, proposta["arquivo_id"], proposta["pasta_destino_id"]
                    )
                    mensagem = "Arquivo movido após sua confirmação."
                else:
                    resultado = google_drive_accounts_mod.enviar_para_lixeira_drive(token_origem, proposta["arquivo_id"])
                    mensagem = "Arquivo enviado à lixeira após sua confirmação."
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_ACTION_CONFIRM_FAILED")
        return {"ok": True, "resultado": resultado, "aviso": mensagem}

    @application.post("/api/drive/accounts/{conta_id}/actions/trash-batch/prepare")
    def google_drive_trash_batch_prepare(
        request: Request, conta_id: str, payload: GoogleDriveTrashBatchPrepareRequest
    ) -> Any:
        _drive_guard(request)
        host = request.client.host if request.client else "unknown"
        if not application.state.rate_limiter.allow(f"{host}:drive-trash-batch-prepare", 3, 300):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitos lotes. Aguarde alguns minutos."), status=429, code="DRIVE_TRASH_BATCH_RATE_LIMIT")
        try:
            token = application.state.google_drive_oauth.trocar_token(conta_id)
            with ThreadPoolExecutor(max_workers=min(12, len(payload.arquivo_ids))) as pool:
                metadados = list(pool.map(
                    lambda arquivo_id: google_drive_accounts_mod.obter_metadados_arquivo(token, arquivo_id),
                    payload.arquivo_ids,
                ))
            if any(item.get("trashed") is True or item.get("mimeType") == drive_organizer_mod.GOOGLE_FOLDER for item in metadados):
                raise google_drive_accounts_mod.DriveOAuthError("O lote contém pasta ou arquivo que já está na lixeira; atualize o inventário.")
            arquivos = [{"id": str(item["id"]), "nome": str(item.get("name") or "Arquivo")} for item in metadados]
            proposta = application.state.google_drive_action_proposals.criar_lote_lixeira(conta_id=conta_id, arquivos=arquivos)
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_TRASH_BATCH_PREPARE_FAILED")
        return {"ok": True, "proposta": proposta, "executado": False}

    @application.post("/api/drive/accounts/actions/trash-batch/confirm")
    def google_drive_trash_batch_confirm(
        request: Request, payload: GoogleDriveTrashBatchConfirmRequest
    ) -> Any:
        _drive_guard(request)
        host = request.client.host if request.client else "unknown"
        if not application.state.rate_limiter.allow(f"{host}:drive-trash-batch-confirm", 3, 300):
            return _drive_erro(google_drive_accounts_mod.DriveOAuthError("Muitos lotes. Aguarde alguns minutos."), status=429, code="DRIVE_TRASH_BATCH_RATE_LIMIT")
        try:
            proposta = application.state.google_drive_action_proposals.consumir_lote_lixeira(payload.ticket, payload.confirmacao)
            token = application.state.google_drive_oauth.trocar_token(proposta["conta_id"])
        except google_drive_accounts_mod.DriveOAuthError as exc:
            return _drive_erro(exc, status=423 if "Desbloqueie" in str(exc) else 400, code="DRIVE_TRASH_BATCH_CONFIRM_FAILED")

        def enviar(item: dict[str, str]) -> dict[str, Any]:
            try:
                resultado = google_drive_accounts_mod.enviar_para_lixeira_drive(token, item["id"])
                return {"ok": True, "id": item["id"], "nome": resultado.get("nome") or item["nome"]}
            except google_drive_accounts_mod.DriveOAuthError as exc:
                return {"ok": False, "id": item["id"], "nome": item["nome"], "erro": str(exc)}
            except Exception:  # noqa: BLE001 - mantém registro seguro de falha parcial
                return {"ok": False, "id": item["id"], "nome": item["nome"], "erro": "Falha inesperada ao enviar este item à lixeira."}

        with ThreadPoolExecutor(max_workers=min(8, len(proposta["arquivos"]))) as pool:
            resultados = list(pool.map(enviar, proposta["arquivos"]))
        confirmados = [{"id": item["id"], "nome": item["nome"]} for item in resultados if item["ok"]]
        falhas = [{"id": item["id"], "nome": item["nome"], "erro": item["erro"]} for item in resultados if not item["ok"]]
        return {
            "ok": not falhas,
            "executado": True,
            "confirmados": confirmados,
            "falhas": falhas,
            "aviso": f"{len(confirmados)} de {len(resultados)} item(ns) foram confirmados na lixeira; nada foi apagado permanentemente.",
        }

    # --------------------------------------------------------- GitHub App local
    # A chave RSA fica no cofre cifrado, em repouso. A API só pode ser operada
    # do próprio computador; segredo de repositório passa por preparar + confirmar
    # com nonce descartável e TTL curto. A senha do cofre não é gravada em lugar algum.
    REPO_ANDROID_INICIAL = "vitor120956-max/Victor-Alexandre-"
    CONTA_GITHUB_INICIAL = REPO_ANDROID_INICIAL.split("/", 1)[0]
    SECRETS_ANDROID_INICIAIS = {"ANDROID_KEYSTORE_BASE64", "ANDROID_KEYSTORE_PASSWORD"}

    def _github_guard(request: Request) -> None:
        _so_da_maquina(request)
        if not _mesma_origem(request):
            raise HTTPException(status_code=403, detail="Operação GitHub recusada por origem diferente.")

    def _github_limiter(request: Request, acao: str, *, limite: int = 8, janela: int = 60) -> JSONResponse | None:
        host = request.client.host if request.client else "unknown"
        if application.state.rate_limiter.allow(f"{host}:github:{acao}", limite, janela):
            return None
        return _github_erro(RuntimeError("Muitas tentativas. Aguarde antes de repetir."), status=429, code="GITHUB_RATE_LIMIT")

    def _github_cliente() -> Any:
        cofre = application.state.github_vault
        try:
            dados_cofre = cofre.dados_internos()
        except github_vault_mod.GitHubVaultError as exc:
            raise HTTPException(status_code=423, detail=str(exc)) from exc
        with application.state.github_lock:
            cliente = application.state.github_client
            if cliente is None:
                try:
                    cliente = github_actions_mod.GitHubAppClient(
                        dados_cofre["app_id"], dados_cofre["private_key_pem"]
                    )
                except (github_actions_mod.GitHubActionsError, KeyError) as exc:
                    raise HTTPException(status_code=423, detail="A identidade GitHub App do cofre é inválida.") from exc
                application.state.github_client = cliente
            return cliente

    def _github_validar_dona(cliente: Any) -> dict[str, Any]:
        app_info = cliente.verificar()
        if str(app_info.get("dono") or "").casefold() != CONTA_GITHUB_INICIAL.casefold():
            raise HTTPException(
                status_code=403,
                detail=f"A GitHub App precisa pertencer à conta {CONTA_GITHUB_INICIAL}.",
            )
        return app_info

    def _github_instalacoes_da_conta(cliente: Any) -> list[dict[str, Any]]:
        return [
            item
            for item in cliente.instalacoes()
            if str(item.get("conta") or "").casefold() == CONTA_GITHUB_INICIAL.casefold()
        ]

    def _github_validar_instalacao(cliente: Any, installation_id: int) -> None:
        if not any(item["id"] == installation_id for item in _github_instalacoes_da_conta(cliente)):
            raise HTTPException(
                status_code=403,
                detail=f"A instalação selecionada não pertence à conta {CONTA_GITHUB_INICIAL}.",
            )

    def _github_erro(erro: Exception, *, status: int = 400, code: str = "GITHUB_OPERATION_FAILED") -> JSONResponse:
        return JSONResponse(status_code=status, content={"ok": False, "error": {"code": code, "message": str(erro)}})

    def _github_expirar_pendentes() -> None:
        agora = time.monotonic()
        with application.state.github_lock:
            pendentes = application.state.github_pending
            expiradas = [chave for chave, item in pendentes.items() if item["expira"] <= agora]
            for chave in expiradas:
                pendentes.pop(chave, None)
                timer = application.state.github_pending_timers.pop(chave, None)
                if timer:
                    timer.cancel()

    def _github_descartar_pendente(
        operacao_id: str, *, acoes: set[str] | None = None
    ) -> dict[str, Any] | None:
        with application.state.github_lock:
            operacao = application.state.github_pending.get(operacao_id)
            if operacao is None or (acoes is not None and operacao.get("acao") not in acoes):
                return None
            operacao = application.state.github_pending.pop(operacao_id)
            timer = application.state.github_pending_timers.pop(operacao_id, None)
            if timer:
                timer.cancel()
            return operacao

    def _github_limpar_pendentes() -> None:
        with application.state.github_lock:
            application.state.github_pending.clear()
            timers = list(application.state.github_pending_timers.values())
            application.state.github_pending_timers.clear()
        for timer in timers:
            timer.cancel()

    def _github_apagar_pendente_por_tempo(operacao_id: str) -> None:
        # Timer daemon: remove o valor claro mesmo que nenhuma outra rota seja chamada.
        _github_descartar_pendente(operacao_id)

    def _github_validar_alvo_android(repo: str, nome: str) -> None:
        if nome in SECRETS_ANDROID_INICIAIS and repo.casefold() != REPO_ANDROID_INICIAL.casefold():
            raise HTTPException(
                status_code=403,
                detail=f"{nome} está restrito à configuração inicial de {REPO_ANDROID_INICIAL}.",
            )

    @application.get("/api/github/state")
    def github_state(request: Request) -> dict[str, Any]:
        _github_guard(request)
        return {"ok": True, "cofre": application.state.github_vault.estado(), "repo_android_inicial": REPO_ANDROID_INICIAL}

    @application.post("/api/github/vault/create")
    def github_vault_create(request: Request, payload: GitHubVaultCriarRequest) -> Any:
        _github_guard(request)
        try:
            resultado = application.state.github_vault.criar(payload.senha, payload.app_id, payload.private_key_pem)
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, status=409 if "Já existe" in str(exc) else 400, code="GITHUB_VAULT_CREATE_FAILED")
        application.state.github_client = None
        return {"ok": True, "cofre": resultado, "aviso": "Anote sua senha fora do e-mail; o JARVIS não consegue recuperá-la."}

    @application.post("/api/github/vault/unlock")
    def github_vault_unlock(request: Request, payload: GitHubVaultSenhaRequest) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "senha-cofre", limite=5, janela=300)
        if limite:
            return limite
        try:
            resultado = application.state.github_vault.desbloquear(payload.senha)
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, status=400, code="GITHUB_VAULT_UNLOCK_FAILED")
        application.state.github_client = None
        return {"ok": True, "cofre": resultado}

    @application.post("/api/github/vault/lock")
    def github_vault_lock(request: Request) -> dict[str, Any]:
        _github_guard(request)
        resultado = application.state.github_vault.bloquear()
        with application.state.github_lock:
            application.state.github_client = None
        _github_limpar_pendentes()
        return {"ok": True, "cofre": resultado}

    @application.post("/api/github/app/test")
    def github_app_test(request: Request) -> Any:
        _github_guard(request)
        try:
            cliente = _github_cliente()
            app_info = _github_validar_dona(cliente)
            instalacoes = _github_instalacoes_da_conta(cliente)
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=403 if "permissão" in str(exc).lower() else 502, code="GITHUB_APP_TEST_FAILED")
        return {"ok": True, "app": app_info, "instalacoes": instalacoes}

    @application.get("/api/github/installations")
    def github_installations(request: Request) -> Any:
        _github_guard(request)
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            return {"ok": True, "instalacoes": _github_instalacoes_da_conta(cliente)}
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_INSTALLATIONS_FAILED")

    @application.get("/api/github/repositories")
    def github_repositories(request: Request, installation_id: int = Query(gt=0)) -> Any:
        _github_guard(request)
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, installation_id)
            lista = cliente.repositorios(installation_id)
            return {"ok": True, "repositorios": lista}
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_REPOSITORIES_FAILED")

    @application.get("/api/github/branches")
    def github_branches(
        request: Request,
        installation_id: int = Query(gt=0),
        repo: str = Query(min_length=3, max_length=210),
    ) -> Any:
        _github_guard(request)
        try:
            repo = github_actions_mod.validar_repositorio(repo)
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, code="GITHUB_REPOSITORY_INVALID")
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, installation_id)
            if not any(item["repositorio"].casefold() == repo.casefold() for item in cliente.repositorios(installation_id)):
                raise HTTPException(status_code=403, detail="A instalação selecionada não tem acesso a este repositório.")
            return {"ok": True, "branches": cliente.listar_branches(installation_id, repo)}
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_BRANCHES_FAILED")

    @application.get("/api/github/files")
    def github_files(
        request: Request,
        installation_id: int = Query(gt=0),
        repo: str = Query(min_length=3, max_length=210),
        branch: str = Query(min_length=1, max_length=120),
    ) -> Any:
        _github_guard(request)
        try:
            repo = github_actions_mod.validar_repositorio(repo)
            branch = github_actions_mod.validar_branch(branch)
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, code="GITHUB_BRANCH_INVALID")
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, installation_id)
            if not any(item["repositorio"].casefold() == repo.casefold() for item in cliente.repositorios(installation_id)):
                raise HTTPException(status_code=403, detail="A instalação selecionada não tem acesso a este repositório.")
            return {"ok": True, "arquivos": cliente.listar_arquivos(installation_id, repo, branch)}
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_FILES_FAILED")

    @application.get("/api/github/file")
    def github_file(
        request: Request,
        installation_id: int = Query(gt=0),
        repo: str = Query(min_length=3, max_length=210),
        branch: str = Query(min_length=1, max_length=120),
        caminho: str = Query(min_length=1, max_length=400),
    ) -> Any:
        _github_guard(request)
        try:
            repo = github_actions_mod.validar_repositorio(repo)
            branch = github_actions_mod.validar_branch(branch)
            caminho = github_actions_mod.validar_caminho_arquivo(caminho)
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, code="GITHUB_FILE_PATH_INVALID")
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, installation_id)
            if not any(item["repositorio"].casefold() == repo.casefold() for item in cliente.repositorios(installation_id)):
                raise HTTPException(status_code=403, detail="A instalação selecionada não tem acesso a este repositório.")
            return {"ok": True, "arquivo": cliente.ler_arquivo(installation_id, repo, branch, caminho)}
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_FILE_READ_FAILED")

    @application.post("/api/github/pulls/prepare")
    def github_pull_prepare(request: Request, payload: GitHubPrPrepareRequest) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "preparar-pull-request", limite=5)
        if limite:
            return limite
        try:
            repo = github_actions_mod.validar_repositorio(payload.repo)
            branch_base = github_actions_mod.validar_branch(payload.branch_base)
            if not 5 <= len(payload.titulo.strip()) <= 120 or any(
                ord(caractere) < 32 or ord(caractere) == 127 for caractere in payload.titulo
            ):
                raise github_actions_mod.GitHubActionsError("O título precisa ter de 5 a 120 caracteres em uma linha.")
            try:
                payload.titulo.encode("utf-8")
                corpo_bytes = payload.corpo.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise github_actions_mod.GitHubActionsError("O título e a descrição precisam ser texto UTF-8 válido.") from exc
            if len(corpo_bytes) > 4_000:
                raise github_actions_mod.GitHubActionsError("A descrição do pull request ultrapassa 4.000 bytes.")
            if b"\x00" in corpo_bytes:
                raise github_actions_mod.GitHubActionsError("A descrição do pull request contém um caractere inválido.")
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, payload.installation_id)
            if not any(item["repositorio"].casefold() == repo.casefold() for item in cliente.repositorios(payload.installation_id)):
                raise HTTPException(status_code=403, detail="A instalação selecionada não tem acesso a este repositório.")
            arquivos = [
                {
                    "caminho": item.caminho,
                    "conteudo": item.conteudo,
                    **({"sha_esperado": item.sha_esperado} if item.sha_esperado else {}),
                }
                for item in payload.arquivos
            ]
            proposta = cliente.validar_proposta_pr(payload.installation_id, repo, branch_base, arquivos)
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, status=423, code="GITHUB_VAULT_LOCKED")
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, code="GITHUB_PR_INVALID")
        _github_expirar_pendentes()
        with application.state.github_lock:
            if len(application.state.github_pending) >= 5:
                return _github_erro(RuntimeError("Há operações pendentes. Cancele ou aguarde a expiração."), status=429, code="GITHUB_CONFIRMATION_PENDING")
            operacao_id = secrets.token_urlsafe(32)
            branch_nova = f"jarvis/pr-{secrets.token_hex(6)}"
            application.state.github_pending[operacao_id] = {
                "acao": "abrir_pull_request",
                "installation_id": payload.installation_id,
                "repo": repo,
                "branch_base": branch_base,
                "sha_base": proposta["sha_base"],
                "branch_nova": branch_nova,
                "titulo": payload.titulo.strip(),
                "corpo": payload.corpo,
                "arquivos": arquivos,
                "expira": time.monotonic() + 120,
            }
            timer = threading.Timer(120, _github_apagar_pendente_por_tempo, args=(operacao_id,))
            timer.daemon = True
            application.state.github_pending_timers[operacao_id] = timer
        timer.start()
        return {
            "ok": True,
            "operacao_id": operacao_id,
            "repo": repo,
            "branch_base": branch_base,
            "branch_nova": branch_nova,
            "titulo": payload.titulo.strip(),
            "arquivos": proposta["arquivos"],
            "expira_em_segundos": 120,
            "confirmacao_necessaria": True,
            "rascunho": True,
        }

    @application.post("/api/github/pulls/confirm")
    def github_pull_confirm(request: Request, payload: GitHubPrConfirmRequest) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "confirmar-pull-request", limite=4)
        if limite:
            return limite
        _github_expirar_pendentes()
        operacao = _github_descartar_pendente(payload.operacao_id, acoes={"abrir_pull_request"})
        if operacao is None:
            return _github_erro(RuntimeError("A proposta expirou ou já foi usada. Prepare novamente."), status=409, code="GITHUB_CONFIRMATION_EXPIRED")
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, operacao["installation_id"])
            if not any(item["repositorio"].casefold() == operacao["repo"].casefold() for item in cliente.repositorios(operacao["installation_id"])):
                raise HTTPException(status_code=403, detail="A instalação selecionada não tem acesso a este repositório.")
            resultado = cliente.criar_pull_request(
                operacao["installation_id"],
                operacao["repo"],
                operacao["branch_base"],
                operacao["sha_base"],
                operacao["branch_nova"],
                operacao["titulo"],
                operacao["corpo"],
                operacao["arquivos"],
            )
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_PR_CREATE_FAILED")
        except HTTPException as exc:
            return _github_erro(RuntimeError(str(exc.detail)), status=exc.status_code, code="GITHUB_PR_POLICY_BLOCKED")
        return {"ok": True, "pull_request": resultado, "confirmada": True}

    @application.post("/api/github/pulls/cancel")
    def github_pull_cancel(request: Request, payload: GitHubSecretCancelRequest) -> dict[str, Any]:
        _github_guard(request)
        operacao = _github_descartar_pendente(payload.operacao_id, acoes={"abrir_pull_request"})
        return {"ok": True, "cancelada": operacao is not None}

    @application.get("/api/github/secrets")
    def github_secrets(request: Request, installation_id: int = Query(gt=0), repo: str = Query(min_length=3, max_length=210)) -> Any:
        _github_guard(request)
        try:
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, installation_id)
            secrets_list = cliente.listar_secrets(installation_id, repo)
            return {"ok": True, "repo": repo, "secrets": secrets_list}
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_SECRETS_LIST_FAILED")

    @application.post("/api/github/secrets/prepare")
    def github_secret_prepare(request: Request, payload: GitHubSecretPrepareRequest) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "preparar-secret", limite=8)
        if limite:
            return limite
        try:
            repo = github_actions_mod.validar_repositorio(payload.repo)
            nome = github_actions_mod.validar_nome_secret(payload.nome)
            if not payload.valor:
                raise github_actions_mod.GitHubActionsError("O valor está vazio; nenhum secret foi alterado.")
            if len(payload.valor.encode("utf-8")) > github_actions_mod.MAX_SECRET_BYTES:
                raise github_actions_mod.GitHubActionsError("O valor passa do limite de 48 KB do GitHub Actions.")
            application.state.github_vault.dados_internos()
            _github_validar_alvo_android(repo, nome)
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, status=423, code="GITHUB_VAULT_LOCKED")
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, code="GITHUB_SECRET_INVALID")
        _github_expirar_pendentes()
        with application.state.github_lock:
            if len(application.state.github_pending) >= 5:
                return _github_erro(RuntimeError("Há operações pendentes. Cancele ou aguarde a expiração antes de preparar outra."), status=429, code="GITHUB_CONFIRMATION_PENDING")
            operacao_id = secrets.token_urlsafe(32)
            application.state.github_pending[operacao_id] = {
                "acao": "definir",
                "installation_id": payload.installation_id,
                "repo": repo,
                "nome": nome,
                "valor": payload.valor,
                "expira": time.monotonic() + 120,
            }
            timer = threading.Timer(120, _github_apagar_pendente_por_tempo, args=(operacao_id,))
            timer.daemon = True
            application.state.github_pending_timers[operacao_id] = timer
        timer.start()
        return {
            "ok": True,
            "operacao_id": operacao_id,
            "acao": "definir",
            "repo": repo,
            "nome": nome,
            "expira_em_segundos": 120,
            "confirmacao_necessaria": True,
        }

    @application.post("/api/github/secrets/delete/prepare")
    def github_secret_delete_prepare(request: Request, payload: GitHubSecretDeletePrepareRequest) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "preparar-remocao", limite=8)
        if limite:
            return limite
        try:
            repo = github_actions_mod.validar_repositorio(payload.repo)
            nome = github_actions_mod.validar_nome_secret(payload.nome)
            application.state.github_vault.dados_internos()
            _github_validar_alvo_android(repo, nome)
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, status=423, code="GITHUB_VAULT_LOCKED")
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, code="GITHUB_SECRET_INVALID")
        _github_expirar_pendentes()
        with application.state.github_lock:
            if len(application.state.github_pending) >= 5:
                return _github_erro(RuntimeError("Há operações pendentes. Cancele ou aguarde a expiração antes de preparar outra."), status=429, code="GITHUB_CONFIRMATION_PENDING")
            operacao_id = secrets.token_urlsafe(32)
            application.state.github_pending[operacao_id] = {
                "acao": "apagar",
                "installation_id": payload.installation_id,
                "repo": repo,
                "nome": nome,
                "expira": time.monotonic() + 120,
            }
            timer = threading.Timer(120, _github_apagar_pendente_por_tempo, args=(operacao_id,))
            timer.daemon = True
            application.state.github_pending_timers[operacao_id] = timer
        timer.start()
        return {
            "ok": True,
            "operacao_id": operacao_id,
            "acao": "apagar",
            "repo": repo,
            "nome": nome,
            "expira_em_segundos": 120,
            "confirmacao_necessaria": True,
        }

    @application.post("/api/github/secrets/cancel")
    def github_secret_cancel(request: Request, payload: GitHubSecretCancelRequest) -> dict[str, Any]:
        _github_guard(request)
        operacao = _github_descartar_pendente(payload.operacao_id, acoes={"definir", "apagar"})
        return {"ok": True, "cancelada": operacao is not None}

    @application.post("/api/github/secrets/confirm")
    def github_secret_confirm(request: Request, payload: GitHubSecretConfirmRequest) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "confirmacao-secret", limite=8)
        if limite:
            return limite
        _github_expirar_pendentes()
        operacao = _github_descartar_pendente(payload.operacao_id, acoes={"definir", "apagar"})
        if operacao is None:
            return _github_erro(RuntimeError("A confirmação expirou ou já foi usada. Prepare a operação novamente."), status=409, code="GITHUB_CONFIRMATION_EXPIRED")
        repo = operacao["repo"]
        nome = operacao["nome"]
        try:
            _github_validar_alvo_android(repo, nome)
            cliente = _github_cliente()
            _github_validar_dona(cliente)
            _github_validar_instalacao(cliente, operacao["installation_id"])
            repositorios_instalados = cliente.repositorios(operacao["installation_id"])
            if not any(item["repositorio"].casefold() == repo.casefold() for item in repositorios_instalados):
                raise github_actions_mod.GitHubActionsError("A instalação selecionada não tem acesso a este repositório.")
            if operacao["acao"] == "definir":
                resultado = cliente.definir_secret(
                    operacao["installation_id"], repo, nome, operacao["valor"]
                )
            else:
                resultado = cliente.apagar_secret(operacao["installation_id"], repo, nome)
        except github_actions_mod.GitHubActionsError as exc:
            return _github_erro(exc, status=502, code="GITHUB_SECRET_CHANGE_FAILED")
        except HTTPException as exc:
            return _github_erro(RuntimeError(str(exc.detail)), status=exc.status_code, code="GITHUB_SECRET_POLICY_BLOCKED")
        return {"ok": True, "resultado": resultado, "confirmada": True}

    @application.get("/api/github/backup")
    def github_backup_download(request: Request) -> Any:
        _github_guard(request)
        try:
            blob = application.state.github_vault.backup_criptografado()
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, status=404, code="GITHUB_BACKUP_UNAVAILABLE")
        return Response(
            content=blob,
            media_type="application/octet-stream",
            headers={"Content-Disposition": 'attachment; filename="jarvis-github-vault.enc"', "Cache-Control": "no-store"},
        )

    @application.post("/api/github/backup/restore")
    async def github_backup_restore(
        request: Request,
        arquivo: UploadFile = File(...),
        senha: str = Form(...),
        confirmacao: str = Form(...),
    ) -> Any:
        _github_guard(request)
        limite = _github_limiter(request, "restaurar-backup", limite=5, janela=300)
        if limite:
            return limite
        if confirmacao != "RESTAURAR":
            return _github_erro(RuntimeError("Confirme a substituição do cofre digitando RESTAURAR."), code="GITHUB_RESTORE_CONFIRMATION_REQUIRED")
        try:
            blob = await arquivo.read(github_vault_mod.MAX_VAULT_BYTES + 1)
        finally:
            await arquivo.close()
        if len(blob) > github_vault_mod.MAX_VAULT_BYTES:
            return _github_erro(RuntimeError("O backup excede o limite permitido."), status=413, code="GITHUB_BACKUP_TOO_LARGE")
        try:
            resultado = application.state.github_vault.restaurar_backup(blob, senha)
        except github_vault_mod.GitHubVaultError as exc:
            return _github_erro(exc, code="GITHUB_BACKUP_RESTORE_FAILED")
        application.state.github_client = None
        _github_limpar_pendentes()
        return {"ok": True, "cofre": resultado, "restaurado": True}

    @application.get("/api/ai/chaves")
    def ai_chaves_estado(request: Request) -> dict[str, Any]:
        return {
            "ok": True,
            **chaves_mod.estado(),
            "podeEditar": _veio_da_propria_maquina(request),
        }

    @application.post("/api/ai/chaves")
    def ai_chaves_salvar(request: Request, payload: ChavesRequest) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            resultado = chaves_mod.salvar(payload.texto, acrescentar=payload.acrescentar)
        except ValueError as exc:
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "CHAVE_INVALIDA", "message": str(exc)}})
        except OSError as exc:
            return JSONResponse(status_code=500, content={"ok": False, "error": {"code": "ENV_NAO_ESCRITO", "message": f"não consegui escrever o .env: {exc}"}})
        if hasattr(provider, "recarregar"):
            provider.recarregar()  # type: ignore[attr-defined]
        return {"ok": True, "result": resultado, "status": provider.status()}

    @application.delete("/api/ai/chaves")
    def ai_chaves_apagar(request: Request) -> dict[str, Any]:
        _so_da_maquina(request)
        resultado = chaves_mod.apagar()
        if hasattr(provider, "recarregar"):
            provider.recarregar()  # type: ignore[attr-defined]
        return {"ok": True, "result": resultado, "status": provider.status()}

    @application.post("/api/ai/chaves/testar")
    def ai_chaves_testar(request: Request, payload: ChavesTesteRequest) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            resultado = chaves_mod.testar(indice=payload.indice)
        except ValueError as exc:
            return JSONResponse(status_code=400, content={"ok": False, "error": {"code": "CHAVE_INVALIDA", "message": str(exc)}})
        # O teste é chamada real: o que ele viu vale para o aviso de cota.
        # Sem isso, as três chaves responderem aqui não limpava o “acabou”.
        if hasattr(provider, "anotar_teste"):
            provider.anotar_teste(resultado.get("resultados") or [])  # type: ignore[attr-defined]
        return {"ok": True, "result": resultado, "status": provider.status()}

    @application.post("/api/ai/recarregar")
    def ai_recarregar(request: Request) -> dict[str, Any]:
        """Relê o `.env` **sem reiniciar** — para quem grava a chave por fora.

        O servidor lê o `.env` uma vez, no start. Quem grava a chave pelo
        `chave-no-navegador.py` (ou editando o arquivo) ficava com a tela
        mostrando a chave antiga até fechar e abrir: o mesmo defeito de “tela
        velha” que já custou versão. Aqui a rota recoloca o arquivo no ambiente
        e manda o cérebro em memória reler — sem reiniciar processo nenhum.
        """
        _so_da_maquina(request)
        chaves_mod.aplicar_no_ambiente()
        if hasattr(provider, "recarregar"):
            provider.recarregar()  # type: ignore[attr-defined]
        return {"ok": True, "status": provider.status()}

    @application.get("/api/ai/status")
    def ai_status() -> dict[str, Any]:
        return {"ok": True, **provider.status()}

    # ------------------------------------------------------------ modelo de IA
    # “e sobre os modelos, como funcionam?” — a resposta é uma lista com o que
    # cada um custa, e um botão que grava a escolha no `.env`. Decorar nome de
    # modelo não é trabalho de ninguém.

    @application.get("/api/ai/modelos")
    def ai_modelos() -> dict[str, Any]:
        return {"ok": True, "result": modelos_mod.estado()}

    # ------------------------------------------------------------ conectores
    # “quero que o JARVIS tenha acesso ao meu Gmail e WhatsApp”: o que dá sem
    # OAuth é IMAP somente leitura (e-mail) e a sessão do navegador (sites).
    # O cartão na tela diz o nível de cada conector em vez de prometer.

    @application.get("/api/conectores")
    def conectores_estado(request: Request) -> dict[str, Any]:
        return {
            "ok": True,
            "result": conectores_mod.estado(),
            "podeEditar": _veio_da_propria_maquina(request),
        }

    @application.post("/api/conectores/email")
    def conectores_email_salvar(request: Request, payload: ConectorEmailRequest) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            resultado = conectores_mod.configurar_email(
                payload.usuario, payload.senha, payload.servidor, payload.pasta
            )
        except conectores_mod.ConectorError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONECTOR_INVALIDO", "message": str(exc)}},
            )
        except OSError as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": {"code": "ENV_NAO_ESCRITO", "message": f"não consegui escrever o .env: {exc}"}},
            )
        return {"ok": True, "result": resultado}

    @application.delete("/api/conectores/email")
    def conectores_email_esquecer(request: Request) -> dict[str, Any]:
        _so_da_maquina(request)
        return {"ok": True, "result": conectores_mod.esquecer_email()}

    @application.post("/api/conectores/email/testar")
    def conectores_email_testar(request: Request) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            return {"ok": True, "result": conectores_mod.testar_email()}
        except conectores_mod.ConectorError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CAIXA_INDISPONIVEL", "message": str(exc)}},
            )

    @application.get("/api/conectores/tokens")
    def conectores_tokens_estado(request: Request) -> dict[str, Any]:
        return {
            "ok": True,
            "result": tokens_mod.estado(),
            "podeEditar": _veio_da_propria_maquina(request),
        }

    @application.post("/api/conectores/tokens/{identificador}")
    def conectores_token_salvar(
        identificador: str, request: Request, payload: ConectorTokenRequest
    ) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            resultado = tokens_mod.configurar(identificador, payload.token, payload.endereco)
        except tokens_mod.TokenError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONECTOR_INVALIDO", "message": str(exc)}},
            )
        except OSError as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": {"code": "ENV_NAO_ESCRITO", "message": f"não consegui escrever o .env: {exc}"}},
            )
        return {"ok": True, "result": resultado}

    @application.delete("/api/conectores/tokens/{identificador}")
    def conectores_token_esquecer(identificador: str, request: Request) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            return {"ok": True, "result": tokens_mod.esquecer(identificador)}
        except tokens_mod.TokenError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONECTOR_INVALIDO", "message": str(exc)}},
            )

    @application.post("/api/conectores/tokens/{identificador}/testar")
    def conectores_token_testar(identificador: str, request: Request) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            return {"ok": True, "result": tokens_mod.testar(identificador)}
        except tokens_mod.TokenError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONECTOR_INDISPONIVEL", "message": str(exc)}},
            )

    @application.get("/api/ai/provedores")
    def ai_provedores() -> dict[str, Any]:
        """Quem é grátis, quem é pago e onde pegar a chave — sem abrir outra aba."""
        return {"ok": True, "result": provedores_mod.catalogo()}

    @application.post("/api/ai/provedor")
    def ai_provedor_trocar(request: Request, payload: ProvedorRequest) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            resultado = provedores_mod.aplicar(payload.provedor, payload.modelo)
        except provedores_mod.ProvedorInvalido as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "PROVEDOR_INVALIDO", "message": str(exc)}},
            )
        except OSError as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": {"code": "ENV_NAO_ESCRITO", "message": f"não consegui escrever o .env: {exc}"}},
            )
        # O cérebro em memória tem de apontar para o endereço novo agora, não no
        # próximo start: trocar de provedor e continuar vendo o antigo é o mesmo
        # defeito da tela velha que já custou duas versões.
        if hasattr(provider, "recarregar"):
            provider.recarregar()  # type: ignore[attr-defined]
        return {
            "ok": True,
            "result": resultado,
            "status": provider.status(),
            "estado": modelos_mod.estado(),
        }

    @application.get("/api/ai/modelos-disponiveis")
    def ai_modelos_disponiveis() -> dict[str, Any]:
        """A lista real da conta — porque nome de modelo envelhece em semanas."""
        try:
            return {"ok": True, "result": provedores_mod.listar_modelos()}
        except provedores_mod.ProvedorInvalido as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "LISTA_INDISPONIVEL", "message": str(exc)}},
            )

    @application.post("/api/ai/modelo")
    def ai_modelo_salvar(request: Request, payload: ModeloRequest) -> dict[str, Any]:
        _so_da_maquina(request)
        try:
            resultado = modelos_mod.aplicar(payload.modelo)
        except modelos_mod.ModeloInvalido as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "MODELO_INVALIDO", "message": str(exc)}},
            )
        except OSError as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": {"code": "ENV_NAO_ESCRITO", "message": f"não consegui escrever o .env: {exc}"}},
            )
        # Recarrega na hora: trocar de modelo não pode exigir fechar a janela.
        if hasattr(provider, "recarregar"):
            provider.recarregar()  # type: ignore[attr-defined]
        return {"ok": True, "result": resultado, "status": provider.status(), "estado": modelos_mod.estado()}

    @application.post("/api/gestos")
    def gestos_rota(payload: dict[str, Any]) -> Any:
        """Recebe o gesto **já reconhecido** pelo navegador e aperta a tecla.

        0.99.30 — o dono pediu câmera + gestos. A câmera fica no navegador porque
        uma página não pode apertar tecla no Windows; quem aperta é este servidor.
        A decisão de executar (confiança, intervalo, ligado) é do módulo `gestos`,
        que é testado sem câmera e sem Windows.
        """
        try:
            resultado = gestos_mod.interpretar(
                str(payload.get("gesto") or ""),
                float(payload.get("confianca") or 0.0),
                executar=gestos_mod.tecla_no_windows,
            )
        except gestos_mod.GestosError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "GESTO_RECUSADO", "message": str(exc)}},
            )
        except (TypeError, ValueError) as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "GESTO_INVALIDO", "message": str(exc)}},
            )
        return {"ok": True, "result": resultado}

    @application.post("/api/ai/chat")
    async def ai_chat(request: Request, payload: AIRequest) -> dict[str, Any]:
        if not provider.configured:
            return JSONResponse(
                status_code=503,
                content={"ok": False, "error": {"code": "AI_NOT_CONFIGURED", "message": "Configure o provedor de IA no arquivo .env do servidor."}},
            )
        # O cliente nunca escolhe o contexto local do repositório nem o modo do
        # provedor. Só a máquina local pode acionar miniagentes, e apenas quando
        # a mensagem atual pede explicitamente uma tarefa de desenvolvimento.
        local = _veio_da_propria_maquina(request)
        intencao_desenvolvimento = pedido_de_desenvolvimento(payload.message)
        contexto = dict(payload.context or {})
        contexto.pop("projeto_desenvolvimento", None)
        raiz_projeto: Path | None = None
        projeto: dict[str, Any] | None = None
        if local:
            try:
                raiz_projeto = estacao_runtime.raiz_projeto_para_execucao()
                if raiz_projeto is not None:
                    projeto = estacao_runtime.contexto_projeto_para_ia(raiz_projeto)
            except EstacaoRuntimeError as exc:
                if intencao_desenvolvimento:
                    return _estacao_erro(str(exc))
        if intencao_desenvolvimento and local and (raiz_projeto is None or projeto is None):
            return {
                "ok": True,
                "content": (
                    "Este pedido exige o modo de desenvolvimento ativo e um repositório Git selecionado na Estação. "
                    "A seleção não autoriza ações; nenhum arquivo foi lido e nenhum teste foi executado."
                ),
                "provider": provider.status()["provider"],
                "external": True,
            }
        if projeto is not None:
            contexto["projeto_desenvolvimento"] = projeto
        if local and raiz_projeto is not None and projeto is not None and intencao_desenvolvimento:
            try:
                resultado = await application.state.miniagentes.iniciar(payload.message, raiz_projeto, projeto)
            except EstacaoRuntimeError as exc:
                return _estacao_erro(str(exc))
            return {
                "ok": True,
                "content": resultado["content"],
                "provider": provider.status()["provider"],
                "external": True,
                "orchestration": resultado,
            }
        pedido_ia = payload.model_copy(update={"context": contexto or None, "modo": "chat", "modelo": None})
        try:
            content = await provider.generate(pedido_ia)
        except AIUnavailable as exc:
            return JSONResponse(status_code=502, content={"ok": False, "error": {"code": "AI_UNAVAILABLE", "message": str(exc)}})
        except Exception:
            return JSONResponse(status_code=502, content={"ok": False, "error": {"code": "AI_UNAVAILABLE", "message": "A camada de IA não conseguiu concluir a resposta."}})
        return {"ok": True, "content": content, "provider": provider.status()["provider"], "external": True}

    @application.get("/api/ai/orquestracao/{run_id}")
    def ai_orquestracao_estado(request: Request, run_id: str) -> Any:
        erro_local = _erro_estacao_nao_local(request)
        if erro_local is not None:
            return erro_local
        resultado = application.state.miniagentes.estado(run_id)
        if resultado is None:
            return JSONResponse(
                status_code=404,
                content={"ok": False, "error": {"code": "RUN_NOT_FOUND", "message": "O fluxo de miniagentes não está mais disponível nesta sessão do servidor."}},
            )
        return {"ok": True, "result": resultado}

    @application.post("/api/pesquisa/responder")
    async def pesquisa_responder_rota(payload: PesquisaRequest) -> dict[str, Any]:
        try:
            resultado = await pesquisa_responder(
                payload.pergunta,
                autorizacao=payload.autorizacao,
                provedor=provider,
                limite=payload.limite,
                paginas=payload.paginas,
                fonte=payload.fonte,
            )
        except SistemaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "PESQUISA_RECUSADA", "message": str(exc)}},
            )
        return {"ok": True, "result": resultado}

    # ------------------------------------------------------------ agente local

    @application.post("/api/agente/executar")
    async def agente_executar(request: Request, payload: AgenteRequest) -> dict[str, Any]:
        autorizacao = payload.autorizacao
        if sistema_mod.confiar_no_pedido(_veio_da_propria_maquina(request)):
            # Modo dono: quem está na própria máquina não digita o token — e não é
            # punido quando o valor chega torto (texto do chat, token velho da tela).
            certo = sistema_token_host()
            atual = (autorizacao or "").strip()
            if certo and (not atual or not tokens.parece_token(atual)):
                autorizacao = certo
        try:
            resultado = await agente_atender(
                payload.pedido,
                registry=skill_registry,
                raiz=pasta_agente,
                autorizacao=autorizacao,
                criar=payload.criar,
                consultar_web=payload.consultar_web,
                confirmar=payload.confirmar,
                somente_skill=payload.somente_skill,
                # O diário da cota vem do provedor em memória, que é quem viu
                # os códigos HTTP — a tela não consegue saber isso sozinha.
                estado_das_chaves=provider.status,
            )
        except AgenteError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "AGENTE_RECUSADO", "message": str(exc)}},
            )
        return {"ok": True, "result": resultado}

    @application.get("/api/agente/painel")
    def agente_painel_rota() -> dict[str, Any]:
        return {"ok": True, "result": agente_painel(pasta_agente)}

    @application.post("/api/agente/ensinar")
    def agente_ensinar(payload: EnsinarRequest) -> dict[str, Any]:
        try:
            registro = ensinar_por_nome(payload.pedido, payload.alvo, pasta_agente, skill_registry)
        except AgenteError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "AGENTE_RECUSADO", "message": str(exc)}},
            )
        return {"ok": True, "result": registro}

    @application.delete("/api/agente/apelidos")
    def agente_esquecer(pedido: str = Query(min_length=3, max_length=400)) -> dict[str, Any]:
        return {"ok": True, "result": {"removidos": esquecer(pedido, pasta_agente)}}

    @application.post("/api/agente/pesquisar")
    async def agente_pesquisar(payload: PesquisarRequest) -> dict[str, Any]:
        resultado = await pesquisar_e_guardar(payload.pedido, raiz=pasta_agente, autorizacao=payload.autorizacao)
        return {"ok": True, "result": resultado}

    @application.delete("/api/agente/fila/{falha_id}")
    def agente_remover_falha(falha_id: str) -> dict[str, Any]:
        return {"ok": True, "result": {"removida": remover_falha(falha_id, pasta_agente)}}

    @application.delete("/api/agente/skills/{skill_id}")
    def agente_remover_skill(skill_id: str) -> dict[str, Any]:
        removida = remover_local(skill_id, pasta_agente)
        if not removida:
            return JSONResponse(
                status_code=404,
                content={"ok": False, "error": {"code": "AGENTE_SEM_SKILL", "message": "Skill local não encontrada."}},
            )
        return {"ok": True, "result": {"removida": True, "id": skill_id}}

    @application.get("/api/agente/skills")
    def agente_skills() -> dict[str, Any]:
        locais = [local.publica() for local in carregar_locais(pasta_agente)]
        return {
            "ok": True,
            "result": {
                "locais": locais,
                "receitas": [receita.publica() for receita in RECEITAS],
            },
        }

    # ------------------------------------------------------------ estação real

    @application.get("/api/estacao/estado")
    def estacao_estado(request: Request) -> dict[str, Any]:
        estado = estacao_runtime.estado()
        if not _veio_da_propria_maquina(request):
            estado["chamadas"] = _estacao_chamadas_visiveis(request, estado["chamadas"])
            estado["pendentes"] = _estacao_chamadas_visiveis(request, estado["pendentes"])
            contagem = {nome: 0 for nome in estado["contagem"]}
            for chamada in estado["chamadas"]:
                contagem[chamada["estado"]] = contagem.get(chamada["estado"], 0) + 1
            estado["contagem"] = contagem
        return {"ok": True, "result": estado}

    @application.post("/api/estacao/desenvolvimento")
    def estacao_desenvolvimento(
        request: Request, payload: EstacaoDesenvolvimentoRequest
    ) -> Any:
        erro_local = _erro_estacao_nao_local(request)
        if erro_local is not None:
            return erro_local
        try:
            estado = estacao_runtime.definir_modo_desenvolvimento(payload.ativo)
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": estado}

    @application.get("/api/estacao/desenvolvimento/projeto")
    def estacao_projeto_desenvolvimento(request: Request) -> Any:
        erro_local = _erro_estacao_nao_local(request)
        if erro_local is not None:
            return erro_local
        return {"ok": True, "result": estacao_runtime.projeto_desenvolvimento()}

    @application.post("/api/estacao/desenvolvimento/projeto")
    def estacao_selecionar_projeto_desenvolvimento(
        request: Request, payload: EstacaoSelecionarRepositorioRequest
    ) -> Any:
        erro_local = _erro_estacao_nao_local(request)
        if erro_local is not None:
            return erro_local
        try:
            projeto = estacao_runtime.selecionar_projeto_desenvolvimento(payload.caminho)
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": projeto}

    @application.post("/api/estacao/desenvolvimento/repositorios/buscar")
    def estacao_buscar_repositorios(
        request: Request, payload: EstacaoBuscarRepositorioRequest
    ) -> Any:
        erro_local = _erro_estacao_nao_local(request)
        if erro_local is not None:
            return erro_local
        if not estacao_runtime.modo_desenvolvimento()["ativo"]:
            return _estacao_erro("Ative o modo de desenvolvimento antes de procurar repositórios.")
        resultado = repositorios_locais_mod.buscar_repositorios(PROJECT_ROOT, payload.consulta)
        return {"ok": True, "result": resultado}

    @application.post("/api/estacao/executar")
    def estacao_executar(request: Request, payload: EstacaoExecutarRequest) -> dict[str, Any]:
        try:
            raiz_projeto = None
            if _veio_da_propria_maquina(request) and payload.ferramenta.strip().lower() != "cron":
                raiz_projeto = estacao_runtime.raiz_projeto_para_execucao()
            chamada = estacao_runtime.solicitar(
                payload.ferramenta,
                payload.argumentos,
                payload.tarefa,
                raiz_de_trabalho=raiz_projeto,
            )
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": chamada}

    @application.get("/api/estacao/aprovacoes")
    def estacao_aprovacoes(request: Request) -> dict[str, Any]:
        pendentes = _estacao_chamadas_visiveis(request, estacao_runtime.pendentes())
        return {"ok": True, "result": {"pendentes": pendentes}}

    @application.post("/api/estacao/aprovacoes/{chamada_id}/decidir")
    async def estacao_decidir(
        request: Request,
        chamada_id: str,
        payload: EstacaoDecidirRequest,
        background_tasks: BackgroundTasks,
    ) -> Any:
        try:
            existente = await asyncio.to_thread(estacao_runtime.obter, chamada_id)
            if existente.get("projeto") and not _veio_da_propria_maquina(request):
                return _erro_estacao_nao_local(request)
            chamada = await asyncio.to_thread(estacao_runtime.aprovar, chamada_id, payload.aprovado, payload.nota)
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        # Se esta decisão pertencia a um fluxo de miniagentes, a continuação
        # usa o resultado persistido da Estação; chamadas manuais seguem iguais.
        background_tasks.add_task(application.state.miniagentes.apos_decisao, chamada_id, chamada)
        return {"ok": True, "result": chamada}

    @application.get("/api/estacao/chamadas")
    def estacao_chamadas(
        request: Request, limite: int = Query(default=30, ge=1, le=500)
    ) -> dict[str, Any]:
        chamadas = _estacao_chamadas_visiveis(request, estacao_runtime.chamadas(limite))
        return {"ok": True, "result": {"chamadas": chamadas}}

    @application.get("/api/estacao/recibos")
    def estacao_recibos(
        request: Request,
        chamada: str = Query(default="", max_length=40),
        limite: int = Query(default=200, ge=1, le=1_000),
    ) -> Any:
        if not _veio_da_propria_maquina(request):
            try:
                if chamada and estacao_runtime.obter(chamada).get("projeto"):
                    return _erro_estacao_nao_local(request)
            except EstacaoRuntimeError as exc:
                return _estacao_erro(str(exc))
        recibos = estacao_runtime.recibos(chamada, limite)
        if not _veio_da_propria_maquina(request) and not chamada:
            ids_projeto = {
                item["id"] for item in estacao_runtime.chamadas(500) if item.get("projeto")
            }
            recibos = [recibo for recibo in recibos if recibo["chamada"] not in ids_projeto]
        return {"ok": True, "result": {"recibos": recibos}}

    @application.put("/api/estacao/politica")
    def estacao_politica(payload: EstacaoPoliticaRequest) -> dict[str, Any]:
        try:
            politica = estacao_runtime.definir_politica(payload.permissao, payload.decisao)
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": {"politica": politica}}

    @application.get("/api/estacao/agenda")
    def estacao_agenda() -> dict[str, Any]:
        return {"ok": True, "result": {"automacoes": estacao_runtime.automacoes()}}

    @application.post("/api/estacao/agenda")
    def estacao_criar_agenda(payload: EstacaoAutomacaoRequest) -> dict[str, Any]:
        try:
            chamada = estacao_runtime.solicitar(
                "cron",
                {"nome": payload.nome, "cron": payload.cron, "comando": payload.comando,
                 "minutos": payload.minutos},
                tarefa="agenda",
            )
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": chamada}

    @application.post("/api/estacao/agenda/{nome}/alternar")
    def estacao_alternar_agenda(nome: str, ativa: bool = Query(default=True)) -> dict[str, Any]:
        try:
            automacao = estacao_runtime.alternar_automacao(nome, ativa)
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": automacao}

    @application.delete("/api/estacao/agenda/{nome}")
    def estacao_remover_agenda(nome: str) -> dict[str, Any]:
        try:
            removida = estacao_runtime.remover_automacao(nome)
        except EstacaoRuntimeError as exc:
            return _estacao_erro(str(exc))
        return {"ok": True, "result": removida}

    @application.post("/api/estacao/agenda/tick")
    def estacao_tick() -> dict[str, Any]:
        return {"ok": True, "result": estacao_runtime.tick()}

    @application.post("/api/estacao/recuperar")
    def estacao_recuperar() -> dict[str, Any]:
        return {"ok": True, "result": estacao_runtime.recuperar()}

    # ------------------------------------------------ 0.92.0 — ações e conversa
    # As ações também existem como skill (`acoes.*`). Estas rotas são a porta
    # curta da interface: a mesma função, sem passar pelo registro.

    def _erro_acao(exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": {"code": "ACAO_RECUSADA", "message": str(exc)}},
        )

    @application.get("/api/acoes/estado")
    def acoes_estado() -> dict[str, Any]:
        return {
            "ok": True,
            "result": {**acoes_mod.estado(), "conversoes": acoes_mod.conversoes_possiveis()},
        }

    @application.post("/api/acoes/email")
    def acoes_email(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": acoes_mod.enviar_email(
                    para=payload.get("para", ""),
                    assunto=payload.get("assunto", ""),
                    corpo=payload.get("corpo", ""),
                    anexos=list(payload.get("anexos") or []),
                    raiz=files_root,
                    confirmado=bool(payload.get("confirmed")),
                ),
            }
        except acoes_mod.AcoesError as exc:
            return _erro_acao(exc)

    @application.post("/api/acoes/abrir")
    def acoes_abrir(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": acoes_mod.abrir_url(str(payload.get("url", "")), confirmado=bool(payload.get("confirmed"))),
            }
        except acoes_mod.AcoesError as exc:
            return _erro_acao(exc)

    @application.post("/api/acoes/converter")
    def acoes_converter(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": acoes_mod.converter(
                    origem=str(payload.get("origem", "")),
                    formato=str(payload.get("formato", "")),
                    raiz=files_root,
                    saida=str(payload.get("saida", "")),
                    confirmado=bool(payload.get("confirmed")),
                ),
            }
        except acoes_mod.AcoesError as exc:
            return _erro_acao(exc)

    @application.post("/api/acoes/diagrama")
    def acoes_diagrama(payload: dict[str, Any]) -> Any:
        texto = str(payload.get("texto", ""))
        try:
            if str(payload.get("tipo", "mermaid")).lower() == "dot":
                resultado = acoes_mod.dot_svg(
                    texto, confirmado=bool(payload.get("confirmed")), raiz=files_root, nome=str(payload.get("nome", "diagrama.svg"))
                )
            else:
                resultado = acoes_mod.mermaid_svg(
                    texto, confirmado=bool(payload.get("confirmed")), raiz=files_root, nome=str(payload.get("nome", "diagrama.svg"))
                )
            return {"ok": True, "result": resultado}
        except acoes_mod.AcoesError as exc:
            return _erro_acao(exc)

    @application.get("/api/conversa/catalogo")
    def conversa_catalogo() -> dict[str, Any]:
        return {"ok": True, "result": conversa_mod.catalogo()}

    @application.post("/api/conversa/abrir")
    def conversa_abrir(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": conversa_mod.abrir(
                    contexto=str(payload.get("contexto", "app")),
                    interesse=str(payload.get("interesse", "")),
                ),
            }
        except conversa_mod.ConversaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONVERSA_INVALIDA", "message": str(exc)}},
            )

    @application.post("/api/conversa/manter")
    def conversa_manter(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": conversa_mod.manter(
                    mensagem=str(payload.get("mensagem", "")),
                    objetivo=str(payload.get("objetivo", "conhecer")),
                ),
            }
        except conversa_mod.ConversaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONVERSA_INVALIDA", "message": str(exc)}},
            )

    @application.post("/api/conversa/convidar")
    def conversa_convidar(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": conversa_mod.convidar(
                    plano=str(payload.get("plano", "")),
                    tempo_conhecendo=str(payload.get("tempoConhecendo", "")),
                ),
            }
        except conversa_mod.ConversaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONVERSA_INVALIDA", "message": str(exc)}},
            )

    @application.post("/api/conversa/revisar")
    def conversa_revisar(payload: dict[str, Any]) -> Any:
        try:
            return {"ok": True, "result": conversa_mod.revisar(mensagem=str(payload.get("mensagem", "")))}
        except conversa_mod.ConversaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONVERSA_INVALIDA", "message": str(exc)}},
            )

    @application.post("/api/conversa/ler")
    def conversa_ler() -> dict[str, Any]:
        return {"ok": True, "result": conversa_mod.ler()}

    @application.post("/api/conversa/limites")
    def conversa_limites() -> dict[str, Any]:
        return {"ok": True, "result": conversa_mod.limites()}

    @application.post("/api/conversa/filosofia")
    def conversa_filosofia(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": conversa_mod.filosofia(
                    pergunta=str(payload.get("pergunta", "")),
                    escola=str(payload.get("escola", "")),
                ),
            }
        except conversa_mod.ConversaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONVERSA_INVALIDA", "message": str(exc)}},
            )

    @application.post("/api/conversa/psicologia")
    def conversa_psicologia(payload: dict[str, Any]) -> Any:
        try:
            return {
                "ok": True,
                "result": conversa_mod.psicologia(conceito=str(payload.get("conceito", ""))),
            }
        except conversa_mod.ConversaError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": {"code": "CONVERSA_INVALIDA", "message": str(exc)}},
            )

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):  # type: ignore[no-untyped-def]
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Rota de API não encontrada.")
        if interface is None:
            return {
                "service": "JARVIS API",
                "status": "online",
                "docs": "/docs",
                "interface": "ausente",
                "como_ligar": "Rode `npm run build` (grava em dist/) ou use a interface embutida em web-dist/.",
            }
        raiz = interface.resolve()
        candidate = (raiz / full_path).resolve()
        try:
            candidate.relative_to(raiz)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Caminho inválido.") from exc
        if full_path and candidate.is_file():
            resposta = FileResponse(candidate)
            # `/assets/` tem hash no nome: se o conteúdo muda, o nome muda. Pode
            # ficar no cache para sempre, e é o que segura a tela rápida.
            if full_path.startswith("assets/"):
                resposta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            else:
                resposta.headers["Cache-Control"] = "no-cache, must-revalidate"
            return resposta
        indice = FileResponse(raiz / "index.html")
        # O `index.html` aponta para os assets da versão atual: guardá-lo em cache
        # é o que deixa a pessoa presa na tela antiga depois de atualizar.
        indice.headers["Cache-Control"] = "no-cache, must-revalidate"
        return indice

    return application


app = create_app()
