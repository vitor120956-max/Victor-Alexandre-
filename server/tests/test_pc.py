"""Testes da camada do PC — nada aqui abre programa de verdade."""
from __future__ import annotations

from pathlib import Path

import pytest

from server import pc


@pytest.fixture(autouse=True)
def _ligado(monkeypatch):
    monkeypatch.setenv(pc.AMBIENTE, "1")
    monkeypatch.setattr(pc.sys, "platform", "win32")


def test_programas_lista_sem_executar(monkeypatch):
    monkeypatch.delenv(pc.AMBIENTE, raising=False)
    lista = pc.programas()
    assert lista["ligado"] is False
    assert lista["lista"] == "aberta"
    assert {item["nome"] for item in lista["atalhos_programas"]} >= {"notepad", "calc", "cmd", "powershell"}
    assert {item["nome"] for item in lista["atalhos_comandos"]} >= {"ip", "sistema", "processos"}


def test_abrir_programa_resolve_apelido():
    chamados: list[str] = []
    resultado = pc.abrir_programa("bloco de notas", abrir=chamados.append)
    assert chamados == ["notepad.exe"]
    assert resultado["programa"] == "notepad"
    assert "Bloco de notas" in resultado["resposta"]


def test_abrir_programa_lista_aberta_aceita_nome_livre():
    """Lista aberta: um nome fora dos atalhos é tentado como executável."""
    chamados: list[str] = []
    resultado = pc.abrir_programa("chrome", abrir=chamados.append)
    assert chamados == ["chrome"]
    assert resultado["programa"] == "chrome"


def test_abrir_programa_recusa_executavel_nao_encontrado():
    def abrir(exe: str) -> None:
        raise FileNotFoundError(exe)

    with pytest.raises(pc.PcError) as erro:
        pc.abrir_programa("programa_que_nao_existe", abrir=abrir)
    assert "Não achei o executável" in str(erro.value)


def test_abrir_programa_sem_o_windows_recusa(monkeypatch):
    monkeypatch.setattr(pc.sys, "platform", "linux")
    with pytest.raises(pc.PcError):
        pc.abrir_programa("notepad", abrir=lambda exe: None)


def test_abrir_programa_com_executavel_ausente():
    def abrir(exe: str) -> None:
        raise FileNotFoundError(exe)

    with pytest.raises(pc.PcError):
        pc.abrir_programa("calc", abrir=abrir)


def test_abrir_programa_desligado(monkeypatch):
    monkeypatch.delenv(pc.AMBIENTE, raising=False)
    with pytest.raises(pc.PcError) as erro:
        pc.abrir_programa("notepad", abrir=lambda exe: None)
    # 0.95.14 — a mensagem aponta o .bat, não manda digitar variável.
    assert ".bat" in str(erro.value)


@pytest.mark.parametrize(
    ("apelido", "chave", "url"),
    [
        ("youtube", "youtube", "https://www.youtube.com"),
        ("gov.br", "gov", "https://www.gov.br"),
        ("google drive", "drive", "https://drive.google.com"),
        ("gmail", "gmail", "https://mail.google.com"),
    ],
)
def test_resolver_site_usa_apenas_destinos_conhecidos(apelido, chave, url):
    assert pc.resolver_site(apelido) == {
        "site": chave,
        "url": url,
        "rotulo": pc.SITES_WEB[chave][1],
    }


def test_resolver_site_aceita_url_livre():
    """Lista aberta: qualquer endereço HTTPS entra."""
    resultado = pc.resolver_site("https://exemplo.com")
    assert resultado["url"] == "https://exemplo.com"
    assert resultado["rotulo"] == "https://exemplo.com"


def test_resolver_site_recusa_endereco_sem_protocolo():
    with pytest.raises(pc.PcError, match="endereço completo"):
        pc.resolver_site("exemplo.com")


def test_abrir_site_sem_confirmacao_nao_abre_navegador():
    chamados: list[tuple[str, int]] = []
    resultado = pc.abrir_site("youtube", abrir=lambda url, new=0: chamados.append((url, new)) or True)
    assert chamados == []
    assert resultado["executado"] is False
    assert "Confirme" in resultado["o_que_fazer"]


def test_abrir_site_confirmado_abre_no_navegador_do_pc():
    chamados: list[tuple[str, int]] = []
    resultado = pc.abrir_site(
        "drive",
        confirmado=True,
        abrir=lambda url, new=0: chamados.append((url, new)) or True,
    )
    assert chamados == [("https://drive.google.com", 2)]
    assert resultado["executado"] is True
    assert "não no celular" in resultado["mensagem"]


