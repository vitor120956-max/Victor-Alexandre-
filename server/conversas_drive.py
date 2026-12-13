"""Gravação explícita de transcrições do Android na pasta sincronizada do Drive.

O serviço Android envia o conteúdo apenas depois da confirmação do usuário. O
servidor grava um arquivo de texto na pasta local do Google Drive para Desktop;
o próprio cliente do Drive sincroniza o arquivo com a conta conectada. Esta
camada não chama IA, não varre conversas e não abre o conteúdo em segundo plano.
"""
from __future__ import annotations

import os
import re
import unicodedata
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import dados

PASTA_DRIVE = "Conversas"
LIMITE_TEXTO = 20_000
DIAS_PARA_REVISAO = 30

# Proteção de melhor esforço para linhas que anunciam credenciais/códigos. A
# transcrição exibida pelo app ainda deve ser revisada antes da confirmação:
# nenhum padrão consegue reconhecer todos os segredos escritos de forma livre.
_PADRAO_CREDENCIAL = re.compile(
    r"\b(?:senha|password|passphrase|passcode|pin|cvv|cvc|otp|"
    r"c[oó]digo(?:s)?\s+(?:de\s+)?(?:acesso|verifica[cç][aã]o|seguran[cç]a)|"
    r"token\s+de\s+acesso|chave\s+de\s+recupera[cç][aã]o)\b",
    re.IGNORECASE,
)
_PADRAO_CARTAO = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


class ConversaDriveError(ValueError):
    """A transcrição não pôde ser salva com segurança no Drive sincronizado."""


def _linha(valor: str, *, limite: int, padrao: str) -> str:
    texto = " ".join((valor or "").replace("\x00", " ").split())
    return texto[:limite] or padrao



def _slug_curto(valor: str) -> str:
    normalizado = unicodedata.normalize("NFKD", valor)
    simples = normalizado.encode("ascii", "ignore").decode("ascii")
    if sum(caractere.isdigit() for caractere in simples) >= 5:
        return "conversa"
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", simples).strip("._-")
    return slug[:32].strip("._-") or "conversa"


def _cartao_valido(numero: str) -> bool:
    digitos = [int(caractere) for caractere in numero if caractere.isdigit()]
    if not 13 <= len(digitos) <= 19:
        return False
    soma = 0
    paridade = len(digitos) % 2
    for indice, digito in enumerate(digitos):
        if indice % 2 == paridade:
            digito *= 2
            if digito > 9:
                digito -= 9
        soma += digito
    return soma % 10 == 0


def _mascarar_segredos(texto: str) -> tuple[str, int]:
    """Oculta linhas com rótulos explícitos de credencial e cartões detectáveis."""
    linhas: list[str] = []
    mascaradas = 0
    for linha in texto.splitlines():
        if _PADRAO_CREDENCIAL.search(linha):
            linhas.append("[mensagem omitida: possível senha, PIN ou código de acesso]")
            mascaradas += 1
            continue

        def trocar_cartao(casamento: re.Match[str]) -> str:
            nonlocal mascaradas
            numero = casamento.group(0)
            if _cartao_valido(numero):
                mascaradas += 1
                return "[número de cartão ocultado]"
            return numero

        linhas.append(_PADRAO_CARTAO.sub(trocar_cartao, linha))
    return "\n".join(linhas), mascaradas


def _pasta_conversas(raiz_drive: Path | str | None = None) -> Path:
    raiz = Path(raiz_drive).expanduser() if raiz_drive is not None else dados.detectar_drive()
    if raiz is None:
        raise ConversaDriveError(
            "Não encontrei uma pasta do Google Drive sincronizada neste PC. "
            "Entre no Google Drive para computador ou configure JARVIS_DRIVE no .env."
        )
    try:
        raiz_resolvida = raiz.resolve(strict=True)
    except OSError as exc:
        raise ConversaDriveError("A pasta configurada do Drive não está disponível neste PC.") from exc
    if not raiz_resolvida.is_dir():
        raise ConversaDriveError("O caminho configurado para o Drive não é uma pasta.")

    pasta = raiz_resolvida / PASTA_DRIVE
    if pasta.exists() and (pasta.is_symlink() or not pasta.is_dir()):
        raise ConversaDriveError("O destino Conversas existe, mas não é uma pasta segura.")
    try:
        pasta.mkdir(parents=False, exist_ok=True)
        pasta_resolvida = pasta.resolve(strict=True)
    except OSError as exc:
        raise ConversaDriveError("Não consegui criar a pasta Conversas dentro do Drive sincronizado.") from exc
    if pasta_resolvida.parent != raiz_resolvida:
        raise ConversaDriveError("A pasta Conversas aponta para fora do Drive escolhido.")
    return pasta_resolvida


