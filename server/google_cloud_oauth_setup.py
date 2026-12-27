"""Provision a Desktop OAuth client through the owner's Google Cloud Console.

Desktop provisioning uses the dedicated JARVIS Chrome profile via local CDP.
Android runtimes can create a project through a narrowly scoped Accessibility
flow, then hand OAuth client setup to the native browser. No browser cookies are
read/exported; sign-in/MFA and consent stay visible.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from . import chrome_cdp, google_oauth

PORT = chrome_cdp.PORTA_PADRAO
CLIENT_ID_RE = re.compile(r"\b\d{6,}-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com\b")
PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
CLIENT_NAME = "JARVIS Desktop"
CONSOLE_HOST = "console.cloud.google.com"
_DIAGNOSTICO_MEMORIA_LOCK = threading.Lock()
_DIAGNOSTICO_MEMORIA: dict[str, Any] = {}
_DIAGNOSTICO_MEMORIA_EXPIRA_EM = 0.0
_DIAGNOSTICO_MEMORIA_TIMER: threading.Timer | None = None


def _expirar_diagnostico_memoria(expira_em: float) -> None:
    global _DIAGNOSTICO_MEMORIA_EXPIRA_EM, _DIAGNOSTICO_MEMORIA_TIMER
    with _DIAGNOSTICO_MEMORIA_LOCK:
        if _DIAGNOSTICO_MEMORIA_EXPIRA_EM == expira_em and time.time() >= expira_em:
            _DIAGNOSTICO_MEMORIA.clear()
            _DIAGNOSTICO_MEMORIA_EXPIRA_EM = 0.0
            _DIAGNOSTICO_MEMORIA_TIMER = None


class GoogleCloudSetupError(RuntimeError):
    """Safe description of a provisioning step that needs attention."""


def em_termux() -> bool:
    """Runtime hint set by scripts/termux-start.sh; PREFIX is a fallback."""
    prefix = (os.getenv("PREFIX") or "").lower()
    return os.getenv("JARVIS_TERMUX") == "1" or "com.termux" in prefix


def em_android_integrado() -> bool:
    """The APK sets this before importing the embedded Python backend."""
    return os.getenv("JARVIS_ANDROID_APP") == "1"


def _url_google_permitida(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return (
            parts.scheme == "https"
            and parts.hostname in {CONSOLE_HOST, "accounts.google.com"}
            and parts.username is None
            and parts.password is None
            and parts.port is None
        )
    except ValueError:
        return False


def termux_open_url(url: str) -> bool:
    """Use Termux's Android intent bridge for an allowlisted Google URL."""
    if not _url_google_permitida(url):
        return False
    candidates = [os.getenv("JARVIS_TERMUX_OPEN_URL"), shutil.which("termux-open-url"), "/data/data/com.termux/files/usr/bin/termux-open-url"]
    command = next((item for item in candidates if item and Path(item).is_file()), None)
    if not command:
        return False
    try:
        completed = subprocess.run([command, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False)
        return completed.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def android_integrado_open_url(url: str) -> bool:
    """Ask the foreground APK Activity to open an allowlisted Google URL."""
    if not _url_google_permitida(url):
        return False
    try:
        from java import jclass  # type: ignore[import-not-found]
        activity = jclass("com.vitoralexandre.jarvis.MainActivity")
        return bool(activity.abrirUrlGoogle(url))
    except Exception:
        return False


def abrir_url_android(url: str) -> bool:
    """Open Google in Android through the bridge belonging to this runtime."""
    if em_termux():
        return termux_open_url(url)
    if em_android_integrado():
        return android_integrado_open_url(url)
    return False


def _estado_android_projeto(accessibility: Any, *, use_cached_on_disconnect: bool = False) -> dict[str, Any]:
    """Read and cache only this attempt's redacted diagnostics in local process memory."""
    global _DIAGNOSTICO_MEMORIA_EXPIRA_EM, _DIAGNOSTICO_MEMORIA_TIMER
    try:
        estado = json.loads(str(accessibility.estadoCriacaoProjetoGoogle()))
        if not isinstance(estado, dict):
            return {}
    except (TypeError, ValueError, json.JSONDecodeError, AttributeError):
        estado = {}
    diagnostico = str(estado.get("diagnostics") or "")
    with _DIAGNOSTICO_MEMORIA_LOCK:
        if _DIAGNOSTICO_MEMORIA_EXPIRA_EM and _DIAGNOSTICO_MEMORIA_EXPIRA_EM <= time.time():
            if _DIAGNOSTICO_MEMORIA_TIMER is not None:
                _DIAGNOSTICO_MEMORIA_TIMER.cancel()
            _DIAGNOSTICO_MEMORIA_TIMER = None
            _DIAGNOSTICO_MEMORIA.clear()
            _DIAGNOSTICO_MEMORIA_EXPIRA_EM = 0.0
        if diagnostico:
            stage = diagnostico.split(";", 1)[0]
            new_attempt = stage == "stage=SESSION" and estado.get("status") == "starting"
            if new_attempt or _DIAGNOSTICO_MEMORIA_EXPIRA_EM <= time.time():
                if _DIAGNOSTICO_MEMORIA_TIMER is not None:
                    _DIAGNOSTICO_MEMORIA_TIMER.cancel()
                if new_attempt:
                    _DIAGNOSTICO_MEMORIA.clear()
                _DIAGNOSTICO_MEMORIA_EXPIRA_EM = time.time() + 24 * 60 * 60
                _DIAGNOSTICO_MEMORIA_TIMER = threading.Timer(
                    24 * 60 * 60, _expirar_diagnostico_memoria, args=(_DIAGNOSTICO_MEMORIA_EXPIRA_EM,)
                )
                _DIAGNOSTICO_MEMORIA_TIMER.daemon = True
                _DIAGNOSTICO_MEMORIA_TIMER.start()
            _DIAGNOSTICO_MEMORIA.clear()
            _DIAGNOSTICO_MEMORIA.update(estado)
        elif use_cached_on_disconnect and estado.get("status") == "unavailable" \
                and _DIAGNOSTICO_MEMORIA and _DIAGNOSTICO_MEMORIA_EXPIRA_EM > time.time():
            return dict(_DIAGNOSTICO_MEMORIA)
    return estado


_DIAGNOSTICO_LOCAL_RE = re.compile(r"^[A-Za-z0-9_.,:;|=@-]{1,3000}$")


def _diagnostico_em_etapas(diagnostico: str) -> list[tuple[str, str]]:
    trace = diagnostico.split(";trace=", 1)[1] if ";trace=" in diagnostico else ""
    return [
        (stage, outcome)
        for stage, outcome in re.findall(r"([A-Z_]+):([A-Z_]+)@\d+x\d+", trace)
    ]


def _analisar_diagnostico_local(estado: dict[str, Any]) -> str:
    diagnostico = str(estado.get("diagnostics") or "")
    eventos = _diagnostico_em_etapas(diagnostico)
    etapas = {(stage, outcome) for stage, outcome in eventos}
    if ("ACTIVE_WINDOW", "MISSING") in etapas and not any(stage == "ACTIVE_WINDOW" and outcome == "AVAILABLE" for stage, outcome in eventos):
        return "A Acessibilidade não recebeu uma janela ativa do navegador durante as tentativas."
    if ("ACTIVE_WINDOW", "NOT_DETECTED") in etapas and not any(stage == "ACTIVE_WINDOW" and outcome == "AVAILABLE" for stage, outcome in eventos):
        return "O navegador não foi reconhecido como janela ativa pelo serviço de Acessibilidade."
    if ("CLOUD_PAGE", "NOT_DETECTED") in etapas and not ("CLOUD_PAGE", "DETECTED") in etapas:
        return "O navegador abriu, mas o texto acessível não confirmou uma página do Google Cloud Console."
    if ("CREATE_FORM", "NOT_DETECTED") in etapas and not ("CREATE_FORM", "DETECTED") in etapas:
        return "A página do Cloud foi reconhecida, mas o formulário de criação de projeto não apareceu na árvore acessível."
    if ("OCR_CAPTURE", "FAILED") in etapas:
        return "A captura temporária para OCR falhou; o campo não pôde ser comparado visualmente."
    if ("OCR_MATCH", "NOT_MATCHED") in etapas and ("CREATE_FORM", "DETECTED") in etapas:
        return "A página e o formulário foram reconhecidos, mas Acessibilidade e OCR não encontraram uma correspondência única e segura para o campo Nome do projeto."
    if ("ACCESSIBILITY_FIELD", "AMBIGUOUS") in etapas or ("OCR_MATCH", "AMBIGUOUS") in etapas:
        return "Mais de um alvo possível apareceu; o agente parou por ambiguidade, sem selecionar um campo."
    if ("SET_TEXT", "REJECTED") in etapas:
        return "O campo seguro foi encontrado, mas o Chrome recusou a ação de preenchimento."
    if ("READBACK", "NOT_MATCHED") in etapas:
        return "O campo foi localizado, mas a leitura de volta não confirmou exatamente o nome solicitado."
    if ("CREATE_BUTTON", "NONE") in etapas or ("CREATE_BUTTON", "AMBIGUOUS") in etapas:
        return "O nome foi verificado, mas não havia exatamente um botão Criar acessível e seguro para continuar."
    if not eventos:
        return "O serviço não produziu etapas do fluxo; confira se a Acessibilidade estava conectada."
    return "O fluxo parou em uma etapa não classificada; consulte o trace e o arquivo local para ver a sequência observada."


def _com_diagnostico_local(mensagem: str, estado: dict[str, Any]) -> str:
    """Append the rule-based diagnosis and local report link, not the private page text."""
    diagnostico = str(estado.get("diagnostics") or "")
    if not _DIAGNOSTICO_LOCAL_RE.fullmatch(diagnostico):
        diagnostico = ""
    if not diagnostico:
        return mensagem
    partes = [mensagem, _analisar_diagnostico_local(estado)]
    partes.append(
        "Diagnóstico local: etapas/códigos, texto visível do Cloud Console, "
        "valor do campo Nome do projeto e IDs de recurso ficam somente no aparelho; "
        "senhas, códigos MFA, tokens e cookies não são registrados."
    )
    arquivo = str(estado.get("diagnostics_file") or "").strip()
    if arquivo and len(arquivo) < 300:
        partes.append(f"Arquivo temporário privado (limpeza programada para 24 h; se o serviço for encerrado, remoção ao reconectar): {arquivo}")
    partes.append("Relatório completo no mesmo aparelho: /api/google-cloud/diagnostico/relatorio")
    partes.append("Resumo técnico (códigos/tempos/contagens): " + diagnostico)
    return "\n".join(partes)


def android_integrado_diagnostico_atual() -> dict[str, Any]:
    """Live, redacted progress snapshot for the same-device UI narrator."""
    if not em_android_integrado():
        return {"active": False, "status": "not_android_integrated", "stage": "", "outcome": ""}
    try:
        from java import jclass  # type: ignore[import-not-found]
        accessibility = jclass("com.vitoralexandre.jarvis.JarvisAccessibilityService")
        estado = _estado_android_projeto(accessibility, use_cached_on_disconnect=True)
    except Exception:
        estado = {}
    diagnostico = str(estado.get("diagnostics") or "")
    stage_match = re.search(r"(?:^|;)stage=([A-Z_]+);outcome=([A-Z_]+)", diagnostico)
    status = str(estado.get("status") or "unavailable")
    snapshot = {
        "active": status in {"starting", "waiting_browser", "waiting_for_signin", "waiting_for_console", "locating_project_field", "filling_project_name", "creating_project", "waiting_for_project_id"},
        "status": status,
        "stage": stage_match.group(1) if stage_match else "",
        "outcome": stage_match.group(2) if stage_match else "",
        "message": str(estado.get("message") or "")[:500],
        "diagnostics": diagnostico if _DIAGNOSTICO_LOCAL_RE.fullmatch(diagnostico) else "",
    }
    return snapshot


def android_integrado_relatorio_local() -> dict[str, Any]:
    """Return the explicit on-device report view, never used as an AI prompt."""
    if not em_android_integrado():
        return {"available": False, "reason": "not_android_integrated"}
    try:
        from java import jclass  # type: ignore[import-not-found]
        accessibility = jclass("com.vitoralexandre.jarvis.JarvisAccessibilityService")
        estado = _estado_android_projeto(accessibility, use_cached_on_disconnect=True)
    except Exception:
        estado = {}
    return {
        "available": bool(estado),
        "status": str(estado.get("status") or "unavailable"),
        "diagnostics": str(estado.get("diagnostics") or ""),
        "screen_text": str(estado.get("screen_text") or "")[:12_000],
        "project_name_value": str(estado.get("project_name_value") or "")[:120],
        "project_id": str(estado.get("observed_project_id") or "")[:120],
        "resource_ids": [str(value)[:160] for value in estado.get("resource_ids", [])[:12]]
            if isinstance(estado.get("resource_ids"), list) else [],
        "diagnostics_file": str(estado.get("diagnostics_file") or "")[:300],
    }


def android_integrado_criar_projeto(nome_projeto: str, *, timeout_seconds: int = 480) -> str:
    """Create a Google Cloud project via the foreground APK's scoped Accessibility flow.

    The user must already have confirmed `google.oauth_conectar`. Google sign-in
    and MFA are never filled by JARVIS; only the project-name field and the
    uniquely labeled Create button on the Cloud Console project form are touched.
    Google generates the unique Project ID, which is read back from visible UI.
    """
    nome = (nome_projeto or "").strip()
    if not 4 <= len(nome) <= 30 or "\n" in nome or "\r" in nome:
        raise GoogleCloudSetupError("O nome do novo projeto precisa ter de 4 a 30 caracteres.")
    if not 60 <= timeout_seconds <= 900:
        raise GoogleCloudSetupError("O limite de espera para criação do projeto precisa ficar entre 60 e 900 segundos.")
    try:
        from java import jclass  # type: ignore[import-not-found]
        accessibility = jclass("com.vitoralexandre.jarvis.JarvisAccessibilityService")
    except Exception as exc:
        raise GoogleCloudSetupError("A ponte de Acessibilidade/Android não está disponível neste runtime.") from exc
    if not bool(accessibility.iniciarCriacaoProjetoGoogle(nome)):
        estado = _estado_android_projeto(accessibility)
        raise GoogleCloudSetupError(_com_diagnostico_local(
            "Ative o Serviço de Acessibilidade do JARVIS; ele é necessário para criar o projeto no Console. O JARVIS não tentou digitar nem clicar.",
            estado,
        ))
    abriu_console = android_integrado_open_url(f"https://{CONSOLE_HOST}/projectcreate")
    try:
        accessibility.registrarResultadoAberturaGoogle(bool(abriu_console))
    except Exception:
        pass
    if not abriu_console:
        accessibility.cancelarCriacaoProjetoGoogle()
        estado = _estado_android_projeto(accessibility)
        raise GoogleCloudSetupError(_com_diagnostico_local(
            "Não consegui abrir a página de criação do Google Cloud no navegador Android.", estado
        ))

    deadline = time.monotonic() + timeout_seconds
    try:
        ultimo_estado: dict[str, Any] = {}
        while time.monotonic() < deadline:
            status = _estado_android_projeto(accessibility)
            if status:
                ultimo_estado = status
            state = str(status.get("status") or "")
            message = str(status.get("message") or "")
            if state == "complete":
                return validar_project_id(str(status.get("project_id") or ""))
            if state in {"error", "timeout", "unavailable", "cancelled"}:
                raise GoogleCloudSetupError(_com_diagnostico_local(
                    message or "A automação assistida do Cloud Console foi interrompida sem confirmar a criação.",
                    status,
                ))
            time.sleep(0.8)
        latest = _estado_android_projeto(accessibility) or ultimo_estado
        raise GoogleCloudSetupError(_com_diagnostico_local(
            str(latest.get("message") or "A criação do projeto excedeu o tempo de espera; confira o Cloud Console antes de tentar novamente."),
            latest,
        ))
    finally:
        try:
            accessibility.cancelarCriacaoProjetoGoogle()
        except Exception:
            pass


def cancelar_criacao_projeto_android() -> dict[str, Any]:
    """Stop the integrated APK's pending Cloud Console automation, if any.

    The chat's AbortSignal only closes its HTTP wait; it does not interrupt a
    synchronous handler running in `asyncio.to_thread`. This native cancellation
    flips the Accessibility state first, causing its polling loop to exit before
    it can fill/click any later control.
    """
    if not em_android_integrado():
        return {"cancelled": False, "reason": "not_android_integrated"}
    try:
        from java import jclass  # type: ignore[import-not-found]
        accessibility = jclass("com.vitoralexandre.jarvis.JarvisAccessibilityService")
        cancelled = bool(accessibility.cancelarCriacaoProjetoGoogle())
        return {
            "cancelled": cancelled,
            "reason": "cancel_requested" if cancelled else "no_active_project_automation",
        }
    except Exception:
        return {"cancelled": False, "reason": "android_bridge_unavailable"}


def validar_project_id(project_id: str) -> str:
    project_id = (project_id or "").strip()
    if not PROJECT_ID_RE.fullmatch(project_id):
        raise GoogleCloudSetupError("Informe o Project ID exato do projeto Google Cloud existente, não o nome de exibição nem o número.")
    return project_id


def _chrome_bin() -> str | None:
    candidates = [
        shutil.which("google-chrome"), shutil.which("google-chrome-stable"),
        shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("chrome"),
    ]
    if os.name == "nt":
        local = os.getenv("LOCALAPPDATA", "")
        pf = os.getenv("ProgramFiles", r"C:\Program Files")
        pf86 = os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")
        candidates += [
            str(Path(pf) / "Google/Chrome/Application/chrome.exe"),
            str(Path(pf86) / "Google/Chrome/Application/chrome.exe"),
            str(Path(local) / "Google/Chrome/Application/chrome.exe"),
        ]
    return next((str(item) for item in candidates if item and Path(item).is_file()), None)


def _start_controlled_chrome(project_id: str) -> None:
    executable = _chrome_bin()
    if not executable:
        raise GoogleCloudSetupError("Não achei Chrome/Chromium para abrir o perfil controlado do JARVIS.")
    from . import dados as dados_locais

    profile = dados_locais.PROJETO / "perfil-cdp"
    profile.mkdir(parents=True, exist_ok=True)
    url = f"https://{CONSOLE_HOST}/auth/clients?{urlencode({'project': project_id})}"
    command = [
        executable, f"--user-data-dir={profile}", f"--remote-debugging-port={PORT}",
        "--no-first-run", "--no-default-browser-check", "--disable-sync",
        "--disable-extensions", "--disable-background-networking",
        "--disable-component-update", "--disable-default-apps", "--no-service-autorun", url,
    ]
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise GoogleCloudSetupError(f"Não consegui abrir o Chrome controlado ({type(exc).__name__}).") from exc
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if chrome_cdp.porta_aberta(PORT):
            return
        time.sleep(0.25)
    raise GoogleCloudSetupError("O Chrome abriu, mas a porta local de controle não iniciou.")


def _state(session: Any) -> dict[str, Any]:
    expression = """(() => ({url:location.href,title:document.title||'',text:(document.body?.innerText||'').slice(0,10000),ready:document.readyState}))()"""
    value = session.javascript(expression, segundos_limite=5)
    return value if isinstance(value, dict) else {}


def _selected_project_id() -> str:
    """Return the active project from the controlled Cloud Console tab, if unique."""
    projects = set()
    for target in chrome_cdp.alvos(PORT):
        url = str(target.get("url") or "")
        if CONSOLE_HOST not in url:
            continue
        query = parse_qs(urlsplit(url).query)
        candidate = (query.get("project") or [""])[0]
        if PROJECT_ID_RE.fullmatch(candidate):
            projects.add(candidate)
    return next(iter(projects)) if len(projects) == 1 else ""


def _page_for_project(project_id: str, timeout: int = 600) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for target in chrome_cdp.alvos(PORT):
            url = str(target.get("url") or "")
            if (CONSOLE_HOST in url and f"project={project_id}" in url) or "accounts.google.com" in url:
                return target
        time.sleep(0.4)
    raise GoogleCloudSetupError("Não encontrei a aba do projeto no Chrome controlado. Entre no Google Cloud Console e tente de novo.")


def _eval(session: Any, source: str, *args: str) -> Any:
    encoded = ", ".join(json.dumps(value) for value in args)
    return session.javascript(f"(({source})({encoded}))", segundos_limite=8)


_JS_CLICK = r"""(needle) => {
  const n=s=>(s||'').replace(/\s+/g,' ').trim().toLowerCase();
  const visible=e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden'};
  const items=[...document.querySelectorAll('button,a,[role=button],[role=radio],[role=option],[role=combobox],mat-select,mat-option,label')].filter(visible);
  const exact=items.filter(e=>n(e.innerText||e.getAttribute('aria-label')||e.getAttribute('title'))===n(needle));
  let found=exact.length===1?exact[0]:null;
  if(!exact.length){const matches=items.filter(e=>n(e.innerText||e.getAttribute('aria-label')||e.getAttribute('title')).includes(n(needle)));if(matches.length===1)found=matches[0]}
  if(!found)return false;found.scrollIntoView({block:'center'});found.click();return true;
}"""

_JS_FILL = r"""(label,value) => {
  const n=s=>(s||'').replace(/\s+/g,' ').trim().toLowerCase();
  const vis=e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden'};
  const fields=[...document.querySelectorAll('input,textarea')].filter(vis);
  const labelOf=e=>n(e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.name||e.id||e.closest('label')?.innerText||e.parentElement?.innerText||'');
  const matches=fields.filter(e=>labelOf(e)===n(label));
  const el=matches.length===1?matches[0]:(matches.length?null:fields.find(e=>labelOf(e).includes(n(label))));
  if(!el)return false;const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
  const setter=Object.getOwnPropertyDescriptor(proto,'value').set;el.focus();setter.call(el,value);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));return el.value===value;
}"""


def _navigate(session: Any, project_id: str, route: str) -> None:
    url = f"https://{CONSOLE_HOST}/{route}?{urlencode({'project': project_id})}"
    session.chamar("Page.navigate", {"url": url})


def _wait_page(session: Any, timeout: int = 90) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        try:
            last = _state(session)
        except Exception:
            time.sleep(0.4)
            continue
        url = str(last.get("url") or "")
        if CONSOLE_HOST in url and last.get("ready") == "complete":
            return last
        time.sleep(0.4)
    return last


def _account_email(session: Any) -> str:
    expression = r"""(() => {
      const re=/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i;
      const nodes=[...document.querySelectorAll('[aria-label],[title]')];
      for(const el of nodes){const text=(el.getAttribute('aria-label')||'')+' '+(el.getAttribute('title')||'');if(/google account|account/i.test(text)){const m=text.match(re);if(m)return m[0]}}
      return '';
    })()"""
    try:
        value = session.javascript(expression, segundos_limite=5)
    except Exception:
        return ""
    return value.strip() if isinstance(value, str) else ""


def _configure_consent_basics(session: Any, project_id: str) -> None:
    """Fill Cloud's basic branding/audience/test-user setup when it is blank."""
    email = _account_email(session)
    _navigate(session, project_id, "auth/branding")
    state = _wait_page(session, 90)
    body = str(state.get("text") or "")
    if "get started" in body.lower():
        if not _eval(session, _JS_CLICK, "Get started"):
            raise GoogleCloudSetupError("A tela de branding pede Get started, mas não consegui selecionar esse botão com segurança.")
        state = _wait_page(session, 60)
        body = str(state.get("text") or "")
    labels = session.javascript("""[...document.querySelectorAll('input,textarea')].map(e=>(e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.name||e.id||e.closest('label')?.innerText||e.parentElement?.innerText||'').toLowerCase())""", segundos_limite=5)
    has_brand_form = isinstance(labels, list) and any(any(word in str(label) for word in ("app name", "application name", "support email", "contact information")) for label in labels)
    if has_brand_form:
        if not _eval(session, _JS_FILL, "App name", "JARVIS") and not _eval(session, _JS_FILL, "Application name", "JARVIS"):
            raise GoogleCloudSetupError("Não consegui preencher o nome do app na tela de branding.")
        if email:
            _eval(session, _JS_CLICK, "User support email")
            _eval(session, _JS_CLICK, email)
            _eval(session, _JS_FILL, "Developer contact information", email)
            _eval(session, _JS_FILL, "Email addresses", email)
        else:
            raise GoogleCloudSetupError("A tela de branding precisa do e-mail da conta Google autenticada. Entre no Chrome controlado e tente novamente.")
        if not (_eval(session, _JS_CLICK, "Save") or _eval(session, _JS_CLICK, "Continue") or _eval(session, _JS_CLICK, "Next")):
            raise GoogleCloudSetupError("Preenchi branding, mas não achei um botão único para salvar/continuar.")
        _wait_page(session, 60)

    _navigate(session, project_id, "auth/audience")
    state = _wait_page(session, 90)
    body = str(state.get("text") or "")
    if "external" in body.lower():
        _eval(session, _JS_CLICK, "External")
        _eval(session, _JS_CLICK, "Save")
        _wait_page(session, 45)
    state = _state(session)
    body = str(state.get("text") or "")
    if "test user" in body.lower() and not email:
        raise GoogleCloudSetupError("Não consegui identificar a conta autenticada para adicioná-la como test user. Entre no perfil Google do Chrome controlado e tente novamente.")
    if email and "test user" in body.lower() and email.lower() not in body.lower():
        if _eval(session, _JS_CLICK, "Add users"):
            _eval(session, _JS_FILL, "Email addresses", email)
            _eval(session, _JS_CLICK, "Add")
            _eval(session, _JS_CLICK, "Save")
            _wait_page(session, 45)


def _enable_api(session: Any, project_id: str, service: str, label: str) -> None:
    _navigate(session, project_id, f"apis/library/{service}")
    state = _wait_page(session, 90)
    body = str(state.get("text") or "")
    if not state or CONSOLE_HOST not in str(state.get("url") or ""):
        raise GoogleCloudSetupError(f"A página da API {label} não carregou no Console.")
    if "disable api" in body.lower() or "api enabled" in body.lower():
        return
    if not _eval(session, _JS_CLICK, "Enable"):
        raise GoogleCloudSetupError(f"Não achei um botão Enable único para a API {label}; parei sem alterar uma tela ambígua.")
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        state = _state(session)
        body = str(state.get("text") or "").lower()
        if "disable api" in body or "api enabled" in body:
            return
        time.sleep(0.5)
    raise GoogleCloudSetupError(f"Não consegui confirmar que a API {label} foi habilitada no projeto.")


def open_in_controlled_chrome(url: str) -> bool:
    """Open OAuth consent in the JARVIS-controlled profile when it is live."""
    if not chrome_cdp.porta_aberta(PORT):
        return False
    target = next((item for item in chrome_cdp.alvos(PORT) if CONSOLE_HOST in str(item.get("url") or "")), None)
    if target is None:
        return False
    try:
        session = chrome_cdp.Sessao(target, segundos=10)
        try:
            session.chamar("Page.navigate", {"url": url})
        finally:
            session.fechar()
        return True
    except Exception:
        return False


def create_desktop_client(project_id: str, *, timeout_seconds: int = 600) -> dict[str, Any]:
    """Enable Workspace APIs, create a Desktop OAuth client, and save its ID.

    The selected project is explicit so the JARVIS never provisions into an
    arbitrary project. Login/MFA is performed by the owner in the controlled
    Chrome profile; OAuth data consent remains a separate approval step.
    """
    project_id = (project_id or "").strip()
    if em_termux() or em_android_integrado():
        runtime = "Termux" if em_termux() else "servidor embutido do APK"
        if not project_id:
            raise GoogleCloudSetupError(f"No {runtime}, informe `projeto_id`; esta interface não tem Chrome CDP para detectar o projeto ativo.")
        project_id = validar_project_id(project_id)
        target = f"https://{CONSOLE_HOST}/auth/clients/create?{urlencode({'project': project_id})}"
        opened = abrir_url_android(target)
        if opened:
            raise GoogleCloudSetupError(f"Abri o Cloud Console no navegador Android. O {runtime} não automatiza essa interface: habilite as APIs Workspace solicitadas, crie um OAuth Desktop Client, copie o Client ID público e execute `google.oauth_conectar` informando `client_id`; o JARVIS salva o ID e continua o consentimento. Login/MFA e aprovação permanecem manuais.")
        bridge = "`termux-open-url`" if em_termux() else "a ponte nativa do APK para abrir links"
        raise GoogleCloudSetupError(f"O {runtime} não conseguiu abrir o navegador Android por {bridge}. Abra o Cloud Console manualmente e tente novamente com o Client ID público.")
    if not project_id and chrome_cdp.porta_aberta(PORT):
        project_id = _selected_project_id()
    if not project_id:
        raise GoogleCloudSetupError("Não detectei um projeto selecionado no Chrome do JARVIS. Informe `projeto_id` ou selecione o projeto desejado no Cloud Console e tente novamente.")
    project_id = validar_project_id(project_id)
    if not 60 <= timeout_seconds <= 900:
        raise GoogleCloudSetupError("O limite de espera precisa ficar entre 60 e 900 segundos.")
    if not chrome_cdp.porta_aberta(PORT):
        _start_controlled_chrome(project_id)
    else:
        targets = chrome_cdp.alvos(PORT)
        if not any(CONSOLE_HOST in str(item.get("url") or "") or "accounts.google.com" in str(item.get("url") or "") for item in targets):
            url = f"https://{CONSOLE_HOST}/auth/clients?{urlencode({'project': project_id})}"
            try:
                request = Request(f"http://127.0.0.1:{PORT}/json/new?{quote(url, safe='')}", method="PUT")
                with urlopen(request, timeout=3):
                    pass
            except Exception as exc:
                raise GoogleCloudSetupError("Não consegui abrir uma aba nova no Chrome controlado; abra o Cloud Console nessa janela e tente novamente.") from exc
    target = _page_for_project(project_id, timeout=min(timeout_seconds, 600))
    try:
        session = chrome_cdp.Sessao(target, segundos=20)
    except chrome_cdp.CdpError as exc:
        raise GoogleCloudSetupError("Não consegui controlar a aba do Google Cloud no Chrome do JARVIS.") from exc
    try:
        state = _state(session)
        if "accounts.google.com" in str(state.get("url") or ""):
            deadline = time.monotonic() + timeout_seconds
            while time.monotonic() < deadline:
                time.sleep(0.5)
                state = _state(session)
                if CONSOLE_HOST in str(state.get("url") or "") and f"project={project_id}" in str(state.get("url") or ""):
                    break
            if CONSOLE_HOST not in str(state.get("url") or ""):
                raise GoogleCloudSetupError("O login Google não terminou. Entre e conclua MFA na janela controlada; rode a skill novamente depois.")

        if google_oauth.has_client_id():
            return {"created": False, "configured": True, "project_id": project_id, "message": "Já existe um Client ID OAuth configurado; não criei outro."}

        _configure_consent_basics(session, project_id)
        for service, label in (
            ("drive.googleapis.com", "Drive"),
            ("gmail.googleapis.com", "Gmail"),
            ("calendar-json.googleapis.com", "Calendar"),
            ("docs.googleapis.com", "Docs"),
            ("sheets.googleapis.com", "Sheets"),
            ("slides.googleapis.com", "Slides"),
        ):
            _enable_api(session, project_id, service, label)

        _navigate(session, project_id, "auth/clients")
        listing = _wait_page(session, 90)
        if CLIENT_NAME.lower() in str(listing.get("text") or "").lower():
            ids = CLIENT_ID_RE.findall(str(listing.get("text") or ""))
            if len(ids) == 1:
                return {"created": False, **google_oauth.configure_client_id(ids[0]), "project_id": project_id}
            raise GoogleCloudSetupError("Já existe um cliente chamado JARVIS Desktop. Não criei duplicata; abra esse cliente no Console e rode novamente para recuperar o ID.")

        _navigate(session, project_id, "auth/clients/create")
        state = _wait_page(session, 120)
        body = str(state.get("text") or "")
        if not state:
            raise GoogleCloudSetupError("A tela de criação de OAuth Client não carregou.")

        if not _eval(session, _JS_CLICK, "Desktop app"):
            if "desktop app" not in body.lower():
                raise GoogleCloudSetupError("Não encontrei a opção Desktop app; parei sem escolher outra plataforma OAuth.")
            raise GoogleCloudSetupError("A tela já mostra Desktop app, mas não consegui selecionar a opção com segurança.")

        state = _wait_page(session, 30)
        if "name" in str(state.get("text") or "").lower():
            if not _eval(session, _JS_FILL, "Name", CLIENT_NAME):
                raise GoogleCloudSetupError("Não consegui preencher o nome do OAuth Client com segurança.")
        if not _eval(session, _JS_CLICK, "Create"):
            raise GoogleCloudSetupError("Não achei um botão Create único/visível; nenhuma criação foi confirmada.")

        deadline = time.monotonic() + 60
        client_id = ""
        while time.monotonic() < deadline:
            try:
                state = _state(session)
            except Exception:
                time.sleep(0.4)
                continue
            client_id = next(iter(CLIENT_ID_RE.findall(str(state.get("text") or ""))), "")
            if client_id:
                break
            time.sleep(0.4)
        if not client_id:
            raise GoogleCloudSetupError("O Console não exibiu o Client ID após criar. Confira a janela; o JARVIS não gravou valor inferido.")
        saved = google_oauth.configure_client_id(client_id)
        return {"created": True, "project_id": project_id, **saved, "message": "APIs habilitadas, OAuth Client Desktop criado e ID salvo no .env local. A autorização de dados ainda exige aprovação na página Google."}
    finally:
        session.fechar()
