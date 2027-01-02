#!/usr/bin/env python3
"""Sobe o JARVIS sem Node e sem npm — só com Python.

Serve a API e a interface compilada (pasta `web-dist/`, versionada no repositório)
na mesma porta. É o caminho para quem roda de um pendrive lento e não quer
esperar o `npm install`.

Uso:
    py iniciar.py                 # porta 8000
    py iniciar.py --porta 8080
    py iniciar.py --host 0.0.0.0  # expõe na rede local

Nada aqui instala, baixa ou altera arquivo: só sobe o servidor.
"""
from __future__ import annotations

import argparse
import copy
import logging
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
VENV = RAIZ / ".venv"
if (VENV / "Scripts" / "python.exe").is_file() or (VENV / "bin" / "python").is_file():
    # Usa o interpretador do .venv quando este script for chamado com outro Python.
    candidato = VENV / "Scripts" / "python.exe" if os.name == "nt" else VENV / "bin" / "python"
    if Path(sys.executable).resolve() != candidato.resolve() and os.environ.get("JARVIS_SEM_VENV") != "1":
        os.environ["JARVIS_SEM_VENV"] = "1"
        os.execv(str(candidato), [str(candidato), str(Path(__file__).resolve()), *sys.argv[1:]])


def _env_declarou(raiz: Path, nome: str) -> bool:
    """O `.env` deste projeto declara `nome=`? (comentário não conta.)"""
    caminho = raiz / ".env"
    if not caminho.is_file():
        return False
    try:
        linhas = caminho.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    for linha in linhas:
        limpa = linha.strip()
        if not limpa or limpa.startswith("#") or "=" not in limpa:
            continue
        if limpa.partition("=")[0].strip().strip('"').strip("'") == nome:
            return True
    return False


def _ligar_bracos_padrao(raiz: Path = RAIZ) -> None:
    """0.105.93 — os braços NÃO dependem mais do `.bat` para ligar.

    O dono pediu: nada de ficar rodando `.bat` a cada atualização. O
    `.bat` só setava `JARVIS_HOST_PC=1` quando o `.env` não existia (com
    `.env` de chaves, a camada subia desligada — corrigido no `.bat` na
    0.105.91, mas quem sobe pelo `iniciar.py` direto, ou volta pelo
    reinício desacoplado, herdava um ambiente sem a variável). Agora o
    próprio launcher liga PC/celular/arrumar por padrão, salvo linha
    explícita no `.env` (aí manda o `.env`, via `load_dotenv` no
    `create_app`) ou variável já definida no shell.
    """
    for nome in ("JARVIS_HOST_PC", "JARVIS_HOST_CELULAR", "JARVIS_HOST_ARRUMAR"):
        if nome not in os.environ and not _env_declarou(raiz, nome):
            os.environ[nome] = "1"


