# 0.103.0 — o espelho que volta sozinho, "Jarvis" por voz e o celular fora de casa

Sua frase:

> **tava rodando tudo muito bem mas do nd a taxa de quadros caiu e ficou todo
> embaralhado, mas os proximos passos vai ser eu conseguir chamar o jarvis como
> se fosse um gloogle assistente e conseguir manter a conecçao mesmo sem estar
> na mesma rede**

## 1. O espelho embaralhado

**O que eu achei:** o JARVIS abria o espelho, olhava o console do scrcpy por 3
segundos e ia embora. Se a conexão caísse depois disso, ele não sabia: a janela
ficava aberta com a imagem quebrada e nada acontecia.

**O que mudou:** o JARVIS agora vigia o espelho enquanto ele estiver aberto.

| O que acontece | O que o JARVIS faz |
|---|---|
| A conexão cai | espera 5 s, tenta reconectar e reabre o espelho com as mesmas opções, por até 2 minutos |
| A imagem quebra (três ou mais avisos de erro no console) | fecha a janela ruim e abre de novo mais leve (720p, 20 quadros por segundo); no máximo 2 vezes; na terceira ele para e pede um print |
| Você fecha a janela | não reabre |
| Você clica em Espelhar de novo | o vigia antigo sai do caminho |

Um aviso de erro sozinho não derruba nada: um tropeço do Wi-Fi é um aviso;
"todo embaralhado" é uma fila deles.

**Na tela:** em **Máquina → Opções**, com o espelho aberto, aparece a saúde
dele — por exemplo "28 quadros por segundo (mínimo 9) · 10 quadros pulados ·
perfil leve". Se a taxa cair, é essa linha que mostra.

**O que eu não sei:** não vou dizer que achei a causa do embaralhado no seu
aparelho, porque não tenho como ver daqui. O que eu sei é o que o scrcpy faz:
ele não descarta quadro atrasado, e quando a imagem quebra ele escreve no
console. A causa no seu caso — perda de pacote no Wi-Fi ou o decodificador por
software — só o seu aparelho mostra.

**Se acontecer de novo:** me mande o print dessa linha de saúde. Com ela eu vejo
se o JARVIS reabriu, em qual perfil e quantos quadros foram pulados.

## 2. Chamar o JARVIS como um assistente

**Onde fica:** no chat, o botão do **ouvido**, ao lado do microfone. Clique uma
vez: a escuta fica ligada e aparece "Diga “Jarvis” para chamar".

- Diga **"Jarvis, que horas são?"** — ele responde em voz alta.
- Ou diga só **"Jarvis"** — ele faz um bip e fica 12 segundos esperando o
  pedido.
- Enquanto ele fala a resposta, ele não se escuta — senão a própria voz
  chamaria de novo.
- Para desligar, clique no ouvido de novo.

**O que precisa:** a aba do JARVIS aberta no **Chrome ou Edge**, com internet
(o reconhecimento de voz é do próprio navegador). No celular, só funciona pelo
endereço `http://localhost:8000` do túnel, em Máquina → "Abrir no celular (com
voz)" — como o microfone já funcionava.

**O que não foi testado:** não tenho microfone aqui. Testei a palavra em 28
casos (achar "Jarvis" no começo, no meio, com acento, com vírgula; não
confundir com "jardim" nem "jarra"; aceitar "Jarvez" e "Charvis") e a divisão
da fala em 9. **A escuta e o bip só funcionam no seu PC.** Se o botão não
responder, me diga o que aparece na tela.

## 3. O celular fora da mesma rede

**A verdade primeiro:** fora do mesmo Wi-Fi, quem faz o celular e o PC se
enxergarem é um **túnel**. O mais simples é o **Tailscale**: instalado no PC e
no celular, na mesma conta. O JARVIS não instala porque precisa da sua conta e
de permissão de administrador.

**O que o JARVIS faz:** peça "celular fora da rede" e ele responde:

- se o túnel está instalado e conectado no PC;
- quais aparelhos estão na rede do túnel, e se o celular está online;
- só os passos que faltam.

Quando o túnel estiver de pé, ele pede **uma coisa só**: a porta da Depuração
sem fio, que aparece no celular em Ajustes → Opções do desenvolvedor →
Depuração sem fio. O IP ele já tem. Aí você diz "conecta no celular fora da
rede na porta NNNNN" e ele roda o `adb` por dentro do túnel — e só diz
"conectado" se o aparelho aparecer como `device`.

**O que não foi testado:** o `adb` por túnel com o celular em 4G não foi rodado
no seu aparelho. O código foi testado com dublês (43 testes, incluindo se o seu pedido chega na skill certa). Se o `adb`
recusar, a resposta traz a dica, e eu preciso do print.

## Testes

| Arquivo | Quantos | O que prova |
|---|---|---|
| `test_celular_espelho.py` | 26 | a queda, o fechamento pelo dono, a imagem ruim, o prazo, a desistência, o estado na tela |
| `test_fora_da_rede.py` | 43 | o túnel instalado ou não, os passos, a porta, a conexão que só confirma com `device` |
| tela (web) | 320 | a palavra de ativação, a fala em pedaços, a saúde do espelho |

Skills: 380.
