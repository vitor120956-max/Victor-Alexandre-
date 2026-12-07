"""QR Code próprio — para parear o celular sem digitar IP nem código.

0.98.2 — pedido do dono: *"não tem como o JARVIS gerar o QR code para mim ler e
fazer o pareamento?"* Tem, e é o caminho que o Android desenhou para isso.

**O protocolo.** O PC inventa um nome de serviço e uma senha, publica os dois
num QR no formato que o Android Studio usa::

    WIFI:T:ADB;S:studio-<servico>;P:<senha>;;

O dono abre no celular **Depuração sem fio → Parear dispositivo com QR code**,
aponta a câmera, e o aparelho passa a anunciar `_adb-tls-pairing._tcp` na rede.
Aí o `adb pair IP:PORTA SENHA` fecha — o endereço vem do anúncio do próprio
celular, então ninguém digita IP e ninguém adivinha porta (foi o erro da 0.98.0:
a IA externa inventou um endereço e o pareamento nunca abriu diálogo).

**Por que um encoder aqui, sem dependência.** A atualização do projeto roda
`pip install` quando `requirements.txt` muda; se o download falhar, a API não
sobe. Um QR de 150 bytes não vale arriscar o programa inteiro — e a
verificação contra a biblioteca de referência (`test_qr.py`) prova que a matriz
sai idêntica à do `qrcode` em vez de confiar na memória.

**A armadilha do esquema `WIFI:`.** O payload começa com `WIFI:` de propósito
(é o formato do Android Studio), mas a câmera do celular e o Google Lens leem
isso como **"entrar nesta rede"**: derrubam o Wi-Fi atual e salvam uma rede
falsa chamada `studio-<servico>`. O QR tem de ser escaneado **de dentro** do
diálogo de pareamento. Por isso o resultado desta função sempre carrega o aviso
junto — separar o aviso do QR é entregar uma armadilha.
"""

from __future__ import annotations

import secrets
from typing import Any

VERSAO = "0.99.25"

# Correção de erro L: sobra o máximo de espaço para os dados. Um QR mostrado numa
# tela de PC é lido de perto e não precisa da redundância de M/Q/H. Vale a pena
# cabeçalho curto: menos módulos = menos chance de a câmera errar.
_NIVEL_CORRECAO = "L"

# Índice de alinhamento por versão (ISO/IEC 18004, tabela E.1). Só até a versão
# 10 — o payload do pareamento tem ~60 caracteres e cabe na 4.
_ALINHAMENTO = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
}

# Capacidade em bytes (modo byte, correção L) por versão — ISO/IEC 18004, tabela 7.
# Capacidade em bytes do modo byte (cabeçalho de 12 bits ≈ 2 codewords a menos).
_CAPACIDADE_L = {1: 17, 2: 32, 3: 53, 4: 78, 5: 106, 6: 134, 7: 154, 8: 192, 9: 230}


def texto_do_pareamento(*, servico: str, senha: str) -> str:
    """O conteúdo que o celular lê — o mesmo formato do Android Studio.

    `S` é o nome do serviço (o celular procura esse nome no anúncio mDNS) e `P`
    é a senha que o `adb pair` usa. Os dois são sorteados por sessão: a senha
    vive no QR, então ela não pode ser fixa nem reaproveitada.
    """
    limpo = (servico or "").strip()
    segredo = (senha or "").strip()
    if not limpo or not segredo:
        return ""
    # `;` e `\` são os separadores do formato: dentro de um valor eles quebrariam
    # o parser do celular. O nome é nosso (só ASCII seguro), mas não confio nisso
    # sem barrar — um `;` aqui viraria outro campo.
    for valor in (limpo, segredo):
        if any(caractere in valor for caractere in ";:\\"):
            raise ValueError("O nome do serviço e a senha não podem ter ';', ':' nem '\\'.")
    return f"WIFI:T:ADB;S:{limpo};P:{segredo};;"


def novo_pareamento() -> dict[str, Any]:
    """Sorteia serviço e senha de uma sessão de pareamento.

    Devolve o texto para o QR **e** o nome do serviço: é por ele que se reconhece
    o anúncio mDNS do celular depois do escaneamento. `WIFI:T:ADB` é o formato do
    Android Studio — a senha é de uso único e morre quando o diálogo fecha.
    """
    servico = f"studio-jarvis-{secrets.token_hex(4)}"
    senha = secrets.token_urlsafe(9).replace("-", "").replace("_", "")[:12]
    return {
        "servico": servico,
        "senha": senha,
        "texto": texto_do_pareamento(servico=servico, senha=senha),
        "validade": "até o diálogo de pareamento fechar no celular",
    }