def _atalho_de_inicializacao(raiz: Path = RAIZ) -> bool:
    """0.105.99 — o JARVIS cria o próprio atalho de inicialização ao subir.

    Pedido do dono: "sou um humano preguiçoso que não gosta de fazer nada
    manual — quanto mais automático for e eu não precisar fazer nada,
    melhor". Nem o `automatico-windows.bat` ele precisa rodar: na primeira
    subida de uma versão com isto, o atalho `JARVIS.lnk` aparece na pasta
    Inicializar e o JARVIS passa a abrir sozinho em todo login. Desligar:
    `JARVIS_AUTOSTART=0` no ambiente/`.env`, ou apagar o atalho
    (`automatico-windows-desligar.bat` também remove). Melhor esforço:
    qualquer falha devolve False e a subida segue normal.
    """
    import subprocess  # noqa: PLC0415

    if os.environ.get("JARVIS_AUTOSTART", "1").strip().lower() in {"0", "off", "false", "no"}:
        return False
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return False
    pasta = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    atalho = pasta / "JARVIS.lnk"
    if atalho.is_file():
        return True
    alvo = str(raiz / "iniciar-jarvis.bat")
    comando = (
        "$ws=New-Object -ComObject WScript.Shell; "
        f"$s=$ws.CreateShortcut('{atalho}'); "
        f"$s.TargetPath='{alvo}'; "
        f"$s.WorkingDirectory='{raiz}'; "
        "$s.WindowStyle=7; "
        "$s.Description='JARVIS - abre sozinho e se atualiza sozinho'; "
        "$s.Save()"
    )
    try:
        concluido = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", comando],
            shell=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        return concluido.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _atualizar_sozinho() -> None:
    """Atualiza antes de subir — só quando ninguém fez isso nesta execução.

    O `iniciar-jarvis.bat` já roda `server.atualizacao --auto` e marca
    `JARVIS_AUTO_FEITO=1`; aqui o mesmo passo vale para quem chama
    `py iniciar.py` direto. Duas verificações seguidas baixariam o manifesto
    duas vezes, o que num pendrive lento se nota.
    """
    if os.environ.get("JARVIS_AUTO_FEITO") == "1":
        return
    try:
        from server import atualizacao  # noqa: PLC0415

        if not atualizacao.auto_ligado(RAIZ):
            return
        resultado = atualizacao.auto_atualizar(projeto=RAIZ)
        if resultado.get("resumo"):
            print(f"  {resultado['resumo']}")
        if resultado.get("atualizou"):
            _conferir_depois_de_atualizar(atualizacao)
    except Exception as exc:  # nunca impede o start
        print(f"  [atualizacao] nao deu para atualizar agora ({type(exc).__name__}); seguindo.")


def _conferir_depois_de_atualizar(atualizacao, arquivos_mexidos: list[str] | None = None) -> None:
    """A árvore ainda fecha depois de aplicar? Se não, desfaz na hora.

    O dono já levou `ImportError: cannot import name 'LeanError'` **depois** de
    atualizar: arquivo novo chamando nome que o arquivo velho não tinha. A
    atualização acertou o resto, mas o JARVIS não subiu — e da frente do
    traceback não havia o que fazer.

    Aqui a conta fecha antes de a API tentar subir: arquivo aplicado + árvore que
    não importa = volta o backup. Se nem o backup resolver, segue como está e diz
    — subir com a árvore mista é pior do que subir com a antiga.
    """
    conferencia = atualizacao.conferir_arvore(RAIZ)
    if arquivos_mexidos and not conferencia.get("ok"):
        # 0.105.92 — mesmo filtro do auto_atualizar: problema fora dos
        # arquivos que esta atualização mexeu não desfaz nada (foi o falso
        # positivo do pydantic_compat que segurou a 0.105.91 no PC).
        mexidos = set(arquivos_mexidos)
        conferencia = {
            **conferencia,
            "ok": not any(
                f"server/{prob.get('arquivo')}" in mexidos
                or f"server/{prob.get('em')}" in mexidos
                for prob in (conferencia.get("problemas") or [])
            ),
        }
    if conferencia.get("ok"):
        print("  Arvore conferida: nada ficou pela metade.")
        return
    print(f"  ATENCAO: {conferencia.get('resumo')}")
    volta = atualizacao.desfazer(projeto=RAIZ)
    if volta.get("desfeito"):
        print(f"  Voltei para a versao anterior: {len(volta.get('restaurados') or [])} arquivo(s).")
    else:
        print(f"  Nao consegui voltar sozinho ({volta.get('motivo')}).")


def _pasta_da_interface() -> Path | None:
    """`dist` (build local) ou `web-dist` (a interface que vem no zip)."""
    for nome in ("dist", "web-dist"):
        candidata = RAIZ / nome
        if (candidata / "index.html").is_file():
            return candidata
    return None


