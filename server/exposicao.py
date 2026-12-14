"""Minha exposição — OSINT apontado para o próprio dono.

Pedido do dono (0.96.0): no lugar de uma skill de OSINT genérica, ele escolheu
*"ver a MINHA exposição: checar se meu e-mail/CPF/senha apareceram em vazamentos,
quais perfis meus estão públicos, o que o meu domínio expõe — alvo sou eu"*.

Essa escolha define o módulo inteiro, e vale escrever o porquê porque é a
diferença entre uma ferramenta de privacidade e uma de assédio:

- **não consulto serviço externo.** Todo site de "veja se seu e-mail vazou"
  recebe o e-mail que você digita. Consultar por você é entregar o dado a um
  terceiro que você não conhece, para proteger você de terceiros. O módulo
  monta o passo a passo para você mesmo fazer no site oficial, e diz o que olhar.
- **CPF e senha nunca entram em consulta.** Não é configuração: `consultar()`
  recusa os dois e levanta erro. CPF é dado sensível por lei; senha não se testa
  em site nenhum, nem no seu.
- **não afirma o que não mediu.** Sem alvo definido, o relatório diz o que falta
  em vez de dizer "você está seguro".

O que ele faz de verdade: lista o que revisar, monta o roteiro de cada serviço
oficial e organiza o que você já conferiu.
"""
from __future__ import annotations

from typing import Any

VERSAO = "0.96.0"


class ExposicaoError(ValueError):
    """Consulta recusada — com o motivo, não só "não posso"."""


# Serviços oficiais onde o dono confere. `onde` é domínio, nunca URL com dado.
_SERVICOS = {
    "email": {
        "onde": "haveibeenpwned.com",
        "passos": [
            "abrir o site e digitar o e-mail **lá**, não aqui",
            "marcar “Notify me” nos vazamentos que aparecerem",
            "para cada vazamento: trocar a senha do serviço e de qualquer outro onde repetiu",
            "ligar a verificação em duas etapas onde ainda não estiver ligada",
        ],
    },
    "senha": {
        "onde": "haveibeenpwned.com/Passwords",
        "passos": [
            "digitar a senha no site oficial — ele confere por prefixo de hash e não recebe a senha inteira",
            "se aparecer: trocar em todo lugar onde ela foi usada",
            "usar gerenciador de senhas para não repetir",
        ],
    },
    "dominio": {
        "onde": "registro.br (WHOIS) e dnsdumpster.com",
        "passos": [
            "conferir se o WHOIS expõe seu nome, telefone e endereço",
            "se expõe: ligar a proteção de dados do registro",
            "listar subdomínios e ver o que não devia estar público",
        ],
    },
}


def _parece_cpf(texto: str) -> bool:
    digitos = "".join(c for c in texto if c.isdigit())
    return len(digitos) == 11 and ("." in texto or "-" in texto or texto.isdigit())


def _parece_senha(texto: str) -> bool:
    """Sinal de senha: não tem espaço, tem letra, e o dono chamaria de senha.

    Não é um detector perfeito — é uma cerca. `consultar()` é a única entrada e
    todas as consultas legítimas são e-mail, domínio ou usuário.
    """
    corpo = (texto or "").strip()
    if " " in corpo or "@" in corpo or "." in corpo:
        return False
    return len(corpo) >= 6 and not corpo.isdigit()


def consultar(texto: str) -> dict[str, Any]:
    """Recusa CPF e senha, e devolve o roteiro do que fazer no site oficial."""
    corpo = (texto or "").strip()
    if not corpo:
        raise ExposicaoError("Diga o que conferir: e-mail, domínio ou nome de usuário.")
    if _parece_cpf(corpo):
        raise ExposicaoError(
            "CPF não entra em consulta nenhuma — nem aqui, nem em site. É dado sensível "
            "por lei e não existe serviço legítimo que precise dele. Para saber se seu CPF "
            "apareceu, o caminho é o Registrato do Banco Central, com a sua conta gov.br."
        )
    if _parece_senha(corpo):
        raise ExposicaoError(
            "Isso parece uma senha. Senha não se digita aqui: o JARVIS não guarda, não "
            "transmite e não testa. Para saber se uma senha vazou, o site oficial confere "
            "por prefixo de hash sem receber a senha inteira. Se quiser, peça o roteiro."
        )
    if "@" in corpo:
        return como_checar_email(corpo)
    if "." in corpo and not corpo.startswith("."):
        return _roteiro("dominio", corpo)
    return _roteiro("email", f"usuário “{corpo}” — procure em sites de verificação de usuário")


def como_checar_email(email: str) -> dict[str, Any]:
    """Roteiro para o dono conferir o e-mail **no site**, nunca por aqui."""
    return {
        "alvo": email,
        "aviso": (
            "Eu **não envio** o seu e-mail para nenhum site: quem consulta é você. "
            "Todo serviço de verificação de vazamento recebe o e-mail consultado — "
            "entregar o seu para um terceiro é o oposto de proteger."
        ),
        **_SERVICOS["email"],
    }


def _roteiro(chave: str, alvo: str) -> dict[str, Any]:
    return {
        "alvo": alvo,
        "aviso": "Consultado no site oficial, por você. Eu não transmito o dado.",
        **_SERVICOS[chave],
    }


def perfis_para_revisar() -> list[dict[str, str]]:
    """O que olhar em cada perfil — lista curta, porque lista longa não é usada."""
    return [
        {
            "nome": "GitHub",
            "o_que_olhar": "e-mail no commit (`git config user.email`), repositórios privados "
                           "que viraram públicos, chaves em arquivo",
        },
        {
            "nome": "LinkedIn",
            "o_que_olhar": "telefone e e-mail visíveis para quem não está conectado",
        },
        {
            "nome": "Instagram e Twitter/X",
            "o_que_olhar": "perfil público sem você perceber; localização em foto",
        },
        {
            "nome": "Google (sua própria conta)",
            "o_que_olhar": "“Resultados sobre mim”, apps com acesso, dispositivos conectados",
        },
    ]


def relatorio(alvos: dict[str, Any] | None = None) -> dict[str, Any]:
    """O que foi conferido e o que ainda não — sem dizer "você está seguro"."""
    conferidos = sorted((alvos or {}).keys())
    return {
        "medido": conferidos,
        "nao_medido": [
            f"“{servico}” — o roteiro está pronto, a conferência é sua"
            for servico in _SERVICOS
            if servico not in conferidos
        ],
        "perfis": perfis_para_revisar(),
    }
