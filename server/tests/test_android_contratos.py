"""Contratos estáticos de segurança das edições Android.

Estes testes protegem decisões verificáveis no manifesto/código-fonte. Não
substituem build Android nem validação em aparelho físico.
"""
from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
ANDROID = ROOT / "android" / "app"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
TOOLS_NS = "{http://schemas.android.com/tools}"


def _manifesto(caminho: Path):
    return ET.parse(caminho).getroot()


def test_edicao_banksafe_remove_capacidades_sensiveis_do_manifesto():
    """A edição compatível remove permissões e serviços; não é só um rótulo/UI."""
    raiz = _manifesto(ANDROID / "src/bankSafe/AndroidManifest.xml")
    removidas = {
        elemento.get(ANDROID_NS + "name")
        for elemento in raiz.findall("uses-permission")
        if elemento.get(TOOLS_NS + "node") == "remove"
    }
    assert {
        "android.permission.QUERY_ALL_PACKAGES",
        "android.permission.PACKAGE_USAGE_STATS",
        "android.permission.REQUEST_DELETE_PACKAGES",
        "android.permission.REQUEST_INSTALL_PACKAGES",
        "android.permission.FOREGROUND_SERVICE",
    } <= removidas
    application = raiz.find("application")
    assert application is not None
    servicos_removidos = {
        elemento.get(ANDROID_NS + "name")
        for elemento in application.findall("service")
        if elemento.get(TOOLS_NS + "node") == "remove"
    }
    assert {".JarvisAccessibilityService", ".JarvisBackendService"} <= servicos_removidos


def test_edicao_completa_mantem_acessibilidade_com_finalidade_declarada():
    raiz = _manifesto(ANDROID / "src/main/AndroidManifest.xml")
    servico = next(
        e for e in raiz.findall("./application/service")
        if e.get(ANDROID_NS + "name") == ".JarvisAccessibilityService"
    )
    assert servico.get(ANDROID_NS + "permission") == "android.permission.BIND_ACCESSIBILITY_SERVICE"
    assert servico.find("./intent-filter/action").get(ANDROID_NS + "name") == "android.accessibilityservice.AccessibilityService"


def test_servidor_embutido_e_loopback_e_opt_in():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    assert "BuildConfig.DEBUG ? 18000 : 8000" in fonte
    assert '"http://127.0.0.1:" + PORTA_SERVIDOR_EMBUTIDO' in fonte
    assert 'construtor.setNeutralButton("Iniciar neste app"' in fonte
    assert "BuildConfig.BANK_SAFE_EDITION" in fonte


def test_variantes_debug_e_estavel_usam_portas_embutidas_distintas():
    atividade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisBackendService.java").read_text(encoding="utf-8")
    bootstrap = (ANDROID / "src/main/python/jarvis_android.py").read_text(encoding="utf-8")
    assert "BuildConfig.DEBUG ? 18000 : 8000" in atividade
    assert "BuildConfig.DEBUG ? 18000 : 8000" in servico
    assert '"run_server", getFilesDir().getAbsolutePath(), archive.getAbsolutePath(), PORTA_SERVIDOR' in servico
    assert "def run_server(files_dir: str, archive_path: str, port: int = 8000)" in bootstrap
    assert 'port=int(port)' in bootstrap


def test_oauth_android_embutido_abre_somente_google_por_atividade_nativa():
    atividade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    metodo = atividade[atividade.index("public static boolean abrirUrlGoogle"):atividade.index("@Override", atividade.index("public static boolean abrirUrlGoogle"))]
    assert '"accounts.google.com".equals(host)' in metodo
    assert '"console.cloud.google.com".equals(host)' in metodo
    assert '"https".equals(uri.getScheme())' in metodo
    assert "uri.getUserInfo() != null" in metodo
    assert "activity.startActivity(new Intent(Intent.ACTION_VIEW, uri))" in metodo
    assert "@JavascriptInterface" not in metodo


def test_criacao_project_id_android_usa_apenas_fluxo_explicitamente_confirmado():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    inicio = acessibilidade.index("private void acompanharCriacaoProjetoGoogleNaUi")
    fim = acessibilidade.index("private String redigirSegredosDiagnosticoGoogle", inicio)
    metodo = acessibilidade[inicio:fim]
    assert "getRootInActiveWindow()" in metodo
    assert "pacoteNavegadorGoogle(pacote)" in metodo
    assert "encontrarCampoNomeProjeto" in metodo
    assert "encontrarBotaoCriarProjeto" in metodo
    assert "ACTION_SET_TEXT" in metodo
    assert "ACTION_FOCUS" in metodo
    assert "ACTION_CLICK" in metodo
    assert "Acessibilidade do JARVIS foi desconectada" in acessibilidade
    assert "if (!no.isEditable() && !campoPodeReceberTexto(no))" in acessibilidade
    assert "Do not collect values from editable inputs" in acessibilidade
    assert "password" not in metodo.lower() and "cookie" not in metodo.lower()
    assert "redigirSegredosDiagnosticoGoogle(texto.toString())" in acessibilidade
    assert "Bearer [REDACTED]" in acessibilidade
    assert "api[_ ]?key" in acessibilidade
    assert "googleProjectDiagnostics.setScreenText" in acessibilidade
    assert "googleProjectDiagnostics.appendScreenText" in acessibilidade
    assert "googleProjectDiagnostics.setProjectNameValue" in acessibilidade
    assert "googleProjectDiagnostics.setProjectId" in acessibilidade
    assert "TimeUnit.HOURS.toMillis(24)" in acessibilidade
    assert "new AtomicFile(googleProjectDiagnosticsFile())" in acessibilidade
    assert "descartarDiagnosticoGoogleSeExpirado()" in acessibilidade
    assert "googleProjectDiagnosticsExpired" in acessibilidade
    assert "diagnosticAvailable ? atual.googleProjectDiagnostics.screenText() : \"\"" in acessibilidade
    assert "googleProjectDiagnosticsSessionStartedAtUtcMs" in acessibilidade
    assert "getLabeledBy()" in acessibilidade
    assert "ACTION_SET_TEXT" in acessibilidade[acessibilidade.index("private boolean campoPodeReceberTexto"):acessibilidade.index("private AccessibilityNodeInfo encontrarCampoNomeProjeto")]
    assert "rotulados.size() == 1" in acessibilidade
    assert "rotuloVisivel" not in acessibilidade
    assert "editaveisVisiveis.size() == 1" not in acessibilidade
    assert "String.valueOf(no.getText())" not in acessibilidade[acessibilidade.index("private void coletarCamposProjeto"):acessibilidade.index("private AccessibilityNodeInfo encontrarBotaoCriarProjeto")]
    assert "GOOGLE_MAX_TENTATIVAS_CAMPO = 10" in acessibilidade
    assert "GOOGLE_MAX_TENTATIVAS_BOTAO = 15" in acessibilidade
    assert "Nem a árvore de Acessibilidade nem o OCR local" in acessibilidade
    assert "Reconheci e toquei no campo visualmente" in acessibilidade
    assert "GoogleProjectLogic.nameConfirmed(googleProjectName, valorProjeto.toString())" in metodo
    assert metodo.index("GoogleProjectLogic.nameConfirmed(googleProjectName, valorProjeto.toString())") < metodo.index("encontrarBotaoCriarProjeto")
    assert "GoogleProjectLogic.mayAttemptSetText(googleProjectSetTextAttempts)" in metodo
    assert "googleProjectSetTextAttempts++" in metodo
    assert "googleProjectSessionIsCurrent(sessao)" in metodo