def _situacao_da_porta(host: str, porta: int) -> dict:
    """Quem está na porta: este JARVIS, outro JARVIS, outro programa ou ninguém.

    A lógica mora em `server/instancia.py` porque o `parar-jarvis.bat` também
    precisa dela — e porque aqui ela era um booleano que não dizia a versão.
    """
    from server import instancia  # noqa: PLC0415

    return instancia.avaliar(
        instancia.ler_health(host, porta),
        instancia.versao_da_pasta(RAIZ),
        porta=porta,
        ocupada=not _porta_livre(host, porta),
    )


def _porta_livre(host: str, porta: int) -> bool:
    import socket  # noqa: PLC0415

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
        sonda.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sonda.bind(("127.0.0.1" if host in {"0.0.0.0", "::"} else host, porta))
        except OSError:
            return False
    return True


class _SemCtrlC(logging.Filter):
    """O uvicorn fecha o banner pedindo a combinação de teclas para encerrar.

    Aqui a janela se fecha no X, então essa linha em inglês só confundiria: o
    endereço e a instrução certa já aparecem no bloco do JARVIS.
    """

    def filter(self, registro: logging.LogRecord) -> bool:
        return "CTRL+C" not in registro.getMessage()


def _config_de_log() -> dict:
    """Log do uvicorn igual ao de sempre, sem a linha do atalho de teclado."""
    from uvicorn.config import LOGGING_CONFIG

    config = copy.deepcopy(LOGGING_CONFIG)
    config["filters"] = {"sem-ctrl-c": {"()": _SemCtrlC}}
    config["handlers"]["default"]["filters"] = ["sem-ctrl-c"]
    return config


def _watchdog_atualizacao(intervalo_s: int = 120) -> None:
    """Verifica periodicamente se há versão nova; se houver, aplica e reinicia.

    0.105.82 — o dono queria o JARVIS já aberto puxando as atualizações
    sozinho, sem fechar o .bat. Roda em thread daemon: a cada `intervalo_s`
    (padrão 5 min) checa o manifesto da main. Se há versão nova, prepara o
    delta e aplica em disco.

    0.105.93 — o reinício NÃO depende mais do `.bat`: o watchdog usa o
    `reiniciar_desacoplado()` (filho separado encerra este processo e sobe
    o novo), e o código 42 vira só plano B para quem subiu pelo `.bat`.
    Pedido do dono: "não quero ter que ficar apertando atualizar.bat ou
    iniciar.bat toda vez que tiver uma atualização". Se alguns arquivos
    ficaram em uso (falhas), o reinício libera eles e a próxima checagem
    do watchdog (ou o `_atualizar_sozinho` da próxima subida)026 aplica o
    restante sozinho.

    Desligar: JARVIS_WATCHDOG=0 no .env.
    """
    import os
    import threading
    import time

    from server import atualizacao  # noqa: PLC0415

    ligado = os.environ.get("JARVIS_WATCHDOG", "1").strip().lower()
    if ligado in {"0", "off", "false", "no"}:
        return

    def _loop() -> None:
        primeira = True
        while True:
            try:
                # 0.105.90 — a primeira checagem vem ~20 s depois de subir,
                # não só após o intervalo inteiro: versão publicada com o
                # JARVIS já aberto era vista até 5 min depois, e nesse meio
                # tempo o topo seguia mostrando a versão antiga.
                time.sleep(20 if primeira else intervalo_s)
                primeira = False
                checagem = atualizacao.verificar(forcar=True)
                if not checagem.get("disponivel"):
                    # 0.105.102 — silêncio parecia travamento ("ta demorando
                    # demais" — dono esperando a .101): cada checagem diz no
                    # console que está viva e em que versão segue.
                    print(f"[JARVIS] Watchdog: sem versao nova ({atualizacao.VERSAO} segue no ar).")
                    continue
                print("\n[JARVIS] Versao nova detectada — aplicando...")
                preparacao = atualizacao.preparar()
                if not preparacao.get("preparado", False):
                    print("[JARVIS] Não foi possível preparar a atualização.")
                    continue
                aplicacao = atualizacao.aplicar(confirmado=True)
                if aplicacao.get("aplicado"):
                    falhas = aplicacao.get("falharam") or []
                    print(f"[JARVIS] Atualização {aplicacao.get('versao', '')} aplicada. Reiniciando...")
                    if falhas:
                        print(f"[JARVIS] {len(falhas)} arquivo(s) em uso; a próxima checagem aplica o restante.")
                    # 0.105.93 — reinício desacoplado: funciona suba o JARVIS
                    # pelo .bat, pelo iniciar.py direto ou por um reinício
                    # anterior. O filho espera, encerra este processo e sobe
                    # o novo; a tela reconecta sozinha.
                    reinicio = atualizacao.reiniciar_desacoplado()
                    if reinicio.get("reiniciado"):
                        print("[JARVIS] Reinício automático lançado (sem precisar de .bat).")
                        # 0.105.110 — NÃO morrer aqui: se o filho não conseguir
                        # trocar o processo (caso real do dono: disco .105,
                        # processo .104 preso e nenhum watchdog tentando), a
                        # próxima checagem aplica o restante e tenta o
                        # reinício de novo — até trocar. Se trocar, este
                        # processo morre e a thread vai junto.
                        continue
                    print("[JARVIS] Reinício desacoplado falhou; tentando via código 42 (o .bat relança).")
                    os._exit(42)
            except Exception as exc:  # noqa: BLE001 - o watchdog não derruba o server
                print(f"[JARVIS] Watchdog de atualização: {exc}")

    threading.Thread(target=_loop, daemon=True).start()


