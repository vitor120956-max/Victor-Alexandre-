from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.ai import AIRequest
from server.app import create_app
from server.estacao_runtime import EstacaoRuntime
from server.miniagentes import (
    MiniAgentesError,
    _acao_json,
    _plano_json,
    _validar_caminho_de_ia,
    _validar_passo,
    pedido_de_desenvolvimento,
)
from server.skill_registry import build_registry


class ProvedorDePlanos:
    """Stub determinístico que mantém distintos os modelos de coordenação e trabalho."""

    model = "modelo-coordenador-fake"

    def __init__(self, respostas: list[str]) -> None:
        self.respostas = list(respostas)
        self.pedidos: list[AIRequest] = []
        self._configured = True

    @property
    def configured(self) -> bool:
        return self._configured

    def status(self) -> dict[str, object]:
        return {"configured": self._configured, "provider": "Provedor de teste", "model": self.model, "external": True}

    async def generate(self, request: AIRequest) -> str:
        self.pedidos.append(request)
        if not self.respostas:
            raise AssertionError(f"O teste não preparou resposta para o modo {request.modo}.")
        return self.respostas.pop(0)


@pytest.fixture(autouse=True)
def modelos_de_teste(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JARVIS_AI_WORKER_MODEL", "modelo-trabalhador-fake")
    monkeypatch.delenv("JARVIS_AI_COORDINATOR_MODEL", raising=False)
    monkeypatch.delenv("JARVIS_AI_INSPECTOR_MODEL", raising=False)
    monkeypatch.delenv("JARVIS_AI_EXECUTOR_MODEL", raising=False)
    monkeypatch.delenv("JARVIS_AI_OPERATOR_MODEL", raising=False)


def plano(faltam: list[str], agente: str | None = None, tarefa: str | None = None, mensagem: str = "") -> str:
    delegacao = {"miniagente": agente, "tarefa": tarefa} if agente and tarefa else None
    return json.dumps({
        "concluido": not bool(faltam),
        "mensagem": mensagem,
        "faltam": faltam,
        "delegacao": delegacao,
    }, ensure_ascii=False)


def acao(ferramenta: str, argumentos: dict[str, object]) -> str:
    return json.dumps({"ferramenta": ferramenta, "argumentos": argumentos}, ensure_ascii=False)


def projeto_git(tmp_path: Path) -> Path:
    projeto = tmp_path / "repo"
    (projeto / ".git").mkdir(parents=True)
    (projeto / "README.md").write_text("Projeto de teste", encoding="utf-8")
    return projeto


def app_de_teste(tmp_path: Path, runtime: EstacaoRuntime, provider: ProvedorDePlanos):
    raiz_padrao = runtime.root
    return create_app(ai_provider=provider, registry=build_registry(raiz_padrao), estacao=runtime)


def test_pedido_exige_acao_e_alvo_explicitos():
    assert pedido_de_desenvolvimento("Inspecione o projeto e sugira melhorias")
    assert pedido_de_desenvolvimento("Rode os testes do repositório")
    assert pedido_de_desenvolvimento("Instale as dependências do projeto")
    assert pedido_de_desenvolvimento("Faça deploy do projeto")
    assert pedido_de_desenvolvimento("Crie um cron para o repositório")
    assert not pedido_de_desenvolvimento("O projeto parece interessante")
    assert not pedido_de_desenvolvimento("Inspecione a previsão do tempo")


def test_coordenador_valida_lista_clara_e_delegacao_de_um_item():
    resultado = _plano_json(plano(["Ler README", "Rodar testes"], "inspetor", "Ler README"))
    assert resultado["faltam"] == ["Ler README", "Rodar testes"]
    assert resultado["delegacao"] == {"miniagente": "inspetor", "tarefa": "Ler README"}
    assert _plano_json(plano([], mensagem="Nada mais falta."))["concluido"] is True

    with pytest.raises(MiniAgentesError):
        _plano_json(plano(["Ler README"], "inspetor", "Rodar testes"))
    with pytest.raises(MiniAgentesError):
        _plano_json(plano(["Ler README", "Ler README"], "inspetor", "Ler README"))
    with pytest.raises(MiniAgentesError):
        _plano_json(json.dumps({"concluido": False, "mensagem": "", "passo": {"ferramenta": "cron"}}))


def test_trabalhador_so_propoe_ferramenta_e_argumentos():
    assert _acao_json(acao("write_file", {"caminho": "README.md", "conteudo": "novo"})) == {
        "ferramenta": "write_file", "argumentos": {"caminho": "README.md", "conteudo": "novo"}
    }
    with pytest.raises(MiniAgentesError):
        _acao_json('{"ferramenta":"exec","argumentos":{},"executado":true}')


def test_miniagente_nao_recebe_caminhos_ocultos_ou_credenciais():
    assert _validar_caminho_de_ia("src/main.py") == "src/main.py"
    assert _validar_caminho_de_ia(".gitignore") == ".gitignore"
    for caminho in (
        ".env", ".env.local", ".git/config", "../segredo", ".ssh/id_rsa",
        "certificado.pem", "secrets.yaml", "credentials-store.json",
    ):
        with pytest.raises(MiniAgentesError):
            _validar_caminho_de_ia(caminho)


def test_validadores_exigem_intencao_explicita_e_respeitam_papeis():
    with pytest.raises(MiniAgentesError, match="não pediu execução"):
        _validar_passo("executor", "exec", {"comando": "npm install"}, "Inspecione o projeto")
    with pytest.raises(MiniAgentesError, match="não pediu alteração"):
        _validar_passo("executor", "write_file", {"caminho": "README.md", "conteudo": "x"}, "Inspecione o projeto")
    with pytest.raises(MiniAgentesError, match="não está habilitada"):
        _validar_passo("inspetor", "write_file", {"caminho": "README.md", "conteudo": "x"}, "Implemente uma mudança no projeto")
    with pytest.raises(MiniAgentesError, match="relativo"):
        _validar_passo("executor", "exec", {"comando": "npm test", "diretorio": "../outro"}, "Execute os testes do projeto")


def test_miniagentes_usa_modelo_independente_e_broker_para_inspecao(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos([
        plano(["Listar os arquivos da raiz"], "inspetor", "Listar os arquivos da raiz"),
        acao("list_dir", {}),
        plano([], mensagem="A inspeção está completa."),
        "O projeto contém um README. Não foram feitas alterações.",
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={
            "message": "Inspecione o projeto e sugira melhorias",
            "context": {"notas": ["não enviar aos miniagentes"]},
        })

    assert resposta.status_code == 200
    corpo = resposta.json()
    run = corpo["orchestration"]
    assert run["state"] == "concluido"
    assert run["pendingTasks"] == []
    assert run["calls"][0]["agent"] == "inspetor"
    assert run["calls"][0]["tool"] == "list_dir"
    assert run["calls"][0]["state"] == "ok"
    chamadas = runtime.chamadas(5)
    assert chamadas[0]["projeto"] is True
    assert Path(chamadas[0]["raiz"]) == projeto.resolve()
    assert chamadas[0]["estado"] == "ok"
    assert [pedido.modo for pedido in provider.pedidos] == ["planejamento", "delegado", "planejamento", "sintese"]
    assert provider.pedidos[0].modelo == "modelo-coordenador-fake"
    assert provider.pedidos[1].modelo == "modelo-trabalhador-fake"
    assert provider.pedidos[2].modelo == "modelo-coordenador-fake"
    assert "notas" not in (provider.pedidos[0].context or {})
    assert "projeto_desenvolvimento" in (provider.pedidos[0].context or {})
    assert "O projeto contém" in corpo["content"]


def test_modelo_igual_ao_coordenador_nao_cria_chamada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    monkeypatch.setenv("JARVIS_AI_WORKER_MODEL", "modelo-coordenador-fake")
    provider = ProvedorDePlanos([
        plano(["Listar arquivos"], "inspetor", "Listar arquivos"),
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        run = client.post("/api/ai/chat", json={"message": "Inspecione o projeto"}).json()["orchestration"]

    assert run["state"] == "falhou"
    assert runtime.chamadas(5) == []
    assert "precisa ser diferente" in run["content"]


def test_modelo_de_trabalhador_ausente_mostra_o_que_falta_sem_chamar_broker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    monkeypatch.delenv("JARVIS_AI_WORKER_MODEL", raising=False)
    provider = ProvedorDePlanos([
        plano(["Inspecionar a raiz"], "inspetor", "Inspecionar a raiz"),
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        run = client.post("/api/ai/chat", json={"message": "Inspecione o projeto"}).json()["orchestration"]

    assert run["state"] == "falhou"
    assert run["pendingTasks"] == ["Inspecionar a raiz"]
    assert "Configure um modelo válido" in run["content"]
    assert runtime.chamadas(5) == []


def test_broker_recusa_leitura_de_segredo_sem_criar_chamada(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    (projeto / ".env").write_text("TOKEN=nao-enviar", encoding="utf-8")
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos([
        plano(["Ler configuração"], "inspetor", "Ler configuração"),
        acao("read_file", {"caminho": ".env"}),
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "Inspecione o projeto"})

    assert resposta.json()["orchestration"]["state"] == "falhou"
    assert runtime.chamadas(5) == []
    assert "credenciais" in resposta.json()["content"]


def test_ask_pausa_e_retoma_pelo_fluxo_de_aprovacao_existente(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    runtime.definir_politica("files.read", "ask")
    provider = ProvedorDePlanos([
        plano(["Listar a raiz"], "inspetor", "Listar a raiz"),
        acao("list_dir", {}),
        plano([], mensagem="A inspeção está completa."),
        "A raiz contém o README do projeto.",
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "Inspecione o projeto"})
        run = resposta.json()["orchestration"]
        assert run["state"] == "aguardando_aprovacao"
        assert run["pendingTasks"] == ["Listar a raiz"]
        assert "ainda não foi executada" in run["content"]
        chamada_id = run["calls"][0]["id"]
        pendente = runtime.obter(chamada_id)
        assert pendente["estado"] == "pendente"
        assert pendente["projeto"] is True
        assert not pendente["executou"]
        outro_projeto = tmp_path / "outro-repo"
        (outro_projeto / ".git").mkdir(parents=True)
        runtime.selecionar_projeto_desenvolvimento(outro_projeto)

        decisao = client.post(
            f"/api/estacao/aprovacoes/{chamada_id}/decidir",
            json={"aprovado": True, "nota": "Revisado"},
        )
        estado = client.get(f"/api/ai/orquestracao/{run['runId']}").json()["result"]

    assert decisao.json()["result"]["estado"] == "ok"
    assert estado["state"] == "concluido"
    assert "A raiz contém" in estado["content"]
    assert runtime.obter(chamada_id)["projeto"] is True


def test_coordenador_replaneja_e_teste_so_roda_apos_aprovacao(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    (projeto / "package.json").write_text(json.dumps({"scripts": {"test:web": "echo test-suite-ok"}}), encoding="utf-8")
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos([
        plano(["Inspecionar a raiz", "Executar os testes web"], "inspetor", "Inspecionar a raiz"),
        acao("list_dir", {}),
        plano(["Executar os testes web"], "executor", "Executar os testes web"),
        acao("exec", {"comando": "npm run test:web", "timeout_s": 60}),
        plano([], mensagem="Os testes foram verificados."),
        "A execução de testes terminou com sucesso.",
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "Inspecione o projeto e execute os testes"})
        run = resposta.json()["orchestration"]
        assert run["state"] == "aguardando_aprovacao"
        assert run["pendingTasks"] == ["Executar os testes web"]
        assert [item["state"] for item in run["calls"]] == ["ok", "pendente"]
        chamada_teste = run["calls"][1]["id"]
        aprovada = client.post(
            f"/api/estacao/aprovacoes/{chamada_teste}/decidir",
            json={"aprovado": True, "nota": "Comando de teste revisado"},
        )
        estado = client.get(f"/api/ai/orquestracao/{run['runId']}").json()["result"]

    assert aprovada.json()["result"]["estado"] == "ok"
    assert estado["state"] == "concluido"
    assert [item["state"] for item in estado["calls"]] == ["ok", "ok"]
    assert "código 0" in estado["content"]
    assert [pedido.modo for pedido in provider.pedidos] == [
        "planejamento", "delegado", "planejamento", "delegado", "planejamento", "sintese"
    ]
    assert provider.pedidos[3].modelo == "modelo-trabalhador-fake"
    assert "test-suite-ok" in provider.pedidos[-1].material


def test_escrita_usa_politica_files_write_e_so_acontece_apos_aprovacao(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos([
        plano(["Atualizar README"], "executor", "Atualizar README"),
        acao("write_file", {"caminho": "README.md", "conteudo": "Atualizado pelo agente", "simular": False}),
        plano([], mensagem="A gravação foi confirmada."),
        "O README foi alterado após aprovação.",
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "Implemente uma mudança no projeto"})
        run = resposta.json()["orchestration"]
        chamada_id = run["calls"][0]["id"]
        assert run["state"] == "aguardando_aprovacao"
        assert not (projeto / "README.md").read_text(encoding="utf-8") == "Atualizado pelo agente"
        pendente = runtime.obter(chamada_id)
        assert pendente["permissao"] == "files.write"
        decisao = client.post(f"/api/estacao/aprovacoes/{chamada_id}/decidir", json={"aprovado": True})
        estado = client.get(f"/api/ai/orquestracao/{run['runId']}").json()["result"]

    assert decisao.json()["result"]["estado"] == "ok"
    assert (projeto / "README.md").read_text(encoding="utf-8") == "Atualizado pelo agente"
    assert estado["state"] == "concluido"
    assert "escrita por write_file" not in provider.pedidos[1].material


@pytest.mark.parametrize(
    ("mensagem", "tarefa", "comando"),
    [
        ("Instale as dependências do projeto", "Instalar dependências", "npm install"),
        ("Faça deploy do projeto", "Publicar a aplicação", "npx vercel deploy"),
    ],
)
def test_instalacao_e_deploy_passam_por_computer_exec_ask(
    tmp_path: Path, mensagem: str, tarefa: str, comando: str
):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos([
        plano([tarefa], "operador", tarefa),
        acao("exec", {"comando": comando, "timeout_s": 300}),
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        run = client.post("/api/ai/chat", json={"message": mensagem}).json()["orchestration"]

    assert run["state"] == "aguardando_aprovacao"
    chamada = runtime.obter(run["calls"][0]["id"])
    assert chamada["ferramenta"] == "exec"
    assert chamada["argumentos"]["comando"] == comando
    assert chamada["permissao"] == "computer.exec"
    assert chamada["decisao"] == "ask"
    assert chamada["projeto"] is True
    assert not chamada["executou"]


def test_cron_passa_por_automations_e_fica_vinculado_ao_repositorio(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos([
        plano(["Agendar verificações"], "operador", "Agendar verificações"),
        acao("cron", {
            "nome": "verificar-projeto",
            "cron": "0 9 * * 1-5",
            "comando": "npm test",
            "minutos": 10,
        }),
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        run = client.post("/api/ai/chat", json={"message": "Crie um cron para o projeto"}).json()["orchestration"]
        chamada = runtime.obter(run["calls"][0]["id"])
        assert run["state"] == "aguardando_aprovacao"
        assert chamada["permissao"] == "automations"
        assert chamada["decisao"] == "ask"
        aprovada = client.post(f"/api/estacao/aprovacoes/{chamada['id']}/decidir", json={"aprovado": True})

    assert aprovada.json()["result"]["estado"] == "ok"
    agenda = runtime.automacoes()[0]
    assert agenda["nome"] == "verificar-projeto"
    assert agenda["projeto"] is True
    assert runtime.tick()["total"] == 0
    assert runtime.automacao("verificar-projeto")["ativa"] is True


def test_deny_bloqueia_sem_tentar_contornar(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    runtime.definir_politica("files.read", "deny")
    provider = ProvedorDePlanos([
        plano(["Listar a raiz"], "inspetor", "Listar a raiz"),
        acao("list_dir", {}),
    ])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "Inspecione o projeto"})

    run = resposta.json()["orchestration"]
    assert run["state"] == "bloqueado"
    assert run["calls"][0]["state"] == "negado"
    assert "sem tentar contornar" in run["content"]
    assert len(provider.pedidos) == 2


def test_selecao_do_projeto_sozinha_nao_dispara_miniagentes(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos(["Resposta normal."])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "O que há no projeto?"})

    assert resposta.status_code == 200
    assert "orchestration" not in resposta.json()
    assert provider.pedidos[-1].modo == "chat"
    assert runtime.chamadas(5) == []


def test_pedido_de_projeto_sem_modo_ativo_nao_chama_provedor_ou_broker(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    provider = ProvedorDePlanos([])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app) as client:
        resposta = client.post("/api/ai/chat", json={"message": "Inspecione o projeto"})

    assert resposta.status_code == 200
    assert "nenhum arquivo foi lido" in resposta.json()["content"]
    assert provider.pedidos == []
    assert runtime.chamadas(5) == []


def test_rotas_de_miniagentes_sao_locais_e_modo_cliente_e_ignorado(tmp_path: Path):
    projeto = projeto_git(tmp_path)
    runtime = EstacaoRuntime(root=tmp_path / "files", db_path=tmp_path / "estacao.db", project_root=projeto)
    runtime.definir_modo_desenvolvimento(True)
    provider = ProvedorDePlanos(["Resposta normal."])
    app = app_de_teste(tmp_path, runtime, provider)

    with TestClient(app, client=("203.0.113.8", 12345)) as remoto:
        resposta = remoto.post("/api/ai/chat", json={
            "message": "Inspecione o projeto",
            "modo": "planejamento",
            "modelo": "modelo-injetado",
        })
        status = remoto.get("/api/ai/orquestracao/nao-importa")

    assert resposta.status_code == 200
    assert "orchestration" not in resposta.json()
    assert provider.pedidos[-1].modo == "chat"
    assert provider.pedidos[-1].modelo is None
    assert provider.pedidos[-1].context is None
    assert status.status_code == 403
