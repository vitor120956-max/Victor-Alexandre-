"""Captions-first de vídeo e downloads explícitos via yt-dlp.

A leitura de captions continua sem mídia nem autenticação: YouTube usa a faixa
`captionTracks`; outras plataformas permitidas podem usar yt-dlp opcionalmente,
salvando apenas legendas temporárias. Um fluxo separado baixa áudio/vídeo só
por pedido e confirmação próprios, com limite de tamanho, e pode ler cookies
de um navegador local escolhido pelo usuário. Nenhum fluxo aceita senha no chat,
executa ASR ou tenta contornar DRM/paywall/bloqueios.
"""
from __future__ import annotations

import hashlib
import html
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse, urlunparse

AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Jarvis/0.43"
TIMEOUT = 20
IDIOMAS = ("pt-BR", "pt-br", "pt", "en", "en-US", "es")

_RX_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_RX_PLAYER = re.compile(r"ytInitialPlayerResponse\s*=\s*(\{.*?\})\s*;\s*(?:var|</script>)", re.S)
_CHAVE_FAIXAS = '"captionTracks"'


class VideoError(ValueError):
    """Link inválido, vídeo sem legenda ou página que não veio."""


def id_do_video(url: str) -> str:
    """Aceita `watch?v=`, `youtu.be/`, `/shorts/`, `/embed/` e o ID puro."""
    bruto = (url or "").strip()
    if _RX_ID.match(bruto):
        return bruto
    try:
        partes = urlparse(bruto if "://" in bruto else f"https://{bruto}")
    except ValueError as exc:
        raise VideoError("Endereço de vídeo inválido.") from exc
    host = (partes.hostname or "").lower()
    if "youtu.be" in host:
        candidato = partes.path.lstrip("/").split("/")[0]
        if _RX_ID.match(candidato):
            return candidato
    consulta = parse_qs(partes.query)
    if consulta.get("v"):
        candidato = consulta["v"][0]
        if _RX_ID.match(candidato):
            return candidato
    achado = re.search(r"/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})", partes.path)
    if achado:
        return achado.group(1)
    raise VideoError("Não achei o ID do vídeo no link. Use o endereço completo do YouTube.")


