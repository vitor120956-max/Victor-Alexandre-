# 0.99.10 — a conexão caiu, ele levanta sozinho

Conectou. Os seus prints mostram **CONECTADO** duas vezes — `192.168.15.22:37753`
e o nome do aparelho pelo mDNS — e o celular exibindo *"pc@DESKTOP-CKOQTOI ·
Conectados no momento"*. O passo 1 da missão está fechado.

Aí vieram duas queixas. Elas não são a mesma coisa, e é importante não misturar.

## 1. A conexão cai quando você apaga a tela

**Isso não é defeito do JARVIS.** É o Android: o serviço que atende a depuração
sem fio é encerrado quando a tela apaga, por economia de bateria. O programa já
avisava isso desde antes — nunca prometeu "conexão permanente", porque seria
mentira.

**O que era defeito:** reconectar dependia de você pedir. Você só descobria que
caiu no momento em que precisava espelhar — o pior momento possível.

**Agora:** o servidor olha a cada 30 segundos. Se a conexão caiu, ele religa
sozinho e a tela diz *"A conexão tinha caído e eu reliiguei sozinho — não
precisou pedir"*. Se não conseguir, diz o que fazer: **acenda a tela**.

Duas decisões deliberadas:
- **Está conectado? Não mexe.** Reiniciar conexão que funciona é criar problema.
- **Nunca conectou? Fica quieto.** Quem nunca pareou não pode ver "a conexão
  caiu" do nada. Alarme falso é pior que silêncio.

## 2. O toque fantasma

**Não é o JARVIS.** Fui verificar antes de acreditar: não existe `input tap`,
`input swipe` nem injeção de toque em nenhum módulo do servidor. E deixei um
teste que quebra se alguém adicionar isso no futuro — tocar na tela de alguém
sem pedir é outra categoria de coisa.

O que importa para você, e não é sobre o programa:

Se o fantasma só aparece quando você apaga e acende a tela, o mais provável é o
**toque por toque do A34**, e a ordem de teste é barata:

1. **Carregador.** Se piora carregando, troque o cabo/carregador — é a causa mais
   comum e a mais fácil de descartar.
2. **Película e capinha.** Bolha presa ou borda levantada cria pressão constante
   na tela. Tire a película e teste.
3. **Tela limpa e seca.** Gordura e umidade contam como dedo.
4. **Modo seguro** (segure *Desligar* → toque e segure *Desligar* → Modo seguro).
   Se parar no modo seguro, é app instalado.
5. **Samsung Members → Suporte → Diagnóstico → Tela de toque.** Ele testa o
   painel e te diz se é hardware.

Se persistir depois disso, é o digitalizador (a camada que sente o toque) — aí é
assistência, não configuração.

**Enquanto isso:** a reconexão automática existe justamente para o celular
problemático não interromper o trabalho. Você apaga a tela para parar o fantasma,
ele religa a conexão sozinho.

## Um erro meu, corrigido

O bump de versão da 0.99.9 converteu os três `.bat` de CRLF (Windows) para LF
(Unix) — e três testes que exigem formato Windows caíram. Peguei na suíte,
restaurei em binário e mudei o método: agora o bump troca só os bytes da versão.
Fica registrado porque é o tipo de erro que passaria despercebido até você rodar
o `.bat` no Windows e ele falhar por motivo que ninguém liga ao programa.

## Números

- Suíte: **4622 passed** (6 falhas de ambiente, as de sempre).
- `test_sem_fio.py`: **61** testes (6 novos).
- Manifesto: **734 arquivos** @ 0.99.10.

## Missão de três passos

1. ✅ **Conectar o celular no PC** — feito, e agora sobrevive à tela apagada.
2. ⏭️ **Chamar o JARVIS pelo celular.**
3. ⏭️ **Pedir para o JARVIS abrir algo no PC pelo celular.**

Quer que eu siga para o passo 2?
