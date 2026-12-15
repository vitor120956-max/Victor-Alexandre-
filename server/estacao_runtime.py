"""Executor real da Estação: gate de permissão, fila de aprovação, recibos e recuperação.

Diferente das skills de `server/estacao.py` — que só leem texto e devolvem plano —
este módulo **executa**: roda `bash -lc` no diretório de trabalho da Estação, lê e
grava arquivos dentro dele, e mantém tudo em SQLite com recibo por chamada.

As garantias são as do upstream:

* **Permissão declarada** decide cada chamada (`allow`, `ask`, `deny`) antes de ela rodar.
* **`ask` para a rodada**: a chamada fica pendente com os argumentos completos, a
  decisão é registrada uma vez e libera aquela chamada uma única vez.
* **No máximo uma vez**: a chamada reivindica a linha com `UPDATE ... WHERE estado='pendente'`,
  então duas aprovações concorrentes não executam duas vezes.
* **Queda**: linha que ficou em `executando` é marcada `interrompido` na recuperação,
  com o aviso de que pode ter surtido efeito.
* **Recibo**: `intent`, `ok`/`erro`, `recusado`, `negado` e `interrompido`, com hora.

No modo de desenvolvimento, somente chamadas manuais podem usar o repositório selecionado;
a raiz fica gravada na chamada para que uma aprovação posterior não troque de alvo. As
automações continuam na área padrão. O confinamento de arquivos é a raiz registrada; o shell
herda as permissões do servidor e não tem sandbox de sistema operacional — o upstream usa
uma VM para isso, que este repositório não tem.
"""
from __future__ import annotations

import json
import os
import re
import signal
import sqlite3
import subprocess
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .estacao import proxima_execucao
from .repositorios_locais import raiz_repositorio
from .workspace import safe_path

VERSAO = "0.75.0"
MAX_SAIDA = 20_000
MAX_ARQUIVO = 2_000_000
TIMEOUT_PADRAO = 60
TIMEOUT_MAX = 600
MAX_CHAMADAS = 500
DIRETORIOS_PESQUISA_IGNORADOS = frozenset(
    {".git", ".venv", "venv", "node_modules", "vendor", "build", "dist", "target", ".next", ".cache", "coverage"}
)
ARQUIVOS_PRIVADOS_IGNORADOS = frozenset({".netrc", ".npmrc", ".pypirc", "credentials", "secrets.json"})

INTERROMPIDA = (
    "Esta chamada foi interrompida antes de o resultado ser registrado. "
    "Pode ter surtido efeito e pode ainda estar rodando. "
    "Confira o estado atual antes de chamar de novo."
)


class EstacaoRuntimeError(ValueError):
    """Erro de entrada do executor; a API devolve 200 com `ok:false`."""


FERRAMENTAS: dict[str, dict[str, Any]] = {
    "exec": {
        "permissao": "computer.exec",
        "descricao": "Roda `bash -lc` no diretório da Estação, com timeout.",
        "argumentos": ("comando", "timeout_s", "diretorio"),
    },
    "read_file": {
        "permissao": "files.read",
        "descricao": "Lê um arquivo de texto dentro da Estação.",
        "argumentos": ("caminho", "limite_linhas"),
    },
    "write_file": {
        "permissao": "files.write",
        "descricao": "Grava um arquivo inteiro dentro da Estação.",
        "argumentos": ("caminho", "conteudo", "simular"),
    },
    "list_dir": {
        "permissao": "files.read",
        "descricao": "Lista um diretório da Estação.",
        "argumentos": ("caminho", "recursivo"),
    },
    "grep": {
        "permissao": "files.read",
        "descricao": "Procura expressão regular no conteúdo dos arquivos.",
        "argumentos": ("padrao", "caminho", "limite"),
    },
    "cron": {
        "permissao": "automations",
        "descricao": "Cria uma automação agendada que roda `exec`.",
        "argumentos": ("nome", "cron", "comando", "minutos"),
    },
}

PERMISSOES: dict[str, dict[str, Any]] = {
    "computer.exec": {"risco": "alto", "padrao": "ask", "rotulo": "Executar comandos"},
    "files.read": {"risco": "baixo", "padrao": "allow", "rotulo": "Ler arquivos"},
    "files.write": {"risco": "médio", "padrao": "ask", "rotulo": "Escrever arquivos"},
    "automations": {"risco": "alto", "padrao": "ask", "rotulo": "Criar automações"},
}

DECISOES = ("allow", "ask", "deny")
ESTADOS = ("pendente", "executando", "ok", "erro", "interrompido", "recusado", "negado")

SCHEMA = """
CREATE TABLE IF NOT EXISTS chamadas (
    id TEXT PRIMARY KEY,
    tarefa TEXT NOT NULL DEFAULT '',
    ferramenta TEXT NOT NULL,
    permissao TEXT NOT NULL,
    decisao TEXT NOT NULL,
    estado TEXT NOT NULL,
    argumentos TEXT NOT NULL,
    raiz TEXT NOT NULL DEFAULT '',
    projeto INTEGER NOT NULL DEFAULT 0,
    resultado TEXT NOT NULL DEFAULT '',
    duracao_ms INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chamadas_estado ON chamadas (estado, criado_em);
CREATE TABLE IF NOT EXISTS recibos (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    chamada TEXT NOT NULL,
    evento TEXT NOT NULL,
    em TEXT NOT NULL,
    detalhe TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS recibos_chamada ON recibos (chamada, seq);
CREATE TABLE IF NOT EXISTS politica (
    permissao TEXT PRIMARY KEY,
    decisao TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS automacoes (
    nome TEXT PRIMARY KEY,
    cron TEXT NOT NULL,
    comando TEXT NOT NULL,
    minutos INTEGER NOT NULL DEFAULT 10,
    ativa INTEGER NOT NULL DEFAULT 1,
    proxima TEXT NOT NULL,
    ultima TEXT NOT NULL DEFAULT '',
    falhas INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL,
    raiz TEXT NOT NULL DEFAULT '',
    projeto INTEGER NOT NULL DEFAULT 0
);
"""


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _truncar(texto: str) -> tuple[str, bool]:
    if len(texto) <= MAX_SAIDA:
        return texto, False
    return texto[:MAX_SAIDA] + "\n… corte em 20 000 caracteres.", True


