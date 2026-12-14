"""O professor: trilha por objetivo, missão em vez de aula.

Pedido do dono (0.96.0): *"dá a ele a skill de professor, porque no futuro quero
aprender a programar"* e, sobre o formato, *"o diferencial é ele ensinar e eu
fazer, como um jogo interativo, para mais fácil o aprendizado"*.

O `estudo.py` já tinha o motor de repetição espaçada (SM-2, boletim, cartões).
O que faltava não era outro motor: era **o que estudar e em que ordem**. Este
módulo não duplica o `estudo` — ele aponta para lá quando o cartão precisa voltar.

Três ideias, e cada uma tem um porquê:

1. **Trilha** é uma sequência com ordem explícita. Variável antes de função,
   `git init` antes de `git branch`, `nmap` antes de exploit. Lista solta de
   assuntos é o que faz o iniciante desistir na terceira semana.
2. **Missão** é a unidade de estudo: pergunta, resposta, e — se errar — **o que
   revisar**. Erro não é nota baixa, é o próximo cartão.
3. **XP** existe para dar ritmo, mas errar não tira XP de ninguém: jogo que pune
   o erro ensina a não tentar.

O que este módulo não faz: não executa código do aluno, não corrige projeto
inteiro (isso é `revisao`), não inventa aula com modelo. O conteúdo é escrito à
mão, curto, e o que não estiver aqui ele diz que não tem.
"""
from __future__ import annotations

from typing import Any

VERSAO = "0.96.0"


class ProfessorError(ValueError):
    """Trilha ou missão que não existe — com a lista do que existe."""


# ---------------------------------------------------------------------------
# As trilhas — ordem explícita, porque a ordem é o conteúdo
# ---------------------------------------------------------------------------

