"""Programas de fora que o dono mandou adicionar — com o veredito desta máquina.

Este catálogo começou com os repositórios Mickey e ARTEX pedidos na 0.95.14 e
foi ampliado com ferramentas de trading/conteúdo e agora FreeCAD, Kdenlive,
PeerTube, Focalboard, Karakeep, OpenCut, Ollama, ComfyUI, CrewAI, Transformers,
Blender Anything, Caramel-2, Awesome Free AI APIs e Claude Code.

Eles não viram skills executáveis só por aparecerem aqui. São **programas de
terceiros** que o dono quer conhecer; este módulo registra finalidade, licença,
requisitos e uma avaliação conservadora em vez de instalar ou supor que rodam.

Cada ficha diz:

- **o que é**, quem mantém, licença e linguagem — do repositório, não de memória;
- **o que exige** para rodar;
- **roda nesta máquina?** — com o motivo, e não com um “talvez”;
- **como instalar**, e se o JARVIS consegue fazer (skill `sistema.instalar`).

O caso que obrigou o módulo a existir: ARTEX exige Docker, e o Docker Desktop
não instala no Windows 10 build 14393 do dono — ele pede 19044 ou mais novo.
Dizer “instale o ARTEX” sem isso seria mandá-lo bater numa porta fechada.
"""
from __future__ import annotations

import platform
import shutil
from pathlib import Path
from typing import Any

from .sistema import SistemaError

# Build em que o Docker Desktop passou a instalar (Windows 10 21H2).
BUILD_MINIMO_DOCKER = 19044


def _build_do_windows() -> int | None:
    """O número de build, quando roda no Windows. `None` fora dele."""
    if platform.system() != "Windows":
        return None
    try:
        return int(platform.version().split(".")[-1])
    except (AttributeError, ValueError):
        return None


def _medir() -> dict[str, Any]:
    """O que esta máquina tem, para o veredito não ser palpite."""
    return {
        "sistema": platform.system(),
        "versao": platform.release(),
        "build": _build_do_windows(),
        "arquitetura": platform.machine(),
        "docker": bool(shutil.which("docker")),
        "wsl": bool(shutil.which("wsl")),
        "virtualbox": bool(shutil.which("VBoxManage")),
        "ollama": bool(shutil.which("ollama")),
        "windows_para_docker": (lambda b: b is None or b >= BUILD_MINIMO_DOCKER)(_build_do_windows()),
    }


def _roda_docker(aqui: dict[str, Any]) -> tuple[bool, str]:
    """Docker neste PC? Devolve (roda, motivo)."""
    if aqui["sistema"] != "Windows":
        return (aqui["docker"], "Docker instalado." if aqui["docker"] else "Docker não encontrado.")
    build = aqui["build"]
    if build is None:
        return False, "Não consegui ler a versão do Windows."
    if build < BUILD_MINIMO_DOCKER:
        return False, (
            f"Seu Windows é build {build}. O Docker Desktop só instala a partir do build "
            f"{BUILD_MINIMO_DOCKER} (Windows 10 21H2) — em versão mais antiga ele é "
            "bloqueado na instalação, não é questão de configurar."
        )
    return True, f"Windows build {build} comporta o Docker Desktop."


FERRAMENTAS: tuple[dict[str, Any], ...] = (
    {
        "id": "mickey",
        "nome": "Mickey",
        "site": "https://mickey.hypedeveloper.com",
        "repo": "EduardoMG12/mickey",
        "linguagem": "Rust",
        "licenca": "GPL-3.0",
        "versao": "0.6.0",
        "o_que_e": (
            "Compartilha **um teclado e um mouse** entre vários computadores na mesma "
            "rede. O cursor atravessa a borda da tela e aparece no outro PC; a área de "
            "transferência vai junto, cifrada. Tem versão para Windows e Linux."
        ),
        "o_que_faz": (
            "• achar os PCs que rodam Mickey na rede local e conectar com um clique;",
            "• empurrar o mouse para a borda e ele entra no monitor do outro PC;",
            "• Ctrl+C num PC e Ctrl+V em outro, com o texto/imagem/arquivo indo cifrado;",
            "• pareamento por código de seis dígitos, para ninguém entrar sem você ver.",
        ),
        "exige": ("Dois ou mais computadores na mesma rede.", "Windows ou Linux em cada um."),
        "como_instalar": (
            "Windows: baixe Mickey-Setup-0.6.0.exe e rode (abre junto com o Windows, fica na bandeja).",
            "Linux: tar xf mickey-linux-x86_64.tar.gz && ./install.sh",
        ),
        "via_jarvis": "sistema.instalar",
        "release_assinado": True,
        "observacao": (
            "Serve para **vários** PCs. Com um computador só, ele não tem o que fazer — "
            "não é defeito, é o caso de uso."
        ),
        "risco": "baixo",
    },
    {
        "id": "artex",
        "nome": "ARTEX",
        "site": "https://github.com/BaaRai/ARTEX",
        "repo": "BaaRai/ARTEX",
        "linguagem": "Go + Next.js",
        "licenca": "AGPL-3.0",
        "versao": "—",
        "o_que_e": (
            "Plataforma **autônoma de teste de invasão** (pentest) movida por LLM, que "
            "roda na sua máquina (self-hosted). Não é um chat com scanner: um planejador "
            "divide o objetivo, agentes executam ferramentas de verdade, e cada achado "
            "fica preso à requisição/resposta que o comprova."
        ),
        "o_que_faz": (
            "• planejador + agentes (multiagente) com orçamento de tempo e de tokens;",
            "• dois grafos ligados: o que existe no alvo e o que já foi tentado;",
            "• proxy MITM que grava o tráfego, para o achado ter prova;",
            "• aprovação humana, regras de escopo e lista de bloqueio antes de agir.",
        ),
        "exige": (
            "Docker (Docker Desktop no Windows ou Docker Engine no Linux).",
            "PostgreSQL — vem no docker compose.",
            "Uma chave de LLM (Anthropic ou compatível com OpenAI) **ou** Ollama local.",
            "~8 GB de RAM livre para o compose subir confortável.",
        ),
        "como_instalar": (
            "git clone https://github.com/BaaRai/ARTEX.git",
            "cd ARTEX && cp .env.example .env   (defina POSTGRES_PASSWORD)",
            "docker compose up -d --build",
            "abra http://localhost:8787 e siga o /setup (token de instalação aparece no start)",
        ),
        "via_jarvis": "",
        "release_assinado": False,
        "observacao": (
            "É ferramenta **ofensiva**: use só em alvo seu ou com autorização escrita. "
            "Apontar isso para qualquer outro sistema é crime no Brasil (Lei 12.737/2012)."
        ),
        "risco": "alto",
    },
    {
        "id": "artex-global",
        "nome": "ARTEX Global Edition",
        "site": "https://github.com/jiwoochris/artex-global",
        "repo": "jiwoochris/artex-global",
        "linguagem": "Go + Next.js",
        "licenca": "AGPL-3.0",
        "versao": "—",
        "o_que_e": (
            "A **mesma plataforma ARTEX**, em edição global: inglês como padrão, com "
            "tradução para coreano. Os tópicos do repositório mostram o foco extra em "
            "**blue team** — regras Sigma e detecção de ameaça."
        ),
        "o_que_faz": (
            "• tudo do ARTEX (planejador, agentes, prova por requisição);",
            "• interface internacionalizada, com inglês por padrão;",
            "• material de detecção (Sigma) para quem defende, além do teste ofensivo.",
        ),
        "exige": (
            "As mesmas do ARTEX: Docker, PostgreSQL, chave de LLM ou Ollama.",
        ),
        "como_instalar": (
            "git clone https://github.com/jiwoochris/artex-global.git",
            "cd artex-global && cp .env.example .env",
            "docker compose up -d --build",
        ),
        "via_jarvis": "",
        "release_assinado": False,
        "observacao": (
            "É a mesma base do ARTEX com outro idioma e foco. Manter **as duas** "
            "instaladas não faz sentido: escolha uma."
        ),
        "risco": "alto",
    },
    {
        "id": "artex-devcomputaria",
        "nome": "ARTEX (cópia DevComputaria)",
        "site": "https://github.com/DevComputaria/ARTEX",
        "repo": "DevComputaria/ARTEX",
        "linguagem": "Go + Next.js",
        "licenca": "AGPL-3.0",
        "versao": "—",
        "o_que_e": (
            "Repositório do mesmo código ARTEX, sem descrição e **sem estrelas**. Não "
            "está marcado como *fork* no GitHub, mas tem a mesma linguagem, a mesma "
            "licença e os últimos commits vieram de ramos `DevComputaria/...` "
            "misturados ao histórico do BaaRai."
        ),
        "o_que_faz": (
            "• o mesmo produto, mantido numa cópia separada;",
            "• não é a fonte das atualizações nem das versões publicadas.",
        ),
        "exige": (
            "As mesmas do ARTEX: Docker, PostgreSQL, chave de LLM ou Ollama.",
        ),
        "como_instalar": ("Prefira o original: https://github.com/BaaRai/ARTEX",),
        "via_jarvis": "",
        "release_assinado": False,
        "observacao": (
            "Cópia sem releases: instalar esta em vez do original significa não receber "
            "correção de segurança. Se a ideia é contribuir, é o mesmo código — "
            "mande o PR no BaaRai."
        ),
        "risco": "alto",
    },
)