class EstacaoRuntime:
    """Fila durável de chamadas com gate de permissão e execução real."""

    def __init__(
        self,
        root: Path,
        db_path: Path | None = None,
        project_root: Path | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(db_path) if db_path else self.root.parent / "estacao" / "estacao.db"
        self.project_root = Path(project_root).resolve() if project_root else None
        self._lock = threading.RLock()
        self._em_curso: set[str] = set()
        self._pronto = False
        # Opt-in e projeto escolhido valem só nesta sessão; nunca são restaurados do banco.
        self._modo_desenvolvimento = False
        self._projeto_desenvolvimento: Path | None = None
        self._projeto_desenvolvimento_automatico = False

    def modo_desenvolvimento(self) -> dict[str, Any]:
        """Estado do modo de desenvolvimento e do privilégio real do processo.

        O modo não eleva o processo: no Windows, operações administrativas só
        funcionam quando o próprio Windows já iniciou este processo sob UAC.
        """
        with self._lock:
            ativo = self._modo_desenvolvimento
        try:
            # Reutiliza a detecção já adotada pelo fluxo de manutenção do JARVIS.
            from .arrumar import elevado  # noqa: PLC0415

            elevacao = elevado()
        except Exception:  # noqa: BLE001 - estado desconhecido não deve derrubar a tela
            elevacao = None
        return {"ativo": ativo, "elevado": elevacao, "escopo": "sessao"}

    def definir_modo_desenvolvimento(self, ativo: bool) -> dict[str, Any]:
        if type(ativo) is not bool:
            raise EstacaoRuntimeError("`ativo` precisa ser verdadeiro ou falso.")
        projeto_atual = raiz_repositorio(self.project_root) if ativo else None
        with self._lock:
            self._modo_desenvolvimento = ativo
            self._projeto_desenvolvimento = projeto_atual
            self._projeto_desenvolvimento_automatico = projeto_atual is not None
        return self.modo_desenvolvimento()

    def projeto_desenvolvimento(self) -> dict[str, Any]:
        """Retorna o repositório ativo; a rota que o expõe é local-only."""
        with self._lock:
            projeto = self._projeto_desenvolvimento if self._modo_desenvolvimento else None
            automatico = bool(projeto and self._projeto_desenvolvimento_automatico)
        return {
            "caminho": str(projeto) if projeto else "",
            "automatico": automatico,
            "selecionado": projeto is not None,
        }

    def selecionar_projeto_desenvolvimento(self, caminho: str | Path) -> dict[str, Any]:
        with self._lock:
            if not self._modo_desenvolvimento:
                raise EstacaoRuntimeError("Ative o modo de desenvolvimento antes de escolher um projeto.")
        projeto = raiz_repositorio(caminho)
        if projeto is None:
            raise EstacaoRuntimeError("Não encontrei uma raiz Git válida nessa pasta.")
        with self._lock:
            if not self._modo_desenvolvimento:
                raise EstacaoRuntimeError("O modo de desenvolvimento foi desligado; nenhum projeto foi selecionado.")
            self._projeto_desenvolvimento = projeto
            self._projeto_desenvolvimento_automatico = False
        return self.projeto_desenvolvimento()

    def raiz_projeto_para_execucao(self) -> Path | None:
        """Raiz do projeto para uma chamada manual, se houver seleção ativa.

        A raiz é revalidada no momento do pedido: um repositório removido ou
        transformado em pasta comum não vira silenciosamente uma área de escrita.
        """
        with self._lock:
            projeto = self._projeto_desenvolvimento if self._modo_desenvolvimento else None
        if projeto is None:
            return None
        atual = raiz_repositorio(projeto)
        if atual != projeto or not projeto.is_dir():
            raise EstacaoRuntimeError("O repositório selecionado não está mais disponível como raiz Git.")
        return projeto

    def contexto_projeto_para_ia(self, raiz_esperada: Path | None = None) -> dict[str, Any] | None:
        """Metadados modestos do projeto; nunca lê nem envia conteúdo de arquivo.

        Quando uma chamada captura a raiz, o contexto precisa descrever essa
        mesma raiz; uma troca concorrente de seleção não pode misturar projetos.
        """
        with self._lock:
            projeto = self._projeto_desenvolvimento if self._modo_desenvolvimento else None
        if projeto is None or (raiz_esperada is not None and projeto != Path(raiz_esperada)):
            return None

        itens: list[str] = []
        limitado = False
        try:
            if projeto.is_dir():
                for item in sorted(projeto.iterdir(), key=lambda entrada: entrada.name.casefold()):
                    # Não transmitir nomes ocultos (por exemplo `.env`) nem
                    # seguir symlinks. O próprio nome do repositório basta para
                    # identificar o contexto sem revelar o caminho do usuário.
                    if (
                        item.name.startswith(".")
                        or item.name.casefold() in ARQUIVOS_PRIVADOS_IGNORADOS
                        or item.is_symlink()
                    ):
                        continue
                    nome = "".join(caractere for caractere in item.name if caractere.isprintable())[:80]
                    if not nome:
                        continue
                    if len(itens) >= 80:
                        limitado = True
                        break
                    itens.append(nome + ("/" if item.is_dir() else ""))
        except OSError:
            # A seleção continua válida como rótulo, mas não inventamos um inventário.
            itens = []

        nome_projeto = "".join(caractere for caractere in projeto.name if caractere.isprintable())[:120]
        return {
            "nome": nome_projeto,
            "itens_visiveis_na_raiz": itens,
            "inventario_limitado": limitado,
            "conteudo_de_arquivos_enviado": False,
        }

    # ------------------------------------------------------------- armazenamento

    def _preparar(self) -> None:
        """Cria diretório e esquema na primeira chamada — importar `create_app` não grava nada."""
        if self._pronto:
            return
        with self._lock:
            if self._pronto:
                return
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self.db_path) as conn:
                conn.executescript(SCHEMA)
                colunas = {linha[1] for linha in conn.execute("PRAGMA table_info(chamadas)")}
                if "raiz" not in colunas:
                    conn.execute("ALTER TABLE chamadas ADD COLUMN raiz TEXT NOT NULL DEFAULT ''")
                if "projeto" not in colunas:
                    conn.execute("ALTER TABLE chamadas ADD COLUMN projeto INTEGER NOT NULL DEFAULT 0")
                colunas_automacoes = {linha[1] for linha in conn.execute("PRAGMA table_info(automacoes)")}
                if "raiz" not in colunas_automacoes:
                    conn.execute("ALTER TABLE automacoes ADD COLUMN raiz TEXT NOT NULL DEFAULT ''")
                if "projeto" not in colunas_automacoes:
                    conn.execute("ALTER TABLE automacoes ADD COLUMN projeto INTEGER NOT NULL DEFAULT 0")
            self._pronto = True

    def _conn(self) -> sqlite3.Connection:
        self._preparar()
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def _recibo(self, chamada: str, evento: str, detalhe: str = "") -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO recibos (chamada, evento, em, detalhe) VALUES (?, ?, ?, ?)",
                (chamada, evento, _agora(), detalhe[:2_000]),
            )

    def _atualizar(self, chamada: str, **campos: Any) -> None:
        if not campos:
            return
        campos["atualizado_em"] = _agora()
        chaves = ", ".join(f"{chave} = ?" for chave in campos)
        valores = list(campos.values()) + [chamada]
        with self._conn() as conn:
            conn.execute(f"UPDATE chamadas SET {chaves} WHERE id = ?", valores)

    # ---------------------------------------------------------------- política

    def politica(self) -> dict[str, str]:
        valores = {nome: dados["padrao"] for nome, dados in PERMISSOES.items()}
        with self._conn() as conn:
            for linha in conn.execute("SELECT permissao, decisao FROM politica"):
                valores[linha["permissao"]] = linha["decisao"]
        return valores

    def definir_politica(self, permissao: str, decisao: str) -> dict[str, str]:
        if permissao not in PERMISSOES:
            raise EstacaoRuntimeError(
                "Permissão desconhecida. Use: " + ", ".join(sorted(PERMISSOES)) + "."
            )
        if decisao not in DECISOES:
            raise EstacaoRuntimeError("Decisão inválida: use allow, ask ou deny.")
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO politica (permissao, decisao) VALUES (?, ?) "
                "ON CONFLICT(permissao) DO UPDATE SET decisao = excluded.decisao",
                (permissao, decisao),
            )
        return self.politica()

    def decisao(self, permissao: str) -> str:
        return self.politica().get(permissao, "deny")

    # ------------------------------------------------------------------ chamada

    def _validar(self, ferramenta: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        if ferramenta not in FERRAMENTAS:
            raise EstacaoRuntimeError(
                f"Ferramenta desconhecida: `{ferramenta}`. Use " + ", ".join(sorted(FERRAMENTAS)) + "."
            )
        if not isinstance(argumentos, dict):
            raise EstacaoRuntimeError("Os argumentos precisam ser um objeto.")
        permitidos = set(FERRAMENTAS[ferramenta]["argumentos"])
        extras = {chave for chave in argumentos if chave not in permitidos}
        if extras:
            raise EstacaoRuntimeError(
                f"Argumento não aceito por `{ferramenta}`: {', '.join(sorted(extras))}."
            )
        for chave, valor in argumentos.items():
            if isinstance(valor, (dict, list)):
                raise EstacaoRuntimeError(f"O argumento `{chave}` precisa ser um valor simples.")
        return argumentos

    def solicitar(
        self,
        ferramenta: str,
        argumentos: dict[str, Any] | None = None,
        tarefa: str = "",
        *,
        raiz_de_trabalho: Path | None = None,
    ) -> dict[str, Any]:
        ferramenta = (ferramenta or "").strip().lower()
        dados = self._validar(ferramenta, dict(argumentos or {}))
        self._validar_argumentos(ferramenta, dados)
        raiz = self.root
        projeto = False
        if raiz_de_trabalho is not None:
            try:
                raiz = Path(raiz_de_trabalho).expanduser().resolve(strict=True)
            except (OSError, RuntimeError, ValueError) as exc:
                raise EstacaoRuntimeError("A raiz de trabalho do projeto não está disponível.") from exc
            selecionada = self.raiz_projeto_para_execucao()
            if selecionada is None or raiz != selecionada:
                raise EstacaoRuntimeError("A raiz de trabalho não corresponde ao projeto ativo nesta sessão.")
            projeto = True
        permissao = FERRAMENTAS[ferramenta]["permissao"]
        decisao = self.decisao(permissao)
        chamada_id = uuid.uuid4().hex[:12]
        agora = _agora()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO chamadas (id, tarefa, ferramenta, permissao, decisao, estado, argumentos, raiz, projeto,"
                " resultado, duracao_ms, criado_em, atualizado_em) "
                "VALUES (?, ?, ?, ?, ?, 'pendente', ?, ?, ?, '', 0, ?, ?)",
                (chamada_id, tarefa[:200], ferramenta, permissao, decisao,
                 json.dumps(dados, ensure_ascii=False), str(raiz), int(projeto), agora, agora),
            )
        alvo = self._alvo(ferramenta, dados)
        self._recibo(chamada_id, "intent", f"{ferramenta} {alvo}".strip())
        if decisao == "deny":
            self._atualizar(chamada_id, estado="negado", resultado=json.dumps({"motivo": "política deny"}))
            self._recibo(chamada_id, "negado", f"{permissao}=deny")
            return self.obter(chamada_id)
        if decisao == "allow":
            return self._executar(chamada_id)
        return self.obter(chamada_id)

    def _alvo(self, ferramenta: str, argumentos: dict[str, Any]) -> str:
        if ferramenta == "exec":
            return str(argumentos.get("comando", ""))[:120]
        if ferramenta == "cron":
            return str(argumentos.get("nome", ""))
        return str(argumentos.get("caminho", "") or argumentos.get("padrao", ""))[:120]

    def _validar_argumentos(self, ferramenta: str, argumentos: dict[str, Any]) -> None:
        if ferramenta == "exec":
            comando = str(argumentos.get("comando", "")).strip()
            if not comando:
                raise EstacaoRuntimeError("`exec` precisa de `comando`.")
            if len(comando) > 8_000:
                raise EstacaoRuntimeError("O comando passa de 8 000 caracteres.")
            timeout = argumentos.get("timeout_s", TIMEOUT_PADRAO)
            try:
                timeout = int(timeout)
            except (TypeError, ValueError) as exc:
                raise EstacaoRuntimeError("`timeout_s` precisa ser inteiro.") from exc
            if not 1 <= timeout <= TIMEOUT_MAX:
                raise EstacaoRuntimeError(f"`timeout_s` fica entre 1 e {TIMEOUT_MAX}.")
            argumentos["timeout_s"] = timeout
        elif ferramenta == "read_file":
            if not str(argumentos.get("caminho", "")).strip():
                raise EstacaoRuntimeError("`read_file` precisa de `caminho`.")
        elif ferramenta == "write_file":
            if not str(argumentos.get("caminho", "")).strip():
                raise EstacaoRuntimeError("`write_file` precisa de `caminho`.")
            conteudo = argumentos.get("conteudo", "")
            if not isinstance(conteudo, str):
                raise EstacaoRuntimeError("`conteudo` precisa ser texto.")
            if len(conteudo) > MAX_ARQUIVO:
                raise EstacaoRuntimeError("O conteúdo passa de 2 MB.")
        elif ferramenta == "grep":
            if not str(argumentos.get("padrao", "")).strip():
                raise EstacaoRuntimeError("`grep` precisa de `padrao`.")
            try:
                re.compile(str(argumentos["padrao"]))
            except re.error as exc:
                raise EstacaoRuntimeError(f"Expressão regular inválida: {exc}.") from exc
        elif ferramenta == "cron":
            for campo in ("nome", "cron", "comando"):
                if not str(argumentos.get(campo, "")).strip():
                    raise EstacaoRuntimeError(f"`cron` precisa de `{campo}`.")
            try:
                proxima_execucao(str(argumentos["cron"]), datetime.now(timezone.utc))
            except ValueError as exc:
                raise EstacaoRuntimeError(f"Cron inválido: {exc}") from exc

    def _executar(self, chamada_id: str) -> dict[str, Any]:
        with self._lock:
            if chamada_id in self._em_curso:
                return self.obter(chamada_id)
            with self._conn() as conn:
                cursor = conn.execute(
                    "UPDATE chamadas SET estado = 'executando', atualizado_em = ? "
                    "WHERE id = ? AND estado = 'pendente'",
                    (_agora(), chamada_id),
                )
                reivindicou = cursor.rowcount == 1
            if not reivindicou:
                return self.obter(chamada_id)
            self._em_curso.add(chamada_id)
        linha = self._linha(chamada_id)
        argumentos = json.loads(linha["argumentos"])
        raiz = Path(linha["raiz"] or self.root).resolve()
        projeto = bool(linha["projeto"])
        inicio = time.monotonic()
        try:
            if projeto and (not raiz.is_dir() or raiz_repositorio(raiz) != raiz):
                raise EstacaoRuntimeError("O repositório desta chamada não está mais disponível como raiz Git.")
            resultado, estado = self._rodar(linha["ferramenta"], argumentos, raiz, projeto)
        except EstacaoRuntimeError as erro:
            resultado, estado = {"erro": str(erro)}, "erro"
        except OSError as erro:
            resultado, estado = {"erro": f"Falha ao executar: {erro}"}, "erro"
        except Exception as erro:  # noqa: BLE001 - a chamada nunca deixa a linha pendurada
            resultado, estado = {"erro": f"Falha inesperada: {erro}"}, "erro"
        finally:
            duracao = int((time.monotonic() - inicio) * 1000)
            with self._lock:
                self._em_curso.discard(chamada_id)
        self._atualizar(
            chamada_id,
            estado=estado,
            resultado=json.dumps(resultado, ensure_ascii=False),
            duracao_ms=duracao,
        )
        self._recibo(chamada_id, estado, f"{duracao} ms")
        return self.obter(chamada_id)

    # --------------------------------------------------------------- ferramentas

    def _ambiente(self, raiz: Path | None = None) -> dict[str, str]:
        return {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": str(raiz or self.root),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "TERM": "dumb",
        }

    def _rodar(
        self, ferramenta: str, argumentos: dict[str, Any], raiz: Path, projeto: bool
    ) -> tuple[dict[str, Any], str]:
        if ferramenta == "exec":
            return self._exec(argumentos, raiz, projeto)
        if ferramenta == "read_file":
            return self._ler(argumentos, raiz, projeto)
        if ferramenta == "write_file":
            return self._escrever(argumentos, raiz, projeto)
        if ferramenta == "list_dir":
            return self._listar(argumentos, raiz, projeto)
        if ferramenta == "grep":
            return self._grep(argumentos, raiz, projeto)
        if ferramenta == "cron":
            return self._cron(argumentos, raiz, projeto)
        raise EstacaoRuntimeError(f"Ferramenta sem executor: {ferramenta}.")

    def _caminho(self, relativo: str, raiz: Path | None = None, projeto: bool = False) -> Path:
        base = Path(raiz or self.root).resolve()
        if not projeto:
            try:
                return safe_path(base, relativo, allow_root=relativo.strip() in {"", "."})
            except ValueError as exc:
                raise EstacaoRuntimeError(str(exc)) from exc

        valor = str(relativo or "").strip().replace("\\", "/")
        if valor in {"", "."}:
            return base
        partes = valor.split("/")
        if (
            "\x00" in valor
            or valor.startswith("/")
            or re.match(r"^[A-Za-z]:", valor)
            or any(parte in {"", ".", ".."} for parte in partes)
        ):
            raise EstacaoRuntimeError("Caminho inválido: use um caminho relativo dentro do repositório.")
        if any(parte.casefold() == ".git" for parte in partes):
            raise EstacaoRuntimeError("A pasta interna `.git` não é acessível pelas ferramentas da Estação.")
        candidato = base
        for parte in partes:
            candidato = candidato / parte
            try:
                if candidato.is_symlink():
                    raise EstacaoRuntimeError("Caminhos simbólicos não são acessíveis pelas ferramentas da Estação.")
            except OSError as exc:
                raise EstacaoRuntimeError("O caminho do projeto não pôde ser verificado.") from exc
        try:
            caminho = candidato.resolve()
            caminho.relative_to(base)
        except (OSError, RuntimeError, ValueError) as exc:
            raise EstacaoRuntimeError("O caminho sai do repositório ou não pode ser resolvido.") from exc
        return caminho

    def _exec(self, argumentos: dict[str, Any], raiz: Path, projeto: bool) -> tuple[dict[str, Any], str]:
        comando = str(argumentos["comando"])
        timeout = int(argumentos.get("timeout_s", TIMEOUT_PADRAO))
        diretorio = str(argumentos.get("diretorio", "")).strip()
        cwd = self._caminho(diretorio, raiz, projeto) if diretorio else raiz
        if not cwd.is_dir():
            raise EstacaoRuntimeError("`diretorio` não é uma pasta da área de trabalho selecionada.")
        processo = subprocess.Popen(
            ["bash", "-lc", comando],
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self._ambiente(raiz),
            start_new_session=True,
        )
        estourou = False
        try:
            saida, erro = processo.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            estourou = True
            try:
                os.killpg(os.getpgid(processo.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                processo.kill()
            saida, erro = processo.communicate()
        texto = saida or ""
        if erro:
            texto += ("\n" if texto else "") + "[stderr]\n" + erro
        texto, truncado = _truncar(texto)
        resultado = {
            "codigo": processo.returncode,
            "saida": texto,
            "truncado": truncado,
            "timeout": estourou,
            "diretorio": str(cwd.relative_to(raiz)) or ".",
        }
        if estourou:
            resultado["erro"] = f"Tempo limite de {timeout}s excedido; o grupo de processos foi encerrado."
            return resultado, "erro"
        return resultado, "ok" if processo.returncode == 0 else "erro"

    def _ler(self, argumentos: dict[str, Any], raiz: Path, projeto: bool) -> tuple[dict[str, Any], str]:
        caminho = self._caminho(str(argumentos["caminho"]), raiz, projeto)
        if not caminho.is_file() or caminho.is_symlink():
            raise EstacaoRuntimeError("Arquivo não encontrado na área de trabalho selecionada.")
        if caminho.stat().st_size > MAX_ARQUIVO:
            raise EstacaoRuntimeError("O arquivo passa de 2 MB.")
        bruto = caminho.read_bytes()
        if b"\x00" in bruto[:4_000]:
            return {"caminho": str(caminho.relative_to(raiz)), "binario": True, "bytes": len(bruto)}, "ok"
        texto = bruto.decode("utf-8", errors="replace")
        limite = argumentos.get("limite_linhas")
        linhas = texto.splitlines()
        if isinstance(limite, int) and limite > 0:
            linhas = linhas[:limite]
        texto = "\n".join(linhas)
        cortado, truncado = _truncar(texto)
        return {
            "caminho": str(caminho.relative_to(raiz)),
            "bytes": len(bruto),
            "linhas": len(linhas),
            "texto": cortado,
            "truncado": truncado,
        }, "ok"

    def _escrever(self, argumentos: dict[str, Any], raiz: Path, projeto: bool) -> tuple[dict[str, Any], str]:
        caminho = self._caminho(str(argumentos["caminho"]), raiz, projeto)
        conteudo = str(argumentos.get("conteudo", ""))
        simular = bool(argumentos.get("simular", False))
        existia = caminho.exists()
        if existia and not caminho.is_file():
            raise EstacaoRuntimeError("O caminho existe e não é um arquivo.")
        if not simular:
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_text(conteudo, encoding="utf-8")
        return {
            "caminho": str(caminho.relative_to(raiz)),
            "bytes": len(conteudo.encode("utf-8")),
            "criado": not existia,
            "simulado": simular,
        }, "ok"

    def _listar(self, argumentos: dict[str, Any], raiz: Path, projeto: bool) -> tuple[dict[str, Any], str]:
        relativo = str(argumentos.get("caminho", "")).strip()
        base = self._caminho(relativo, raiz, projeto) if relativo else raiz
        if not base.is_dir():
            raise EstacaoRuntimeError("O caminho não é uma pasta da área de trabalho selecionada.")
        recursivo = bool(argumentos.get("recursivo", False))
        itens: list[dict[str, Any]] = []
        if not recursivo:
            candidatos = sorted(base.iterdir(), key=lambda item: item.name.casefold())
        else:
            candidatos = []
            pilha = [base]
            ignorados = DIRETORIOS_PESQUISA_IGNORADOS
            while pilha and len(candidatos) < 300:
                pasta = pilha.pop()
                try:
                    filhos = sorted(pasta.iterdir(), key=lambda item: item.name.casefold())
                except OSError:
                    continue
                subpastas: list[Path] = []
                for filho in filhos:
                    partes = filho.relative_to(raiz).parts
                    if filho.is_symlink() or any(parte.casefold() == ".git" for parte in partes):
                        continue
                    if not projeto and any(parte.startswith(".") for parte in partes):
                        continue
                    if any(parte.casefold() in ignorados - {".git"} for parte in partes):
                        continue
                    candidatos.append(filho)
                    if filho.is_dir():
                        subpastas.append(filho)
                    if len(candidatos) >= 300:
                        break
                pilha.extend(reversed(subpastas))
        for item in candidatos:
            if item.is_symlink():
                continue
            partes = item.relative_to(raiz).parts
            if any(parte.casefold() == ".git" for parte in partes):
                continue
            if not projeto and any(parte.startswith(".") for parte in partes):
                continue
            if len(itens) >= 300:
                break
            relativo_item = str(item.relative_to(raiz))
            itens.append({
                "caminho": relativo_item,
                "tipo": "pasta" if item.is_dir() else "arquivo",
                "bytes": item.stat().st_size if item.is_file() else 0,
            })
        return {"raiz": str(base.relative_to(raiz)) or ".", "itens": itens, "total": len(itens)}, "ok"

    def _grep(self, argumentos: dict[str, Any], raiz: Path, projeto: bool) -> tuple[dict[str, Any], str]:
        padrao = re.compile(str(argumentos["padrao"]))
        relativo = str(argumentos.get("caminho", "")).strip()
        base = self._caminho(relativo, raiz, projeto) if relativo else raiz
        limite = int(argumentos.get("limite", 50) or 50)
        limite = max(1, min(limite, 200))
        achados: list[dict[str, Any]] = []
        if base.is_file():
            arquivos = [base]
        else:
            arquivos = []
            for atual, diretorios, nomes in os.walk(base):
                pasta = Path(atual)
                diretorios[:] = sorted(
                    nome for nome in diretorios
                    if nome.casefold() not in DIRETORIOS_PESQUISA_IGNORADOS
                    and not (not projeto and nome.startswith("."))
                    and not (pasta / nome).is_symlink()
                )
                for nome in sorted(nomes, key=str.casefold):
                    if nome.startswith(".env") or nome.casefold() in ARQUIVOS_PRIVADOS_IGNORADOS:
                        continue
                    if not projeto and nome.startswith("."):
                        continue
                    arquivos.append(pasta / nome)
                    if len(arquivos) >= 10_000:
                        break
                if len(arquivos) >= 10_000:
                    break
        for arquivo in arquivos:
            if len(achados) >= limite:
                break
            if not arquivo.is_file() or arquivo.is_symlink():
                continue
            if arquivo.stat().st_size > MAX_ARQUIVO:
                continue
            try:
                conteudo = arquivo.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for numero, linha in enumerate(conteudo.splitlines(), start=1):
                if padrao.search(linha):
                    achados.append({
                        "caminho": str(arquivo.relative_to(raiz)),
                        "linha": numero,
                        "texto": linha.strip()[:200],
                    })
                    if len(achados) >= limite:
                        break
        return {"achados": achados, "total": len(achados), "limite": limite}, "ok"

    def _cron(self, argumentos: dict[str, Any], raiz: Path, projeto: bool) -> tuple[dict[str, Any], str]:
        automacao = self.criar_automacao(
            nome=str(argumentos["nome"]),
            cron=str(argumentos["cron"]),
            comando=str(argumentos["comando"]),
            minutos=int(argumentos.get("minutos", 10) or 10),
            raiz_de_trabalho=raiz if projeto else None,
        )
        return automacao, "ok"

    # ------------------------------------------------------------- aprovações

    def obter(self, chamada_id: str) -> dict[str, Any]:
        linha = self._linha(chamada_id)
        return self._publico(linha)

    def _linha(self, chamada_id: str) -> sqlite3.Row:
        with self._conn() as conn:
            linha = conn.execute("SELECT * FROM chamadas WHERE id = ?", (chamada_id,)).fetchone()
        if linha is None:
            raise EstacaoRuntimeError("Chamada não encontrada.")
        return linha

    def _publico(self, linha: sqlite3.Row) -> dict[str, Any]:
        resultado: Any = {}
        if linha["resultado"]:
            try:
                resultado = json.loads(linha["resultado"])
            except json.JSONDecodeError:
                resultado = {"texto": linha["resultado"]}
        return {
            "id": linha["id"],
            "tarefa": linha["tarefa"],
            "ferramenta": linha["ferramenta"],
            "permissao": linha["permissao"],
            "decisao": linha["decisao"],
            "estado": linha["estado"],
            "argumentos": json.loads(linha["argumentos"]),
            "raiz": linha["raiz"] or str(self.root),
            "projeto": bool(linha["projeto"]),
            "resultado": resultado,
            "duracao_ms": linha["duracao_ms"],
            "criado_em": linha["criado_em"],
            "atualizado_em": linha["atualizado_em"],
            "executou": linha["estado"] in {"ok", "erro"},
        }

    def aprovar(self, chamada_id: str, aprovado: bool, nota: str = "") -> dict[str, Any]:
        with self._lock:
            linha = self._linha(chamada_id)
            if linha["estado"] != "pendente":
                return {
                    **self._publico(linha),
                    "ignorada": True,
                    "motivo_ignorada": f"A chamada já está em `{linha['estado']}`; a decisão não é reaplicada.",
                }
            if aprovado:
                self._recibo(chamada_id, "aprovado", nota[:400])
                return self._executar(chamada_id)
            self._atualizar(
                chamada_id,
                estado="recusado",
                resultado=json.dumps({"motivo": "recusada", "nota": nota}, ensure_ascii=False),
            )
            self._recibo(chamada_id, "recusado", nota[:400])
            return self._publico(self._linha(chamada_id))

    def pendentes(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            linhas = conn.execute(
                "SELECT * FROM chamadas WHERE estado = 'pendente' ORDER BY criado_em DESC LIMIT 100"
            ).fetchall()
        return [self._publico(linha) for linha in linhas]

    def chamadas(self, limite: int = 30) -> list[dict[str, Any]]:
        limite = max(1, min(int(limite), MAX_CHAMADAS))
        with self._conn() as conn:
            linhas = conn.execute(
                "SELECT * FROM chamadas ORDER BY criado_em DESC LIMIT ?", (limite,)
            ).fetchall()
        return [self._publico(linha) for linha in linhas]

    def recibos(self, chamada: str = "", limite: int = 200) -> list[dict[str, Any]]:
        limite = max(1, min(int(limite), 1_000))
        with self._conn() as conn:
            if chamada:
                linhas = conn.execute(
                    "SELECT * FROM recibos WHERE chamada = ? ORDER BY seq DESC LIMIT ?",
                    (chamada, limite),
                ).fetchall()
            else:
                linhas = conn.execute(
                    "SELECT * FROM recibos ORDER BY seq DESC LIMIT ?", (limite,)
                ).fetchall()
        return [
            {"seq": linha["seq"], "chamada": linha["chamada"], "evento": linha["evento"],
             "em": linha["em"], "detalhe": linha["detalhe"]}
            for linha in linhas
        ]

    # ------------------------------------------------------------ automações

    def criar_automacao(
        self,
        nome: str,
        cron: str,
        comando: str,
        minutos: int = 10,
        *,
        raiz_de_trabalho: Path | None = None,
    ) -> dict[str, Any]:
        nome = nome.strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", nome.lower()):
            raise EstacaoRuntimeError("O nome aceita de 1 a 40 caracteres: letras minúsculas, números e hífen.")
        if not comando.strip():
            raise EstacaoRuntimeError("A automação precisa de `comando`.")
        minutos = max(1, min(int(minutos), 60))
        try:
            proxima = proxima_execucao(cron, datetime.now(timezone.utc))
        except ValueError as exc:
            raise EstacaoRuntimeError(f"Cron inválido: {exc}") from exc
        raiz = self.root
        projeto = False
        if raiz_de_trabalho is not None:
            try:
                raiz = Path(raiz_de_trabalho).expanduser().resolve(strict=True)
            except (OSError, RuntimeError, ValueError) as exc:
                raise EstacaoRuntimeError("A raiz da automação não está disponível.") from exc
            if not raiz.is_dir() or raiz_repositorio(raiz) != raiz:
                raise EstacaoRuntimeError("A automação só pode ser vinculada à raiz válida de um repositório Git.")
            projeto = True
        with self._conn() as conn:
            existente = conn.execute("SELECT nome FROM automacoes WHERE nome = ?", (nome.lower(),)).fetchone()
            if existente:
                raise EstacaoRuntimeError(f"Já existe uma automação chamada `{nome}`.")
            conn.execute(
                "INSERT INTO automacoes (nome, cron, comando, minutos, ativa, proxima, ultima, falhas, criado_em, raiz, projeto)"
                " VALUES (?, ?, ?, ?, 1, ?, '', 0, ?, ?, ?)",
                (nome.lower(), cron, comando, minutos, proxima.isoformat(timespec="seconds"), _agora(), str(raiz), int(projeto)),
            )
        return self.automacao(nome.lower())

    def automacao(self, nome: str) -> dict[str, Any]:
        with self._conn() as conn:
            linha = conn.execute("SELECT * FROM automacoes WHERE nome = ?", (nome,)).fetchone()
        if linha is None:
            raise EstacaoRuntimeError("Automação não encontrada.")
        return {
            "nome": linha["nome"],
            "cron": linha["cron"],
            "comando": linha["comando"],
            "minutos": linha["minutos"],
            "ativa": bool(linha["ativa"]),
            "proxima": linha["proxima"],
            "ultima": linha["ultima"],
            "falhas": linha["falhas"],
            "projeto": bool(linha["projeto"]),
            "criado_em": linha["criado_em"],
        }

    def automacoes(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            nomes = [linha["nome"] for linha in conn.execute("SELECT nome FROM automacoes ORDER BY nome")]
        return [self.automacao(nome) for nome in nomes]

    def remover_automacao(self, nome: str) -> dict[str, Any]:
        with self._conn() as conn:
            cursor = conn.execute("DELETE FROM automacoes WHERE nome = ?", (nome.lower(),))
        if cursor.rowcount != 1:
            raise EstacaoRuntimeError("Automação não encontrada.")
        return {"removida": nome.lower()}

    def alternar_automacao(self, nome: str, ativa: bool) -> dict[str, Any]:
        with self._conn() as conn:
            cursor = conn.execute(
                "UPDATE automacoes SET ativa = ? WHERE nome = ?", (1 if ativa else 0, nome.lower())
            )
        if cursor.rowcount != 1:
            raise EstacaoRuntimeError("Automação não encontrada.")
        return self.automacao(nome.lower())

    def tick(self, agora: datetime | None = None) -> dict[str, Any]:
        """Dispara as automações vencidas; cada uma passa pelo mesmo gate."""
        agora = agora or datetime.now(timezone.utc)
        disparadas: list[dict[str, Any]] = []
        with self._conn() as conn:
            linhas = conn.execute("SELECT * FROM automacoes WHERE ativa = 1").fetchall()
        for linha in linhas:
            proxima = datetime.fromisoformat(linha["proxima"])
            if proxima.tzinfo is None:
                proxima = proxima.replace(tzinfo=timezone.utc)
            if proxima > agora:
                continue
            projeto_agendado = bool(linha["projeto"])
            raiz_agendada = Path(linha["raiz"] or self.root).resolve()
            if projeto_agendado:
                # Uma automação do projeto não sobrevive ao opt-out do modo
                # desenvolvimento nem troca de repositório silenciosamente.
                with self._lock:
                    ativo = self._modo_desenvolvimento
                    selecionada = self._projeto_desenvolvimento if ativo else None
                if not ativo or selecionada != raiz_agendada:
                    continue
            try:
                chamada = self.solicitar(
                    "exec",
                    {"comando": linha["comando"], "timeout_s": min(linha["minutos"] * 60, TIMEOUT_MAX)},
                    tarefa=f"automacao:{linha['nome']}",
                    raiz_de_trabalho=raiz_agendada if projeto_agendado else None,
                )
            except EstacaoRuntimeError as erro:
                with self._conn() as conn:
                    conn.execute(
                        "UPDATE automacoes SET falhas = falhas + 1 WHERE nome = ?", (linha["nome"],)
                    )
                disparadas.append({"nome": linha["nome"], "erro": str(erro)})
                continue
            falhas = linha["falhas"] + (1 if chamada["estado"] in {"erro", "negado"} else 0)
            ativa = 0 if falhas >= 3 else 1
            try:
                seguinte = proxima_execucao(linha["cron"], agora)
            except EstacaoRuntimeError:
                seguinte = proxima + timedelta(days=1)
            with self._conn() as conn:
                conn.execute(
                    "UPDATE automacoes SET ultima = ?, proxima = ?, falhas = ?, ativa = ? WHERE nome = ?",
                    (chamada["id"], seguinte.isoformat(timespec="seconds"), falhas, ativa, linha["nome"]),
                )
            disparadas.append({
                "nome": linha["nome"], "chamada": chamada["id"], "estado": chamada["estado"],
                "falhas": falhas, "ativa": bool(ativa),
            })
        return {"disparadas": disparadas, "total": len(disparadas)}

    # ------------------------------------------------------------ recuperação

    def recuperar(self) -> dict[str, Any]:
        """Marca como interrompida toda chamada que ficou em `executando`."""
        with self._lock:
            with self._conn() as conn:
                ids = [linha["id"] for linha in conn.execute(
                    "SELECT id FROM chamadas WHERE estado = 'executando'"
                )]
            for chamada_id in ids:
                self._atualizar(
                    chamada_id,
                    estado="interrompido",
                    resultado=json.dumps({"mensagem": INTERROMPIDA, "resultado_desconhecido": True}, ensure_ascii=False),
                )
                self._recibo(chamada_id, "interrompido", "recuperação na entrada da unidade")
        return {"interrompidas": len(ids), "mensagem": INTERROMPIDA if ids else ""}

    def estado(self) -> dict[str, Any]:
        chamadas = self.chamadas(limite=30)
        pendentes = self.pendentes()
        contagem = {estado: 0 for estado in ESTADOS}
        for chamada in chamadas:
            contagem[chamada["estado"]] = contagem.get(chamada["estado"], 0) + 1
        return {
            "raiz": str(self.root),
            "banco": str(self.db_path),
            "politica": self.politica(),
            "permissoes": [
                {"nome": nome, **dados} for nome, dados in sorted(PERMISSOES.items())
            ],
            "ferramentas": [
                {"nome": nome, **dados} for nome, dados in sorted(FERRAMENTAS.items())
            ],
            "chamadas": chamadas,
            "pendentes": pendentes,
            "automacoes": self.automacoes(),
            "contagem": contagem,
            "versao": VERSAO,
            "executado": True,
            "desenvolvimento": self.modo_desenvolvimento(),
        }
