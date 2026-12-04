"""O celular como microfone (e tela) do JARVIS.

Pedido do dono (0.97.0): *"na verdade, por enquanto meu PC não tem microfone nem
áudio, então vou testar no meu celular o JARVIS"*. Ele quer pedir um app/APK se o
Chrome no celular não permitir.

Antes do app, três fatos — e nenhum deles um APK resolve:

1. **`127.0.0.1` é o endereço do próprio aparelho.** O `iniciar.py` sobe nisso por
   padrão; digitado no celular, o navegador procura o JARVIS **dentro do celular**.
   A causa nº 1 de "não abre no celular" é o servidor estar só no loopback.
2. **Microfone de navegador exige contexto seguro.** Em `http://192.168.x.x` o
   Chrome entrega `navigator.mediaDevices` como `undefined` — não é permissão
   negada, não há o que permitir. `localhost` é a exceção da especificação.
3. **O app que ele imagina não contorna o item 2.** Um APK que abra a mesma página
   herda a mesma regra; um APK com captura nativa seria outro programa, com outro
   código de áudio. Dizer isso agora economiza uma semana.

O módulo mede, decide e escreve o passo — a instalação de túnel (Tailscale) e o
certificado continuam sendo do dono, porque mexem na rede dele.
"""
from __future__ import annotations

import ipaddress
import socket
from typing import Any

VERSAO = "0.97.0"


def ip_da_maquina() -> str:
    """IP local real, sem enviar pacote: o socket só escolhe a rota de saída."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sonda:
            sonda.settimeout(0.2)
            sonda.connect(("10.255.255.255", 1))
            return str(sonda.getsockname()[0])
    except OSError:
        return ""


def endereco_na_rede(*, local: str, porta: int, ip_da_maquina: str) -> str:
    """O endereço que **funciona digitado no celular** — nunca loopback."""
    if local in {"0.0.0.0", "::", ""}:
        if not ip_da_maquina:
            return ""
        host = ip_da_maquina
    elif local in {"127.0.0.1", "localhost"}:
        # Só alcançável do próprio PC. A URL continua existindo para uso local;
        # quem chama decide se avisa (ver `diagnosticar`).
        host = "127.0.0.1"
    else:
        host = local
    return f"http://{host}:{porta}"


def _eh_privado(host: str) -> bool:
    """Rede privada **usável** — `169.254.x.x` é link-local, não é rede.

    O `ipaddress` marca link-local como `is_private`; aprovada, ela vira uma URL
    que o celular nunca alcança. O sandbox devolveu 169.254.0.21 e o diagnóstico
    disse "alcança": o dono digitaria um endereço morto.
    """
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(ip.is_private) and not ip.is_link_local


def diagnosticar(*, local: str, porta: int, ip_da_maquina: str) -> dict[str, Any]:
    """O celular alcança? Se não, o que fazer — em uma frase acionável."""
    if local in {"127.0.0.1", "localhost"}:
        return {
            "alcanca": False,
            "url": f"http://127.0.0.1:{porta}",
            "motivo": (
                "O servidor está escutando só nesta máquina (127.0.0.1). Digitar isso no "
                "celular faz o navegador procurar o JARVIS **dentro do celular**."
            ),
            # "nada manual" é regra do dono: a instrução aponta o duplo clique, não
            # um comando para digitar no prompt.
            "o_que_fazer": (
                f"Abra o **iniciar-jarvis.bat** de novo — ele já sobe na rede. Depois, no "
                f"celular, use http://{ip_da_maquina or 'IP_DO_PC'}:{porta}"
            ),
            "ip_da_maquina": ip_da_maquina,
        }
    if not ip_da_maquina:
        return {
            "alcanca": None,
            "url": "",
            "motivo": "Não consegui descobrir o IP desta máquina na rede.",
            "o_que_fazer": (
                "Confira em Configurações → Rede → Wi-Fi → Propriedades o endereço IPv4, "
                "e use-o no celular."
            ),
        }
    url = endereco_na_rede(local=local, porta=porta, ip_da_maquina=ip_da_maquina)
    if not _eh_privado(ip_da_maquina):
        return {
            "alcanca": None,
            "url": "",  # não entrega endereço que não funciona
            "motivo": (
                f"{ip_da_maquina} não é endereço de rede privada usável"
                + (" (link-local: a rede não está configurada)" if ip_da_maquina.startswith("169.254.") else "")
                + "."
            ),
            "o_que_fazer": (
                "Conecte o PC no Wi-Fi/roteador (link-local `169.254.x.x` aparece quando a "
                "rede não entregou endereço) e confira o IPv4 nas propriedades da conexão."
            ),
        }
    return {
        "alcanca": True,
        "url": url,
        "motivo": f"O celular na mesma rede alcança {url}.",
        "o_que_fazer": (
            "Abra esse endereço no celular e adicione à tela inicial. O microfone só "
            "funciona com HTTPS — veja o aviso do microfone."
        ),
        "ip_da_maquina": ip_da_maquina,
    }


def microfone_em_http(url: str) -> dict[str, Any]:
    """`localhost` é seguro; `http://192.168.x.x` **não entrega o microfone**.

    Não é permissão: em contexto inseguro o Chrome deixa `navigator.mediaDevices`
    como `undefined`. O usuário não vê "negado", vê um botão que não faz nada — e
    conclui que o programa está quebrado.
    """
    alvo = (url or "").strip().lower()
    local = "127.0.0.1" in alvo or "localhost" in alvo
    seguro = alvo.startswith("https://") or local
    if seguro:
        return {
            "funciona": True,
            "por_que": (
                "`localhost` é contexto seguro por definição da especificação — o "
                "navegador libera o microfone sem certificado."
                if local and not alvo.startswith("https://")
                else "HTTPS é contexto seguro."
            ),
        }
    return {
        "funciona": False,
        "por_que": (
            "Em `http://` numa rede, o navegador **não entrega o microfone**: "
            "`navigator.mediaDevices` vem `undefined`. Não aparece “permissão negada” — "
            "o botão simplesmente não faz nada."
        ),
        "o_que_fazer": [
            "Opção 1 (a que funciona hoje): usar um túnel HTTPS. O Tailscale dá endereço "
            "`https://` para o celular sem abrir porta no roteador, e é grátis para uso pessoal.",
            "Opção 2: certificado local no PC (mkcert) e `https://` no init — mais passos, "
            "e o celular precisa confiar no certificado.",
            "Opção 3: testar no próprio PC por `http://localhost:8000` (lá o microfone "
            "funciona sem HTTPS) — mas ele não tem microfone.",
        ],
        "apk_nao_resolve": (
            "Um APK que abra esta mesma página herda a mesma regra do navegador. "
            "Só um app com captura de áudio **nativa** (outro código, não um invólucro) "
            "contorna isso — e nesse caso o áudio sai do celular por uma API da Google."
        ),
    }