# ── A lista que o dono mandou em 23/10 (trading, conteúdo, automação) ───────
#
# Ele pediu: *“adicione essas coisas”*, e depois: *“quero o JARVIS fazendo isso
# por mim”*, com o objetivo de **ganhar dinheiro**. Então o veredito aqui não é
# “o repositório é bom” — é **esta máquina roda isto, hoje, e isso paga o
# esforço?**
#
# A régua é a mesma dos outros: medir em vez de supor. E o resultado tem um
# padrão que vale dizer em voz alta antes das fichas:
#
# - **trading automatizado** (Freqtrade, StockSharp, Howtrader, QuantDinger):
#   nenhum roda aqui de verdade. Freqtrade exige Docker na maioria dos casos e
#   opera em cripto; StockSharp é .NET com integração de corretora; os outros
#   pedem servidor. Além disso, bot que opera precisa de corretora com API,
#   chave e dinheiro em risco — três coisas que o JARVIS não tem.
# - **conteúdo** (MoneyPrinterTurbo, PeakCut, FunClip): pedem **ffmpeg + GPU**
#   e vários GB. Num PC de 4 GB, a renderização de vídeo é o gargalo real, não
#   o Python.
# - **o que já funciona hoje**: ler cotação (feito, skill `mercado.cotacao`),
#   ler a caixa (IMAP, feito) e organizar arquivo/texto (feito).
#
# Isto não é “não dá”: é a ordem certa. Primeiro o que cabe e já está pronto;
# cada programa pesado entra quando houver um motivo concreto e um lugar para
# ele rodar.
FERRAMENTAS_DO_DINHEIRO: tuple[dict[str, Any], ...] = (
    {
        "id": "freqtrade",
        "nome": "Freqtrade",
        "site": "https://github.com/freqtrade/freqtrade",
        "repo": "freqtrade/freqtrade",
        "linguagem": "Python",
        "licenca": "GPL-3.0",
        "area": "trading",
        "o_que_e": (
            "O bot de cripto mais usado do GitHub: backtest com taxa e slippage, "
            "otimização de parâmetros (HyperOpt), interface web e controle por Telegram."
        ),
        "exige": (
            "Docker (o caminho recomendado) ou Python 3.11+ com dezenas de pacotes.",
            "Uma corretora de cripto com API — e dinheiro real nela para operar.",
            "Histórico de dados para testar: baixa vários GB.",
        ),
        "peso": "~1,5 GB com dados",
        "roda": "difícil",
        "porque": (
            "Roda no seu PC **só em modo de teste**: backtest de poucos pares cabe. "
            "Operar de verdade exige corretora, chave de API e dinheiro em risco — "
            "decisão sua, não do programa."
        ),
        "comecar_por": (
            "Não comece por ele. Um backtest só ensina algo se você tiver uma ideia "
            "de estratégia; sem isso, o HyperOpt otimiza ruído — e é ele que vai "
            "dizer “achei 300% ao ano”, porque testou mil variações no passado. "
            "Financeiramente, isso não é previsão."
        ),
        "risco": "alto",
    },
    {
        "id": "stocksharp",
        "nome": "StockSharp",
        "site": "https://github.com/StockSharp/StockSharp",
        "repo": "StockSharp/StockSharp",
        "linguagem": "C# (.NET)",
        "licenca": "Apache-2.0",
        "area": "trading",
        "o_que_e": (
            "Plataforma de produção para ações, futuros, opções e cripto, com conexão "
            "a corretoras em tempo real e arquitetura madura."
        ),
        "exige": (
            ".NET SDK (não está neste PC)",
            "Conta e API de uma corretora compatível",
        ),
        "peso": "~500 MB com o .NET",
        "roda": "não",
        "porque": (
            "É C#/.NET: nada neste projeto usa essa pilha, e não há .NET instalado. "
            "Para o JARVIS, seria uma segunda plataforma inteira para manter."
        ),
        "comecar_por": (
            "Se o seu alvo é a **B3**, o caminho barato é o que já existe: leitura de "
            "cotação (skill `mercado.cotacao`) e decisão humana. StockSharp entra "
            "quando houver uma corretora que você já use e queira automatizar."
        ),
        "risco": "alto",
    },
    {
        "id": "howtrader",
        "nome": "Howtrader",
        "site": "https://github.com/51bitquant/howtrader",
        "repo": "51bitquant/howtrader",
        "linguagem": "Python",
        "licenca": "MIT",
        "area": "trading",
        "o_que_e": (
            "Plataforma de cripto para escrever estratégia, testar e executar ao vivo, "
            "com integração a exchanges."
        ),
        "exige": ("Python + exchange com API", "Chave de API e fundos na exchange"),
        "peso": "~300 MB",
        "roda": "difícil",
        "porque": (
            "Mesmo caso do Freqtrade, com menos gente usando e menos resposta pronta "
            "quando algo quebra. Menos comunidade = mais tempo seu consertando."
        ),
        "comecar_por": (
            "Entre ele e o Freqtrade, fique no Freqtrade: mais exemplos, mais "
            "respostas, e o mesmo risco."
        ),
        "risco": "alto",
    },
    {
        "id": "moneyprinterturbo",
        "nome": "MoneyPrinterTurbo",
        "site": "https://github.com/harry0703/MoneyPrinterTurbo",
        "repo": "harry0703/MoneyPrinterTurbo",
        "linguagem": "Python",
        "licenca": "MIT",
        "area": "conteudo",
        "o_que_e": (
            "Gera vídeo vertical completo (roteiro, narração, legendas, clipes de "
            "apoio) a partir de um tema — o formato que TikTok e Shorts pedem."
        ),
        "exige": (
            "**ffmpeg** (não está neste PC)",
            "Chave de um provedor de IA para o roteiro e a voz (paga, por uso)",
            "Banco de vídeos de apoio (Pexels/Pixabay) — grátis, mas pede cadastro",
            "~2 GB de disco e paciência: renderizar vídeo num PC de 4 GB é lento",
        ),
        "peso": "~2 GB",
        "roda": "difícil",
        "porque": (
            "Instala e roda, mas **renderizar** é o gargalo: cada vídeo de 60 s "
            "consome a máquina inteira por vários minutos, e o PC fica sem uso "
            "enquanto isso. Não é impossível — é caro em tempo."
        ),
        "comecar_por": (
            "Se o objetivo é ganhar dinheiro com conteúdo, o gargalo não é gerar "
            "vídeo: é **publicar com constância**. Antes de instalar 2 GB, resolva "
            "o calendário e a publicação — é o que o Postiz/Mixpost fazem e o que "
            "realmente falta."
        ),
        "risco": "médio",
    },
    {
        "id": "peakcut",
        "nome": "PeakCut",
        "site": "https://github.com/haziqahmedqasmi/PeakCut",
        "repo": "haziqahmedqasmi/PeakCut",
        "linguagem": "Python",
        "licenca": "—",
        "area": "conteudo",
        "o_que_e": (
            "Acha os melhores momentos de vídeos longos e lives, corta em 9:16 e "
            "legenda para Reels, TikTok e Shorts."
        ),
        "exige": ("ffmpeg", "Vídeo longo de origem (o seu, ou com direito de usar)", "GPU ajuda muito"),
        "peso": "~1 GB",
        "roda": "difícil",
        "porque": (
            "O corte é a parte fácil; transcrever e renderizar em 4 GB de RAM é o "
            "que trava. Sem GPU, um vídeo de 1 h pode levar mais de uma hora."
        ),
        "comecar_por": (
            "Só faz sentido se você **já tem** vídeo longo para cortar. Sem acervo, "
            "é uma ferramenta sem matéria-prima."
        ),
        "risco": "médio",
    },
    {
        "id": "postiz",
        "nome": "Postiz",
        "site": "https://github.com/gitroomhq/postiz-app",
        "repo": "gitroomhq/postiz-app",
        "linguagem": "TypeScript / Docker",
        "licenca": "AGPL-3.0",
        "area": "conteudo",
        "o_que_e": (
            "Agendador de posts self-hosted: Instagram, TikTok, YouTube, LinkedIn, X, "
            "Threads, Reddit — com IA para texto e agentes via MCP."
        ),
        "exige": (
            "**Docker** — e o seu Windows não instala o Docker Desktop (build antigo)",
            "Um servidor ou VPS para ficar ligado 24 h (agendar exige estar no ar)",
            "Contas de desenvolvedor em cada rede (Meta, TikTok…) com revisão de app",
        ),
        "peso": "~1 GB + banco",
        "roda": "não",
        "porque": (
            "Duas travas: o Docker não instala no seu Windows (build 14393), e "
            "agendador precisa estar ligado na hora do post — o seu PC desliga. "
            "Isso pede um VPS, que é gasto mensal."
        ),
        "comecar_por": (
            "Enquanto não houver VPS: publicar pelo navegador com o texto pronto é "
            "o caminho. O que o JARVIS pode fazer **hoje** é escrever e organizar a "
            "fila de posts — isso não precisa de servidor."
        ),
        "risco": "médio",
    },
    {
        "id": "n8n",
        "nome": "n8n",
        "site": "https://github.com/n8n-io/n8n",
        "repo": "n8n-io/n8n",
        "linguagem": "TypeScript / Docker",
        "licenca": "Sustainable Use",
        "area": "automacao",
        "o_que_e": (
            "Automação visual: liga Gmail, Instagram, LinkedIn, X e modelos de IA num "
            "fluxo só — “e-mail chegou → vira rascunho de post”."
        ),
        "exige": (
            "Docker (ou Node 20+)",
            "Para os gatilhos rodarem sempre: máquina ligada 24 h",
            "Credenciais OAuth de cada serviço",
        ),
        "peso": "~800 MB",
        "roda": "difícil",
        "porque": (
            "Roda aqui por `npx`, sem Docker — o n8n não precisa dele. O que não "
            "existe é o **gatilho**: fluxo que reage a e-mail precisa de alguém "
            "ouvindo 24 h, e o seu PC desliga. Montar o fluxo e rodar na mão "
            "funciona; deixar ligado esperando, não."
        ),
        "comecar_por": (
            "O JARVIS já lê a caixa por IMAP e roda comandos. Se o fluxo for "
            "“e-mail → ação”, dá para fazer nativo, sem 800 MB de n8n. Ele passa a "
            "valer quando forem **muitos** serviços e você quiser ver o desenho."
        ),
        "risco": "médio",
    },
    {
        "id": "riskfolio",
        "nome": "Riskfolio-Lib",
        "site": "https://github.com/dcajasn/Riskfolio-Lib",
        "repo": "dcajasn/Riskfolio-Lib",
        "linguagem": "Python",
        "licenca": "BSD-3",
        "area": "trading",
        "o_que_e": (
            "Otimização de carteira e modelagem de risco: dado um conjunto de ativos, "
            "calcula os pesos que minimizam risco para um retorno alvo."
        ),
        "exige": (
            "pandas, numpy, scipy, matplotlib, cvxpy — ~400 MB só de bibliotecas",
            "Histórico de preços dos ativos (a brapi grátis dá 3 meses)",
        ),
        "peso": "~400 MB",
        "roda": "sim",
        "porque": (
            "É o único desta lista que **faz sentido no seu PC**: não renderiza vídeo "
            "nem precisa de servidor. Mas com 3 meses de histórico grátis, o "
            "resultado é frágil — otimizar carteira com 60 pontos é chute com fórmula."
        ),
        "comecar_por": (
            "Vale quando você tiver uma carteira de verdade e histórico pago (ou "
            "comprar mais meses). Antes disso, o cálculo dá uma falsa sensação de rigor."
        ),
        "risco": "baixo",
    },
    {
        "id": "traderskill",
        "nome": "11 Claude Skills for Day Trading",
        "site": "https://github.com/Jakeschincariol/trader-skill",
        "repo": "Jakeschincariol/trader-skill",
        "linguagem": "Markdown (skill de IA)",
        "licenca": "MIT",
        "area": "ia",
        "o_que_e": (
            "11 habilidades em texto para o Claude: varredura de gráficos, notícias, "
            "entrada/saída, gestão de risco, simulação e rastreio de congressistas."
        ),
        "exige": ("Um modelo de IA que leia as skills (o JARVIS importa o texto)",),
        "peso": "~200 KB",
        "roda": "sim",
        "porque": (
            "É **texto**: o JARVIS importa com `habilidades.importar` e usa como "
            "roteiro. Não instala nada. Mas as skills que dependem de dados ao vivo "
            "(Yahoo Finance) só funcionam com o modelo certo e rede."
        ),
        "comecar_por": (
            "Barato de tentar: é o único item da lista de trading que não pesa nada. "
            "O que ele **não** faz é prever preço — são rotinas de disciplina "
            "(stop, tamanho de posição, diário), e é aí que ele vale."
        ),
        "risco": "baixo",
    },
)