_TRILHAS: dict[str, dict[str, Any]] = {
    "programacao": {
        "nome": "Programação do zero ao projeto",
        "por_que": (
            "Você pediu para aprender a programar. A ordem abaixo evita o erro clássico "
            "de começar por framework: quem aprende a base lê qualquer framework depois."
        ),
        "passos": [
            {"ordem": 1, "tema": "Lógica e variáveis", "por_que": "Sem isso, tudo depois é decoreba."},
            {"ordem": 2, "tema": "Condições e repetição", "por_que": "É aqui que o programa começa a decidir."},
            {"ordem": 3, "tema": "Funções", "por_que": "Nomear um bloco é o primeiro ato de arquitetura."},
            {"ordem": 4, "tema": "Listas e dicionários", "por_que": "Quase todo dado real é lista de coisas."},
            {"ordem": 5, "tema": "Arquivos e erros", "por_que": "Programa que lê arquivo precisa saber falhar."},
            {"ordem": 6, "tema": "Git e GitHub", "por_que": "Sem versionar, você não consegue voltar — e vai precisar."},
            {"ordem": 7, "tema": "HTML, CSS e JavaScript", "por_que": "O que roda no navegador; é onde o VS Code e o DevTools fazem sentido."},
            {"ordem": 8, "tema": "Consumo de API", "por_que": "Ler JSON de fora é o que separa exercício de programa útil."},
            {"ordem": 9, "tema": "Projeto próprio", "por_que": "Nada fixa como algo que você quer que exista."},
        ],
        "recursos": [
            {"nome": "freeCodeCamp", "url": "https://www.freecodecamp.org", "para": "trilha guiada com exercício corrigido"},
            {"nome": "Frontend Mentor", "url": "https://www.frontendmentor.io", "para": "desafio de layout com design pronto"},
            {"nome": "public-apis", "url": "https://github.com/public-apis/public-apis", "para": "de onde tirar dado real para o projeto"},
        ],
    },
    "seguranca": {
        "nome": "Segurança da Informação — técnico e tecnólogo",
        "por_que": (
            "A base do tecnólogo em Segurança da Informação, na ordem em que a faculdade "
            "cobra — e com laboratório desde o começo, porque segurança sem prática é decoreba "
            "de sigla."
        ),
        "passos": [
            {"ordem": 1, "tema": "Redes (TCP/IP, portas, DNS)", "por_que": "Todo ataque e toda defesa passam por aqui."},
            {"ordem": 2, "tema": "Sistemas operacionais e Linux", "por_que": "Kali é Linux; sem ele o laboratório não abre."},
            {"ordem": 3, "tema": "Fundamentos de segurança (CIA, risco, ameaça)", "por_que": "É o vocabulário que a prova e a entrevista usam."},
            {"ordem": 4, "tema": "Reconhecimento com nmap", "por_que": "Primeiro contato real: descobrir sem invadir."},
            {"ordem": 5, "tema": "Vulnerabilidades web (SQLi, XSS, IDOR)", "por_que": "É onde o mercado mais contrata e onde o laboratório rende."},
            {"ordem": 6, "tema": "Criptografia aplicada", "por_que": "Hash, TLS e assinatura — sem matemática além do necessário."},
            {"ordem": 7, "tema": "Resposta a incidentes e forense", "por_que": "Metade do tecnólogo é depois que algo deu errado."},
            {"ordem": 8, "tema": "Ética, LGPD e escopo", "por_que": "Sem escopo escrito, teste em alvo de terceiro é crime, não aula."},
        ],
        "laboratorio": "laboratorio.avaliar() decide entre VM e laboratório web antes de qualquer download.",
        "recursos": [
            {"nome": "TryHackMe", "url": "https://tryhackme.com", "para": "máquina de treino já pronta, no navegador"},
            {"nome": "Metasploitable 2", "url": "https://docs.rapid7.com/metasploit/metasploitable-2/", "para": "o alvo local do laboratório"},
            {"nome": "Kali Linux", "url": "https://www.kali.org/get-kali/#kali-virtual-machines", "para": "a máquina de ataque"},
        ],
    },
    "concurso": {
        "nome": "Concursos: PC, CBM e Guarda Municipal",
        "por_que": (
            "Os três que você citou têm edital parecido no núcleo (português, matemática, "
            "informática, direito constitucional) e diferem na parte específica. Estudar o "
            "núcleo uma vez e ramificar depois economiza meses."
        ),
        "concursos": [
            {
                "sigla": "PC",
                "nome": "Polícia Civil",
                "especifico": "Direito penal e processual penal, investigação, legislação estadual",
            },
            {
                "sigla": "CBM",
                "nome": "Corpo de Bombeiros Militar",
                "especifico": "Legislação militar, prevenção e combate a incêndio, atendimento pré-hospitalar",
            },
            {
                "sigla": "Guarda Municipal",
                "nome": "Guarda Municipal",
                "especifico": "Estatuto do Desarmamento, legislação municipal, segurança pública",
            },
        ],
        "passos": [
            {"ordem": 1, "tema": "Português (interpretação e gramática)", "por_que": "É o que mais elimina e o que menos gente treina."},
            {"ordem": 2, "tema": "Matemática e raciocínio lógico", "por_que": "Peso alto nos três editais."},
            {"ordem": 3, "tema": "Informática", "por_que": "O que você já está estudando aqui serve."},
            {"ordem": 4, "tema": "Direito constitucional", "por_que": "Base comum aos três."},
            {"ordem": 5, "tema": "Legislação específica do alvo", "por_que": "Só depois do núcleo — é a parte que muda por concurso."},
        ],
    },
    "certificacao": {
        "nome": "Certificações: Cisco, IBM e AWS",
        "por_que": (
            "Os três cursos que você citou têm valor de currículo e conteúdo de base. "
            "A trilha abaixo usa o conteúdo deles dentro da ordem de segurança, em vez de "
            "tratá-los como fim em si."
        ),
        "passos": [
            {"ordem": 1, "tema": "Cisco — Introdução à Cibersegurança", "por_que": "Dá o vocabulário antes de tocar em ferramenta."},
            {"ordem": 2, "tema": "IBM — Fundamentos de Cloud Computing", "por_que": "Explica onde o servidor mora; hoje quase tudo é nuvem."},
            {"ordem": 3, "tema": "AWS — Agente de IA / fundamentos", "por_que": "Por último de propósito: sem rede e sem cloud antes, vira decoreba de sigla."},
        ],
        "recursos": [
            {"nome": "Cisco Networking Academy", "url": "https://www.netacad.com", "para": "Introdução à Cibersegurança"},
            {"nome": "IBM SkillsBuild", "url": "https://skillsbuild.org", "para": "Fundamentos de Cloud Computing"},
            {"nome": "AWS Skill Builder", "url": "https://skillbuilder.aws", "para": "fundamentos e trilha de IA"},
        ],
    },
}

