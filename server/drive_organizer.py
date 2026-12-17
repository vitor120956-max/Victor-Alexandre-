"""Planejador somente leitura para organizar itens do Google Drive.

Este módulo transforma metadados da Drive API em sugestões de pastas e grupos
de duplicados exatos. Não chama a rede, não move nem apaga arquivos. A execução
remota só deve ser adicionada atrás de OAuth por conta e confirmação explícita.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

GOOGLE_FOLDER = "application/vnd.google-apps.folder"
GOOGLE_SHORTCUT = "application/vnd.google-apps.shortcut"
GOOGLE_DOCS_PREFIXES = (
    "application/vnd.google-apps.document",
    "application/vnd.google-apps.spreadsheet",
    "application/vnd.google-apps.presentation",
    "application/vnd.google-apps.drawing",
)
DOCUMENT_MIMES = {
    "application/pdf",
    "application/msword",
    "application/rtf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
    "text/markdown",
    "text/csv",
}


def _data(valor: Any) -> datetime | None:
    if not isinstance(valor, str) or not valor.strip():
        return None
    texto = valor.strip()
    if texto.endswith("Z"):
        texto = texto[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        return None


def _classe(mime_type: str) -> str:
    mime = mime_type.lower().strip()
    if mime.startswith("image/"):
        return "Imagens"
    if mime in DOCUMENT_MIMES or mime.startswith(GOOGLE_DOCS_PREFIXES):
        return "Documentos"
    return "Arquivos"


def plano_organizacao(
    arquivos: Iterable[dict[str, Any]],
    *,
    por_data: str = "createdTime",
) -> dict[str, Any]:
    """Sugere `Categoria/Ano/Mês` sem modificar a Drive.

    Pastas, itens já na lixeira e atalhos são ignorados. A origem atual é
    preservada no resultado para que uma futura tela possa mostrar a prévia.
    """
    if por_data not in {"createdTime", "modifiedTime"}:
        raise ValueError("Escolha createdTime ou modifiedTime para agrupar por período.")

    itens: list[dict[str, Any]] = []
    ignorados = {"pastas": 0, "atalhos": 0, "lixeira": 0, "sem_data": 0}
    for arquivo in arquivos:
        mime = str(arquivo.get("mimeType") or "application/octet-stream")
        if mime == GOOGLE_FOLDER:
            ignorados["pastas"] += 1
            continue
        if mime == GOOGLE_SHORTCUT:
            ignorados["atalhos"] += 1
            continue
        if arquivo.get("trashed") is True:
            ignorados["lixeira"] += 1
            continue

        data = _data(arquivo.get(por_data))
        if data is None:
            periodo = "Sem-data"
            ignorados["sem_data"] += 1
        else:
            periodo = f"{data.year:04d}/{data.month:02d}"
        itens.append({
            "id": str(arquivo.get("id") or ""),
            "nome": str(arquivo.get("name") or "Sem nome"),
            "mime_type": mime,
            "categoria": _classe(mime),
            "periodo": periodo,
            "destino_sugerido": f"{_classe(mime)}/{periodo}",
            "pais_atuais": list(arquivo.get("parents") or []),
            "tamanho": _inteiro(arquivo.get("size")),
            "modified_time": str(arquivo.get("modifiedTime") or ""),
        })

    itens.sort(key=lambda item: (item["destino_sugerido"], item["nome"].casefold(), item["id"]))
    por_destino: dict[str, int] = {}
    for item in itens:
        destino = item["destino_sugerido"]
        por_destino[destino] = por_destino.get(destino, 0) + 1
    return {
        "executado": False,
        "por_data": por_data,
        "itens": itens,
        "quantidade": len(itens),
        "destinos": por_destino,
        "ignorados": ignorados,
        "aviso": "Prévia somente leitura: nenhum arquivo foi movido, renomeado ou apagado.",
    }


def _inteiro(valor: Any) -> int | None:
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if numero >= 0 else None


def duplicados_exatos(arquivos: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Agrupa somente arquivos binários com o mesmo MD5, tamanho e MIME.

    Drive não fornece `md5Checksum` para Google Docs/Sheets/Slides nativos;
    esses itens ficam explicitamente fora do resultado, sem inferência por nome.
    Nenhum item é escolhido ou excluído automaticamente.
    """
    grupos: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    ignorados = {"pasta_ou_atalho": 0, "lixeira": 0, "sem_hash": 0, "metadado_invalido": 0}
    for arquivo in arquivos:
        mime = str(arquivo.get("mimeType") or "application/octet-stream")
        if mime in {GOOGLE_FOLDER, GOOGLE_SHORTCUT}:
            ignorados["pasta_ou_atalho"] += 1
            continue
        if arquivo.get("trashed") is True:
            ignorados["lixeira"] += 1
            continue
        checksum = str(arquivo.get("md5Checksum") or "").lower().strip()
        tamanho = _inteiro(arquivo.get("size"))
        if not checksum:
            ignorados["sem_hash"] += 1
            continue
        if len(checksum) != 32 or any(c not in "0123456789abcdef" for c in checksum) or tamanho is None:
            ignorados["metadado_invalido"] += 1
            continue
        chave = (checksum, tamanho, mime)
        membro = {
            "id": str(arquivo.get("id") or ""),
            "nome": str(arquivo.get("name") or "Sem nome"),
            "mime_type": mime,
            "tamanho": tamanho,
            "created_time": str(arquivo.get("createdTime") or ""),
            "modified_time": str(arquivo.get("modifiedTime") or ""),
            "pais_atuais": list(arquivo.get("parents") or []),
        }
        # A análise entre contas usa esses campos para que o dono saiba em qual
        # origem cada cópia existe; inventários de conta única não os fornecem.
        if arquivo.get("_conta_id"):
            membro["conta_id"] = str(arquivo["_conta_id"])
            membro["conta_rotulo"] = str(arquivo.get("_conta_rotulo") or "Conta Google")
            membro["email_mascarado"] = str(arquivo.get("_email_mascarado") or "")
        grupos.setdefault(chave, []).append(membro)

    resultado = []
    for (checksum, tamanho, mime), membros in sorted(grupos.items()):
        if len(membros) < 2:
            continue
        membros.sort(key=lambda item: (item["created_time"], item["nome"].casefold(), item["id"]))
        resultado.append({
            "checksum_md5": checksum,
            "tamanho": tamanho,
            "mime_type": mime,
            "quantidade": len(membros),
            "arquivos": membros,
        })
    return {
        "executado": False,
        "criterio": "MD5 + tamanho + MIME idênticos",
        "grupos": resultado,
        "quantidade_grupos": len(resultado),
        "quantidade_itens_duplicados": sum(grupo["quantidade"] for grupo in resultado),
        "ignorados": ignorados,
        "aviso": "Prévia somente leitura: confira cada grupo. Nenhum item foi movido à lixeira.",
    }