def _ficha_repositorio(
    *, id: str, nome: str, repo: str, linguagem: str, licenca: str, area: str,
    o_que_e: str, exige: tuple[str, ...], peso: str, roda: str, porque: str,
    comecar_por: str, como_instalar: tuple[str, ...], observacao: str,
    risco: str = "baixo", alternativas: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Ficha normalizada para os repositórios adicionais enviados pelo usuário."""
    return {
        "id": id,
        "nome": nome,
        "site": f"https://github.com/{repo}",
        "repo": repo,
        "linguagem": linguagem,
        "licenca": licenca,
        "area": area,
        "o_que_e": o_que_e,
        "o_que_faz": (o_que_e,),
        "exige": exige,
        "peso": peso,
        "roda": roda,
        "porque": porque,
        "comecar_por": comecar_por,
        "como_instalar": como_instalar,
        "observacao": observacao,
        "alternativas": alternativas,
        "risco": risco,
    }


FERRAMENTAS_DOS_REPOSITORIOS: tuple[dict[str, Any], ...] = (
    _ficha_repositorio(
        id="freecad", nome="FreeCAD", repo="FreeCAD/FreeCAD",
        linguagem="C++ / Python", licenca="LGPL-2.1", area="design",
        o_que_e="Modelador CAD 3D paramétrico multiplataforma para peças mecânicas, engenharia e projetos técnicos.",
        exige=("Windows/macOS/Linux 64-bit; OpenGL/GPU e RAM ajudam nos modelos grandes.",),
        peso="médio/pesado", roda="difícil",
        porque="É um aplicativo desktop legítimo, mas CAD 3D exige memória e aceleração gráfica; neste PC antigo só é prudente testar uma peça simples, sem prometer desempenho em montagens grandes.",
        comecar_por="Baixe a versão estável do site oficial e teste um modelo simples antes de trazer arquivos de projeto.",
        como_instalar=("Versões estáveis oficiais: https://www.freecad.org/downloads.php",),
        observacao="O JARVIS não cria nem edita arquivos CAD ainda; registro no catálogo não instala FreeCAD nem executa macro.",
    ),
    _ficha_repositorio(
        id="kdenlive", nome="Kdenlive", repo="KDE/kdenlive",
        linguagem="C++ / Qt / MLT", licenca="GPL-3.0", area="conteudo",
        o_que_e="Editor de vídeo não linear para montagem em timeline, títulos, áudio e exportação.",
        exige=("Windows/macOS/Linux; edição e renderização de vídeo consomem RAM, CPU/GPU e espaço temporário.",),
        peso="pesado", roda="difícil",
        porque="Este PC pode abrir um editor, mas o hardware antigo torna timeline e renderização de projetos longos lentos; não confundir com o yt-dlp, que apenas obtém mídia.",
        comecar_por="Instale uma versão estável oficial e teste um clipe curto; mantenha cópia dos projetos e originais.",
        como_instalar=("Downloads oficiais: https://kdenlive.org/download/",),
        observacao="O JARVIS não controla a timeline do Kdenlive nem processa vídeo nele.",
    ),
    _ficha_repositorio(
        id="peertube", nome="PeerTube", repo="Chocobozzz/PeerTube",
        linguagem="TypeScript / Node.js", licenca="AGPL-3.0", area="video",
        o_que_e="Plataforma federada de hospedagem e transmissão de vídeo, com ActivityPub e distribuição P2P pelo navegador.",
        exige=("Servidor Linux ou equivalente sempre ligado; PostgreSQL, Redis, FFmpeg, armazenamento e administração de uma instância pública.",),
        peso="pesado + armazenamento contínuo", roda="não",
        porque="Não é um leitor de vídeo isolado: hospedar uma instância exige serviço permanente, manutenção, moderação, rede pública e espaço para os uploads; isso não cabe no JARVIS desktop desligado.",
        comecar_por="Se quiser publicar, use uma instância existente confiável; self-host só depois de planejar domínio, armazenamento, backup, atualização e moderação.",
        como_instalar=("Guia oficial de produção: https://docs.joinpeertube.org/install/any-os",),
        alternativas=("Usar uma instância PeerTube mantida por alguém de confiança.", "Self-host só em servidor separado que fique ligado e tenha espaço, backup, atualização e moderação."),
        observacao="O /watch do JARVIS não aceita automaticamente qualquer domínio de instância PeerTube; não ampliei a allowlist de rede para hosts arbitrários.",
        risco="médio",
    ),
    _ficha_repositorio(
        id="focalboard", nome="Focalboard", repo="mattermost/focalboard",
        linguagem="Go / TypeScript", licenca="Termos Mattermost: fonte AGPL-3.0/comercial; binários oficiais têm termos MIT próprios",
        area="produtividade",
        o_que_e="Quadros kanban e gestão de projetos pessoais/equipe; alternativa autohospedada a Trello/Notion.",
        exige=("A versão de servidor pede administração; desktop e servidor têm caminhos distintos.",),
        peso="médio", roda="difícil",
        porque="O README upstream informa que o repositório não é mantido. O LICENSE.txt distingue código-fonte, builds oficiais e licença comercial; não é seguro recomendar uma compilação própria como se fosse MIT simples.",
        comecar_por="Não iniciar uma instalação nova com este repositório; comparar uma alternativa mantida e revisar a licença antes de migrar dados.",
        como_instalar=("Repositório para conferência do estado: https://github.com/mattermost/focalboard",),
        observacao="Não integrado. JARVIS já possui planejamento persistente; não importa cartões nem credenciais.",
        risco="médio",
    ),
    _ficha_repositorio(
        id="karakeep", nome="Karakeep", repo="karakeep-app/karakeep",
        linguagem="TypeScript / Next.js", licenca="AGPL-3.0", area="leitura",
        o_que_e="Gerenciador self-hosted de favoritos, artigos para ler depois, notas e imagens, com busca e etiquetagem assistida por IA.",
        exige=("Instância self-hosted com serviços de aplicação e armazenamento; implantação oficial documentada via Docker.", "Conta/segredos próprios se habilitar serviços externos de IA."),
        peso="médio/pesado", roda="não",
        porque="A implantação completa é outro serviço web, não um plugin. O host antigo do JARVIS não tem a base adequada para manter o stack e o JARVIS já dispõe de ponte explícita de compartilhamento e biblioteca para leituras pontuais.",
        comecar_por="Para guardar uma página no JARVIS, use a ponte de compartilhamento somente leitura; adote Karakeep só se precisar de um arquivo permanente de muitos links.",
        como_instalar=("Guia oficial: https://docs.karakeep.com/Installation/docker",),
        observacao="AGPL-3.0; não importar nem sincronizar links automaticamente. A ponte não transmite cookies/senhas.",
        alternativas=("Usar a ponte JARVIS para leitura pontual compartilhada, sem arquivar cookies.", "Se precisar de arquivo permanente, hospedar Karakeep em máquina/servidor separado após revisar a licença e o armazenamento."),
        risco="médio",
    ),
    _ficha_repositorio(
        id="opencut", nome="OpenCut", repo="OpenCut-app/OpenCut",
        linguagem="TypeScript / web", licenca="MIT", area="conteudo",
        o_que_e="Editor de vídeo de código aberto para web, desktop e celular, apresentado como alternativa ao CapCut.",
        exige=("Build local usa ferramentas de desenvolvimento e dependências do projeto; confira instruções e maturidade da release antes de usar material importante.",),
        peso="em avaliação", roda="difícil",
        porque="É um editor separado e o JARVIS não tem integração de timeline. Não há ganho claro em embutir um editor novo na skill de vídeo; edição de projeto precisa ser avaliada diretamente no app.",
        comecar_por="Teste primeiro uma versão estável oficial com cópia de um clipe não importante; não suponha compatibilidade CapCut de projetos.",
        como_instalar=("Repositório e instruções oficiais: https://github.com/OpenCut-app/OpenCut",),
        observacao="MIT para o código do repositório; verificar separadamente licenças de codecs, assets e modelos incluídos.",
    ),
    _ficha_repositorio(
        id="ollama", nome="Ollama", repo="ollama/ollama",
        linguagem="Go", licenca="MIT", area="ia",
        o_que_e="Servidor local para executar modelos de linguagem abertos e expor uma API local.",
        exige=("Modelos ocupam disco e RAM; GPU compatível acelera. A versão atual do Ollama não é suportada pelo Windows antigo registrado para este host.",),
        peso="varia por modelo; vários GB", roda="não",
        porque="O JARVIS já aceita endpoint local compatível com OpenAI/Ollama; o bloqueio é este host: a documentação local registra Windows build 14393, abaixo do requisito do instalador atual. Em Linux ou Windows compatível, o conector já pode usar o endpoint.",
        comecar_por="No host atual, use o backend local suportado pelo guia do JARVIS ou atualize o Windows por decisão própria; não baixe modelo sem medir espaço e RAM.",
        como_instalar=("Downloads e requisitos oficiais: https://ollama.com/download",),
        observacao="Suporte de protocolo já existe em `server/ai.py`/`configurar-chave.py`; não adicionei modelo nem habilitei serviço automático.",
        alternativas=("Usar `llama.cpp` ou `KoboldCpp` conforme o guia local do JARVIS, escolhendo modelo quantizado compatível com RAM/disco.", "Usar um endpoint remoto somente após revisar privacidade e custos dos dados enviados."),
    ),
    _ficha_repositorio(
        id="comfyui", nome="ComfyUI", repo="comfyanonymous/ComfyUI",
        linguagem="Python / PyTorch", licenca="GPL-3.0", area="ia",
        o_que_e="Interface e API local em grafo para compor workflows de geração de imagem, vídeo e outros conteúdos com modelos de difusão.",
        exige=("PyTorch e dependências grandes; GPU/VRAM e RAM dependem do modelo e workflow; custom nodes são código de terceiros.",),
        peso="muito pesado; modelos somam GB", roda="não",
        porque="Workflows de difusão e modelos não cabem de forma prática no host JARVIS antigo de pouca RAM. Instalar nodes de terceiros também amplia código executável e superfície de ataque.",
        comecar_por="Use apenas em uma máquina com hardware compatível; comece com build oficial e workflow verificado, sem instalar nodes aleatórios.",
        como_instalar=("Instalação oficial: https://docs.comfy.org/installation",),
        observacao="Não integrado ao Maker; não instalar modelos, checkpoints ou custom nodes automaticamente.",
        alternativas=("Usar ComfyUI em outra máquina com GPU/RAM adequadas e manter o serviço em rede privada.", "Não baixar custom nodes ou checkpoints sem revisar código, procedência e licença dos pesos."),
        risco="médio",
    ),
    _ficha_repositorio(
        id="crewai", nome="CrewAI", repo="crewAIInc/crewAI",
        linguagem="Python", licenca="MIT", area="ia",
        o_que_e="Framework Python para definir agentes, tarefas e fluxos coordenados.",
        exige=("Ambiente Python isolado, modelo/provedor e ferramentas explicitamente configuradas.",),
        peso="médio; depende das ferramentas e modelos", roda="difícil",
        porque="JARVIS já implementa `agencia.*` e `maestro.*` com permissões, confirmação e limites próprios. Trazer outro runtime de agentes sobrepõe capacidades e amplia execução externa sem necessidade demonstrada.",
        comecar_por="Descrever primeiro o fluxo que falta e comparar com `agencia.*`; não executar repositórios de agentes sem revisão de ferramentas/permissões.",
        como_instalar=("Documentação oficial: https://docs.crewai.com/",),
        observacao="MIT no repositório; conectores, modelos e ferramentas que uma Crew carrega têm licenças e riscos separados.",
        risco="médio",
    ),
    _ficha_repositorio(
        id="transformers", nome="Hugging Face Transformers", repo="huggingface/transformers",
        linguagem="Python", licenca="Apache-2.0", area="ia",
        o_que_e="Biblioteca para inferência e treinamento de modelos de texto, visão, áudio e multimodais via PyTorch/Flax/JAX.",
        exige=("Framework backend, pesos de modelo e espaço/RAM/GPU proporcionais ao modelo.",),
        peso="muito variável; pesos podem ter vários GB", roda="difícil",
        porque="O JARVIS conversa hoje com provedores HTTP compatíveis e runtimes locais, sem importar Transformers como backend direto. Instalar Torch e um modelo grande no ambiente principal aumentaria muito o pacote sem benefício definido para este host.",
        comecar_por="Só criar um ambiente opcional isolado quando um modelo/tarefa concreto exigir Transformers; auditar licença do código e licença própria dos pesos/dataset.",
        como_instalar=("Guia oficial: https://huggingface.co/docs/transformers/installation",),
        observacao="Apache-2.0 do código não transfere automaticamente a licença dos pesos baixados do Hub.",
        risco="baixo",
    ),
    _ficha_repositorio(
        id="blender-anything", nome="Blender Anything", repo="TiElixir/blender-anything",
        linguagem="Python / Blender", licenca="MIT", area="design",
        o_que_e="Skill de agente que reconstrói cenas 3D no Blender a partir de vídeo de um lugar, combinando trajetória de câmera, geometria e iluminação; marca medidas e estimativas.",
        exige=("Blender 5, Python 3.10+ e FFmpeg conforme o README upstream.", "Vídeo e, para escala absoluta, pelo menos uma medida conhecida; agente visual pode enviar quadros ao provedor configurado."),
        peso="pesado; reconstrução 3D e processamento de vídeo", roda="não",
        porque="É um workflow de agente para Blender, não um plugin do JARVIS. O host registrado tem poucos recursos e sistema antigo; não instalei nem confirmei compatibilidade do Blender 5 nesta máquina.",
        comecar_por="Leia o README e as referências; teste só numa máquina compatível, com cópia de vídeo não sensível e consentimento antes de enviar quadros a qualquer provedor.",
        como_instalar=("README e código: https://github.com/TiElixir/blender-anything",),
        observacao="O repositório indica MIT. A skill executa scripts Python e vê quadros da cena; avalie código, privacidade do vídeo e termos do provedor. O JARVIS não instala o plugin nem controla Blender.",
        alternativas=("Experimentar apenas numa workstation compatível com Blender 5, usando cópia não sensível do vídeo.", "Se não houver hardware adequado, ficar com a análise atual de mídia do JARVIS; não assumir que ela reconstrói cenas 3D."),
        risco="médio",
    ),
    _ficha_repositorio(
        id="caramel-2", nome="Caramel-2", repo="naklecha/caramel-2",
        linguagem="Python / modelo TTS", licenca="Apache-2.0 (metadado do repositório; conferir também a licença dos pesos)", area="ia",
        o_que_e="Modelo de texto para fala, descrito no README como cerca de 1,1B parâmetros, com duas vozes em inglês e execução offline em Macs Apple Silicon.",
        exige=("README declara Mac com Apple Silicon como ambiente testado; modelo e dependências ocupam armazenamento e memória.",),
        peso="modelo de aproximadamente 1,1B parâmetros; conferir download e memória exigidos", roda="não",
        porque="O ambiente declarado/testado upstream é Mac Apple Silicon; isso não corresponde ao host Windows antigo registrado. O README diz que outros hardwares podem ser tentados, mas não os valida. Não baixei pesos nem rodei benchmarks.",
        comecar_por="Confira instruções, código e licença separada dos pesos antes de baixar. Teste com frases próprias e confirme uso comercial/redistribuição na licença aplicável.",
        como_instalar=("Código e README: https://github.com/naklecha/caramel-2",),
        observacao="Não integrado ao TTS do JARVIS; não afirmar suporte a português. A licença indicada pelo GitHub para o repositório não substitui a conferência dos termos dos pesos e vozes.",
        alternativas=("Usar o TTS já configurado no JARVIS sem baixar um novo modelo.", "Considerar Caramel-2 somente num Mac Apple Silicon compatível e depois de confirmar licença dos pesos; suporte de outro hardware não foi provado."),
        risco="médio",
    ),
    _ficha_repositorio(
        id="awesome-free-ai-apis", nome="Awesome Free AI APIs", repo="alihesari/awesome-free-ai-apis",
        linguagem="Markdown / catálogo de serviços", licenca="CC0-1.0 (metadado do repositório)", area="ia",
        o_que_e="Lista comunitária de APIs e serviços de IA que anunciam free tiers, créditos ou modelos gratuitos, com links para páginas oficiais de preços/documentação.",
        exige=("Acesso à web para abrir o catálogo e conferir cada provedor diretamente.",),
        peso="texto; sem runtime", roda="sim",
        porque="É referência para pesquisa, não um provedor nem garantia de uso grátis. Cotas, regiões, exigência de cartão, tratamento de dados e preços mudam; a configuração de provedores do JARVIS não é alterada por essa lista.",
        comecar_por="Use a lista apenas para encontrar opções; confira os termos e limites atuais na página oficial de cada API antes de criar conta ou enviar dados.",
        como_instalar=("Catálogo: https://github.com/alihesari/awesome-free-ai-apis",),
        observacao="Não importar chaves, não presumir API sem custo ou ilimitada, e não enviar dados pessoais antes de revisar retenção, treinamento e localização do serviço.",
        risco="médio",
    ),
    _ficha_repositorio(
        id="claude-code", nome="Claude Code", repo="anthropics/claude-code",
        linguagem="TypeScript / agente de terminal", licenca="Não declarada nos metadados do repositório; conferir termos oficiais do produto",
        area="ia",
        o_que_e="Agente de programação da Anthropic que opera no terminal/IDE e pode ler ou alterar um repositório e executar comandos conforme as permissões concedidas.",
        exige=("Instalação externa e conta/serviço compatível segundo a documentação oficial; pode executar comandos e modificar arquivos.",),
        peso="ferramenta de desenvolvimento", roda="não",
        porque="Não é uma biblioteca/runtime embutido no JARVIS. Não instalei nem executei no host. O repositório público não declara licença nos metadados consultados; não assumir permissão de redistribuição.",
        comecar_por="Se o usuário instalar por conta própria, usar somente em cópia/branch de trabalho, conceder permissões mínimas e revisar cada diff e comando antes de aceitar.",
        como_instalar=("Repositório oficial: https://github.com/anthropics/claude-code", "Documentação oficial apontada pelo README upstream: https://code.claude.com/docs/en/overview"),
        observacao="Loop de verificação recomendado para mudanças de código: inspecionar estado e critérios → fazer patch pequeno → executar testes direcionados → revisar falhas e diff → corrigir e repetir → executar suíte/build mais amplos. O loop é um procedimento de revisão, não uma garantia automática do Claude Code; deploy e ações externas continuam com confirmação humana.",
        alternativas=("Usar o fluxo de revisão e testes já presente no repositório, sem adicionar outro agente CLI.", "Se escolher Claude Code, revisar permissões oficiais e executar apenas numa branch/cópia isolada com diffs sob revisão humana."),
        risco="alto",
    ),
)

FERRAMENTAS = FERRAMENTAS + FERRAMENTAS_DO_DINHEIRO + FERRAMENTAS_DOS_REPOSITORIOS


def _achar(nome: str) -> dict[str, Any]:
    chave = (nome or "").strip().lower()
    apelidos = {
        "mickey": "mickey",
        "mickey.hypedeveloper.com": "mickey",
        "hypedeveloper": "mickey",
        "artex": "artex",
        "baa rai": "artex",
        "baara i": "artex",
        "baarai": "artex",
        "artex global": "artex-global",
        "artex-global": "artex-global",
        "jiwoochris": "artex-global",
        "devcomputaria": "artex-devcomputaria",
        "dev computaria": "artex-devcomputaria",
        # a lista de 23/10 — o dono vai digitar de tudo
        "freqtrade": "freqtrade",
        "bot de cripto": "freqtrade",
        "stocksharp": "stocksharp",
        "stock sharp": "stocksharp",
        "howtrader": "howtrader",
        "moneyprinter": "moneyprinterturbo",
        "moneyprinterturbo": "moneyprinterturbo",
        "peakcut": "peakcut",
        "postiz": "postiz",
        "n8n": "n8n",
        "ollama": "ollama",
        "freecad": "freecad",
        "freecad/freecad": "freecad",
        "kdenlive": "kdenlive",
        "kde/kdenlive": "kdenlive",
        "peertube": "peertube",
        "chocobozzz/peertube": "peertube",
        "focalboard": "focalboard",
        "mattermost/focalboard": "focalboard",
        "mattermost-community/focalboard": "focalboard",
        "karakeep": "karakeep",
        "karakeep-app/karakeep": "karakeep",
        "opencut": "opencut",
        "opencut-app/opencut": "opencut",
        "comfyui": "comfyui",
        "comfyanonymous/comfyui": "comfyui",
        "comfy-org/comfyui": "comfyui",
        "crewai": "crewai",
        "crewaiinc/crewai": "crewai",
        "transformers": "transformers",
        "huggingface/transformers": "transformers",
        "blender anything": "blender-anything",
        "blender-anything": "blender-anything",
        "tielixir/blender-anything": "blender-anything",
        "caramel-2": "caramel-2",
        "caramel 2": "caramel-2",
        "naklecha/caramel-2": "caramel-2",
        "awesome free ai apis": "awesome-free-ai-apis",
        "awesome-free-ai-apis": "awesome-free-ai-apis",
        "alihesari/awesome-free-ai-apis": "awesome-free-ai-apis",
        "claude code": "claude-code",
        "claude-code": "claude-code",
        "anthropics/claude-code": "claude-code",
        "riskfolio": "riskfolio",
        "riskfolio-lib": "riskfolio",
        "trader-skill": "traderskill",
        "trader skill": "traderskill",
        "claude skills": "traderskill",
        "day trading": "traderskill",
    }
    alvo = apelidos.get(chave, chave)
    for ferramenta in FERRAMENTAS:
        if ferramenta["id"] == alvo:
            return ferramenta
    conhecidas = ", ".join(f["nome"] for f in FERRAMENTAS)
    raise SistemaError(f"Não conheço “{nome}”. Tenho: {conhecidas}.")


def listar() -> list[dict[str, Any]]:
    """A lista curta — o que o dono vê primeiro, sem medir a máquina."""
    return [
        {
            "id": f["id"],
            "nome": f["nome"],
            "site": f["site"],
            "linguagem": f["linguagem"],
            "licenca": f["licenca"],
            "risco": f["risco"],
            "o_que_e": f["o_que_e"],
        }
        for f in FERRAMENTAS
    ]


# A ordem em que vale começar — não é a ordem da lista que o dono mandou, é a
# ordem em que o esforço paga. A primeira coluna é o que já está pronto.
ORDEM_PRATICA = (
    ("1. Já funciona hoje, sem instalar nada", (
        "Ler a cotação de uma ação e o dólar (skill `mercado.cotacao` / `mercado.cambio`)",
        "Ler a caixa do Gmail por IMAP e triar por importância (skill `conectores.triar`)",
        "Escrever e organizar a fila de posts como texto (nada de servidor)",
        "Importar as skills de day trade (são texto: skill `habilidades.importar`)",
    )),
    ("2. Roda neste PC, mas pesa", (
        "Riskfolio-Lib — otimizar carteira; só faz sentido com histórico maior que 3 meses",
        "Freqtrade — backtest em modo de teste; operar de verdade exige corretora e dinheiro",
    )),
    ("3. Não roda aqui — pede servidor, Docker ou GPU", (
        "Postiz, n8n, StockSharp, Howtrader, PeakCut, MoneyPrinterTurbo",
        "Nenhum é ruim: o seu PC é de 3,7 GB e desliga. Agendador e bot precisam estar no ar.",
    )),
)


def por_area(area: str = "") -> list[dict[str, Any]]:
    """As fichas filtradas por área (`trading`, `conteudo`, `automacao`, `ia`)."""
    alvo = (area or "").strip().lower()
    if not alvo:
        return listar()
    achadas = [f for f in FERRAMENTAS if f.get("area") == alvo]
    if not achadas:
        areas = sorted({f["area"] for f in FERRAMENTAS if f.get("area")})
        raise SistemaError(
            f"Não tenho nada em “{area}”. Tenho: " + ", ".join(areas) + "."
        )
    return [
        {
            "id": f["id"],
            "nome": f["nome"],
            "area": f["area"],
            "roda": f.get("roda", "?"),
            "peso": f.get("peso", ""),
            "risco": f["risco"],
            "o_que_e": f["o_que_e"],
            "comecar_por": f.get("comecar_por", ""),
        }
        for f in achadas
    ]


def plano_do_dinheiro() -> dict[str, Any]:
    """O veredito da lista inteira, na ordem em que vale começar.

    O que o dono pediu: *“quero o JARVIS fazendo isso por mim”*, com o objetivo
    de **ganhar dinheiro**. A resposta honesta não é uma lista de programas para
    instalar — é a ordem em que o esforço paga, começando pelo que já está
    pronto e não custa nada.
    """
    return {
        "ordem": [{"passo": titulo, "itens": list(itens)} for titulo, itens in ORDEM_PRATICA],
        "ja_pronto": {
            "trading": "skill `mercado.cotacao` — cotação da B3 e dólar, sem instalar nada",
            "conteudo": "escrever e organizar a fila de posts; publicar pelo navegador",
            "automacao": "IMAP de verdade para o Gmail (`conectores.triar`)",
        },
        "o_que_nao_entra_agora": (
            "Bot operando sozinho. Não é só limitação do PC: operar exige corretora "
            "com API, chave e dinheiro em risco — e a decisão de arriscar dinheiro "
            "não é de um programa. O JARVIS lê e informa; quem decide é você."
        ),
        "resumo": (
            "O que rende primeiro não é o programa mais famoso: é publicar com "
            "constância (conteúdo) e decidir com preço na mão (trading). "
            "Os programas pesados entram depois, e nenhum deles substitui a "
            "decisão de arriscar dinheiro."
        ),
    }


def avaliar(nome: str) -> dict[str, Any]:
    """A ficha inteira **desta** máquina — inclusive quando a resposta é “não”."""
    ferramenta = _achar(nome)
    aqui = _medir()
    resposta: dict[str, Any] = {
        "id": ferramenta["id"],
        "nome": ferramenta["nome"],
        "site": ferramenta["site"],
        "repo": ferramenta["repo"],
        "linguagem": ferramenta["linguagem"],
        "licenca": ferramenta["licenca"],
        "o_que_e": ferramenta["o_que_e"],
        "exige": list(ferramenta.get("exige") or ()),
        "risco": ferramenta["risco"],
    }
    # As fichas antigas (Mickey, ARTEX) têm campos que as novas não têm, e
    # vice-versa. Copiar o que existe evita `KeyError` e mantém as duas famílias
    # no mesmo formato de saída.
    for campo in ("o_que_faz", "como_instalar", "observacao", "area", "peso",
                  "comecar_por", "porque", "roda"):
        if campo in ferramenta:
            valor = ferramenta[campo]
            resposta[campo] = list(valor) if isinstance(valor, tuple) else valor
    if "via_jarvis" in ferramenta:
        resposta["por_que_instalar"] = ferramenta["via_jarvis"]
    resposta["esta_maquina"] = {
        "sistema": aqui["sistema"],
        "build": aqui["build"],
        "arquitetura": aqui["arquitetura"],
    }

    if ferramenta["id"] == "ollama":
        resposta["roda_aqui"] = bool(aqui.get("ollama"))
        if aqui.get("ollama"):
            resposta["veredito"] = "Executável Ollama encontrado; confira se o serviço local está ativo e aponte o JARVIS para o endpoint configurado."
            resposta["comecar_por"] = "Confira `ollama list`, espaço de disco e RAM antes de baixar um modelo."
        elif aqui["sistema"] == "Windows" and (aqui.get("build") or 0) < 19045:
            resposta["veredito"] = f"O executável não foi encontrado e este Windows é build {aqui.get('build')}; o instalador atual exige Windows 10 22H2/build 19045 ou mais novo."
            resposta["alternativas"] = list(ferramenta.get("alternativas") or ())
        else:
            resposta["veredito"] = "Ollama não está instalado neste host; ele pode ser instalado em um sistema suportado, medindo antes RAM, GPU e espaço para os modelos."
            resposta["alternativas"] = list(ferramenta.get("alternativas") or ())
        return resposta

    if "roda" in ferramenta:
        # Fichas da lista de 23/10: o veredito foi escrito **para esta máquina**,
        # medindo o que cada uma exige. Aqui só se acrescenta o que é medido agora.
        aqui_tem_ffmpeg = bool(shutil.which("ffmpeg"))
        roda = ferramenta["roda"]
        # Três vereditos, não dois. "difícil" é **roda, mas pesa** — dizer
        # "não roda" para o Freqtrade em modo de teste seria falso, e dizer
        # "roda" sem a ressalva faria o dono esperar um bot leve.
        resposta["roda_aqui"] = roda in ("sim", "difícil")
        resposta["esforco"] = {"sim": "leve", "difícil": "pesado", "não": "não roda aqui"}.get(roda, roda)
        resposta["veredito"] = ferramenta["porque"]
        if "ffmpeg" in " ".join(ferramenta.get("exige") or ()):
            resposta["ffmpeg_encontrado"] = aqui_tem_ffmpeg
            if not aqui_tem_ffmpeg:
                resposta["exige"].append(
                    "ffmpeg **não está instalado** neste PC — sem ele, nenhum vídeo é renderizado."
                )
        if ferramenta.get("roda") == "não":
            resposta["alternativas"] = list(ferramenta.get("alternativas") or (
                "Rodar num VPS Linux (gasto mensal) — é o que essas ferramentas assumem.",
                "Usar a versão sem servidor: publicar pelo navegador com o texto que o JARVIS escreve.",
            ))
        return resposta

    if ferramenta["id"] == "mickey":
        resposta["roda_aqui"] = True
        resposta["veredito"] = (
            "Roda neste PC. Mas ele serve para ligar **dois ou mais** computadores: "
            "com um só, não há o que atravessar."
        )
        resposta["instalacao_pelo_jarvis"] = bool(ferramenta["via_jarvis"])
        return resposta

    # ARTEX (as três variantes) exige Docker — é o que decide tudo no Windows do dono.
    roda, motivo = _roda_docker(aqui)
    resposta["roda_aqui"] = roda
    resposta["veredito"] = motivo if roda else f"Não roda aqui: {motivo}"
    resposta["alternativas"] = [] if roda else [
        "Rodar o ARTEX numa máquina Linux (ou VM) com Docker — é o ambiente previsto para ele.",
        "No seu Windows, o VirtualBox funciona: uma VM Ubuntu com Docker roda o compose inteiro.",
        "Atualizar o Windows para 21H2+ destrava o Docker Desktop, mas isso é decisão sua.",
    ]
    if aqui.get("ollama"):
        resposta["modelo_local"] = "Ollama encontrado: o ARTEX aceita modelo local, sem chave paga."
    return resposta


def em_texto(nome: str) -> str:
    dados = avaliar(nome)
    linhas = [f"{dados['nome']} — {dados['linguagem']} · {dados['licenca']}", ""]
    linhas.append(dados["o_que_e"])
    linhas.append("")
    linhas.append("O que faz:")
    linhas.extend(f"  {item}" for item in dados["o_que_faz"])
    linhas.append("")
    linhas.append("Exige:")
    linhas.extend(f"  - {item}" for item in dados["exige"])
    linhas.append("")
    linhas.append(f"Roda neste PC? {'SIM' if dados['roda_aqui'] else 'NÃO'}")
    linhas.append(f"  {dados['veredito']}")
    for alternativa in dados.get("alternativas", []):
        linhas.append(f"  -> {alternativa}")
    linhas.append("")
    linhas.append("Como instalar:")
    linhas.extend(f"  {comando}" for comando in dados["como_instalar"])
    linhas.append("")
    linhas.append(f"Atenção: {dados['observacao']}")
    return "\n".join(linhas)