def salvar_transcricao(
    *,
    texto: str,
    aplicativo: str,
    titulo_conversa: str,
    request_id: str,
    truncada: bool = False,
    raiz_drive: Path | str | None = None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    """Cria um .txt em Drive/Conversas, sem criar compartilhamentos nem sobrescrever.

    `request_id` é um UUID gerado no Android para tornar segura a repetição de
    uma requisição cujo resultado de rede tenha ficado incerto. O arquivo herda
    as permissões da pasta pai no Google Drive; esta função nunca o compartilha.
    """
    bruto = (texto or "").replace("\x00", "").strip()
    if not bruto:
        raise ConversaDriveError("A transcrição está vazia; nenhum arquivo foi criado.")
    if len(bruto) > LIMITE_TEXTO:
        raise ConversaDriveError(f"A transcrição excede o limite de {LIMITE_TEXTO:,} caracteres.")
    try:
        identificador = uuid.UUID((request_id or "").strip())
    except (ValueError, AttributeError) as exc:
        raise ConversaDriveError("O identificador desta gravação é inválido.") from exc

    app = _linha(aplicativo, limite=100, padrao="App não identificado")
    titulo = _linha(titulo_conversa, limite=140, padrao="Título não identificado")
    texto_seguro, total_mascaradas = _mascarar_segredos(bruto)

    instante = agora.astimezone() if agora else datetime.now().astimezone()
    revisar_em = instante + timedelta(days=DIAS_PARA_REVISAO)
    carimbo = instante.strftime("%Y-%m-%d %H:%M:%S %z")
    corpo = (
        "JARVIS — transcrição acessível de conversa\n"
        f"Capturada em: {carimbo}\n"
        f"App: {app}\n"
        f"Título visível: {titulo}\n"
        f"Caracteres guardados: {len(texto_seguro)}\n"
        f"Limite de leitura atingido: {'sim' if truncada else 'não identificado'}\n"
        f"Revisar após: {revisar_em.date().isoformat()} (30 dias)\n"
        f"Trechos ocultados por possível credencial: {total_mascaradas}\n"
        "Origem: texto que o app expôs à árvore de Acessibilidade. Pode estar incompleto; não inclui conteúdo oculto, mídia ou banco de dados do app.\n"
        "Privacidade: texto enviado pelo JARVIS Android ao servidor JARVIS local e escrito nesta pasta sincronizada. Não foi enviado a uma IA. O arquivo herda o compartilhamento da pasta do Drive.\n"
        "---\n"
        f"{texto_seguro}\n"
    )

    pasta = _pasta_conversas(raiz_drive)
    sufixo = identificador.hex
    nome = f"conversa_{_slug_curto(titulo)}_{sufixo}.txt"
    destino = pasta / nome

    if destino.exists():
        if destino.is_symlink() or not destino.is_file():
            raise ConversaDriveError("O arquivo de destino existe, mas não é um arquivo regular.")
        # Uma repetição do mesmo pedido nunca sobrescreve o que já foi gravado.
        return {
            "criado": False,
            "arquivo": nome,
            "pasta": PASTA_DRIVE,
            "revisar_em": revisar_em.date().isoformat(),
            "conteudos_ocultados": total_mascaradas,
        }

    descritor: int | None = None
    criou_destino = False
    try:
        descritor = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        criou_destino = True
        with os.fdopen(descritor, "w", encoding="utf-8", newline="") as arquivo:
            descritor = None
            arquivo.write(corpo)
            arquivo.flush()
            os.fsync(arquivo.fileno())
    except FileExistsError:
        return {
            "criado": False,
            "arquivo": nome,
            "pasta": PASTA_DRIVE,
            "revisar_em": revisar_em.date().isoformat(),
            "conteudos_ocultados": total_mascaradas,
        }
    except OSError as exc:
        if criou_destino:
            destino.unlink(missing_ok=True)
        raise ConversaDriveError("O Google Drive local não aceitou a gravação; nenhum outro destino foi usado.") from exc
    finally:
        if descritor is not None:
            os.close(descritor)

    return {
        "criado": True,
        "arquivo": nome,
        "pasta": PASTA_DRIVE,
        "revisar_em": revisar_em.date().isoformat(),
        "conteudos_ocultados": total_mascaradas,
    }