def test_abrir_site_desligado_recusa_sem_chamar_navegador(monkeypatch):
    monkeypatch.delenv(pc.AMBIENTE, raising=False)
    chamados: list[str] = []
    with pytest.raises(pc.PcError, match="camada do PC está desligada"):
        pc.abrir_site("gmail", confirmado=True, abrir=lambda url, new=0: chamados.append(url) or True)
    assert chamados == []


def _casa(monkeypatch, tmp_path: Path) -> Path:
    casa = tmp_path / "casa"
    (casa / "Downloads").mkdir(parents=True)
    monkeypatch.setattr(pc.Path, "home", classmethod(lambda cls: casa))
    monkeypatch.setattr(pc.dados, "raiz", lambda: tmp_path / "storage")
    (tmp_path / "storage").mkdir()
    return casa


def test_abrir_arquivo_abre_pdf_do_downloads(monkeypatch, tmp_path: Path):
    casa = _casa(monkeypatch, tmp_path)
    arquivo = casa / "Downloads" / "contrato.pdf"
    arquivo.write_bytes(b"%PDF-1.4")
    chamados: list[str] = []
    resultado = pc.abrir_arquivo("Downloads/contrato.pdf" if False else str(arquivo), abrir=chamados.append)
    assert chamados == [str(arquivo.resolve())]
    assert resultado["nome"] == "contrato.pdf"


def test_abrir_arquivo_recusa_fora_das_pastas(monkeypatch, tmp_path: Path):
    _casa(monkeypatch, tmp_path)
    with pytest.raises(pc.PcError):
        pc.abrir_arquivo("/etc/passwd", abrir=lambda caminho: None)


def test_abrir_arquivo_recusa_executavel(monkeypatch, tmp_path: Path):
    casa = _casa(monkeypatch, tmp_path)
    arquivo = casa / "Downloads" / "instalador.exe"
    arquivo.write_bytes(b"MZ")
    with pytest.raises(pc.PcError) as erro:
        pc.abrir_arquivo(str(arquivo), abrir=lambda caminho: None)
    assert "executável" in str(erro.value)


def test_abrir_arquivo_recusa_extensao_desconhecida(monkeypatch, tmp_path: Path):
    casa = _casa(monkeypatch, tmp_path)
    arquivo = casa / "Downloads" / "coisa.xyz"
    arquivo.write_text("x", encoding="utf-8")
    with pytest.raises(pc.PcError):
        pc.abrir_arquivo(str(arquivo), abrir=lambda caminho: None)


def test_abrir_arquivo_inexistente(monkeypatch, tmp_path: Path):
    _casa(monkeypatch, tmp_path)
    with pytest.raises(pc.PcError):
        pc.abrir_arquivo(str(tmp_path / "storage" / "nao-existe.pdf"), abrir=lambda caminho: None)


def test_rodar_comando_devolve_saida():
    def executar(linha: list[str]):
        assert linha == ["ipconfig"]
        return 0, "Adaptador Ethernet: 192.168.0.10", ""

    resultado = pc.rodar_comando("ip", executar=executar)
    assert "192.168.0.10" in resultado["saida"]
    assert resultado["codigo"] == 0
    assert "Endereços de rede" in resultado["resposta"]


def test_rodar_comando_lista_aberta_aceita_linha_livre():
    """Lista aberta: qualquer linha é aceita, roda como lista sem shell."""
    def executar(linha: list[str]):
        assert linha == ["ipconfig", "/all"]
        return 0, "rede ok", ""

    resultado = pc.rodar_comando("ipconfig /all", executar=executar)
    assert resultado["saida"] == "rede ok"
    assert resultado["codigo"] == 0


def test_rodar_comando_recusa_linha_vazia():
    with pytest.raises(pc.PcError):
        pc.rodar_comando("   ", executar=lambda linha: (0, "", ""))


def test_rodar_comando_corta_saida_gigante():
    resultado = pc.rodar_comando("sistema", executar=lambda linha: (0, "x" * 10_000, ""))
    assert len(resultado["saida"]) <= pc.MAX_SAIDA + 40
    assert resultado["saida"].endswith("(saída cortada)")


def test_rodar_comando_usa_erro_quando_nao_ha_saida():
    resultado = pc.rodar_comando("processos", executar=lambda linha: (1, "", "acesso negado"))
    assert resultado["saida"] == "acesso negado"
    assert resultado["codigo"] == 1


def test_rodar_comando_desligado(monkeypatch):
    monkeypatch.delenv(pc.AMBIENTE, raising=False)
    with pytest.raises(pc.PcError):
        pc.rodar_comando("ip", executar=lambda linha: (0, "", ""))