def test_ocr_google_android_e_local_em_memoria_e_so_toca_no_campo_de_nome():
    """O fallback visual não persiste nem transmite tela e nunca toca em Criar."""
    java = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    gradle = (ANDROID / "build.gradle").read_text(encoding="utf-8")
    inicio = java.index("private void iniciarLocalizarCampoGooglePorOcr")
    fim = java.index("private void coletarCamposProjeto", inicio)
    ocr = java[inicio:fim]
    inicio_toque = ocr.index("private void tocarCampoProjetoPorOcr")
    fim_toque = ocr.index("private void finalizarOcrGoogleSemAlvo", inicio_toque)
    toque_campo = ocr[inicio_toque:fim_toque]
    assert "com.google.mlkit:text-recognition:16.0.1" in gradle
    assert "takeScreenshot(Display.DEFAULT_DISPLAY" in ocr
    assert "TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)" in ocr
    assert "InputImage.fromBitmap(bitmap, 0)" in ocr
    assert "HardwareBuffer" in ocr and "buffer.close()" in ocr
    assert "bitmap.recycle()" in ocr
    assert "FileOutputStream" not in ocr and "HttpURLConnection" not in ocr
    assert "dispatchGesture(gesto" in toque_campo
    assert "encontrarBotaoCriarProjeto" not in toque_campo
    assert "performAction(AccessibilityNodeInfo.ACTION_CLICK)" not in toque_campo
    assert "GoogleProjectLogic.findProjectNameTarget(entradas, googleProjectName)" in ocr
    assert "correspondencia.hasUniqueTarget()" in ocr
    assert "GoogleProjectLogic.Snippet" in ocr
    assert "GoogleProjectLogic.Bounds" in ocr
    assert "containsCenterOf(alvo)" in java
    logic = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/GoogleProjectLogic.java").read_text(encoding="utf-8")
    unit_tests = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/GoogleProjectLogicTest.java").read_text(encoding="utf-8")
    assert "DEFAULT_PROJECT_NAME.matcher(value).matches()" in logic
    assert "horizontalCombinations" in logic
    assert "labels.size() != 1" in logic and "values.size() == 1" in logic
    assert "targetMustBeInsideOnlyTheMatchedEditableNode" in unit_tests
    assert "acceptedActionIsNotEnoughWithoutExactReadback" in unit_tests
    assert "setTextRetriesAreBoundedAndCancellationInvalidatesSession" in unit_tests
    assert "GOOGLE_MAX_TENTATIVAS_OCR = 2" in java
    assert "googleProjectOcrAttempts < GOOGLE_MAX_TENTATIVAS_OCR" in java
    assert "googleProjectOcrAttempts * 4" in java
    assert "googleProjectOcrFieldBounds" in java
    assert '"locating_project_field".equals(googleProjectStatus)' in java
    assert "no.containsCenterOf(alvo)" in java
    assert "ColorSpace.get(ColorSpace.Named.SRGB)" in ocr


def test_cancelar_oauth_android_interrompe_a_automacao_nativa_antes_de_abortar_a_ui():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    contexto = (ROOT / "src/context/AppContext.tsx").read_text(encoding="utf-8")
    api = (ROOT / "server/app.py").read_text(encoding="utf-8")
    assert "googleProjectCancelRequested = true" in acessibilidade
    assert "if (googleProjectCancelRequested)" in acessibilidade
    assert "cancelarCriacaoProjetoGoogleNaUi" in acessibilidade
    assert '"/api/agente/cancelar"' in api
    assert "requestCancelarAgenteLocal(limite.signal)" in contexto


def test_release_tag_aponta_para_o_mesmo_commit_que_foi_buildado():

    workflow = (ROOT / ".github/workflows/release-android-apk.yml").read_text(encoding="utf-8")
    inicio = workflow.index('gh release create "$RELEASE_TAG"')
    fim = workflow.index("\n      - name: Update the stable channel manifest", inicio)
    assert '--target "$GITHUB_SHA"' in workflow[inicio:fim]


def test_comando_usa_entrada_camcorder_explicita_com_reconhecimento_offline():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    assert "SpeechRecognizer.createOnDeviceSpeechRecognizer(activity)" in fonte
    assert "recognizer.startListening(intent)" in fonte
    assert "new AudioRecord.Builder()" in fonte
    assert ".setAudioSource(MediaRecorder.AudioSource.CAMCORDER)" in fonte
    assert '"android.speech.extra.AUDIO_SOURCE"' in fonte
    assert "EXTRA_AUDIO_SOURCE_CHANNEL_COUNT" in fonte
    assert "EXTRA_AUDIO_SOURCE_ENCODING" in fonte
    assert "EXTRA_AUDIO_SOURCE_SAMPLING_RATE" in fonte
    assert "MediaRecorder.AudioSource.MIC)" not in fonte
    assert "noAudioSignalTimeout" not in fonte
    assert "EXTRA_PREFER_OFFLINE" in fonte
    assert '"fontePedida", "CAMCORDER"' in fonte
    assert '"recognizer-timeout"' in fonte


def test_transcritor_midia_usa_whisper_int8_local_e_nao_envia_audio():
    atividade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    ponte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    transcritor = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaFileTranscriber.java").read_text(encoding="utf-8")
    whisper = (ROOT / "src/lib/transcricaoWhisper.ts").read_text(encoding="utf-8")
    bridge = (ROOT / "src/lib/vozAndroid.ts").read_text(encoding="utf-8")
    context = (ROOT / "src/context/AppContext.tsx").read_text(encoding="utf-8")
    chat = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")
    assert 'seletor.setType("video/mp4")' in atividade
    assert "ACTION_OPEN_DOCUMENT" in atividade
    assert "transcreverArquivoSelecionado(data.getData())" in atividade
    assert "@JavascriptInterface\n    public void transcreverMidia()" in ponte
    assert "MediaExtractor" in transcritor and "MediaCodec" in transcritor
    assert "transcricao-midia-pcm-inicio" in transcritor
    assert "transcricao-midia-pcm-bloco" in transcritor
    assert "PCM_CHUNK_BYTES = 256 * 1024" in transcritor
    assert "tempest-whisper-base@1.0.0/model" in whisper
    assert "dtype: 'int8'" in whisper and "providers: ['wasm']" in whisper
    assert "language: 'pt'" in whisper
    assert "crypto.subtle.digest('SHA-256'" in whisper
    assert "cache.put(url" in whisper
    assert "transcricao-midia-pcm-fim" in bridge and "dadosBase64" in bridge
    assert "transcreverPcmWhisper(pcm" in context
    assert "FileOutputStream" not in transcritor
    assert "MediaRecorder.AudioSource.MIC" not in transcritor
    assert "Transcrever MP4 offline" in chat


def test_ordem_de_midia_falada_no_youtube_em_background_vai_direto_a_acessibilidade():
    listener = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    # 0.105.90: o roteamento aceita a conversa de mídia retomada quando o
    # ReVanced volta ao foco depois de uma passada pelo chat do JARVIS.
    assert "boolean conversaMidia = conversaDeMidiaAtiva();" in listener
    assert "if (isYouTubeMediaConversation()) return true;" in listener
    assert "boolean pedidoMidia = isMediaRequest(normalized);" in listener
    assert "if (conversaMidia && pedidoMidia)" in listener
    assert 'String[] skipPrefixes = {"pula", "pular", "pule", "troca", "trocar", "troque"}' in listener
    assert "JarvisAccessibilityService.executarComandoMedia(text, requestId)" in listener
    assert "if (JarvisAccessibilityService.executarComandoMedia(text, requestId)) return;" in listener
    assert 'return target.contains("youtube");' in listener
    assert "JarvisListeningService.reportMediaResult(sucesso);" in acessibilidade
    assert "JarvisListeningService.reportMediaResult(false);" in acessibilidade
    assert "mediaCommandInProgress = true;" in listener
    assert "|| mediaCommandInProgress" in listener
    assert "main.removeCallbacks(service.mediaCommandTimeout);" in listener