# Missões — o "jogo". Curto de propósito: uma pergunta por vez, retorno imediato.
_MISSOES: dict[str, list[dict[str, Any]]] = {
    "programacao": [
        {
            "id": 1, "xp": 10,
            "pergunta": "Qual é o resultado de `x = 5; x = x + 3`?",
            "resposta": "8",
            "se_errar": "Releia 'variável é um nome que guarda um valor'. A segunda linha não soma ao "
                        "nome, soma ao valor que estava lá.",
        },
        {
            "id": 2, "xp": 10,
            "pergunta": "Quantas vezes o corpo de `for i in range(3)` roda?",
            "resposta": "3",
            "se_errar": "`range(3)` conta 0, 1, 2 — começa no zero e para antes do três. Conte os números.",
        },
        {
            "id": 3, "xp": 15,
            "pergunta": "Para que serve `git status` antes de `git commit`?",
            "resposta": "mostra o que mudou",
            "se_errar": "Commit sem status é salvar sem olhar o que está salvando. `status` mostra o que "
                        "mudou e o que ainda não foi marcado para entrar no commit.",
        },
    ],
    "seguranca": [
        {
            "id": 1, "xp": 10,
            "pergunta": "O que a sigla CIA significa em segurança da informação?",
            "resposta": "confidencialidade, integridade e disponibilidade",
            "se_errar": "Não é a agência. É confidencialidade (quem pode ver), integridade (o dado não muda "
                        "sem permissão) e disponibilidade (o serviço responde).",
        },
        {
            "id": 2, "xp": 15,
            "pergunta": "`nmap -sV` faz o quê além de achar a porta aberta?",
            "resposta": "identifica o serviço e a versão",
            "se_errar": "`nmap` sozinho diz que a porta 22 está aberta; `-sV` diz que é OpenSSH 8.2. "
                        "Versão é o que permite procurar vulnerabilidade conhecida.",
        },
        {
            "id": 3, "xp": 20,
            "pergunta": "Por que o alvo do laboratório fica em rede interna sem NAT?",
            "resposta": "para o ataque não sair da máquina",
            "se_errar": "Com NAT, o alvo alcança a internet e a sua rede. Em rede interna isolada, o "
                        "tráfego fica entre as duas VMs e nada mais.",
        },
    ],
    "concurso": [
        {
            "id": 1, "xp": 10,
            "pergunta": "Qual é a base comum aos editais de PC, CBM e Guarda Municipal?",
            "resposta": "português, matemática, informática e direito constitucional",
            "se_errar": "Os três cobram o mesmo núcleo e diferem na legislação específica. Estudar o "
                        "núcleo uma vez vale para os três.",
        },
    ],
    "certificacao": [
        {
            "id": 1, "xp": 10,
            "pergunta": "Qual das três dá o vocabulário antes de tocar em ferramenta: Cisco, IBM ou AWS?",
            "resposta": "cisco",
            "se_errar": "Cisco (Introdução à Cibersegurança) é a porta de entrada; IBM entra com cloud e "
                        "AWS vem depois, com os fundamentos de nuvem já vistos.",
        },
    ],
}


def trilhas() -> list[dict[str, Any]]:
    """As trilhas que existem, com nome — sem inventar as que não existem."""
    return [
        {"id": chave, "nome": dados["nome"], "passos": len(dados["passos"])}
        for chave, dados in _TRILHAS.items()
    ]


def trilha(nome: str) -> dict[str, Any]:
    chave = (nome or "").strip().lower()
    if chave not in _TRILHAS:
        existentes = ", ".join(sorted(_TRILHAS))
        raise ProfessorError(f"Não tenho trilha “{nome}”. Tenho: {existentes}.")
    return {"id": chave, **_TRILHAS[chave], "missoes": len(_MISSOES.get(chave, []))}


def missao(trilha_nome: str, numero: int) -> dict[str, Any]:
    chave = (trilha_nome or "").strip().lower()
    if chave not in _MISSOES:
        raise ProfessorError(f"A trilha “{trilha_nome}” não tem missões ainda.")
    for item in _MISSOES[chave]:
        if item["id"] == numero:
            return {"trilha": chave, **item}
    raise ProfessorError(f"A missão {numero} não existe em “{chave}”.")


def corrigir(trilha_nome: str, numero: int, resposta: str, *, acertou: bool) -> dict[str, Any]:
    """Retorno imediato. Errar não tira XP — dá o que estudar."""
    item = missao(trilha_nome, numero)
    if acertou:
        return {
            "acertou": True,
            "xp_ganho": item["xp"],
            "nivel": _nivel(item["xp"]),
            "resposta_certa": item["resposta"],
        }
    return {
        "acertou": False,
        "xp_ganho": 0,
        "nivel": 0,
        "resposta_certa": item["resposta"],
        "estudar": item["se_errar"],
    }


def _nivel(xp: int) -> int:
    """Nível é só ritmo — não vale nada fora daqui."""
    return 1 + xp // 50


def progresso(trilha_nome: str, *, feitas: list[int], erradas: list[int]) -> dict[str, Any]:
    """Números, não elogio. É o que o dono usa para decidir o que revisar."""
    total = len(missao_lista(trilha_nome))
    feitas_unicas = sorted(set(feitas))
    erradas_unicas = sorted(set(erradas) & set(feitas_unicas))
    acertos = len(feitas_unicas) - len(erradas_unicas)
    return {
        "trilha": trilha_nome,
        "total": total,
        "feitas": len(feitas_unicas),
        "acertos": acertos,
        "erradas": erradas_unicas,
        "aproveitamento": round(acertos / len(feitas_unicas), 2) if feitas_unicas else 0.0,
    }


def missao_lista(trilha_nome: str) -> list[dict[str, Any]]:
    chave = (trilha_nome or "").strip().lower()
    return list(_MISSOES.get(chave, []))