def test_comando_lista_aberta_mas_sem_shell():
    """Lista aberta: a linha é aceita, mas roda via shlex.split (sem shell).

    `;` não é interpretado como separador de comando — fica grudado no
    argumento, e `rm` não vira um comando à parte. Garante que não há
    injeção de shell: um único subprocess, sem comando adicional."""
    linhas_vistas: list[list[str]] = []

    def executar(linha: list[str]):
        linhas_vistas.append(linha)
        return 0, "ok", ""

    pc.rodar_comando("ipconfig; rm -rf /", executar=executar)
    # Um único subprocess, sem comando adicional. O `;` não abriu outro comando.
    assert len(linhas_vistas) == 1
    # O `;` não foi interpretado como separador: não há "rm" sozinho na
    # primeira posição (que seria o executável de um segundo comando).
    assert linhas_vistas[0][0].startswith("ipconfig")
    assert "rm" not in linhas_vistas[0][:1]


def test_microfone_diagnostico_lista_e_habilita():
    """Diagnostica o microfone: devolve a lista de dispositivos e os habilitados."""
    json_saida = (
        '{"Dispositivos":[{"Nome":"Microfone (VIA HD Audio)","Status":"OK","Habilitado":0,'
        '"Id":"AUDIO\\\\1"},{"Nome":"Headphone","Status":"OK","Habilitado":1,"Id":"AUDIO\\\\2"}],'
        '"Habilitados":["Microfone (VIA HD Audio)"]}'
    )

    def executar(linha: list[str]):
        assert linha[0] == "powershell"
        return 0, json_saida, ""

    resultado = pc.diagnostico_microfone(executar=executar)
    assert resultado["vazio"] is False
    assert len(resultado["microfones"]) == 2
    assert resultado["microfones"][0]["nome"] == "Microfone (VIA HD Audio)"
    assert resultado["microfones"][0]["habilitado"] == 0
    assert resultado["habilitados"] == ["Microfone (VIA HD Audio)"]
    assert "Microfone (VIA HD Audio)" in resultado["resposta"]
    assert "Habilitados pelo JARVIS" in resultado["resposta"]


def test_microfone_diagnostico_sem_dispositivos():
    def executar(linha: list[str]):
        return 0, '{"Dispositivos":[],"Habilitados":[]}', ""

    resultado = pc.diagnostico_microfone(executar=executar)
    assert resultado["microfones"] == []
    assert "Nenhum dispositivo de entrada" in resultado["resposta"]


def test_microfone_diagnostico_nenhum_desabilitado():
    def executar(linha: list[str]):
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[]}'
        ), ""

    resultado = pc.diagnostico_microfone(executar=executar)
    assert "Nenhum dispositivo PnP estava desabilitado" in resultado["resposta"]


def test_microfone_diagnostico_sem_o_windows_recusa(monkeypatch):
    monkeypatch.setattr(pc.sys, "platform", "linux")
    with pytest.raises(pc.PcError):
        pc.diagnostico_microfone(executar=lambda linha: (0, "", ""))


def test_microfone_diagnostico_desligado(monkeypatch):
    monkeypatch.delenv(pc.AMBIENTE, raising=False)
    with pytest.raises(pc.PcError):
        pc.diagnostico_microfone(executar=lambda linha: (0, "", ""))


def test_iniciar_liga_camadas_mesmo_com_env_de_chaves():
    """0.105.91 — o PC do dono subiu na 0.105.90 com a camada desligada.

    O `iniciar-jarvis.bat` só fazia `set JARVIS_HOST_PC=1` quando o `.env`
    **não existia**; com `.env` só de chaves (o caso real), os braços
    ficavam desligados e a skill recusava. O padrão é LIGADO salvo linha
    explícita no `.env` (aí quem manda é o `.env`: o .bat desliga a
    variável dele e o `load_dotenv` lê o valor de lá)."""
    raiz = Path(__file__).resolve().parents[2]
    texto = (raiz / "iniciar-jarvis.bat").read_text(encoding="ascii")
    assert 'if not exist ".env" if not defined JARVIS_HOST_PC' not in texto
    assert 'if not exist ".env" if not defined JARVIS_HOST_CELULAR' not in texto
    assert 'findstr /B /L /C:"JARVIS_HOST_PC="' in texto
    assert 'findstr /B /L /C:"JARVIS_HOST_CELULAR="' in texto
    assert "set JARVIS_HOST_PC=1" in texto