def _buscar_padrao(url: str, timeout: int = TIMEOUT) -> str:
    pedido = urllib.request.Request(
        url,
        headers={
            "User-Agent": AGENTE,
            "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
            "Cookie": "CONSENT=YES+cb; SOCS=CAI",
        },
    )
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
            bruto = resposta.read(6 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        raise VideoError(f"O YouTube respondeu {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise VideoError("Sem acesso ao YouTube: verifique a internet.") from exc
    return bruto.decode("utf-8", errors="replace")


def _titulo(html: str) -> str:
    for padrao in (
        r'"title"\s*:\s*"([^"]{3,160})"\s*,\s*"lengthSeconds"',
        r"<title>([^<]{3,160})</title>",
    ):
        achado = re.search(padrao, html)
        if achado:
            return achado.group(1).replace("\\u0026", "&").strip()
    return "Vídeo do YouTube"


def _lista_apos(html: str, chave: str, limite: int = 400_000) -> str:
    """Arranca o array JSON que vem depois de `chave`, contando colchetes.

    Regex não dá conta: dentro de `baseUrl` há `[` e `]` escapados de outro
    jeito e o array é longo. Contar colchetes fora de string é confiável.
    """
    posicao = html.find(chave)
    if posicao < 0:
        return ""
    inicio = html.find("[", posicao + len(chave))
    if inicio < 0:
        return ""
    profundidade = 0
    em_string = False
    escape = False
    for indice in range(inicio, min(len(html), inicio + limite)):
        caractere = html[indice]
        if em_string:
            if escape:
                escape = False
            elif caractere == "\\":
                escape = True
            elif caractere == '"':
                em_string = False
            continue
        if caractere == '"':
            em_string = True
        elif caractere == "[":
            profundidade += 1
        elif caractere == "]":
            profundidade -= 1
            if profundidade == 0:
                return html[inicio : indice + 1]
    return ""


def _faixas(html: str) -> list[dict[str, Any]]:
    """`captionTracks` do player: objeto inteiro e, se falhar, o array cru."""
    candidatos: list[str] = []
    inteiro = _RX_PLAYER.search(html)
    if inteiro:
        try:
            dados = json.loads(inteiro.group(1))
        except json.JSONDecodeError:
            dados = {}
        faixas = (
            dados.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            .get("captionTracks")
        )
        if isinstance(faixas, list) and faixas:
            return [item for item in faixas if isinstance(item, dict)]
    candidatos.append(_lista_apos(html, _CHAVE_FAIXAS))
    for bruto in candidatos:
        if not bruto:
            continue
        try:
            faixas = json.loads(bruto)
        except json.JSONDecodeError:
            continue
        if isinstance(faixas, list) and faixas:
            return [item for item in faixas if isinstance(item, dict)]
    return []


def _escolher(faixas: list[dict[str, Any]]) -> dict[str, Any] | None:
    def idioma(faixa: dict[str, Any]) -> str:
        return str(faixa.get("languageCode") or "")

    for desejado in IDIOMAS:
        for faixa in faixas:
            if idioma(faixa).lower() == desejado.lower():
                return faixa
    return faixas[0] if faixas else None


def _tempo_legivel(milisegundos: int) -> str:
    segundos = max(0, int(milisegundos)) // 1000
    horas, resto = divmod(segundos, 3600)
    minutos, segundos = divmod(resto, 60)
    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


def _segmentos_do_json3(bruto: str) -> list[dict[str, Any]]:
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError:
        return _segmentos_do_xml(bruto)
    saida: list[dict[str, Any]] = []
    for evento in dados.get("events") or []:
        pedacos = [seg.get("utf8", "") for seg in evento.get("segs") or []]
        texto = re.sub(r"\s+", " ", "".join(pedacos)).strip()
        if not texto:
            continue
        inicio = evento.get("tStartMs", 0)
        duracao = evento.get("dDurationMs", 0)
        try:
            inicio_ms = max(0, int(inicio))
            duracao_ms = max(0, int(duracao))
        except (TypeError, ValueError):
            inicio_ms = duracao_ms = 0
        saida.append({
            "inicio_ms": inicio_ms,
            "duracao_ms": duracao_ms,
            "timestamp": _tempo_legivel(inicio_ms),
            "texto": texto,
        })
    return saida


def _segmentos_do_xml(bruto: str) -> list[dict[str, Any]]:
    try:
        raiz = ET.fromstring(bruto)
    except ET.ParseError:
        return []
    saida: list[dict[str, Any]] = []
    for elemento in raiz.iter():
        if elemento.tag.rsplit("}", 1)[-1] != "text":
            continue
        texto = re.sub(r"\s+", " ", html.unescape("".join(elemento.itertext()))).strip()
        if not texto:
            continue
        try:
            inicio_ms = max(0, round(float(elemento.attrib.get("start", "0")) * 1000))
            duracao_ms = max(0, round(float(elemento.attrib.get("dur", "0")) * 1000))
        except (TypeError, ValueError):
            inicio_ms = duracao_ms = 0
        saida.append({
            "inicio_ms": inicio_ms,
            "duracao_ms": duracao_ms,
            "timestamp": _tempo_legivel(inicio_ms),
            "texto": texto,
        })
    return saida


def _texto_do_json3(bruto: str) -> str:
    return " ".join(item["texto"] for item in _segmentos_do_json3(bruto))


def _texto_do_xml(bruto: str) -> str:
    return " ".join(item["texto"] for item in _segmentos_do_xml(bruto))


def legenda(
    url: str,
    *,
    buscar: Callable[[str], str] | None = None,
    idiomas: tuple[str, ...] = IDIOMAS,
) -> dict[str, Any]:
    """Baixa a legenda e devolve texto puro, título e idioma."""
    video_id = id_do_video(url)
    buscar_html = buscar or _buscar_padrao
    pagina = buscar_html(f"https://www.youtube.com/watch?v={video_id}&hl=pt")

    if "consent" in pagina[:4000].lower() and "captionTracks" not in pagina:
        raise VideoError("O YouTube pediu consentimento de cookie; abra o vídeo uma vez no navegador e tente de novo.")

    faixas = _faixas(pagina)
    if not faixas:
        raise VideoError(
            "Este vídeo não tem legenda publicada (nem automática). "
            "Sem legenda não há o que baixar — o JARVIS não transcreve áudio."
        )
    escolhida = _escolher(faixas)
    if escolhida is None:
        raise VideoError("Não consegui escolher a faixa de legenda do vídeo.")

    base = str(escolhida.get("baseUrl") or "")
    if not base:
        raise VideoError("A faixa de legenda veio sem endereço.")
    separador = "&" if "?" in base else "?"
    bruto = buscar_html(f"{base}{separador}fmt=json3")
    segmentos = _segmentos_do_json3(bruto)
    if not segmentos:
        segmentos = _segmentos_do_xml(bruto)
    texto = re.sub(r"\s+", " ", " ".join(item["texto"] for item in segmentos)).strip()
    if not texto:
        raise VideoError("A legenda veio vazia.")

    automatica = str(escolhida.get("kind") or "").lower() == "asr"
    faixas_detalhes = [
        {
            "idioma": str(item.get("languageCode") or "?"),
            "automatica": str(item.get("kind") or "").lower() == "asr",
        }
        for item in faixas[:8]
    ]
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "titulo": _titulo(pagina),
        "idioma": str(escolhida.get("languageCode") or "?"),
        "automatica": automatica,
        "tipo_legenda": "automatica" if automatica else "publicada pelo criador",
        "texto": texto,
        "caracteres": len(texto),
        "faixas": [item["idioma"] for item in faixas_detalhes],
        "faixas_detalhes": faixas_detalhes,
        "total_segmentos": len(segmentos),
        "segmentos": segmentos,
    }

# Yt-dlp is an optional captions-only fallback for public URLs. Do not broaden
# this allowlist from arbitrary user input: extractors can fetch remote pages.
_DOMINIOS_VIDEO_PUBLICO = (
    "youtube.com", "youtu.be", "tiktok.com", "vimeo.com", "x.com",
    "twitter.com", "instagram.com", "facebook.com", "fb.watch", "twitch.tv",
)
_MAX_VTT_BYTES = 3 * 1024 * 1024
_MAX_VTT_CARACTERES = 100_000
_RE_TIMESTAMP_VTT = re.compile(
    r"(?P<inicio>(?:\d{2,}:)?(?:\d{2}:)?\d{2}[.,]\d{3})\s+-->"
)


def _url_video_publico(url: str) -> tuple[str, str]:
    """Validates an HTTPS URL to an explicitly supported public-video domain.

    No local paths, userinfo, non-standard ports or arbitrary extractors. Strip
    tracking/auth query parameters and fragments; only retain public video-ID
    parameters (`v`/`video_id`) needed by common watch URLs.
    """
    bruto = (url or "").strip()
    try:
        partes = urlparse(bruto)
        host = (partes.hostname or "").lower().rstrip(".")
        porta = partes.port
    except ValueError as exc:
        raise VideoError("Endereço de vídeo inválido.") from exc
    autorizado = any(host == dominio or host.endswith("." + dominio) for dominio in _DOMINIOS_VIDEO_PUBLICO)
    if (
        partes.scheme.lower() != "https"
        or not autorizado
        or partes.username is not None
        or partes.password is not None
        or porta not in (None, 443)
        or not partes.path
        or len(bruto) > 4_000
    ):
        raise VideoError("O modo /watch só aceita URL HTTPS pública de YouTube, TikTok, Vimeo, X, Instagram, Facebook ou Twitch — sem credenciais.")
    parametros_publicos = [
        (chave, valor)
        for chave, valor in parse_qsl(partes.query, keep_blank_values=False)
        if chave.lower() in {"v", "video_id"} and len(valor) <= 128
    ]
    query_publica = urlencode(parametros_publicos)
    url_publica = urlunparse(("https", partes.netloc, partes.path, "", query_publica, ""))
    return url_publica, url_publica


def _tempo_vtt_ms(bruto: str) -> int:
    partes = bruto.replace(",", ".").split(":")
    try:
        segundos = float(partes[-1])
        if len(partes) == 2:
            segundos += int(partes[0]) * 60
        elif len(partes) == 3:
            segundos += int(partes[0]) * 3600 + int(partes[1]) * 60
        elif len(partes) != 1:
            return 0
        return max(0, round(segundos * 1000))
    except (TypeError, ValueError):
        return 0


def _segmentos_do_vtt(bruto: str) -> list[dict[str, Any]]:
    """Parses VTT cues into timestamped, deduplicated plain-text segments."""
    saida: list[dict[str, Any]] = []
    anterior = ""
    for bloco in re.split(r"\n\s*\n", bruto.replace("\r", "")):
        linhas = bloco.splitlines()
        posicao = next((i for i, linha in enumerate(linhas) if _RE_TIMESTAMP_VTT.search(linha)), None)
        if posicao is None:
            continue
        achado = _RE_TIMESTAMP_VTT.search(linhas[posicao])
        if achado is None:
            continue
        texto = " ".join(linhas[posicao + 1:])
        texto = html.unescape(re.sub(r"<[^>]*>", "", texto))
        texto = re.sub(r"\s+", " ", texto).strip()
        if not texto or texto == anterior:
            continue
        anterior = texto
        inicio_ms = _tempo_vtt_ms(achado.group("inicio"))
        saida.append({
            "inicio_ms": inicio_ms,
            "duracao_ms": 0,
            "timestamp": _tempo_legivel(inicio_ms),
            "texto": texto,
        })
        if len(saida) >= 20_000:
            break
    return saida


def aceita_url_publica_yt_dlp(url: str) -> bool:
    try:
        _url_video_publico(url)
        return True
    except VideoError:
        return False


def yt_dlp_disponivel() -> bool:
    return shutil.which("yt-dlp") is not None or importlib.util.find_spec("yt_dlp") is not None


def legenda_yt_dlp(url: str, *, timeout: int = 90) -> dict[str, Any]:
    """Captions-only fallback for public supported video URLs.

    Calls yt-dlp with an argv list (never a shell), ignores user config/cookies,
    skips the media download, caps runtime and temp-file sizes, and always
    removes its temporary directory. It does not bypass login, region locks,
    paywalls or missing-caption restrictions, and does not run ASR.
    """
    url_bruto, url_exibicao = _url_video_publico(url)
    timeout = max(1, min(90, int(timeout)))
    if not yt_dlp_disponivel():
        raise VideoError("yt-dlp não está instalado. Instale-o manualmente para habilitar captions de outras plataformas.")
    binario = shutil.which("yt-dlp")
    comando = [binario] if binario else [sys.executable, "-m", "yt_dlp"]
    pasta = Path(tempfile.mkdtemp(prefix="jarvis-watch-captions-"))
    try:
        argv = [
            *comando,
            "--ignore-config", "--no-warnings", "--no-progress", "--skip-download",
            "--no-playlist", "--write-subs", "--write-auto-subs",
            "--sub-langs", "pt-BR,pt.*,pt,en.*,en,es.*",
            "--sub-format", "vtt/best", "--write-info-json",
            "--output", str(pasta / "video.%(ext)s"), "--", url_bruto,
        ]
        try:
            resultado = subprocess.run(
                argv, cwd=pasta, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=timeout, check=False,
            )
        except FileNotFoundError as exc:
            raise VideoError("yt-dlp não está instalado. Instale-o manualmente para habilitar captions de outras plataformas.") from exc
        except subprocess.TimeoutExpired as exc:
            raise VideoError("A busca de legendas expirou; nenhum vídeo foi baixado.") from exc
        if resultado.returncode != 0:
            raise VideoError("yt-dlp não conseguiu obter legendas públicas deste vídeo. Pode estar indisponível, sem legendas ou exigir autenticação.")

        candidatos = [p for p in pasta.glob("video*.vtt") if p.is_file() and p.stat().st_size <= _MAX_VTT_BYTES]
        if not candidatos:
            raise VideoError("Não encontrei legendas públicas neste vídeo; não baixei a mídia nem transcrevi o áudio.")
        info: dict[str, Any] = {}
        caminho_info = pasta / "video.info.json"
        if caminho_info.is_file() and caminho_info.stat().st_size <= 4 * 1024 * 1024:
            try:
                bruto_info = json.loads(caminho_info.read_text(encoding="utf-8", errors="replace"))
                if isinstance(bruto_info, dict):
                    info = bruto_info
            except (OSError, json.JSONDecodeError):
                pass

        def idioma_arquivo(caminho: Path) -> str:
            nome = caminho.name[len("video."):-len(".vtt")]
            return re.sub(r"-(?:orig|forced|sdh)$", "", nome, flags=re.I) or "?"

        idiomas_auto = info.get("automatic_captions") if isinstance(info.get("automatic_captions"), dict) else {}
        idiomas_manuais = info.get("subtitles") if isinstance(info.get("subtitles"), dict) else {}
        ordem = {idioma.lower(): i for i, idioma in enumerate(IDIOMAS)}
        candidatos.sort(key=lambda p: (ordem.get(idioma_arquivo(p).lower(), 99), p.name.lower()))
        escolhida = candidatos[0]
        idioma = idioma_arquivo(escolhida)
        segmentos = _segmentos_do_vtt(escolhida.read_text(encoding="utf-8", errors="replace"))
        if not segmentos:
            raise VideoError("A faixa de legenda veio vazia ou em formato não reconhecido.")
        texto = re.sub(r"\s+", " ", " ".join(item["texto"] for item in segmentos)).strip()[:_MAX_VTT_CARACTERES]
        automatica: bool | None = True if idioma in idiomas_auto else (False if idioma in idiomas_manuais else None)
        faixas = []
        for p in candidatos[:8]:
            lang = idioma_arquivo(p)
            auto: bool | None = True if lang in idiomas_auto else (False if lang in idiomas_manuais else None)
            faixas.append({"idioma": lang, "automatica": auto})
        return {
            "video_id": str(info.get("id") or "")[:128],
            "url": url_exibicao,
            "titulo": str(info.get("title") or "Vídeo público")[:160],
            "idioma": idioma,
            "automatica": automatica,
            "tipo_legenda": "automática" if automatica is True else ("publicada pelo criador" if automatica is False else "não identificada"),
            "texto": texto,
            "caracteres": len(texto),
            "faixas": [item["idioma"] for item in faixas],
            "faixas_detalhes": faixas,
            "total_segmentos": len(segmentos),
            "segmentos": segmentos,
        }
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


_MAX_MEDIA_BYTES = 512 * 1024 * 1024
_MEDIA_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".mp3", ".m4a", ".opus", ".ogg", ".wav"}
_NAVEGADORES_COOKIES = {"chrome", "chromium", "edge", "firefox", "brave", "opera", "vivaldi"}