def test_asr_exige_final_valido_e_interacoes_android_sao_idempotentes():
    voz = (ROOT / "src/lib/vozAndroid.ts").read_text(encoding="utf-8")
    hook = (ROOT / "src/hooks/useSpeechInput.ts").read_text(encoding="utf-8")
    ponte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    assert "[resultadoDoEvento, resultadoFinalAnterior]" in voz
    assert "parcialPodeExecutarComandoMidia" in voz and "interimRef.current.trim()" not in hook
    assert "permitirRecuperacaoDeMidia" in hook
    assert "nativeTerminalEventHandledRef.current" in hook
    assert "terminal_duplicado_ignorado_" in hook
    assert "INTERACTION_EVENTS_SENT" in ponte and "if (!INTERACTION_EVENTS_SENT.add(eventKey)) return;" in ponte
    assert "if (!active && !hasResources) return;" in ponte
    assert "MEDIA_REQUESTS_ACCEPTED" in acessibilidade and "if (MEDIA_REQUESTS_ACCEPTED.contains(requestId)) return true;" in acessibilidade


def test_simulador_le_e_aciona_arvore_real_de_acessibilidade_android():
    simulador = (ANDROID / "src/debug/java/com/vitoralexandre/jarvis/MediaRouteSimulatorActivity.java").read_text(encoding="utf-8")
    teste = (ANDROID / "src/androidTest/java/com/vitoralexandre/jarvis/MediaRouteSimulatorInstrumentedTest.java").read_text(encoding="utf-8")
    assert "Injetar parcial + final vazio/no-match" in simulador
    assert "Editar sugestão" in simulador
    assert "Resultado selecionado " in simulador and "Player: Pausar visível" in simulador
    assert "partialWithEmptyFinalNeverSubmitsSearchOrSelectsMedia" in teste
    assert "androidAccessibilityTreeReadsSyntheticSearchAndPlayerScreen" in teste
    assert "getUiAutomation()" in teste and "findAccessibilityNodeInfosByText" in teste
    assert "performAction(AccessibilityNodeInfo.ACTION_CLICK)" in teste


def test_controle_midia_falha_fechado_quando_acessibilidade_nao_esta_ativa():
    ponte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    contexto = (ROOT / "src/context/AppContext.tsx").read_text(encoding="utf-8")
    assert "acessibilidadeDisponivel(activity)" in ponte
    assert "A Acessibilidade do JARVIS está desligada ou desconectada. Nada foi executado." in ponte
    inicio = acessibilidade.index("public static boolean acessibilidadeDisponivel")
    metodo = acessibilidade[inicio:acessibilidade.index("public static boolean sessaoEstaAtiva", inicio)]
    assert "AccessibilityManager" in metodo and "instancia == null" in metodo
    assert "if (acessibilidadeOff) setAccessibilitySettingsVisible(true)" in contexto


def test_editor_video_android_usa_mediaextractor_e_media_muxer_sem_ffmpeg_desktop():
    splitter = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVideoSplitter.java").read_text(encoding="utf-8")
    acoes = (ROOT / "server/acoes.py").read_text(encoding="utf-8")
    assert "MediaExtractor" in splitter and "MediaMuxer" in splitter
    assert "SAMPLE_FLAG_SYNC" in splitter
    assert "MAX_SAMPLE_BYTES" in splitter
    assert "android_splitter.inspectVideo" in acoes
    assert "android_splitter.splitVideo" in acoes
    assert 'os.environ.get("JARVIS_ANDROID_APP", "0").strip() == "1"' in acoes