def test_recusa_da_camada_indica_o_remedio_certo(monkeypatch):
    """O recado mandava abrir o `arrumar-pc.bat` — que NÃO liga a camada
    do PC (ele só roda a limpeza com `JARVIS_HOST_ARRUMAR` no próprio
    processo). Quem liga é o `iniciar-jarvis.bat`."""
    monkeypatch.delenv(pc.AMBIENTE, raising=False)
    with pytest.raises(pc.PcError) as excinfo:
        pc.diagnostico_microfone(executar=lambda linha: (0, "", ""))
    mensagem = str(excinfo.value)
    assert "iniciar-jarvis.bat" in mensagem
    assert "arrumar-pc.bat" not in mensagem


def test_microfone_diagnostico_usa_timeout_longo(monkeypatch):
    """0.105.94 — evidência na tela do dono (02:35): com a camada ligada, o
    PowerShell frio enumerando PnP passou dos 25 s do TIMEOUT genérico e o
    diagnóstico foi interrompido sem relatório. O diagnóstico tem timeout
    próprio (90 s); o genérico continua valendo para rodar_comando."""
    import subprocess

    capturado: dict = {}

    def run_falso(*args, **kwargs):
        capturado.update(kwargs)
        raise subprocess.TimeoutExpired(args[0] if args else "powershell", kwargs.get("timeout"))

    monkeypatch.setattr(pc.subprocess, "run", run_falso)
    with pytest.raises(pc.PcError, match="90s"):
        pc.diagnostico_microfone()
    assert capturado["timeout"] == pc.TIMEOUT_MICROFONE
    assert pc.TIMEOUT_MICROFONE > pc.TIMEOUT


def test_microfone_diagnostico_comando_poro_seguro():
    """O PowerShell do diagnóstico é um comando fixo: não há injeção."""
    def executar(linha: list[str]):
        return 0, '{"Dispositivos":[],"Habilitados":[]}', ""

    linhas: list[list[str]] = []
    def executar_captura(linha: list[str]):
        linhas.append(linha)
        return 0, '{"Dispositivos":[],"Habilitados":[]}', ""

    pc.diagnostico_microfone(executar=executar_captura)
    # Um único subprocess: powershell com -Command e o script fixo.
    assert len(linhas) == 1
    assert linhas[0][0] == "powershell"
    assert "-Command" in linhas[0]
    # O script é fixo — não contém nada vindo do usuário.


# 0.105.84 — teste de captura real (RMS).
# 0.105.85 — o gravador é injetado (`gravar` devolve PCM). Nada de fakear o
# `wave`: foi esse fake que escondeu que `wave.open(0, "wb")` nunca gravou
# microfone nenhum (é um Wave_write de arquivo, sem `readframes`).


def _audio_com_som() -> bytes:
    # 16-bit PCM: samples alternados altos → RMS alto.
    return b"".join(int(10000 * (1 if i % 2 else -1)).to_bytes(2, "little", signed=True)
                    for i in range(64))


def test_teste_captura_audio_com_som(monkeypatch):
    monkeypatch.setattr(pc, "audioop", None)  # força o fallback manual de RMS
    segundos_vistos: list[int] = []

    def gravar(segundos: int) -> bytes:
        segundos_vistos.append(segundos)
        return _audio_com_som()

    resultado = pc.teste_captura_audio(gravar=gravar)
    assert segundos_vistos == [3]
    assert resultado["captura"] is True
    assert resultado["rms"] > 50
    assert "entregou áudio" in resultado["resposta"]


def test_teste_captura_audio_mudo(monkeypatch):
    monkeypatch.setattr(pc, "audioop", None)
    resultado = pc.teste_captura_audio(gravar=lambda _segundos: b"\x00\x00" * 64)
    assert resultado["captura"] is False
    assert resultado["rms"] == 0
    assert "mudo" in resultado["resposta"]


def test_teste_captura_audio_sem_dispositivo():
    def gravar(_segundos: int) -> bytes:
        raise RuntimeError("sem dispositivo")

    resultado = pc.teste_captura_audio(gravar=gravar)
    assert resultado["captura"] is False
    assert "dispositivo de captura padrão" in resultado["resposta"]
    # "Não consegui gravar" (falha do teste) não é "veio mudo" (gravou ~0).
    assert "mudo" not in resultado["resposta"]


def test_teste_captura_audio_gravacao_vazia():
    resultado = pc.teste_captura_audio(gravar=lambda _segundos: b"")
    assert resultado["captura"] is False
    assert resultado["rms"] == 0
    assert "veio vazia" in resultado["resposta"]


def test_teste_captura_audio_recusa_sem_windows(monkeypatch):
    monkeypatch.setattr(pc.sys, "platform", "linux")
    with pytest.raises(pc.PcError):
        pc.teste_captura_audio()


