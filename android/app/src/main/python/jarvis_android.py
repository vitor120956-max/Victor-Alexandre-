"""Bootstrap do backend Python empacotado no APK JARVIS para Android."""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import zipfile
from pathlib import Path

_server = None


def _extrair_backend(app_data: Path, archive: Path) -> Path:
    if not archive.is_file():
        raise FileNotFoundError("O pacote interno do servidor JARVIS não está no APK.")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    root = app_data / "JARVIS"
    stamp = root / ".backend-sha256"
    if stamp.is_file() and stamp.read_text(encoding="ascii").strip() == digest and (root / "server" / "app.py").is_file():
        return root

    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for item in bundle.infolist():
            member = Path(item.filename)
            if member.is_absolute() or ".." in member.parts:
                raise ValueError("O pacote interno contém um caminho inválido.")
            if not member.parts or member.parts[0] not in {"server", "web-dist", "docs", "package.json"}:
                continue
        for directory in ("server", "web-dist", "docs"):
            old = root / directory
            if old.exists():
                shutil.rmtree(old)
        bundle.extractall(root)
    (root / "storage").mkdir(parents=True, exist_ok=True)
    stamp.write_text(digest, encoding="ascii")
    return root


def run_server(files_dir: str, archive_path: str, port: int = 8000) -> None:
    """Executa o backend ligado apenas ao loopback, dentro do processo de app."""
    global _server
    from uvicorn import Config, Server

    root = _extrair_backend(Path(files_dir), Path(archive_path))
    os.environ["JARVIS_ANDROID_APP"] = "1"
    os.environ["JARVIS_HOST_REDE"] = "0"
    os.environ["JARVIS_HOST_INSTALAR"] = "0"
    os.environ["JARVIS_HOST_TOKEN_SILENCIOSO"] = "1"
    os.environ["JARVIS_REQUIRE_INSTALL_TOKEN"] = "1"
    os.environ["JARVIS_HOST_EXIGIR_TOKEN_LOCAL"] = "1"
    os.environ["JARVIS_FILES_ROOT"] = str(root / "storage" / "user-files")
    os.chdir(root)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from server.app import app

    config = Config(app=app, host="127.0.0.1", port=int(port), log_level="warning", access_log=False)
    _server = Server(config)
    _server.run()


def stop_server() -> None:
    global _server
    if _server is not None:
        _server.should_exit = True
