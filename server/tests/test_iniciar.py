"""Primeira execução sem Node: o erro que o usuário viu, e o atalho que o evita.

O caso real, copiado da tela dele:

    D:\\JARVIS>git pull
    fatal: not a git repository (or any of the parent directories): .git

    D:\\JARVIS>npm run dev
    'concurrently' não é reconhecido como um comando interno

Duas mensagens, nenhuma delas dizendo o que fazer. A pasta veio do zip (sem
`.git`) e o `node_modules` nunca existiu ali. O JARVIS tinha, o tempo todo, um
caminho que não precisa de Node nenhum: `iniciar.py` serve a API com a interface
compilada de `web-dist/`.

O que estes testes travam:

- `iniciar-jarvis.bat` existe, é **ASCII puro** (o console do Windows 10 1607 com
  `chcp 65001` embaralha acento), está em **CRLF** (o Notepad antigo amassa LF),
  todo `goto` tem rótulo e ele **não** chama git, npm nem instala nada sem avisar;
- `npm run dev` deixou de cuspir o erro cru do Windows: agora explica e oferece
  o caminho sem Node;
- o `package.json` aponta `dev` para o script novo.

Nada aqui executa os servidores: os testes leem os arquivos e rodam o Node só no
caso em que ele deve falhar rápido.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
BAT = RAIZ / "iniciar-jarvis.bat"
DEV = RAIZ / "scripts" / "dev.mjs"
NODE = shutil.which("node")


# ------------------------------------------------------------------ o .bat


def test_o_atalho_existe():
    assert BAT.is_file()


def test_o_atalho_e_ascii_puro_e_crlf():
    bruto = BAT.read_bytes()
    estranhos = [b for b in bruto if b > 127]
    assert estranhos == [], f"{len(estranhos)} bytes fora de ASCII"
    assert b"\r\n" in bruto
    assert bruto.count(b"\n") == bruto.count(b"\r\n"), "tem linha só com LF"


def test_todo_goto_tem_rotulo():
    texto = BAT.read_text(encoding="ascii")
    rotulos = set(re.findall(r"^:([A-Za-z_][\w]*)", texto, flags=re.MULTILINE))
    destinos = set(re.findall(r"goto\s+([A-Za-z_][\w]*)", texto, flags=re.IGNORECASE))
    faltando = destinos - rotulos
    assert faltando == set(), f"goto sem rótulo: {sorted(faltando)}"


def test_o_atalho_nao_chama_git_nem_npm():
    """Ele pode *citar* npm na explicação; o que não pode é executar."""
    comandos = [
        linha.strip().lower()
        for linha in BAT.read_text(encoding="ascii").splitlines()
        if not linha.strip().lower().startswith(("echo", "rem", "::"))
    ]
    for linha in comandos:
        for proibido in ("git pull", "git fetch", "git clone", "npm install", "npm run", "npm ci"):
            assert proibido not in linha, linha


def test_o_atalho_usa_iniciar_py_e_o_python_do_venv():
    texto = BAT.read_text(encoding="ascii")
    assert "iniciar.py" in texto
    assert r'".venv\Scripts\python.exe" iniciar.py' in texto


def test_o_atalho_avisa_antes_de_cada_passo_e_nao_pede_ctrl_c():
    texto = BAT.read_text(encoding="ascii")
    total = re.search(r"\[1/(\d+)\]", texto)
    assert total, "o atalho nao numera os passos como [1/N]"
    passos = int(total.group(1))
    assert passos >= 3
    for numero in range(1, passos + 1):
        assert f"[{numero}/{passos}]" in texto, f"[{numero}/{passos}]"
    assert "Ctrl+C" not in texto and "CTRL+C" not in texto
    assert "feche esta janela no X" in texto


def test_o_atalho_sabe_criar_o_venv_e_instalar_as_bibliotecas():
    texto = BAT.read_text(encoding="ascii")
    assert "%PYCMD% -m venv .venv" in texto
    assert "-m pip install -r requirements.txt" in texto
    assert "import uvicorn, fastapi, dotenv" in texto


def test_o_atalho_nao_abre_o_navegador_antes_da_api_responder():
    """Abrir antes mostra 'não foi possível acessar' e o usuário acha que quebrou."""
    texto = BAT.read_text(encoding="ascii")
    linha = next((l for l in texto.splitlines() if "api/health" in l and "start" in l), "")
    assert linha, "não há espera pela API"
    # 0.105.92 — o .bat abria via Start-Process direto; desde a 0.105.83
    # ele abre via `cmd /c start http://localhost:8000` DEPOIS do laço que
    # sonda o /api/health. O que o teste protege continua: navegador só
    # abre depois que a API responde (Invoke-WebRequest + Start-Sleep).
    assert "http://localhost:8000" in linha
    assert "Invoke-WebRequest" in linha
    assert "Start-Sleep" in linha


def test_o_atalho_termina_com_pause_para_ler_o_erro():
    texto = BAT.read_text(encoding="ascii")
    assert texto.count("pause") >= 4


# ------------------------------------------------- consertar-arquivos.bat


def test_o_conserto_existe_e_e_ascii_crlf():
    bruto = (RAIZ / "consertar-arquivos.bat").read_bytes()
    assert [b for b in bruto if b > 127] == []
    assert bruto.count(b"\n") == bruto.count(b"\r\n")


def test_o_conserto_explica_a_armadilha_do_maior_que():
    """`D:\\JARVIS>atualizar.bat` zera o arquivo: é o que aconteceu."""
    texto = (RAIZ / "consertar-arquivos.bat").read_text(encoding="ascii")
    assert "ZERAR" in texto
    assert "0 byte" in texto
    assert "copiar so o comando" in texto.lower() or "copiar só o comando" in texto.lower()


def test_o_conserto_acha_arquivo_vazio_antes_de_baixar():
    texto = (RAIZ / "consertar-arquivos.bat").read_text(encoding="ascii")
    assert "LSS 100" in texto
    assert "VAZIO" in texto and "FALTA" in texto


def test_o_conserto_preserva_dados_ao_copiar():
    texto = (RAIZ / "consertar-arquivos.bat").read_text(encoding="ascii")
    linha = next(l for l in texto.splitlines() if "robocopy" in l)
    assert "/XF .env" in linha
    for protegido in ("storage", ".venv", "node_modules", ".git"):
        assert protegido in linha, protegido
    assert "Remove-Item $d" in linha, "só a pasta temporária pode ser apagada"


def test_o_conserto_confere_depois_de_copiar():
    texto = (RAIZ / "consertar-arquivos.bat").read_text(encoding="ascii")
    assert texto.count("LSS 100") >= 2, "tem que rechecar depois do download"
    assert ":nao_deu" in texto


def test_todo_bat_da_raiz_tem_conteudo():
    """Arquivo de 0 byte é o sintoma do `>`; nenhum commit deve levar isso."""
    vazios = [bat.name for bat in RAIZ.glob("*.bat") if bat.stat().st_size < 100]
    assert vazios == []


# ------------------------------------------------------- npm run dev


def test_o_package_aponta_dev_para_o_script_novo():
    dados = json.loads((RAIZ / "package.json").read_text(encoding="utf-8"))
    assert dados["scripts"]["dev"] == "node scripts/dev.mjs"


def test_o_script_do_dev_explica_antes_de_falhar():
    texto = DEV.read_text(encoding="utf-8")
    assert "node_modules" in texto
    assert "iniciar.py" in texto
    assert "npm install" in texto


def test_o_script_do_dev_nao_instala_nada_sozinho():
    """Baixar 140 MB sem pedir é o que este atalho não faz."""
    texto = DEV.read_text(encoding="utf-8")
    assert "execFile" not in texto
    assert "execSync" not in texto
    for linha in texto.splitlines():
        sem_comentario = linha.split("//")[0]
        if "spawn" in sem_comentario or "exec" in sem_comentario:
            assert "npm" not in sem_comentario or "binConcurrently" in sem_comentario, linha
    assert "spawn(binConcurrently" in texto


@pytest.mark.skipif(NODE is None, reason="Node não está instalado nesta máquina")
def test_sem_node_modules_o_dev_diz_o_que_fazer(tmp_path):
    (tmp_path / "package.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
    pasta = tmp_path / "scripts"
    pasta.mkdir()
    shutil.copy(DEV, pasta / "dev.mjs")
    processo = subprocess.run(
        [NODE, str(pasta / "dev.mjs")],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert processo.returncode == 1
    saida = processo.stdout + processo.stderr
    assert "node_modules" in saida
    assert "iniciar.py" in saida
    assert "9.9.9" in saida, "a mensagem deve citar a versão desta pasta"
    assert "quebrado" in saida


def test_o_atalho_marca_que_a_atualizacao_ja_foi_checada():
    """Sem essa marca o iniciar.py repete a checagem e baixa o manifesto duas vezes."""
    texto = BAT.read_text(encoding="ascii")
    assert "-m server.atualizacao --auto" in texto
    assert "set JARVIS_AUTO_FEITO=1" in texto
    pos_python = texto.index("-m server.atualizacao --auto")
    pos_marca = texto.index("set JARVIS_AUTO_FEITO=1")
    assert pos_marca > pos_python, "a marca tem de vir depois da checagem"


# ------------------------------------------------- automático sem .bat (0.105.93)


def _carregar_iniciar(monkeypatch):
    """Importa o `iniciar.py` sem o re-exec para o .venv do topo do arquivo."""
    import importlib.util

    monkeypatch.setenv("JARVIS_SEM_VENV", "1")
    spec = importlib.util.spec_from_file_location("jarvis_iniciar_teste", RAIZ / "iniciar.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_watchdog_reinicia_sozinho_sem_depender_do_bat():
    """Pedido do dono: "não quero ter que ficar apertando atualizar.bat ou
    iniciar.bat toda vez que tiver uma atualização". O watchdog usa o
    reinício desacoplado; o código 42 fica só de plano B."""
    texto = (RAIZ / "iniciar.py").read_text(encoding="utf-8")
    assert "reiniciar_desacoplado()" in texto
    assert "os._exit(42)" in texto  # plano B, para quem subiu pelo .bat


def test_iniciar_encerra_a_versao_antiga_em_vez_de_desistir():
    """0.105.97 — disco .95 com o processo .93 preso na porta (sem janela
    para "fechar no X"): quem mandou subir pelo iniciar.py encerra a
    versão antiga identificada pelo /api/health e segue, em vez de só
    imprimir instruções e sair."""
    texto = (RAIZ / "iniciar.py").read_text(encoding="utf-8")
    assert 'situacao["estado"] == "jarvis_antiga"' in texto
    assert "_instancia.encerrar(porta=args.porta)" in texto


def test_bracos_padrao_ligam_mesmo_com_env_so_de_chaves(tmp_path, monkeypatch):
    """0.105.93 — quem liga os braços é o `iniciar.py`, não só o `.bat`:
    subir direto (ou voltar por reinício desacoplado) com `.env` só de
    chaves tem de deixar `pc=ligado`, como o `.bat` já fazia."""
    iniciar = _carregar_iniciar(monkeypatch)
    (tmp_path / ".env").write_text("OPENAI_API_KEY=segredo\n", encoding="utf-8")
    for nome in ("JARVIS_HOST_PC", "JARVIS_HOST_CELULAR", "JARVIS_HOST_ARRUMAR"):
        monkeypatch.delenv(nome, raising=False)
    iniciar._ligar_bracos_padrao(tmp_path)
    for nome in ("JARVIS_HOST_PC", "JARVIS_HOST_CELULAR", "JARVIS_HOST_ARRUMAR"):
        assert iniciar.os.environ[nome] == "1", nome


def test_abrir_sozinho_com_o_windows_tem_ligar_e_desligar():
    """0.105.95 — o dono esperou o topo mudar com o JARVIS fechado: programa
    fechado não se atualiza nem se abre. O automático de verdade é o
    atalho na pasta Inicializar (login do Windows) + watchdog; e tem
    botão para desfazer, sem apagar arquivo do projeto."""
    liga = (RAIZ / "automatico-windows.bat").read_text(encoding="ascii")
    desliga = (RAIZ / "automatico-windows-desligar.bat").read_text(encoding="ascii")
    assert "GetFolderPath('Startup')" in liga
    assert "CreateShortcut" in liga
    assert "JARVIS.lnk" in liga
    assert "iniciar-jarvis.bat" in liga
    assert "Remove-Item" in desliga
    assert "JARVIS.lnk" in desliga


def test_watchdog_checa_em_2_minutos_e_diz_no_console():
    """0.105.102 — o dono relatou "ta demorando demais" esperando a .101:
    o watchdog checava a cada 300 s e, sem versão nova, não imprimia nada
    — silêncio indistinguível de travamento. Intervalo menor + linha por
    checagem no console (a janela que ele já lê)."""
    texto = (RAIZ / "iniciar.py").read_text(encoding="utf-8")
    watchdog = texto[texto.index("def _watchdog_atualizacao"):]
    assert "intervalo_s: int = 120" in watchdog
    assert "Watchdog: sem versao nova" in watchdog


def test_principal_chama_bracos_e_atalho():
    """0.105.99 — a chamada dos braços no principal() se perdeu numa edição
    em paralelo da .93 (o helper existia e era testado, mas quem subia pelo
    iniciar.py direto nunca ligava os braços). Travado aqui: o corpo do
    principal tem de CHAMAR os dois helpers."""
    texto = (RAIZ / "iniciar.py").read_text(encoding="utf-8")
    principal = texto[texto.index("def principal"):]
    assert "_ligar_bracos_padrao()" in principal
    assert "_atalho_de_inicializacao()" in principal


def test_atalho_e_criado_uma_vez_e_respeita_o_desligado(tmp_path, monkeypatch):
    """0.105.99 — o JARVIS cria o próprio atalho de inicialização ao subir
    (pedido do dono: nada manual). Já existindo, não roda nada; com
    JARVIS_AUTOSTART=0, também não."""
    import subprocess as _subprocess

    iniciar = _carregar_iniciar(monkeypatch)
    appdata = tmp_path / "AppData" / "Roaming"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("JARVIS_AUTOSTART", raising=False)
    chamadas: list = []

    def run_falso(args, **kwargs):
        chamadas.append(args)
        return _subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(_subprocess, "run", run_falso)
    assert iniciar._atalho_de_inicializacao(tmp_path) is True
    assert chamadas, "devia ter criado o atalho via PowerShell"
    comando = " ".join(chamadas[0])
    assert "JARVIS.lnk" in comando
    assert "iniciar-jarvis.bat" in comando

    monkeypatch.setenv("JARVIS_AUTOSTART", "0")
    chamadas.clear()
    assert iniciar._atalho_de_inicializacao(tmp_path) is False
    assert not chamadas


def test_bracos_padrao_respeitam_o_env_explicito(tmp_path, monkeypatch):
    """Linha explícita no `.env` manda: `JARVIS_HOST_PC=0` continua
    desligando (o helper não seta nada e o `load_dotenv` lê o 0)."""
    iniciar = _carregar_iniciar(monkeypatch)
    (tmp_path / ".env").write_text(
        "JARVIS_HOST_PC=0\n# JARVIS_HOST_CELULAR=0 (comentário não conta)\n",
        encoding="utf-8",
    )
    for nome in ("JARVIS_HOST_PC", "JARVIS_HOST_CELULAR", "JARVIS_HOST_ARRUMAR"):
        monkeypatch.delenv(nome, raising=False)
    iniciar._ligar_bracos_padrao(tmp_path)
    assert "JARVIS_HOST_PC" not in iniciar.os.environ
    assert iniciar.os.environ["JARVIS_HOST_CELULAR"] == "1"


def test_watchdog_nao_morre_depois_de_lancar_o_reinicio():
    """0.105.110 — print real do dono: disco .105, processo .104 preso porque
    a thread do watchdog encerrava após lançar o filho de reinício; se o
    filho falhasse, ninguém tentava de novo. Agora o loop continua."""
    texto = (RAIZ / "iniciar.py").read_text(encoding="utf-8")
    watchdog = texto[texto.index("def _watchdog_atualizacao"):]
    assert "NÃO morrer aqui" in watchdog


def test_automatico_windows_define_pasta_de_trabalho_como_texto():
    """0.105.111 — colar real do dono: "não é possível converter o valor
    D:\\JARVIS do tipo PathInfo em string" em $s.WorkingDirectory=$PWD —
    o atalho era criado sem pasta de trabalho. $PWD.Path é texto."""
    texto = (RAIZ / "automatico-windows.bat").read_text(encoding="ascii")
    assert "$s.WorkingDirectory=$PWD.Path" in texto
    assert "$s.WorkingDirectory=$PWD;" not in texto