def test_microfone_diagnostico_inclui_teste_de_captura(monkeypatch):
    monkeypatch.setattr(pc, "audioop", None)

    def executar(linha: list[str]):
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[]}'
        ), ""

    resultado = pc.diagnostico_microfone(
        executar=executar, gravar=lambda _segundos: b"\x00\x00" * 32
    )
    assert "teste" in resultado
    assert resultado["teste"]["captura"] is False
    assert "mudo" in resultado["resposta"]


# 0.105.88 — endpoint do Som (mmsys) é outra camada do PnP: dispositivo
# habilitado no Gerenciador pode seguir "Atualmente indisponível" na Gravação.

def test_microfone_diagnostico_script_le_endpoints():
    assert "MMDevices\\Audio\\Capture" in pc.POWERSHELL_MICROFONE
    assert "EndpointsAtivados" in pc.POWERSHELL_MICROFONE
    assert "Enable-PnpDevice" in pc.POWERSHELL_MICROFONE


def test_microfone_diagnostico_endpoint_desabilitado_que_falhou():
    def executar(linha: list[str]):
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[],'
            '"Endpoints":[{"Nome":"Microfone (VIA HD Audio)","Estado":"desabilitado"}],'
            '"EndpointsAtivados":[],'
            '"EndpointsFalharam":["Microfone (VIA HD Audio)"]}'
        ), ""

    resultado = pc.diagnostico_microfone(
        executar=executar, gravar=lambda _segundos: b"\x00\x00" * 32
    )
    assert resultado["microfones"][0]["endpoint"] == "desabilitado"
    assert resultado["endpoints_falharam"] == ["Microfone (VIA HD Audio)"]
    assert "endpoint desabilitado" in resultado["resposta"]
    assert "Não consegui ativar pelo JARVIS" in resultado["resposta"]
    assert "Ativar" in resultado["resposta"]


def test_microfone_diagnostico_endpoint_ativado_pelo_jarvis():
    def executar(linha: list[str]):
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[],'
            '"Endpoints":[{"Nome":"Microfone (VIA HD Audio)","Estado":"ativo"}],'
            '"EndpointsAtivados":["Microfone (VIA HD Audio)"],'
            '"EndpointsFalharam":[]}'
        ), ""

    resultado = pc.diagnostico_microfone(
        executar=executar, gravar=lambda _segundos: b"\x00\x00" * 32
    )
    assert resultado["endpoints_ativados"] == ["Microfone (VIA HD Audio)"]
    assert "Endpoints ativados pelo JARVIS" in resultado["resposta"]
    assert "Definir padrão" in resultado["resposta"]


def test_microfone_diagnostico_endpoint_sem_presenca_manda_checar_jack():
    def executar(linha: list[str]):
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[],'
            '"Endpoints":[{"Nome":"Microfone (VIA HD Audio)","Estado":"nao-presente"}],'
            '"EndpointsAtivados":[],'
            '"EndpointsFalharam":[]}'
        ), ""

    resultado = pc.diagnostico_microfone(
        executar=executar, gravar=lambda _segundos: b"\x00\x00" * 32
    )
    assert resultado["microfones"][0]["endpoint"] == "nao-presente"
    assert "Sem nada ligado detectado" in resultado["resposta"]
    assert "jack" in resultado["resposta"]


def test_microfone_diagnostico_script_usa_nome_amigavel_do_endpoint():
    """0.105.98 — no relatório real do dono, todos os endpoints se chamavam
    só "VIA HD Audio" (a primeira string com VIA das Properties é o nome da
    interface, igual para todos). O nome certo é a PKEY_Device_FriendlyName;
    e saída óbvia (Alto-falantes/SPDIF) sem a propriedade IsRenderEndpoint
    não entra mais como se fosse microfone."""
    assert "{a45c254e-df1c-4efd-8020-67d146a850e0},2" in pc.POWERSHELL_MICROFONE
    assert "alto.falantes" in pc.POWERSHELL_MICROFONE
    assert "*VIA*" not in pc.POWERSHELL_MICROFONE


def test_microfone_diagnostico_script_tenta_definir_padrao():
    """0.105.101 — definir padrão saiu do script principal: invocação
    separada (crash contido no subprocesso), tentando a interface Vista e
    a do Windows 7+; o script principal só emite o Id do endpoint. O
    Windows do dono devolveu E_NOINTERFACE na Vista (print das 06:18)."""
    assert "SetDefaultEndpoint" not in pc.POWERSHELL_MICROFONE
    assert "Id=('{0.0.1.00000000}.'" in pc.POWERSHELL_MICROFONE
    assert "SetDefaultEndpoint" in pc.POWERSHELL_DEFINIR_PADRAO
    assert "870A36D2-9378-41DA-8DCB-074E6CFFFFFF" in pc.POWERSHELL_DEFINIR_PADRAO
    assert "167E6F3B-C35F-4E47-A4AB-CEA463CCB842" in pc.POWERSHELL_DEFINIR_PADRAO
    assert "__ENDPOINT_ID__" in pc.POWERSHELL_DEFINIR_PADRAO
    # 0.105.103 — sem InterfaceIsIUnknown o RCW pode nem fazer o
    # QueryInterface direito (E_NOINTERFACE espúrio nas duas vias).
    assert pc.POWERSHELL_DEFINIR_PADRAO.count("InterfaceIsIUnknown") == 2