def baixar_midia_yt_dlp(
    url: str,
    destino: Path,
    *,
    tipo: str = "video",
    navegador_cookies: str = "nenhum",
    perfil_navegador: str = "",
    timeout: int = 1200,
) -> dict[str, Any]:
    """Downloads one media file to a caller-owned folder, optionally using the
    current user's browser session cookies. No passwords or cookie contents are
    accepted, stored, logged, or returned by this function.
    """
    url_publica, _ = _url_video_publico(url)
    if tipo not in {"video", "audio"}:
        raise VideoError("Tipo de mídia inválido; use vídeo ou áudio.")
    navegador = (navegador_cookies or "nenhum").lower()
    if navegador not in _NAVEGADORES_COOKIES | {"nenhum"}:
        raise VideoError("Navegador de cookies não suportado.")
    perfil = (perfil_navegador or "").strip()
    if perfil and (navegador == "nenhum" or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", perfil)):
        raise VideoError("Perfil inválido. Use apenas letras, números, ponto, hífen ou sublinhado, junto com um navegador.")
    timeout = max(30, min(1200, int(timeout)))
    if not yt_dlp_disponivel():
        raise VideoError("yt-dlp não está instalado. Atualize `requirements.txt` ou use `sistema.instalar` com `pacote=pip:yt-dlp`; a instalação do host exige a confirmação e as travas próprias.")

    destino = Path(destino).expanduser()
    destino.mkdir(parents=True, exist_ok=True)
    if destino.is_symlink() or not destino.is_dir():
        raise VideoError("A pasta de destino não é uma pasta regular segura.")
    binario = shutil.which("yt-dlp")
    comando = [binario] if binario else [sys.executable, "-m", "yt_dlp"]
    pasta = Path(tempfile.mkdtemp(prefix="jarvis-video-", dir=destino))
    try:
        formato = "bestaudio/best" if tipo == "audio" else "best[ext=mp4]/best"
        argv = [
            *comando,
            "--ignore-config", "--no-warnings", "--no-progress", "--no-playlist",
            "--no-write-info-json", "--no-write-subs", "--no-write-auto-subs",
            "--no-write-thumbnail", "--no-overwrites", "--no-continue",
            "--socket-timeout", "30", "--retries", "3", "--fragment-retries", "3",
            "--max-filesize", f"{_MAX_MEDIA_BYTES // (1024 * 1024)}M",
            "--format", formato,
            "--output", str(pasta / "media.%(ext)s"),
        ]
        if navegador != "nenhum":
            origem_cookie = navegador + (":" + perfil if perfil else "")
            argv.extend(["--cookies-from-browser", origem_cookie])
        argv.extend(["--", url_publica])
        try:
            resultado = subprocess.run(
                argv, cwd=pasta, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=timeout, check=False,
            )
        except FileNotFoundError as exc:
            raise VideoError("yt-dlp não está instalado. Reinstale/atualize as dependências do JARVIS.") from exc
        except subprocess.TimeoutExpired as exc:
            raise VideoError("O download excedeu o limite de tempo; arquivos parciais foram descartados.") from exc
        if resultado.returncode != 0:
            raise VideoError("yt-dlp não conseguiu baixar esta mídia. Confira o acesso no navegador selecionado, a disponibilidade do vídeo e as regras do site.")

        candidatos = [
            item for item in pasta.iterdir()
            if item.is_file() and not item.is_symlink() and item.suffix.lower() in _MEDIA_EXTENSIONS
        ]
        if len(candidatos) != 1:
            raise VideoError("O download não gerou exatamente um arquivo de mídia utilizável.")
        arquivo = candidatos[0]
        tamanho = arquivo.stat().st_size
        if tamanho <= 0 or tamanho > _MAX_MEDIA_BYTES:
            raise VideoError("O arquivo está vazio ou excedeu o limite de 512 MiB; foi descartado.")
        nome_final = f"video-{uuid.uuid4().hex[:12]}{arquivo.suffix.lower()}"
        final = destino / nome_final
        arquivo.replace(final)
        digest = hashlib.sha256()
        with final.open("rb") as entrada:
            for bloco in iter(lambda: entrada.read(1024 * 1024), b""):
                digest.update(bloco)
        return {
            "arquivo": str(final),
            "nome": nome_final,
            "extensao": final.suffix.lower(),
            "bytes": tamanho,
            "sha256": digest.hexdigest(),
            "tipo": tipo,
            "cookies_usados": navegador != "nenhum",
            "navegador_cookies": navegador if navegador != "nenhum" else None,
        }
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