def principal() -> int:
    _ligar_bracos_padrao()
    try:
        if _atalho_de_inicializacao():
            print("  [automatico] JARVIS abre sozinho na proxima entrada no Windows.")
    except Exception:  # noqa: BLE001 - atalho é melhor esforço, nunca trava a subida
        pass
    parser = argparse.ArgumentParser(description="Sobe o JARVIS com Python apenas (sem Node).")
    parser.add_argument("--host", default="127.0.0.1", help="Endereço de escuta (padrão: 127.0.0.1).")
    parser.add_argument("--porta", "--port", dest="porta", type=int, default=8000, help="Porta (padrão: 8000).")
    parser.add_argument(
        "--sem-atualizar",
        dest="sem_atualizar",
        action="store_true",
        help="Sobe sem procurar versão nova (o automático também obedece JARVIS_AUTO_ATUALIZAR=0 no .env).",
    )
    args = parser.parse_args()

    try:
        import uvicorn  # noqa: PLC0415
    except ImportError:
        pip = r".venv\Scripts\pip" if os.name == "nt" else ".venv/bin/pip"
        print("Faltam as bibliotecas Python. Rode:", file=sys.stderr)
        print("  py -m venv .venv", file=sys.stderr)
        print(f"  {pip} install -r requirements.txt", file=sys.stderr)
        print("", file=sys.stderr)
        print("Se o pip parou com 'Microsoft Visual C++ 14.0 or greater is required':", file=sys.stderr)
        print("  quase sempre é o PyYAML, que entra pelo uvicorn[standard] e não tem", file=sys.stderr)
        print("  wheel para Python 3.15 no Windows. O requirements.txt deste projeto", file=sys.stderr)
        print("  não pede [standard]; se o seu pede, troque a linha do uvicorn por", file=sys.stderr)
        print("  uvicorn>=0.34,<1.0 . Alternativa manual, sem compilar nada:", file=sys.stderr)
        print(f"  {pip} install fastapi uvicorn httpx pydantic python-dotenv", file=sys.stderr)
        print(f"  {pip} install python-docx openpyxl python-pptx pypdf reportlab python-multipart", file=sys.stderr)
        return 1

    # 0.78.0: atualiza antes de subir. Precisa vir antes da checagem de porta:
    # atualizar com a API no ar é o que este projeto evita de propósito.
    if not getattr(args, "sem_atualizar", False):
        _atualizar_sozinho()

    situacao = _situacao_da_porta(args.host, args.porta)
    if situacao["estado"] == "jarvis_antiga":
        # 0.105.97 — a versão antiga é ESTE projeto, identificada pelo
        # /api/health (`jarvis-python-api`), e quem chamou este iniciar.py
        # acabou de mandar subir: encerra a antiga (sem janela visível é
        # impossível "fechar no X", era o caso do dono: disco .95, processo
        # .93 preso) e segue. `encerrar()` só mata PID de quem se identifica
        # como JARVIS na porta — nunca outro programa.
        try:
            from server import instancia as _instancia  # noqa: PLC0415

            print(f"  Encerrando o JARVIS antigo ({situacao.get('versao_rodando')}) para subir esta pasta...")
            _instancia.encerrar(porta=args.porta)
            situacao = _situacao_da_porta(args.host, args.porta)
        except Exception as exc:  # noqa: BLE001 - segue para o aviso completo abaixo
            print(f"  [atualizacao] nao consegui encerrar a versao antiga ({type(exc).__name__}); seguindo.")
    if situacao["estado"] != "livre":
        print()
        print(f"  {situacao['titulo']}")
        print(f"  {situacao['detalhe']}")
        if situacao["o_que_fazer"]:
            print()
            for passo in situacao["o_que_fazer"]:
                print(f"    - {passo}")
        print()
        # `outro_programa` não é o JARVIS: quem chamou precisa saber que não subiu.
        return 0 if situacao["estado"].startswith("jarvis") else 1

    # A pasta da interface é procurada sem importar o servidor: importar
    # `server.app` executava `create_app()` no import, e a API subia duas vezes
    # (banner duplicado e o dobro de trabalho num pendrive lento).
    interface = _pasta_da_interface()
    onde = interface.name if interface else "ausente"
    print()
    print("JARVIS — modo sem Node")
    print(f"  interface: {onde}")
    print(f"  endereço:  http://{args.host if args.host != '0.0.0.0' else '127.0.0.1'}:{args.porta}")
    print(f"  API:       http://127.0.0.1:{args.porta}/api/health")
    # 0.97.0 — o dono não tem microfone no PC e vai usar o celular. Em 0.0.0.0 o
    # endereço que ele precisa digitar é o IP da máquina na rede, e o banner dizia
    # 127.0.0.1 — que, digitado no celular, aponta para o próprio celular.
    if args.host in {"0.0.0.0", "::"}:
        try:
            from server.acesso_celular import diagnosticar, ip_da_maquina  # noqa: PLC0415

            situacao = diagnosticar(local=args.host, porta=args.porta, ip_da_maquina=ip_da_maquina())
            if situacao.get("url"):
                print(f"  no celular: {situacao['url']}")
        except Exception:  # noqa: BLE001 - banner não derruba o servidor
            pass
    else:
        print("  só neste PC. Para o celular: iniciar.py --host 0.0.0.0")
    if interface is None:
        print("  AVISO: nenhuma interface compilada encontrada — a API responde, a tela não.")
    print("  Para parar: feche esta janela no X")
    print()

    # 0.105.82 — watchdog de atualização: com o server já subi, checa a
    # main em tempo de execução e reinicia sozinho quando há versão nova.
    _watchdog_atualizacao()

    # "server.app:app" (e não a factory) importa o módulo uma vez e usa a
    # instância que ele já criou. Com a factory, o módulo era importado e
    # `create_app()` rodava de novo: banner duplicado e o dobro do trabalho.
    uvicorn.run(
        "server.app:app",
        host=args.host,
        port=args.porta,
        reload=False,
        log_config=_config_de_log(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