def test_microfone_diagnostico_padrao_definido_pelo_jarvis():
    chamadas: list[str] = []

    def executar(linha: list[str]):
        chamadas.append(linha[-1])
        if "SetDefaultEndpoint" in linha[-1]:
            return 0, "OK vista", ""
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[],'
            '"Endpoints":[{"Nome":"Microfone","Estado":"ativo",'
            '"Id":"{0.0.1.00000000}.{1ee3a00d-02a8-4b5b-9c9a-0123456789ab}"}],'
            '"EndpointsAtivados":[],'
            '"EndpointsFalharam":[]}'
        ), ""

    # Áudio audível (1000/-1000 alternado): a captura abriu no padrão novo.
    resultado = pc.diagnostico_microfone(
        executar=executar, gravar=lambda _s: b"\xe8\x03\x18\xfc" * 32
    )
    assert resultado["padrao_definido"] == "Microfone"
    assert resultado["teste"]["captura"] is True
    assert "definido pelo JARVIS" in resultado["resposta"]
    assert "falta definir o padrão" not in resultado["resposta"]
    assert len(chamadas) == 2
    assert "1ee3a00d-02a8-4b5b-9c9a-0123456789ab" in chamadas[1]


def test_microfone_diagnostico_sem_padrao_manda_definir_padrao():
    """0.105.98/0.105.101 — microfone ativo, o JARVIS tentou as duas vias e
    o Windows recusou: o erro aparece no relatório e o clique exato de
    Definir padrão no microfone é o passo que falta."""
    def executar(linha: list[str]):
        if "SetDefaultEndpoint" in linha[-1]:
            return 1, "", "E_NOINTERFACE nas duas vias"
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[],'
            '"Endpoints":[{"Nome":"Microfone","Estado":"ativo",'
            '"Id":"{0.0.1.00000000}.{1ee3a00d-02a8-4b5b-9c9a-0123456789ab}"}],'
            '"EndpointsAtivados":[],'
            '"EndpointsFalharam":[]}'
        ), ""

    def gravar_falha(_segundos):
        raise RuntimeError("waveInOpen falhou (código 2): sem dispositivo de captura padrão")

    resultado = pc.diagnostico_microfone(executar=executar, gravar=gravar_falha)
    assert resultado["teste"]["captura"] is False
    assert resultado["padrao_definido"] == ""
    assert "E_NOINTERFACE" in resultado["resposta"]
    assert "Falta definir o padrão na mão" in resultado["resposta"]
    assert "Microfone" in resultado["resposta"]


def test_microfone_diagnostico_microfone_desconectado_manda_plugar():
    """0.105.101 — o caso real do print das 06:18: "Microfone —
    desconectado" (nada no jack) com loopbacks ativos. Loopback como
    padrão gravaria o som do PC, não a voz: o JARVIS nem tenta definir
    padrão nele; o relatório aponta o passo físico (jack traseiro)."""
    def executar(linha: list[str]):
        if "SetDefaultEndpoint" in linha[-1]:
            raise AssertionError("loopback nunca vira alvo de Definir padrão")
        return 0, (
            '{"Dispositivos":['
            '{"Nome":"Mixagem estéreo (VIA HD Audio)","Status":"Unknown","Habilitado":-1,"Id":"M"},'
            '{"Nome":"Áudio CD (VIA HD Audio)","Status":"Unknown","Habilitado":-1,"Id":"C"}],'
            '"Habilitados":[],'
            '"Endpoints":['
            '{"Nome":"Microfone","Estado":"desconectado",'
            '"Id":"{0.0.1.00000000}.{1ee3a00d-02a8-4b5b-9c9a-0123456789ab}"},'
            '{"Nome":"Mixagem estéreo","Estado":"ativo",'
            '"Id":"{0.0.1.00000000}.{2ee3a00d-02a8-4b5b-9c9a-0123456789ab}"},'
            '{"Nome":"Áudio CD","Estado":"ativo",'
            '"Id":"{0.0.1.00000000}.{3ee3a00d-02a8-4b5b-9c9a-0123456789ab}"}],'
            '"EndpointsAtivados":[],'
            '"EndpointsFalharam":[]}'
        ), ""

    def gravar_falha(_segundos):
        raise RuntimeError("waveInOpen falhou (código 2)")

    resultado = pc.diagnostico_microfone(executar=executar, gravar=gravar_falha)
    assert resultado["padrao_definido"] == ""
    assert "Falta o microfone detectado" in resultado["resposta"]
    assert "traseiro" in resultado["resposta"]
    assert "Não consegui definir o padrão pelo JARVIS" not in resultado["resposta"]