def test_android_serves_wasm_isolado_somente_no_loopback_nativo():
    fonte = (ROOT / "server/app.py").read_text(encoding="utf-8")
    vite = (ROOT / "vite.config.ts").read_text(encoding="utf-8")
    runtime = (ROOT / "src/lib/onnxRuntimeRemoto.ts").read_text(encoding="utf-8")
    assert "worker: { format: 'es' }" in vite
    assert "onnxruntime-web@1.31.1/dist/ort.wasm.min.mjs" in runtime
    assert 'os.getenv("JARVIS_ANDROID_APP", "0") == "1"' in fonte
    assert 'JARVISAndroidNative/' in fonte
    assert 'JARVISAndroidNative/1' in (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    assert '"Cross-Origin-Opener-Policy"' in fonte
    assert '"Cross-Origin-Embedder-Policy"' in fonte


def test_android_usa_apenas_atualizador_assinado_e_oculta_autoupdater_de_codigo():
    banner = (ROOT / "src/components/UpdateBanner.tsx").read_text(encoding="utf-8")
    assert "temAplicativoAndroidNativo" in banner
    assert "if (!backendOnline || androidNativo) return;" in banner
    assert "if (androidNativo || fechado) return null;" in banner


def test_chat_isola_captura_contextual_da_confirmacao_e_do_microfone_manual():
    fonte = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")
    assert "const voice = useSpeechInput();" in fonte
    assert "const conversationVoice = useSpeechInput();" in fonte
    inicio = fonte.index("// Depois de confirmar a abertura")
    fim = fonte.index("\n  const submit =", inicio)
    conversa = fonte[inicio:fim]
    assert "conversationVoice.start(" in conversa
    assert "conversationVoice.cancel()" in conversa
    assert "voice.start(" not in conversa
    assert "voice.cancel()" not in conversa


def test_eventos_de_voz_sao_bufferizados_durante_pause_e_reentregues_ao_retomar():
    bridge = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    atividade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    assert "private volatile boolean activityResumed;" in bridge
    assert "private volatile boolean webPageReady;" in bridge
    assert "if (activity.isFinishing() || activity.isDestroyed() || !webPageReady)" in bridge
    emitir = bridge[bridge.index("private void emit(JSONObject detail)"):bridge.index("private void put(JSONObject object")]
    assert "if (!activityResumed) enfileirarEventoDeServico(detail);" in emitir
    assert "dispatchToWebView(detail);" in emitir
    assert "enfileirarEventoDeServico(detail);" in bridge
    assert "entregaId" in bridge
    assert 'if ("nivel".equals(type) || "parcial".equals(type) || "estado".equals(type) || "pronto".equals(type)) return;' in bridge
    assert "drainPendingServiceEvents();" in bridge
    assert "ponteDeVoz.setActivityResumed(false)" in atividade
    assert "ponteDeVoz.setActivityResumed(true)" in atividade
    assert "ponteDeVoz.setWebPageReady(false)" in atividade
    assert "ponteDeVoz.setWebPageReady(true)" in atividade


def test_conversa_android_pausa_captura_durante_tts_e_ignora_callbacks_antigos():
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    ponte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    chat = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")
    assert "ACTION_ASSISTANT_SPEECH_START" in servico and "ACTION_ASSISTANT_SPEECH_END" in servico
    assert "assistantSpeaking = true;" in servico and 'capture.cancel("tts_pause", diagnosticOrigin)' in servico
    assert "|| assistantSpeaking || mediaCommandInProgress) return;" in servico
    assert "pauseForAssistantSpeech(activity)" in ponte
    assert "resumeAfterAssistantSpeech(activity)" in ponte
    assert "generation == ttsGeneration" in ponte and "generation != ttsGeneration" in ponte
    # A nova captura não começa durante a fala; ao terminar, a sessão retoma.
    inicio = chat.index("// Depois de confirmar a abertura")
    fim = chat.index("\n  const submit =", inicio)
    conversa = chat[inicio:fim]
    assert "if (falando || conversationVoice.listening) return undefined;" in conversa
    assert "|| falando" in conversa


def test_remover_jarvis_dos_recents_encerra_microfone_e_ignora_callback_cancelado():
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    removida = servico[servico.index("@Override public void onTaskRemoved"):servico.index("@Override public void onDestroy")]
    assert "stopRequestedByUser = true;" in removida
    assert "recognitionRequested = false;" in removida
    assert "conversationMode = false;" in removida
    assert "main.removeCallbacks(restartCapture);" in removida
    assert 'capture.cancel("task_removed", "tarefa_removida")' in removida
    assert "JarvisAccessibilityService.pararSessao();" in removida
    assert 'recordScreenDiagnostic(this, "Desligada"' in removida
    assert "stopSelf();" in removida
    terminou = servico[servico.index("@Override public void onCaptureEnded"):servico.index("private String safeAppName")]
    assert "if (stopRequestedByUser) return;" in terminou
    # A troca normal para o app-alvo não remove a tarefa; só fechar JARVIS pelos recents para.
    assert "Switching to an approved target app" in removida
    atividade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    destruir = atividade[atividade.index("protected void onDestroy()"):atividade.index("private int dp(")]
    assert 'if (isFinishing() && JarvisListeningService.isRunning(this)) JarvisListeningService.stopFromUser(this, "activity_exit");' in destruir


def test_prontidao_servidor_integrado_exige_identidade_e_sessao_da_instalacao():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    trecho = fonte[fonte.index("private String verificarBackendIntegrado"):fonte.index("private void aguardarServidorIntegrado")]
    assert '"/api/auth/status"' in trecho
    assert '"X-Jarvis-Installation-Token"' in trecho
    assert "Proxy.NO_PROXY" in trecho
    assert "setInstanceFollowRedirects(false)" in trecho
    assert 'optBoolean("required", false)' in trecho
    assert 'optBoolean("authenticated", false)' in trecho
    assert 'return "sem_resposta"' in trecho
    assert 'return "tempo_esgotado"' in trecho
    assert 'return "token_recusado"' in trecho
    assert "erro.getMessage()" not in trecho
    assert "new Socket()" not in fonte
    # Sem token/cookie privado não deve carregar uma página que peça ao usuário
    # o segredo Termux por engano.
    carregar = fonte[fonte.index("private void carregarServidorIntegradoAutenticado"):fonte.index("private boolean mesmaOrigem")]
    falha_cookie = carregar[carregar.index("if (!Boolean.TRUE.equals(sucesso) || !cookiePrivadoPresente)"):carregar.index("cookies.flush();")]
    assert "return;" in falha_cookie
    assert "webView.loadUrl(url);" in carregar


def test_gate_integrado_tenta_de_novo_enquanto_o_token_local_e_criado():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    trecho = fonte[fonte.index("private void aguardarServidorIntegrado"):fonte.index("private void mostrarFalhaServidorIntegrado")]
    assert "while (!isFinishing() && System.currentTimeMillis() - inicio < PRAZO_SERVIDOR_EMBUTIDO_MS)" in trecho
    assert "String segredo = lerSegredoInstalacaoIntegrado();" in trecho
    assert 'ultimoEstado = "token_local_indisponivel"' in trecho
    assert "Thread.sleep(300)" in trecho


def test_falha_do_gate_integrado_exibe_diagnostico_sem_segredo_e_permite_retry():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    trecho = fonte[fonte.index("private void mostrarFalhaServidorIntegrado"):fonte.index("private void carregarServidorIntegradoAutenticado")]
    assert 'Nenhum servidor respondeu em 127.0.0.1:" + PORTA_SERVIDOR_EMBUTIDO' in trecho
    assert '"Um backend respondeu, mas não reconheceu a sessão privada desta instalação."' in trecho
    assert 'setPositiveButton("Tentar novamente"' in trecho
    assert 'setNegativeButton("Fechar"' in trecho
    assert "+ segredo" not in trecho
    assert "Log.w(\"JarvisBackend\", \"Gate integrado recusado; categoria=\" + estadoFinal)" in fonte


def test_variantes_de_app_e_midia_aceitam_frases_do_teste_e_preservam_o_contexto():
    comandos = (ROOT / "src/lib/comandoAndroid.ts").read_text(encoding="utf-8")
    voz = (ROOT / "src/lib/vozAndroid.ts").read_text(encoding="utf-8")
    hook = (ROOT / "src/hooks/useSpeechInput.ts").read_text(encoding="utf-8")
    chat = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    assert "entrar|entre" in comandos and "ir|va|vai" in comandos
    assert "acessar|acesse|iniciar|inicie" in comandos
    assert "[resultadoDoEvento, resultadoFinalAnterior]" in voz
    assert "parcialPodeExecutarComandoMidia" in voz
    assert "interimRef.current.trim()" not in hook[hook.index("const concluir ="):hook.index("const start = useCallback")]
    assert "terminal_duplicado_ignorado_" in hook
    assert "conversationVoice.start(responder, interromperFala, true, conversaAppAndroid.fase === 'midia')" in chat
    assert 'comando.equals("botar musica")' in acessibilidade
    assert 'comando.equals("colocar musica")' in acessibilidade
    assert '"tocar uma musica "' in acessibilidade
    assert '"botar musica "' in acessibilidade
    assert '"entrar no youtube revanced"' in acessibilidade


def test_pedido_de_faixa_especifica_pesquisa_seleciona_e_nao_finge_confirmacao():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    comando = fonte[fonte.index("private void executarComandoMediaNaUi"):fonte.index("private boolean estaAtiva()")]
    busca = fonte[fonte.index("private void buscarEIniciarMusica"):fonte.index("private void concluirComandoMedia")]
    assert "buscarEIniciarMusica(termo, requestId, comando)" in comando
    assert "consultaMediaAtual = termo.trim()" in busca
    assert '"uma musica do "' in fonte and '"musica do "' in fonte
    assert '"colcar "' in fonte and '"colque "' in fonte
    assert '"outras músicas do "' in fonte and '"vídeo do "' in fonte
    assert "ACTION_IME_ENTER" in fonte
    assert "TYPE_INPUT_METHOD" in fonte and "acionarAcaoDeBuscaDoIme()" in fonte
    submissao = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaSearchSubmission.java").read_text(encoding="utf-8")
    assert "MediaSearchSubmission.wasObserved(" in fonte
    assert "actionAccepted && imeVisibleBefore && !imeVisibleAfter" in submissao
    assert '"busca_envio_observado"' in fonte and '"busca_envio_nao_confirmado"' in fonte
    assert '"busca_enviada"' not in fonte
    assert "buscarProximaOpcaoMedia(requestId, comando)" in comando
    listener = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    assert "static boolean isMediaRequest(String normalized)" in listener
    assert '"tocar "' in listener and '"assistir "' in listener and '"musica de "' in listener
    assert "encontrarBotoesDeBusca(raiz)" in fonte
    assert "rotuloOuIdIndicaAcaoDeBusca(no)" in fonte
    assert "String[] skipPrefixes = {\"pula\", \"pular\", \"pule\", \"troca\", \"trocar\", \"troque\"}" in listener
    assert "pula" in fonte and "troca" in fonte
    assert "primeira_opcao_selecionada" in busca and "opcao_seguinte_selecionada_" in busca
    assert "ordenarResultadosDaBusca(correspondencias)" in busca
    assert "ACTION_CLICK" in busca and "controlePausarVisivel()" in busca
    assert ("MediaResultSelection.wasConfirmed(cliqueAceito, tecladoVisivel, sugestoesVisiveis, playerAtivo)" in busca
            or "MediaResultSelection.wasConfirmed(\n                cliqueAceito, tecladoVisivel, sugestoesVisiveis, playerAtivo)" in busca)
    # 0.105.94: ao abrir álbum/playlist/trilha o fluxo desce para a primeira
    # faixa em vez de acionar o rótulo de ação "Reproduzir tudo".
    assert "conteiner_de_midia_aberto_nivel_" in busca
    assert "&& acionarReproduzirTudoSeDisponivel())" not in busca
    assert "sugestoesDeBuscaVisiveis()" in busca
    assert "isSearchSuggestionResourceId(no.getViewIdResourceName())" in busca
    assert "MediaResultChoice.isSearchSuggestionLabel(rotuloDoNo(no))" in busca
    assert "MediaResultChoice.isSearchSuggestionLabel(rotuloDoNo(candidato))" in busca
    assert "Stop climbing here" in busca
    assert "isSearchSuggestionLabel(\"Editar sugestão 300 no site\")" in (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")
    assert "!no.isEditable()" in busca and "!candidato.isEditable()" in busca
    assert "Não vou repetir a busca nem tocar em outro resultado sem sua autorização" in busca
    resultado_selecao = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultSelection.java").read_text(encoding="utf-8")
    assert "clickAccepted && !imeVisible && !searchSuggestionsVisible && playerPauseVisible" in resultado_selecao
    assert "isSearchSuggestionResourceId" in fonte and "search_history" in fonte
    assert "emitirInteracao(requestId, \"comando-midia\", sucesso" in fonte


def test_musica_anterior_usa_acoes_de_interface_sem_forcar_coordenadas():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    assert '"musica anterior"' in fonte
    assert '"Previous track"' in fonte
    assert "Não fiz gesto de deslizar" in fonte
    # A resolução da ação usa nós de acessibilidade/título em vez de toques cegos.
    trecho = fonte[fonte.index('"Previous track"') - 700: fonte.index('"Previous track"') + 1200]
    assert "AccessibilityNodeInfo" in trecho


def test_central_de_seguranca_nao_promete_analise_antivirus_ou_metricas_de_cpu():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    assert "não revela CPU/GPU nem prova mineração" in fonte
    assert "não mede gasto de bateria, processamento ou mineração" in fonte
    assert "não comparada com base de malware" in fonte
    assert "Nada foi instalado nem enviado." in fonte


def test_remocao_de_app_exige_revisao_e_confirmacao_separada():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    assert "confirmar desinstalação de [app]" in fonte
    assert "Não há confirmação válida para esse app" in fonte
    assert "Nada foi removido." in fonte


def test_diagnostico_local_registra_conteudo_optin_com_limites_e_apagamento():
    diario = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/VoiceDiagnosticJournal.java").read_text(encoding="utf-8")
    captura = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/CamcorderSpeechCapture.java").read_text(encoding="utf-8")
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    ponte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    ui = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")

    assert "TimeUnit.HOURS.toMillis(24)" in diario
    assert "MAX_EVENTS = 300" in diario
    assert "reset(Context context)" in diario and "KEY_ENABLED" in diario
    assert "PCM observado nesta janela" in diario and "Análise automática:" in diario
    assert "falas reconhecidas e títulos ficam no relatório" in diario
    assert "MAX_DETAILED_AUDIO_BYTES = 1L * 1024L * 1024L" in diario
    assert "MAX_DETAILED_TEXT_RECORDS = 300" in diario
    assert "MAX_DETAILED_TEXT_BYTES = 512L * 1024L" in diario
    assert "KEY_DETAILED_CAPTURE" in diario and "recordRecognizedSpeech" in diario
    assert "appendAudioCapture" in diario and "beginAudioCapture" in diario
    assert "deleteAllSessionFiles(context)" in diario and "deleteSessionFiles(context, expiredSession)" in diario
    assert "createShareArchive(Context context)" in diario and "speech-audio.pcm" in diario
    assert 'Intent.ACTION_SEND' in ponte and 'share.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)' in ponte
    assert 'Compartilhar diagnóstico' in ui and 'compartilharDiagnosticoVozAndroid' in ui
    assert 'diagnostic-shares/' in (ANDROID / "src/main/res/xml/update_file_paths.xml").read_text(encoding="utf-8")
    assert "recordRecognizedSpeech(context, \"ASR parcial CAMCORDER\", text)" in captura
    assert "recordRecognizedSpeech(context, \"ASR final CAMCORDER\", text)" in captura
    assert "beginAudioCapture(context, \"CAMCORDER PCM mono 16 kHz\")" in captura
    assert "appendAudioCapture(context, chunk, 0, count)" in captura
    assert "endAudioCapture(context" in captura
    assert "resultado_parcial" in captura and "resultado_final" in captura
    assert "VoiceDiagnosticJournal.recordPcmLevel(this, event.optDouble(\"nivel\", 0.0))" in servico
    assert "comando_fora_do_filtro_de_midia" in servico
    assert "recebeu_" in ponte and "copiarDiagnosticoVozAndroid" in ponte
    assert "arvore_indisponivel" in acessibilidade and "toque_recusado" in acessibilidade
    assert "Iniciar diagnóstico" in ui and "Copiar relatório" in ui and "Apagar diagnóstico" in ui
    assert "falas reconhecidas (parciais e finais)" in ui
    assert "nada é enviado automaticamente" in ui
    assert "recordMediaTitles(this, \"resultados YouTube\", titulosVisiveis)" in acessibilidade
    assert "webCallbackSucceeded" in diario and "webCallbackFailed" in diario
    assert "resultado_final_vazio" in diario and "partialResult" in diario
    assert "resultado final utilizável" in diario
    assert "containsStageCodePrefix(events, \"acao_app\", \"resultado_\")" in diario
    assert "appOpenReported && postOpenFailure && !postOpenFinal && !postOpenAction && !accessibilityRequested" in diario
    assert "partialRecoveryOnly" in diario
    assert "!webCallbackSucceeded && !accessibilityRequested" in diario
    assert "!webCallbackSucceeded && !conversationHandled && !accessibilityRequested" in diario
    assert "PROGRESS_EVENT_SAMPLE_MS" in diario and "isProgressEvent" in diario
    assert "não converte o parcial em final ASR" in diario
    assert "editaveis_visiveis_" in acessibilidade
    assert "botao_busca_nao_encontrado" in acessibilidade and "botao_busca_ambiguo" in acessibilidade
    assert "resultados_visiveis_" in acessibilidade and "toque_aceito" in acessibilidade


def test_cancelamento_tardio_da_webview_nao_recria_servico_ou_interrompe_conversa():
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    inicio = servico.index("static void cancelRecognition(Context context)")
    fim = servico.index("/** Pause capture while Android TTS speaks,", inicio)
    cancelamento = servico[inicio:fim]
    assert "activeService" in cancelamento
    assert "cancel_ignorado_servico_inativo" in cancelamento
    assert "service.main.post" in cancelamento
    assert "context.startService" not in cancelamento
    assert "cancel_ignorado_conversa_ativa" in cancelamento


def test_diagnostico_local_correlaciona_fase_tentativa_e_origem_com_fala_optin():
    diario = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/VoiceDiagnosticJournal.java").read_text(encoding="utf-8")
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    captura = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/CamcorderSpeechCapture.java").read_text(encoding="utf-8")

    # O relatório 0.105.62 misturou recuperação de parcial/abertura com no-match depois da abertura.
    assert "KEY_SESSION_ID" in diario and "KEY_EVENT_SEQUENCE" in diario
    assert "KEY_PHASE" in diario and "KEY_ATTEMPT_ID" in diario
    assert "tentativa pico=" in diario and "intervalos=%d, zeros=%d" in diario
    assert "postOpenFailure" in diario and "appOpenReported" in diario
    assert "não há pedido pós-abertura confirmado para Acessibilidade" in diario
    assert "beginAttempt(context)" in captura and "endAttempt(context, code, \"captura_ou_asr\")" in captura
    assert "diagnostic_origin" in servico and "stop_aceito" in servico
    assert "on_destroy_sem_stop_explicito" in servico
    assert "sem_stop_explicito" in servico
    assert "PCM mono 16 kHz" in captura and "MediaRecorder.AudioSource.CAMCORDER" in captura
    assert "áudio" in diario and "transcrições" in diario


def test_conversa_externa_deixa_o_servico_camcorder_ser_o_unico_dono_dos_retries():
    hook = (ROOT / "src/hooks/useSpeechInput.ts").read_text(encoding="utf-8")
    painel = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")
    servico = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    captura = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/CamcorderSpeechCapture.java").read_text(encoding="utf-8")

    assert "conversaGerenciadaPeloServico" in hook
    assert "Listener conectado à conversa CAMCORDER; o serviço foreground controla a captura e os retries." in hook
    assert "parcial_preservado_sem_envio" in hook
    assert "parcialPodeExecutarComandoMidia" in hook
    assert "permitirRecuperacaoDeMidia" in hook
    assert painel.count("conversationVoice.start(responder, interromperFala, true, conversaAppAndroid.fase === 'midia')") == 2
    assert "scheduleRestart()" in servico
    assert "MediaRecorder.AudioSource.CAMCORDER" in captura
    assert "android.speech.extra.AUDIO_SOURCE" in captura


def test_busca_musical_espera_atualizacao_e_rele_a_arvore_antes_de_submeter():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    inicio = fonte.index("private void pesquisarMusica(String consulta, boolean podeAbrirBusca, Consumer<Boolean> aoEnviarBusca, int tentativaCampoBusca)")
    fim = fonte.index("private boolean tecladoDeBuscaVisivel()", inicio)
    busca = fonte[inicio:fim]
    inicio_submissao = fonte.index("private void submeterBuscaAposAtualizarCampo")
    fim_submissao = fonte.index("private void confirmarEnvioDaBusca", inicio_submissao)
    submissao = fonte[inicio_submissao:fim_submissao]

    assert "ACTION_SET_TEXT" in busca
    assert "principal.postDelayed(() -> submeterBuscaAposAtualizarCampo(aoEnviarBusca), 300L)" in busca
    assert busca.index("ACTION_SET_TEXT") < busca.index("submeterBuscaAposAtualizarCampo")
    assert "tecladoDeBuscaVisivel()" not in busca
    assert submissao.index("tecladoDeBuscaVisivel()") < submissao.index("acionarBotaoDeBusca(raiz)")
    assert "obterRaizDoAppAlvo()" in submissao
    assert "acionarBotaoDeBusca(raiz)" in submissao
    assert "acionarAcaoDeBuscaDoIme()" in submissao
    assert "ACTION_IME_ENTER" in submissao
    assert "confirmarEnvioDaBusca(tecladoVisivelAntes, acaoAceita, aoEnviarBusca)" in submissao
    assert "dispatchGesture" not in busca + submissao
    assert "coordenadas" in submissao


def test_resultados_musicais_ambiguos_perguntam_e_so_clicam_escolha_ordinal():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    listener = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    choice = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")
    voz = (ROOT / "src/lib/vozAndroid.ts").read_text(encoding="utf-8")

    inicio = acessibilidade.index("private void selecionarResultadoDaBusca(")
    fim = acessibilidade.index("private List<String> assinaturaDosResultados", inicio)
    selecionar = acessibilidade[inicio:fim]
    inicio_pergunta = acessibilidade.index("private void solicitarEscolhaResultado(")
    fim_pergunta = acessibilidade.index("private void limparEscolhaResultadoPendente", inicio_pergunta)
    pergunta = acessibilidade[inicio_pergunta:fim_pergunta]
    assert "MediaResultChoice.shouldAskBeforeClick(correspondencias.size()," in selecionar
    assert "escolhaExplicita || selecaoAutomaticaAutorizada" in selecionar
    assert selecionar.index("solicitarEscolhaResultado") < selecionar.index("performAction(AccessibilityNodeInfo.ACTION_CLICK)")
    assert "consultaMediaAguardandoEscolha = termo" in pergunta
    assert "assinaturasResultadosAguardandoEscolha = new ArrayList<>(assinaturas)" in pergunta
    assert "Ainda não selecionei nenhuma faixa." in pergunta
    assert "listaDeResultados.append(ordinais[i])" in pergunta
    assert "tituloDoResultado(resultados.get(i)" in pergunta
    # 0.105.90: o sucesso confirmado deixou de narrar passo a passo; a pergunta
    # ordinal continua anunciando a ordem e o título de cada opção.
    assert "Qual você quer? Diga " in acessibilidade
    assert "nomeCurto" in acessibilidade and "Tocando " in acessibilidade
    assert "reportMediaChoicePending()" in pergunta
    assert "anunciarEscolhaResultado(mensagem, requestId)" in pergunta
    assert "performAction(AccessibilityNodeInfo.ACTION_CLICK)" not in pergunta
    inicio_resposta = acessibilidade.index("private void processarEscolhaResultadoPendente(")
    fim_resposta = acessibilidade.index("private void selecionarResultadoDaBusca(", inicio_resposta)
    resposta_ordinal = acessibilidade[inicio_resposta:fim_resposta]
    assert "assinaturasResultadosAguardandoEscolha.size()" not in resposta_ordinal
    assert "canReevaluateCurrentQuery(consultaMediaAtual" in resposta_ordinal
    assert "escolha_ordinal_reavalia_lista_atual_" in resposta_ordinal
    assert "pesquisarMusica(" not in resposta_ordinal
    assert "MAX_TENTATIVAS_CONFIRMACAO_RESULTADO" in acessibilidade
    assert "selecao_nao_confirmada_busca_visivel" in acessibilidade
    assert "selecao_nao_confirmada_sem_player" in acessibilidade
    assert "lista_reavaliada_apos_mudanca" in selecionar
    assert "apliquei a escolha ordinal explícita" in selecionar
    assert "A lista de resultados mudou desde que perguntei." not in selecionar
    assert "raiz.refresh()" in selecionar
    assert "MAX_TENTATIVAS_LISTA_MIDIA" in selecionar
    # 0.105.92: a fala de falha é curta; o compromisso de não repetir a busca
    # continua garantido pelo próprio fluxo (sem nova chamada de busca).
    assert "Não consegui abrir a música agora, senhor." in selecionar
    inicio_proxima = acessibilidade.index("private void buscarProximaOpcaoMedia(")
    fim_proxima = acessibilidade.index("private void buscarOpcaoDaConsulta(", inicio_proxima)
    proxima = acessibilidade[inicio_proxima:fim_proxima]
    assert "selecionarResultadoDaBusca" in proxima
    assert "pesquisarMusica(" not in proxima
    assert "requestedIndex(chave)" in acessibilidade
    assert "isSelectionCommand(command)" in listener
    assert "aguardando_escolha_resultado" in listener
    assert "requestedIndex" in choice and "shouldAskBeforeClick" in choice
    assert "isAnyMusicRequest" in choice
    assert "pedido_qualquer_musica_auto" in acessibilidade
    assert 'buscarEIniciarMusica("musica", requestId, comando, true)' in acessibilidade
    assert "playlist_reproduzir_tudo_aceito" in acessibilidade
    assert "acionarReproduzirTudoSeDisponivel" in acessibilidade
    assert "isRepeatSearchCommand" in choice
    assert "busca_anterior_repetida" in acessibilidade
    # 0.105.92: a fala de falha ficou curta; o detalhe técnico vive no journal.
    assert "Não consegui abrir a música agora, senhor." in acessibilidade
    assert "asksBeforeClickingWhenSeveralResultsExistAndParsesExplicitOrdinalChoices" in unidade
    assert "repeatsThePreviousSearchOnlyForExplicitRetryPhrases" in unidade
    assert "[resultadoDoEvento, resultadoFinalAnterior]" in voz


def test_selecao_nao_clica_na_entrada_da_busca_nem_em_eco_da_consulta():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    choice = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    diario = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/VoiceDiagnosticJournal.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    inicio = acessibilidade.index("private void selecionarResultadoDaBusca(")
    fim = acessibilidade.index("private List<String> assinaturaDosResultados", inicio)
    selecionar = acessibilidade[inicio:fim]
    inicio_coleta = acessibilidade.index("private void coletarResultadosCorrespondentes(")
    fim_coleta = acessibilidade.index("private boolean controlePausarVisivel()", inicio_coleta)
    coleta = acessibilidade[inicio_coleta:fim_coleta]

    assert "if (tecladoDeBuscaVisivel() || sugestoesDeBuscaVisiveis())" in selecionar
    assert "entrada_busca_ainda_visivel_sem_clique" in selecionar
    assert "lista_nao_confirmada_sem_clique" in selecionar
    assert selecionar.index("entrada_busca_ainda_visivel_sem_clique") < selecionar.index("obterRaizDoAppAlvo()")
    assert "correspondencias.size() == 1 && !escolhaExplicita && !selecaoAutomaticaAutorizada" in selecionar
    assert selecionar.index("correspondencias.size() == 1") < selecionar.index("performAction(AccessibilityNodeInfo.ACTION_CLICK)")
    assert "MediaResultChoice.isQueryEchoCandidate(rotuloDoNo(no), termo)" in coleta
    assert "MediaResultChoice.isQueryEchoCandidate(rotuloDoNo(candidato), termo)" in coleta
    assert "static boolean isQueryEchoCandidate(String label, String query)" in choice
    assert "rejectsQueryEchoAsVideoCandidate" in unidade
    assert "a busca foi enviada, mas a interface continuou exibindo teclado/sugestões de busca" in diario


def test_lista_de_musicas_e_reconhecida_por_estrutura_sem_exigir_termo_no_titulo():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    choice = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    inicio = acessibilidade.index("private void selecionarResultadoDaBusca(")
    fim = acessibilidade.index("private List<String> assinaturaDosResultados", inicio)
    selecionar = acessibilidade[inicio:fim]
    inicio_coleta = acessibilidade.index("private void coletarResultadosEstruturais(")
    fim_coleta = acessibilidade.index("private void coletarResultadosCorrespondentes(", inicio_coleta)
    estrutural = acessibilidade[inicio_coleta:fim_coleta]

    assert "coletarResultadosEstruturais(raiz, chaveTermo, correspondencias" in selecionar
    assert "listaEstrutural = !correspondencias.isEmpty()" in selecionar
    assert selecionar.index("coletarResultadosEstruturais") < selecionar.index("coletarResultadosCorrespondentes")
    assert "lista_musicas_reconhecida_por_estrutura" in selecionar
    assert "tituloDoResultado(resultadoVisivel, chaveTermo)" in selecionar
    assert "tituloDoResultado(resultado, chaveTermo)" in selecionar
    assert "tituloDoResultado(resultados.get(i), normalizar(termo))" in acessibilidade
    assert "private String tituloDoResultado(AccessibilityNodeInfo no, String chaveTermo)" in acessibilidade
    assert "MediaResultChoice.isVideoMetadataLine(rotuloDoNo(no))" in estrutural
    assert "MediaResultChoice.isVideoTitleCandidate(" in estrutural
    assert "adicionarResultadoUnico(candidato, encontrados)" in estrutural
    assert "static boolean isVideoMetadataLine(String label)" in choice
    assert "static boolean isVideoTitleCandidate(String label, String query)" in choice
    assert "recognizesVideoListStructureRegardlessOfQueryText" in unidade


def test_confirmacao_de_player_inclui_aba_de_notificacoes_e_limita_varredura():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")

    inicio = acessibilidade.index("private boolean controlePausarVisivel()")
    fim = acessibilidade.index("private void concluirComandoMedia(", inicio)
    controle = acessibilidade[inicio:fim]
    inicio_titulo = acessibilidade.index("private String tituloDoResultado(")
    fim_titulo = acessibilidade.index("private void solicitarEscolhaResultado(", inicio_titulo)
    titulo = acessibilidade[inicio_titulo:fim_titulo]

    assert "contemControlePausarNaRaiz(obterRaizDoAppAlvo())" in controle
    assert "contemControlePausarNaJanelaDeNotificacao()" in controle
    assert "AccessibilityWindowInfo.TYPE_SYSTEM" in controle
    assert "MAX_NOS_TITULO" in titulo and "profundidade > 10" in titulo
    assert "if (MediaResultChoice.isVideoTitleCandidate(proprio, chaveTermo)) return proprio;" in titulo
    assert "player_fora_da_arvore_acessivel" in acessibilidade


def test_confirmacao_de_reproducao_em_segundo_plano_usa_audio_observavel_e_nao_toque():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    verificacao = acessibilidade[acessibilidade.index("private void verificarResultadoTocado("):]
    verificacao = verificacao[:verificacao.index("private boolean acionarReproduzirTudoSeDisponivel()")]

    assert "midiaAtivaAntesDoClique = audioDeMidiaAtivo();" in acessibilidade
    assert "audio.isMusicActive()" in acessibilidade
    assert "boolean audioIniciadoAposToque = audioDeMidiaAtivo() && !midiaAtivaAntesDoClique;" in verificacao
    assert "boolean confirmadoPeloAudio = cliqueAceito && !tecladoVisivel && !sugestoesVisiveis" in verificacao
    assert "reproducao_confirmada_por_audio_em_segundo_plano" in verificacao
    # A abertura da página do vídeo só é aceita como abertura, nunca como áudio confirmado.
    assert "pagina_video_aberta_sem_player_acessivel" in verificacao
    assert "não consigo afirmar que o áudio já começou" in verificacao
    # O áudio só confirma quando começa depois deste toque.
    assert "!midiaAtivaAntesDoClique" in verificacao


def test_releitura_unica_antes_do_clique_evita_atraso_de_dez_ciclos():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    bloco = acessibilidade[acessibilidade.index("// Um único candidato logo após o envio"):]
    bloco = bloco[:bloco.index("if (indiceDesejado == 0 && MediaResultChoice.shouldAskBeforeClick(")]

    assert "&& tentativa == 0) {" in bloco
    assert "MAX_TENTATIVAS_LISTA_MIDIA) {" not in bloco


def test_duracao_falada_nao_e_tratada_como_titulo_de_musica():
    escolha = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    assert "static boolean isDurationLabel(String label)" in escolha
    assert "minuto|minutos|segundo|segundos" in escolha
    assert "isDurationLabel(titulo)" in escolha
    assert "MediaResultChoice.isDurationLabel(\"2 minutos e 49 segundos\")" in unidade
    assert "MediaResultChoice.isVideoTitleCandidate(\"2 minutos e 49 segundos\", \"colocar 300 no 7\")" in unidade


def test_playlist_por_nome_e_modo_aleatorio_sem_coordenadas():
    escolha = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    escuta = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    assert "static boolean isPlaylistRequest(String normalized)" in escolha
    assert "static String playlistName(String frase)" in escolha
    assert "static boolean playlistShuffle(String normalized)" in escolha
    assert "if (MediaResultChoice.isPlaylistRequest(command)) return true;" in escuta

    bloco = acessibilidade[acessibilidade.index("private void iniciarPlaylist("):]
    bloco = bloco[:bloco.index("private boolean abrirAbaBiblioteca(")]
    assert "if (MediaResultChoice.isPlaylistRequest(chave))" in acessibilidade
    assert "encontrarItemDePlaylist(raiz, nome)" in bloco
    assert "playlist_pedido_recebido" in bloco and "playlist_nao_encontrada" in bloco
    assert "ACTION_CLICK" in bloco
    assert "dispatchGesture" not in bloco and "GestureDescription" not in bloco

    reproducao = acessibilidade[acessibilidade.index("private void reproduzirPlaylistAberta("):]
    reproducao = reproducao[:reproducao.index("private void confirmarPlaylist(")]
    for rotulo in ('"Aleatório"', '"Shuffle"', '"Reproduzir tudo"'):
        assert rotulo in reproducao
    assert "playlist_reproducao_confirmada_pelo_audio" in acessibilidade
    assert "playlist_reproducao_confirmada_pelo_player" in acessibilidade
    assert "playlist_reproducao_nao_confirmada" in acessibilidade

    assert "parsesPlaylistRequestsByNameAndShuffle" in unidade
    assert "recommendationQuestionsAreNotTreatedAsSongNames" in unidade


def test_card_com_publico_ao_vivo_tambem_e_reconhecido_como_musica():
    escolha = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    assert "static boolean isVideoMetadataLine(String label)" in escolha
    for sinal in ('"assistindo"', '"watching"', '"ao vivo"', '"transmitindo"', '"premiere"'):
        assert sinal in escolha
    assert 'norm.contains("inscrito")' in escolha
    assert "recognizesCardsThatShowLiveViewersInsteadOfViewCounts" in unidade
    assert 'isVideoMetadataLine("Marília Mendonça ✓ · 77 assistindo")' in unidade


def test_nome_de_musica_sem_verbo_vira_busca_apenas_na_conversa_do_youtube():
    escolha = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    escuta = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    assert "static boolean isBareMediaName(String normalized)" in escolha
    assert 'iniciosDeConversa' in escolha
    assert "if (!pedidoMidia && conversaMidia && MediaResultChoice.isBareMediaName(normalized))" in escuta
    assert '"consulta_de_midia_por_nome"' in escuta
    assert "acceptsSongNameWithoutVerbOnlyInsideYoutubeMediaConversation" in unidade


def test_fechamento_inesperado_fica_registrado_para_diagnostico_sem_logcat():
    guarda = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisCrashGuard.java").read_text(encoding="utf-8")
    diario = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/VoiceDiagnosticJournal.java").read_text(encoding="utf-8")
    atividade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    escuta = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")

    assert "setDefaultUncaughtExceptionHandler" in guarda
    assert "static void install(Context context)" in guarda
    assert "JarvisCrashGuard.install(this);" in atividade
    assert "JarvisCrashGuard.install(this);" in acessibilidade
    assert "JarvisCrashGuard.install(this);" in escuta
    assert "Último fechamento inesperado registrado" in diario
    assert "JarvisCrashGuard.ultimoFechamento(context)" in diario
    # A classificação ajuda a separar OOM/ANR de exceção de nó reciclado.
    assert "OutOfMemoryError" in guarda and "StackOverflowError" in guarda and "NullPointerException" in guarda


def test_falha_interna_da_media_nao_derruba_o_servico():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    assert "private void selecionarResultadoDaBuscaInterno(" in acessibilidade
    assert "private void verificarResultadoTocadoInterno(" in acessibilidade
    assert "falha_interna_recuperada_selecao" in acessibilidade
    assert "falha_interna_recuperada_confirmacao" in acessibilidade
    assert "catch (Throwable erro)" in acessibilidade


def test_prateleiras_de_canal_nao_viram_faixas_da_lista():
    escolha = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/MediaResultChoice.java").read_text(encoding="utf-8")
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    unidade = (ANDROID / "src/test/java/com/vitoralexandre/jarvis/MediaSearchQueryTest.java").read_text(encoding="utf-8")

    assert "static boolean isNavigationOrShelfLabel(String label)" in escolha
    assert "acessar o canal" in escolha and "canais de collab" in escolha
    assert "isNavigationOrShelfLabel(norm)" in escolha
    assert "removerResultadosDuplicadosPorTitulo(correspondencias, chaveTermo)" in acessibilidade
    assert "rejectsChannelShelvesAndPlayerActionsAsSongTitles" in unidade


def test_lista_ordinal_so_fica_pendente_quando_foi_anunciada_e_escuta_esta_ativa():
    acessibilidade = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    listener = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisListeningService.java").read_text(encoding="utf-8")
    inicio = acessibilidade.index("private void solicitarEscolhaResultado(")
    fim = acessibilidade.index("private void limparEscolhaResultadoPendente", inicio)
    pergunta = acessibilidade[inicio:fim]

    assert "if (!JarvisListeningService.reportMediaChoicePending())" in pergunta
    assert "lista_ordinal_sem_escuta_ativa" in pergunta
    bloco_sem_escuta = pergunta[pergunta.index("if (!JarvisListeningService.reportMediaChoicePending())"):pergunta.index("if (!anunciarEscolhaResultado(mensagem, requestId))")]
    assert "limparEscolhaResultadoPendente();" in bloco_sem_escuta
    assert "pedidoMediaId = null;" in bloco_sem_escuta
    assert "if (!anunciarEscolhaResultado(mensagem, requestId))" in pergunta
    assert "lista_ordinal_voz_offline_indisponivel" in pergunta
    assert "Ainda não selecionei nenhuma faixa." in pergunta
    assert "private boolean anunciarEscolhaResultado(" in acessibilidade
    assert "leitor.speak(mensagem, TextToSpeech.QUEUE_FLUSH, null, utteranceId)" in acessibilidade
    assert "JarvisListeningService.pauseForAssistantSpeech(this)" in acessibilidade
    assert "JarvisListeningService.resumeAfterAssistantSpeech(this)" in acessibilidade
    assert "lista_ordinal_anunciada" in acessibilidade
    assert "lista_ordinal_anuncio_falhou" in acessibilidade
    assert "static boolean reportMediaChoicePending()" in listener
    assert "!service.conversationMode || !service.recognitionRequested" in listener
    assert "static void reportMediaChoiceUnavailable()" in listener
    assert "nenhum resultado selecionado" in listener


def test_painel_de_notificacoes_e_teclados_nao_encerram_conversa_com_app():
    fonte = (ANDROID / "src/main/java/com/vitoralexandre/jarvis/JarvisAccessibilityService.java").read_text(encoding="utf-8")
    conferir = fonte[fonte.index("private void conferirAppAlvo()"):fonte.index("private boolean pacoteDeJanelaTransitoria")]
    janela = fonte[fonte.index("private boolean pacoteDeJanelaTransitoria"):fonte.index("private String nomeDoApp")]
    assert "if (pacoteDeJanelaTransitoria(atual)) return;" in conferir
    assert '"com.android.systemui"' in janela
    assert '"com.google.android.permissioncontroller"' in janela
    assert '"com.android.permissioncontroller"' in janela
    assert '"com.google.android.inputmethod.latin"' in janela
    assert '"com.samsung.android.honeyboard"' in janela
    # O escopo de segurança continua: um terceiro app real diferente não é ignorado.
    assert "!pacoteAlvo.equals(atual)" in conferir
    assert "encerrarSessaoNaUi(motivo)" in conferir
