"""Contrato estático: a API não pode aprovar nem acionar envio da Acessibilidade.

Este teste guarda a fronteira entre backend e serviço Android. Não substitui
build/instrumentação em dispositivo: verifica que o único caminho para o clique
continua privado no Java e ligado ao botão nativo explícito de confirmação.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / "android/app/src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java"
APP = ROOT / "server/app.py"
BRIDGE = ROOT / "android/app/src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java"
CONTEXTO = ROOT / "src/context/AppContext.tsx"
MAIN_ACTIVITY = ROOT / "android/app/src/main/java/com/vitoralexandre/jarvis/MainActivity.java"


def _corpo_metodo_java(fonte: str, assinatura: str) -> str:
    inicio = fonte.index(assinatura)
    abre = fonte.index("{", inicio)
    profundidade = 0
    for indice in range(abre, len(fonte)):
        if fonte[indice] == "{":
            profundidade += 1
        elif fonte[indice] == "}":
            profundidade -= 1
            if profundidade == 0:
                return fonte[abre + 1:indice]
    raise AssertionError(f"bloco Java sem fechamento: {assinatura}")


def test_envio_exige_toque_no_botao_nativo_e_revalida_acao_antes_do_clique():
    fonte = JAVA.read_text(encoding="utf-8")
    confirmar = _corpo_metodo_java(fonte, 'private void pedirConfirmacaoDeEnvio(')
    executar = _corpo_metodo_java(fonte, 'private void executarEnvioConfirmado()')

    assert 'adicionarBotaoAoPainel("Confirmar envio", this::executarEnvioConfirmado)' in confirmar
    assert "Nada será enviado até você tocar em ‘Confirmar envio’." in confirmar
    assert "SystemClock.elapsedRealtime() >= pendente.expiraEm" in executar
    assert "!pendente.pacote.equals(pacoteAlvo)" in executar
    assert "!pendente.texto.equals(textoAtual)" in executar
    assert "encontrarBotoesPorRotulo(raiz, pendente.rotuloBotao)" in executar
    assert "alvos.size() != 1" in executar
    assert "alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK)" in executar


def test_nenhuma_rota_backend_ou_ponte_web_aprova_o_pending_send():
    java = JAVA.read_text(encoding="utf-8")
    app = APP.read_text(encoding="utf-8")
    bridge = BRIDGE.read_text(encoding="utf-8")
    contexto = CONTEXTO.read_text(encoding="utf-8")
    activity = MAIN_ACTIVITY.read_text(encoding="utf-8")
    # Há dois caminhos intencionais, ambos partindo do app JARVIS confiável:
    # botão nativo e resposta de voz afirmativa na fase confirmacao-envio.
    assert java.count("executarEnvioConfirmado") == 3
    assert "@JavascriptInterface" not in java
    confirmacao_nativa = _corpo_metodo_java(bridge, "public void confirmarEnvioWhatsApp(")
    assert "idValido(id)" in confirmacao_nativa
    assert "JarvisAccessibilityService.confirmarEnvioWhatsApp(id)" in confirmacao_nativa
    confirmacao_servico = _corpo_metodo_java(java, "public static boolean confirmarEnvioWhatsApp(")
    assert "!atual.modoConversa" in confirmacao_servico
    assert "atual.envioPendente = null" not in confirmacao_servico
    assert "if (conversa.fase === 'confirmacao-envio')" in contexto
    assert "respostaConfirmacaoEnvioWhatsApp(texto)" in contexto
    assert contexto.index("if (!confirmaEnvio)") < contexto.index("bridge.confirmarEnvioWhatsApp?.(requestId)")
    assert "mesmaOrigem(url, origemConfiavel)" in activity
    assert "if (!request.isForMainFrame()) return true;" in activity
    assert "JarvisAccessibilityService" not in app
    assert "executarEnvioConfirmado" not in app
    assert "PendingSend" not in app

    # A rota de memória recebe a transcrição, exige seu próprio confirmed e só
    # grava o texto selecionado; não dispara clique ou envio no app alvo.
    inicio = app.index('@application.post("/api/celular/memoria/conversa")')
    fim = app.find("@application.", inicio + 1)
    trecho = app[inicio:fim if fim != -1 else len(app)]
    assert "if not payload.confirmed" in trecho
    assert "salvar_transcricao(" in trecho
    assert "ACTION_CLICK" not in trecho and "enviar_mensagem" not in trecho
