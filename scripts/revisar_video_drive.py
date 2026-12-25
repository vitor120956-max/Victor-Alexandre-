#!/usr/bin/env python3
"""Fetch a Drive video with JARVIS, split it, inspect its audio/UI, and encrypt findings.

The clear video and report remain in the temporary runner workspace. Only an
RSA-OAEP/AES-GCM encrypted bundle is returned to the repository branch.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

MAX_BYTES = 512 * 1024 * 1024


def run(command: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        # Never echo a transcript, OCR output, file URL, or a credential to CI logs.
        raise RuntimeError(f"Processing step failed ({Path(command[0]).name}, exit {result.returncode}).")
    return result


def require_video(path: Path) -> None:
    if not path.is_file() or path.stat().st_size <= 0:
        raise RuntimeError("Drive returned no video bytes.")
    if path.stat().st_size > MAX_BYTES:
        raise RuntimeError("Video exceeds the JARVIS 512 MiB limit.")


def fetch_and_split(work: Path) -> tuple[Path, list[dict[str, Any]], str]:
    os.environ["JARVIS_ACOES"] = "1"
    from server import acoes

    root = work / "jarvis-files"
    root.mkdir(parents=True, exist_ok=True)
    video_id = os.environ["DRIVE_FILE_ID"].strip()
    token = os.environ.get("JARVIS_GOOGLE_TOKEN", "").strip()
    if token:
        try:
            result = acoes.dividir_video_do_drive(arquivo=video_id, raiz=root, confirmado=True)
            source = root / result["arquivo_local"]
            parts = []
            for part in result.get("partes", []):
                part_path = root / "videos" / part["arquivo"]
                parts.append({
                    "name": part_path.name,
                    "path": str(part_path),
                    "start_seconds": part.get("inicio_segundos"),
                    "end_seconds": part.get("fim_segundos"),
                    "bytes": part_path.stat().st_size if part_path.is_file() else 0,
                })
            require_video(source)
            if len(parts) == 2 and all(item["bytes"] > 0 for item in parts):
                return source, parts, "JARVIS video.drive_dividir (Drive OAuth)"
        except Exception:
            # Fall back to the public shared-link path without printing exception text.
            pass

    videos = root / "videos"
    videos.mkdir(parents=True, exist_ok=True)
    source = videos / "evidencia.mp4"
    import gdown

    downloaded = gdown.download(id=video_id, output=str(source), quiet=True)
    if not downloaded:
        raise RuntimeError("JARVIS OAuth and the Drive shared-link download were both unavailable.")
    require_video(source)
    result = acoes.dividir_video(origem="videos/evidencia.mp4", raiz=root, confirmado=True)
    parts = []
    for part in result.get("partes", []):
        part_path = videos / part["arquivo"]
        if not part_path.is_file() or part_path.stat().st_size <= 0:
            raise RuntimeError("JARVIS did not create both MP4 segments.")
        parts.append({
            "name": part_path.name,
            "path": str(part_path),
            "start_seconds": part.get("inicio_segundos"),
            "end_seconds": part.get("fim_segundos"),
            "bytes": part_path.stat().st_size,
        })
    if len(parts) != 2:
        raise RuntimeError("JARVIS did not return exactly two video segments.")
    return source, parts, "JARVIS video.dividir (Drive shared link)"


def inspect_video(source: Path, parts: list[dict[str, Any]], method: str, work: Path) -> Path:
    from faster_whisper import WhisperModel
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    report_dir = work / "report"
    frames_dir = report_dir / "frames"
    frames_dir.mkdir(parents=True)

    # Ask FFmpeg for container details; output is consumed privately, not sent to logs.
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(source)],
        capture_output=True, text=True, timeout=45, check=False,
    )
    stderr = probe.stderr or probe.stdout or ""
    import re

    duration_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    duration = None
    if duration_match:
        hh, mm, ss = duration_match.groups()
        duration = int(hh) * 3600 + int(mm) * 60 + float(ss)
    dimensions = re.findall(r"(\d{2,5})x(\d{2,5})", stderr)
    video_size = dimensions[0] if dimensions else None

    audio = report_dir / "audio.wav"
    run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(audio)], timeout=180)
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(audio), language="pt", beam_size=5, vad_filter=True)
    transcript = [
        {"start": round(segment.start, 2), "end": round(segment.end, 2), "text": segment.text.strip()}
        for segment in segments
    ]

    # Extract one full-resolution, compressed frame each second for a visual timeline.
    run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
         "-vf", "fps=1", "-q:v", "5", str(frames_dir / "frame-%03d.jpg")], timeout=180)
    import pytesseract
    from PIL import Image

    ocr = []
    frame_paths = sorted(frames_dir.glob("frame-*.jpg"))
    for index, frame in enumerate(frame_paths):
        with Image.open(frame) as image:
            text = pytesseract.image_to_string(image, lang="por+eng", config="--psm 6")
        normalized = " ".join(text.split())
        ocr.append({"second": index, "text": normalized})
        # Keep contact-sheet frames compact while preserving the raw-resolution OCR above.
        with Image.open(frame) as image:
            image.thumbnail((640, 1280))
            image.save(frame, "JPEG", quality=72, optimize=True)

    data = {
        "source_name": source.name,
        "source_bytes": source.stat().st_size,
        "duration_seconds": duration,
        "dimensions": video_size,
        "splitter": method,
        "parts": [{key: value for key, value in part.items() if key != "path"} for part in parts],
        "audio_language_detected": getattr(info, "language", None),
        "transcript": transcript,
        "screen_ocr_each_second": ocr,
        "frame_count": len(frame_paths),
    }
    (report_dir / "analysis.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report_dir


def encrypt_report(report_dir: Path, destination: Path) -> None:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    recipient_b64 = os.environ["RECIPIENT_PUBLIC_KEY_B64"]
    public_pem = base64.b64decode(recipient_b64, validate=True)
    public_key = serialization.load_pem_public_key(public_pem)
    with tempfile.TemporaryDirectory(prefix="jarvis-report-") as temp_dir:
        archive = Path(temp_dir) / "report.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(report_dir, arcname="analysis")
        data = archive.read_bytes()
    key = os.urandom(32)
    nonce = os.urandom(12)
    sealed = AESGCM(key).encrypt(nonce, data, b"JARVIS-DRIVE-REVIEW-v1")
    wrapped_key = public_key.encrypt(
        key,
        padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
    )
    destination.write_bytes(b"JARVIS1" + len(wrapped_key).to_bytes(2, "big") + wrapped_key + nonce + sealed)


def main() -> None:
    destination = Path(os.environ["ENCRYPTED_REPORT_PATH"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = "Drive download and JARVIS split"
    try:
        with tempfile.TemporaryDirectory(prefix="jarvis-drive-video-") as temp:
            work = Path(temp)
            source, parts, method = fetch_and_split(work)
            stage = "audio transcription and screen OCR"
            report = inspect_video(source, parts, method, work)
            stage = "encrypting private report"
            encrypt_report(report, destination)
    except Exception as exc:
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as output:
                output.write("### Private video analysis status\n")
                output.write(f"- Pipeline stage: {stage}\n")
                output.write(f"- JARVIS Drive OAuth secret present: {'yes' if os.environ.get('JARVIS_GOOGLE_TOKEN') else 'no'}\n")
                output.write(f"- Failure type: {type(exc).__name__}\n")
                output.write("- No video, transcript, OCR text, or frame content is included here.\n")
        print(f"Private video processing failed during {stage} ({type(exc).__name__}).", file=sys.stderr)
        raise SystemExit(1)
    # Only generic status is safe for public CI logs.
    print(f"Encrypted private video analysis ready ({destination.stat().st_size} bytes).")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as output:
            output.write("### Private video analysis status\n")
            output.write("- JARVIS split, audio transcription, and per-second screen OCR completed.\n")
            output.write("- Only the encrypted report is returned to the session branch.\n")


if __name__ == "__main__":
    main()