def _bits_do_texto(texto: str, versao: int) -> list[int]:
    """Modo byte + tamanho + dados + terminador, no comprimento da versão."""
    dados = texto.encode("utf-8")
    # Indicador de modo 0100 (byte) e contador de caracteres: 8 bits até a versão 9.
    bits = [0, 1, 0, 0]
    tamanho = len(dados)
    bits += [(tamanho >> posicao) & 1 for posicao in range(7, -1, -1)]
    for byte in dados:
        bits += [(byte >> posicao) & 1 for posicao in range(7, -1, -1)]
    # O preenchimento vai até o total de **codewords de dados** da versão, não até
    # a capacidade em bytes: na versão 4 são 80 codewords e a capacidade do modo
    # byte é 78 (os 12 bits de cabeçalho ocupam a diferença). Misturar as duas
    # contas foi o que estourou o índice dos blocos.
    blocos, dados_por_bloco, _ec_por_bloco = _BLOCOS_L[versao]
    capacidade = blocos * dados_por_bloco * 8
    if len(bits) > capacidade:
        raise ValueError("O texto não cabe nesta versão do QR.")
    # Terminador: até 4 zeros, depois completa até o byte e alterna 0xEC/0x11.
    bits += [0] * min(4, capacidade - len(bits))
    while len(bits) % 8:
        bits.append(0)
    preenchimento = (0xEC, 0x11)
    indice = 0
    while len(bits) < capacidade:
        byte = preenchimento[indice % 2]
        bits += [(byte >> posicao) & 1 for posicao in range(7, -1, -1)]
        indice += 1
    return bits[:capacidade]


def _gf_multiplicar(a: int, b: int) -> int:
    resultado = 0
    for _ in range(8):
        if b & 1:
            resultado ^= a
        alto = a & 0x80
        a = (a << 1) & 0xFF
        if alto:
            a ^= 0x1D  # polinômio primitivo x^8 + x^4 + x^3 + x^2 + 1
        b >>= 1
    return resultado


def _gerador(grau: int) -> list[int]:
    """Coeficientes do polinômio gerador de Reed-Solomon de grau `grau`."""
    coeficientes = [1]
    raiz = 1
    for _ in range(grau):
        # multiplica por (x - raiz) em GF(256)
        novo = [0] * (len(coeficientes) + 1)
        for posicao, valor in enumerate(coeficientes):
            novo[posicao] ^= valor
            novo[posicao + 1] ^= _gf_multiplicar(valor, raiz)
        coeficientes = novo
        raiz = _gf_multiplicar(raiz, 2)
    return coeficientes


def _reed_solomon(dados: list[int], grau: int) -> list[int]:
    """Os `grau` bytes de correção de erro que acompanham os dados."""
    gerador = _gerador(grau)
    resto = list(dados) + [0] * grau
    for posicao in range(len(dados)):
        fator = resto[posicao]
        if fator == 0:
            continue
        for deslocamento, coeficiente in enumerate(gerador):
            resto[posicao + deslocamento] ^= _gf_multiplicar(coeficiente, fator)
    return resto[-grau:]


# Estrutura de blocos por versão (correção L): (blocos, dados por bloco, ec por bloco).
# Tabela conferida contra a `qrcode` (RS_BLOCK_TABLE, nível L) — a primeira
# versão que escrevi de memória estava errada em oito das dez linhas.
_BLOCOS_L = {
    1: (1, 19, 7),
    2: (1, 34, 10),
    3: (1, 55, 15),
    4: (1, 80, 20),
    5: (1, 108, 26),
    6: (2, 68, 18),
    7: (2, 78, 20),
    8: (2, 97, 24),
    9: (2, 116, 30),
}


def _codewords(texto: str, versao: int) -> tuple[list[int], int]:
    """Monta os codewords finais (dados + correção, entrelaçados)."""
    blocos, dados_por_bloco, ec_por_bloco = _BLOCOS_L[versao]
    bits = _bits_do_texto(texto, versao)
    codewords = [int("".join(str(b) for b in bits[i : i + 8]), 2) for i in range(0, len(bits), 8)]
    blocos_dados = [codewords[i * dados_por_bloco : (i + 1) * dados_por_bloco] for i in range(blocos)]
    blocos_ec = [_reed_solomon(bloco, ec_por_bloco) for bloco in blocos_dados]
    final: list[int] = []
    for posicao in range(dados_por_bloco):
        for bloco in blocos_dados:
            final.append(bloco[posicao])
    for posicao in range(ec_por_bloco):
        for bloco in blocos_ec:
            final.append(bloco[posicao])
    return final, ec_por_bloco