def test_microfone_diagnostico_captura_ok_sem_definir_padrao_nao_alarma():
    """0.105.103 — o caso real pós-jack: o Windows recusou mexer no padrão
    (E_NOINTERFACE nas duas vias), mas a captura funcionou com RMS>0 — o
    padrão já era o microfone. O relatório diz isso, em vez de "não
    consegui definir" como se faltasse algo."""
    def executar(linha: list[str]):
        if "SetDefaultEndpoint" in linha[-1]:
            return 1, "", "FALHOU vista: E_NOINTERFACE | win7: E_NOINTERFACE"
        return 0, (
            '{"Dispositivos":[{"Nome":"Microfone","Status":"OK","Habilitado":1,"Id":"X"}],'
            '"Habilitados":[],'
            '"Endpoints":[{"Nome":"Microfone","Estado":"ativo",'
            '"Id":"{0.0.1.00000000}.{1ee3a00d-02a8-4b5b-9c9a-0123456789ab}"}],'
            '"EndpointsAtivados":[],'
            '"EndpointsFalharam":[]}'
        ), ""

    # Áudio audível: a captura abriu no padrão que já existia.
    resultado = pc.diagnostico_microfone(
        executar=executar, gravar=lambda _s: b"\xe8\x03\x18\xfc" * 32
    )
    assert resultado["padrao_definido"] == ""
    assert resultado["teste"]["captura"] is True
    assert "já serviu para gravar" in resultado["resposta"]
    assert "Não consegui definir o padrão pelo JARVIS" not in resultado["resposta"]


def test_tentar_definir_padrao_rejeita_id_invalido_sem_chamar_powershell():
    def executar_que_falha(linha: list[str]):
        raise AssertionError("não devia chamar o PowerShell com id inválido")

    nome, erro = pc._tentar_definir_padrao(
        {"nome": "Microfone", "id": "lixo; rm -rf /"}, executar=executar_que_falha
    )
    assert nome == ""
    assert "id" in erro



def _preferencias_fake(excecoes: dict) -> dict:
    return {
        "profile": {
            "content_settings": {"exceptions": {"media_stream_mic": excecoes}}
        }
    }


def test_config_chrome_mostra_origem_local_e_sem_dispositivo():
    linhas = pc._linhas_config_chrome(
        _preferencias_fake({"https://127.0.0.1:8765,*": {"setting": 1}}), "Default"
    )
    texto = "\n".join(linhas)
    assert "127.0.0.1:8765" in texto
    assert "sem dispositivo escolhido guardado" in texto


def test_config_chrome_detecta_dispositivo_escolhido_guardado():
    linhas = pc._linhas_config_chrome(
        _preferencias_fake(
            {"https://localhost:8765,*": {"setting": {"device_id": "abc123"}}}
        ),
        "Profile 1",
    )
    texto = "\n".join(linhas)
    assert "localhost" in texto
    assert "guarda dispositivo escolhido" in texto
    assert "device_id" in texto


def test_config_chrome_vazio_e_so_outros_sites():
    vazio = "\n".join(pc._linhas_config_chrome({}, "Default"))
    assert "nenhuma permissão de microfone guardada" in vazio
    outros = "\n".join(
        pc._linhas_config_chrome(
            _preferencias_fake({"https://exemplo.com,*": {"setting": 1}}), "Default"
        )
    )
    assert "nenhuma para 127.0.0.1/localhost" in outros


