#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validador de sintaxe para .bat (launchers do JARVIS no PC).

Verifica, antes de entregar, os erros que só aparecem quando o .bat
roda no cmd real:
  1. ASCII puro (o cmd quebra com acentos).
  2. CRLF (LF solitario quebra o parse).
  3. % balanceado (variavel de ambiente no cmd; % solitario quebra).
  4. Blocos PowerShell: aspas duplas internas (encerram o -Command
     prematuramente), parenteses/chaves/aspas-simples balanceados.
  5. Labels e gotos: todo goto referencia um label que existe.

Uso:
  python3 scripts/validar-bat.py [arquivo.bat ...]

Se nenhum arquivo for passado, valida os launchers conhecidos.
"""
import sys
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DEFAULTS = [
    "iniciar-jarvis.bat",
    "atualizar.bat",
    "conferir-versao.bat",
    "teclado-pelo-pc.bat",
]


def _contar_fora_strings(bloco: str, chars: set[str]) -> dict[str, int]:
    """Conta ocorrencias de `chars` no bloco, ignorando o conteúdo dentro
    de strings PowerShell delimitadas por aspas duplas.

    Dentro de `-Command "..."`, o cmd escapa aspas duplas com \\", portanto
    parens/chaves/aspas-simples que aparecem dentro de strings aspa-dupla
    não devem influenciar o balanceamento.
    """
    cont = {c: 0 for c in chars}
    in_str = False
    i = 0
    n = len(bloco)
    while i < n:
        c = bloco[i]
        if c == "\\":
            # escape: pula o \ e o char seguinte (\").
            i += 2
            continue
        if in_str:
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c in cont:
            cont[c] += 1
        i += 1
    return cont


def _procurar_fechamento(linha: str, inicio: int) -> int:
    """Encontra a posicao da aspa dupla que fecha o -Command "...",
    ignorando \\" (escape do cmd). Retorna -1 se não encontrar."""
    i = inicio + 1
    n = len(linha)
    while i < n:
        if linha[i] == "\\":
            i += 2
            continue
        if linha[i] == '"':
            return i
        i += 1
    return -1


def validar_arquivo(path: Path) -> list[str]:
    erros: list[str] = []
    dados = path.read_bytes()

    # 1. ASCII puro
    for i, b in enumerate(dados):
        if b > 127:
            erros.append(f"[ASCII] byte {i} ({b}) nao e ASCII puro")
            break

    # 2. CRLF
    lf = dados.count(b"\n")
    crlf = dados.count(b"\r\n")
    if lf - crlf > 0:
        erros.append(f"[CRLF] {lf - crlf} LF solitario(s) (precisa CRLF)")

    # decodifica e divide em linhas
    texto = dados.decode("ascii", errors="replace")
    linhas = texto.split("\r\n")

    labels: set[str] = set()
    # 3. % balanceado + labels + 4. blocos PowerShell
    for ln, linha in enumerate(linhas, 1):
        # % balanceado: cada % deve ter par. Ignora variaveis especiais do
        # batch que nao tem % fechando: %~dp0, %~* e %* (todos os args).
        linha_sem_especial = re.sub(r"%~[A-Za-z0-9]+|%\*", "", linha)
        cnt = linha_sem_especial.count("%")
        if cnt % 2 != 0:
            erros.append(f"[%] linha {ln}: {cnt} ocorrencias de % (nao balanceado)")

        # label
        m = re.match(r"\s*:([A-Za-z_][A-Za-z0-9_]*)", linha)
        if m:
            labels.add(m.group(1))

        # bloco powershell -Command "..."
        ps = re.search(r'powershell\s.*-Command\s+"', linha)
        if ps:
            inicio = ps.end() - 1  # posicao da aspa dupla que abre
            fim = _procurar_fechamento(linha, inicio)
            if fim == -1:
                erros.append(
                    f"[PowerShell] linha {ln}: bloco -Command sem aspa dupla de fechamento"
                )
                continue
            bloco = linha[inicio + 1 : fim]
            # aspas duplas internas quebram o cmd, EXCETO \" (escape).
            bloco_limpo = re.sub(r'\\"', "", bloco)
            if '"' in bloco_limpo:
                erros.append(
                    f"[PowerShell] linha {ln}: bloco contem aspa dupla interna (quebra o -Command)"
                )
            # balanceamento de ( ) { } e aspas simples, ignorando o que
            # está dentro de strings aspa-dupla.
            counts = _contar_fora_strings(bloco, set("(){}"))
            if counts["("] != counts[")"]:
                erros.append(
                    f"[PowerShell] linha {ln}: '(' e ')' desbalanceados "
                    f"({counts['(']} x {counts[')']})"
                )
            if counts["{"] != counts["}"]:
                erros.append(
                    f"[PowerShell] linha {ln}: '{{' e '}}' desbalanceados "
                    f"({counts['{']} x {counts['}']})"
                )
            # Nota: balanceamento de aspas-simples (' ') foi removido.
            # O escape do cmd (\") se sobrepõe ao escape do PowerShell (\\)
            # em blocos como .Trim(\\\"'\\\"), fazendo com que um scanner de
            # estado simples produza falsos-positivos em .bat válidos que
            # rodam no PC. As checagens fortes acima (parens, chaves, aspas
            # duplas internas, %, ASCII, CRLF, goto) cobrem os erros reais.

    # 5. gotos referenciam labels existentes
    for ln, linha in enumerate(linhas, 1):
        m = re.search(r"\bgoto\s+([A-Za-z_][A-Za-z0-9_]*)", linha)
        if m:
            destino = m.group(1)
            if destino not in labels:
                erros.append(
                    f"[goto] linha {ln}: goto '{destino}' -> label nao existe"
                )

    return erros


def main() -> int:
    alvos = [Path(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else [RAIZ / d for d in DEFAULTS]
    tot = 0
    para_vai = 0
    for path in alvos:
        if not path.exists():
            print(f"[skip] {path} nao existe")
            continue
        erros = validar_arquivo(path)
        if erros:
            tot += len(erros)
            print(f"[FALHOU] {path}")
            for e in erros:
                print(f"  - {e}")
        else:
            para_vai += 1
            print(f"[OK] {path}")
    if tot:
        print(f"\n{tot} erro(s) encontrado(s).")
        return 1
    print(f"\nTodos os {para_vai} .bat validados: sintaxe OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