def _versao_para(tamanho: int) -> int:
    for versao in sorted(_CAPACIDADE_L):
        if tamanho <= _CAPACIDADE_L[versao]:
            return versao
    raise ValueError("Texto longo demais para o QR de pareamento.")


def matriz(texto: str) -> list[list[bool]]:
    """A matriz de módulos (True = escuro), já com padrões, dados e máscara."""
    if not texto:
        raise ValueError("Sem texto não há QR.")
    tamanho = len(texto.encode("utf-8"))
    versao = _versao_para(tamanho)
    codewords, _ec = _codewords(texto, versao)
    lado = 17 + versao * 4
    grade = [[False] * lado for _ in range(lado)]
    reservado = [[False] * lado for _ in range(lado)]

    def marcar(linha: int, coluna: int, escuro: bool) -> None:
        if 0 <= linha < lado and 0 <= coluna < lado:
            grade[linha][coluna] = escuro
            reservado[linha][coluna] = True

    # A reserva do formato vem **antes** de tudo: `(8, 0..8)` e `(0..8, 8)` são
    # escritas pelos olhos, pela sincronização e pelos dados se ninguém as marcar
    # primeiro. Reservando no fim, os bits 6 e 7 eram apagados e o formato saía
    # errado — o mapa de diferenças só acusava essas duas casas.
    for posicao in range(9):
        reservado[8][posicao] = True
        reservado[posicao][8] = True
    for posicao in range(8):
        reservado[8][lado - 1 - posicao] = True
        reservado[lado - 1 - posicao][8] = True

    # Os três olhos de posicionamento (7x7) com a borda clara de 1 módulo.
    for linha, coluna in ((0, 0), (0, lado - 7), (lado - 7, 0)):
        for deslocamento_linha in range(-1, 8):
            for deslocamento_coluna in range(-1, 8):
                dentro = (
                    0 <= deslocamento_linha <= 6 and 0 <= deslocamento_coluna <= 6
                )
                borda = deslocamento_linha in (0, 6) or deslocamento_coluna in (0, 6)
                nucleo = 2 <= deslocamento_linha <= 4 and 2 <= deslocamento_coluna <= 4
                marcar(linha + deslocamento_linha, coluna + deslocamento_coluna, dentro and (borda or nucleo))

    # Sincronização: linha e coluna 6, alternando, fora dos olhos. A posição 8
    # fica de fora: `(8,6)` e `(6,8)` são do formato e são escritas depois.
    for posicao in range(8, lado - 8):
        # `(6,8)` e `(8,6)` **são** da sincronização (coluna/linha 8 é par, logo
        # escuro) — foram três tentativas tratando-os como formato. O que não
        # entra é `lado-8`: essa casa é do escuro fixo do formato.
        marcar(6, posicao, posicao % 2 == 0)
        marcar(posicao, 6, posicao % 2 == 0)

    # Alinhamento (5x5) nas interseções das coordenadas da versão.
    for linha in _ALINHAMENTO[versao]:
        for coluna in _ALINHAMENTO[versao]:
            # Só se pula o alinhamento que **sobrepõe** um olho: o de canto
            # (6,6), (6,lado-7) e (lado-7,6). A minha condição anterior usava
            # `lado-9` e derrubava o alinhamento central da versão 3 (22,22) —
            # oito módulos, os únicos que faltavam.
            if (linha <= 8 and coluna <= 8) \
                    or (linha <= 8 and coluna >= lado - 9) \
                    or (linha >= lado - 9 and coluna <= 8):
                continue
            # O padrão de alinhamento é 5x5: borda escura, anel claro de 1 módulo
            # e centro escuro. `range(-2, 3)` cobre 5 posições de cada lado, mas
            # desenhar a *borda* em todo módulo do anel externo deixa a 7x7 com
            # 1 módulo claro em volta — foi o que fez os 8 módulos do centro
            # aparecerem escuros onde o gabarito tinha claro.
            for deslocamento_linha in range(-2, 3):
                for deslocamento_coluna in range(-2, 3):
                    distancia = max(abs(deslocamento_linha), abs(deslocamento_coluna))
                    escuro = distancia in (0, 2)
                    marcar(linha + deslocamento_linha, coluna + deslocamento_coluna, escuro)


    # Dados em zigue-zague, duas colunas por vez, de baixo para cima.
    indice_bit = 0
    coluna = lado - 1
    subindo = True
    while coluna > 0:
        if coluna == 6:  # a coluna de sincronização não tem dados
            coluna -= 1
        linhas = range(lado - 1, -1, -1) if subindo else range(lado)
        for linha in linhas:
            for deslocamento in (0, 1):
                alvo = coluna - deslocamento
                if alvo < 0 or reservado[linha][alvo]:
                    continue
                if indice_bit < len(codewords) * 8:
                    byte = codewords[indice_bit // 8]
                    grade[linha][alvo] = bool((byte >> (7 - indice_bit % 8)) & 1)
                    indice_bit += 1
        subindo = not subindo
        coluna -= 2

    # Máscara 0: (linha + coluna) % 2 == 0 — a mais simples e previsível.
    for linha in range(lado):
        for coluna_atual in range(lado):
            if not reservado[linha][coluna_atual] and (linha + coluna_atual) % 2 == 0:
                grade[linha][coluna_atual] = not grade[linha][coluna_atual]

    # Informação de formato: nível L (01) e máscara 0 (000), BCH(15,5).
    formato = (1 << 3) | 0
    resto = formato
    for _ in range(10):
        resto = (resto << 1) ^ ((resto >> 9) * 0x537)
    bits_formato = ((formato << 10) | resto) ^ 0x5412
    # Mapeamento lido do código-fonte do `qrcode` (`setup_type_info`), não de
    # memória — foram sete tentativas até aqui, e cada erro era uma posição.
    # vertical: bits 0..5 em `linha 0..5`, 6 e 7 em `linha 7` e `linha 8`,
    #           8..14 em `lado-15+i`.
    # horizontal: bits 0..7 da direita para a esquerda (`lado-1-i`), bit 8 na
    #           coluna 7 e 9..14 em `14-i`.
    # O escuro fixo fica em `lado-8, 8` — e é escrito **depois**, porque é a
    # linha do bit 7 da vertical.
    for posicao in range(15):
        escuro = bool((bits_formato >> posicao) & 1)
        if posicao < 6:
            grade[posicao][8] = escuro
        elif posicao < 8:
            grade[posicao + 1][8] = escuro
        else:
            grade[lado - 15 + posicao][8] = escuro
        if posicao < 8:
            grade[8][lado - 1 - posicao] = escuro
        elif posicao < 9:
            grade[8][7] = escuro
        else:
            grade[8][14 - posicao] = escuro
    grade[lado - 8][8] = True

    return grade


def png(texto: str, *, escala: int = 8, margem: int = 4) -> bytes:
    """O QR como PNG, pronto para a tela — preto sobre branco, com quiet zone."""
    from io import BytesIO

    from PIL import Image

    grade = matriz(texto)
    lado = len(grade)
    total = (lado + margem * 2) * escala
    imagem = Image.new("L", (total, total), 255)
    pixels = imagem.load()
    for linha, coluna in ((linha, coluna) for linha in range(lado) for coluna in range(lado)):
        if not grade[linha][coluna]:
            continue
        origem_linha = (linha + margem) * escala
        origem_coluna = (coluna + margem) * escala
        for deslocamento_linha in range(escala):
            for deslocamento_coluna in range(escala):
                pixels[origem_coluna + deslocamento_coluna, origem_linha + deslocamento_linha] = 0
    saida = BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def aviso_do_qr() -> str:
    """O que impede o QR de fazer estrago: escanear **só** dentro do diálogo.

    O esquema `WIFI:` é o formato do Android Studio, mas a câmera do sistema e o
    Google Lens o leem como "entrar nesta rede" — derrubam o Wi-Fi de casa e
    salvam uma rede falsa. O aviso anda junto com o QR, sempre.
    """
    return (
        "Escaneie **apenas** por Depuração sem fio → “Parear dispositivo com QR code”, "
        "dentro do JARVIS/Android. Pela câmera do celular ou pelo Google Lens, este "
        "código é lido como “entrar nesta rede”: ele derruba o Wi-Fi de casa e salva "
        "uma rede falsa. Não fotografe a tela para escanear depois."
    )