def test_diagnostico_chrome_le_preferences_do_perfil(monkeypatch, tmp_path):
    import json as _json

    dados_dir = tmp_path / "Google" / "Chrome" / "User Data" / "Default"
    dados_dir.mkdir(parents=True)
    (dados_dir / "Preferences").write_text(
        _json.dumps(
            _preferencias_fake({"https://127.0.0.1:8765,*": {"setting": 1}})
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    linhas = pc._diagnostico_chrome_microfone()
    texto = "\n".join(linhas)
    assert "O que o JARVIS enxerga na configuração do Chrome" in texto
    assert "127.0.0.1:8765" in texto
    assert "só leitura" in texto


def test_diagnostico_chrome_sem_chrome_nao_inventa(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert pc._diagnostico_chrome_microfone() == []
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    assert pc._diagnostico_chrome_microfone() == []


def _prefs_com_device(valor: str) -> dict:
    return {
        "profile": {
            "content_settings": {
                "exceptions": {
                    "media_stream_mic": {
                        "https://127.0.0.1:8765,*": {"setting": {"device_id": valor}}
                    }
                }
            }
        }
    }


def test_plano_troca_microfone_escopo_local_e_global():
    dados = _prefs_com_device("velho")
    plano = pc._plano_troca_microfone(dados, "novo1")
    assert len(plano) == 1
    pc._aplicar_plano(dados, plano, "novo1")
    assert (
        dados["profile"]["content_settings"]["exceptions"]["media_stream_mic"][
            "https://127.0.0.1:8765,*"
        ]["setting"]["device_id"]
        == "novo1"
    )
    # Escopo A vazio → escopo B (chave global mic+device)
    global_dados = {"webkit": {"webprefs": {"default_microphone_device_id": "velho2"}}}
    plano_b = pc._plano_troca_microfone(global_dados, "novo2")
    assert len(plano_b) == 1
    # Sem campo conhecido → plano vazio (nada é inventado)
    assert pc._plano_troca_microfone({"profile": {}}, "novo3") == []


def test_definir_microfone_do_chrome_fecha_edita_com_backup_e_reabre(monkeypatch, tmp_path):
    import json as _json
    from datetime import datetime

    perfil = tmp_path / "Google" / "Chrome" / "User Data" / "Default"
    perfil.mkdir(parents=True)
    arquivo = perfil / "Preferences"
    arquivo.write_text(_json.dumps(_prefs_com_device("velho")), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reaberturas: list[str] = []

    resultado = pc.definir_microfone_do_chrome(
        "via-hd-audio-id",
        "Microfone (VIA HD Audio)",
        "http://127.0.0.1:8765/",
        fechar=lambda: True,
        reabrir=lambda alvo: reaberturas.append(alvo) or True,
        agora=datetime(2027, 1, 2, 7, 15, 0),
    )
    assert resultado["ok"] is True
    assert resultado["fechou"] is True
    assert resultado["reabriu"] is True
    assert reaberturas == ["http://127.0.0.1:8765/"]
    assert resultado["backups"] == ["Preferences.jarvis-backup-20270102-071500"]
    assert (perfil / "Preferences.jarvis-backup-20270102-071500").is_file()
    dados = _json.loads(arquivo.read_text(encoding="utf-8"))
    assert (
        dados["profile"]["content_settings"]["exceptions"]["media_stream_mic"][
            "https://127.0.0.1:8765,*"
        ]["setting"]["device_id"]
        == "via-hd-audio-id"
    )
    assert "Chrome ajustado pelo JARVIS" in resultado["resposta"]


def test_definir_microfone_do_chrome_aborta_sem_editar_se_chrome_nao_fecha(monkeypatch, tmp_path):
    import json as _json

    perfil = tmp_path / "Google" / "Chrome" / "User Data" / "Default"
    perfil.mkdir(parents=True)
    arquivo = perfil / "Preferences"
    original = _json.dumps(_prefs_com_device("velho"))
    arquivo.write_text(original, encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    resultado = pc.definir_microfone_do_chrome(
        "via-hd-audio-id", "", "http://127.0.0.1:8765/",
        fechar=lambda: False,
        reabrir=lambda alvo: (_ for _ in ()).throw(AssertionError("não devia reabrir")),
    )
    assert resultado["ok"] is False
    assert resultado["fechou"] is False
    assert arquivo.read_text(encoding="utf-8") == original


def test_definir_microfone_do_chrome_sem_campo_nao_reescreve_mas_reabre(monkeypatch, tmp_path):
    import json as _json

    perfil = tmp_path / "Google" / "Chrome" / "User Data" / "Default"
    perfil.mkdir(parents=True)
    arquivo = perfil / "Preferences"
    original = _json.dumps({"profile": {"content_settings": {"exceptions": {"media_stream_mic": {"https://127.0.0.1:8765,*": {"setting": 1}}}}}})
    arquivo.write_text(original, encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reaberturas: list[str] = []

    resultado = pc.definir_microfone_do_chrome(
        "via-hd-audio-id", "Microfone (VIA HD Audio)", "http://127.0.0.1:8765/",
        fechar=lambda: True,
        reabrir=lambda alvo: reaberturas.append(alvo) or True,
    )
    assert resultado["ok"] is False
    assert resultado["trocas"] == []
    assert arquivo.read_text(encoding="utf-8") == original
    assert reaberturas == ["http://127.0.0.1:8765/"]
    assert "sem campo conhecido" in resultado["resposta"]
