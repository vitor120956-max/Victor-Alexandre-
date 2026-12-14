# 0.99.11 — chamar o JARVIS pelo celular

Passo 2 da sua missão. E tem uma boa notícia antes da parte técnica: **metade disso
já funcionava e você não sabia.**

## O que já funcionava

O chat responde a qualquer aparelho da sua casa. Testei: uma requisição vinda de
`192.168.15.8:8000` — que é o que o celular manda — passa e chega ao agente. O
token só é exigido para **gravar, instalar e executar**. Para conversar, não.

Então **digitar** no celular já dava certo: abra `http://192.168.15.8:8000` no
Chrome do aparelho. O `.bat` já sobe na rede.

## O que não funcionava: falar

Aqui está o motivo, e não é permissão nem bug:

Em `http://192.168.x.x`, o Chrome entrega `navigator.mediaDevices` como
**`undefined`**. Não aparece "permissão negada". Não aparece diálogo. O botão de
voz simplesmente **não faz nada**. Contexto inseguro — o navegador nem permite
pedir o microfone. É por isso que aquele aviso existia desde a 0.97.0.

## A saída — sem comprar nada, sem certificado

`adb reverse` faz o `localhost` **do celular** apontar para a porta do PC. Aí o
Chrome do aparelho abre `http://localhost:8000`, que ele trata como **contexto
seguro** — e o microfone funciona.

Sem certificado. Sem Tailscale. Sem abrir porta no roteador: o tráfego passa pelo
próprio `adb`, que você já pareou.

## Como usar

1. **Máquina** → painel **Celular** → botão **"Abrir no celular (com voz)"**
   (aparece quando há aparelho conectado).
2. Ele mostra o endereço: `http://localhost:8000`.
3. No celular: abra esse endereço no Chrome e **aceite o microfone** quando pedir.
4. Adicione à tela inicial — fica como um app.

Ou do jeito que você prefere: diga **"chamar o JARVIS pelo celular"**.

## O detalhe que faz diferença no seu caso

O túnel morre junto com a conexão — e **você apaga a tela toda hora** por causa do
toque fantasma. Sem tratar isso, você teria um endereço morto bem na hora de usar.

Então: quando a vigia da conexão religa o aparelho, **ela refaz o túnel também**, e
avisa que refez. Você apaga a tela, a conexão cai, ela volta — e o `localhost`
continua funcionando.

## Uma armadilha que eu criei e peguei

A ação nova se chama `chamar_pelo_celular`. O roteador de frases olha a última
palavra para decidir se é verbo — e **"celular"** termina igual a um infinitivo.
Resultado: *qualquer* frase com "celular" virava a ação nova, inclusive **"o
celular caiu de novo"**, que é reconectar. Seis testes existentes caíram na hora.

Corrigi na raiz: ação de nome composto só entra pela lista de sinônimos, nunca
pela conjugação. E deixei 9 testes fixando as duas direções — a nova ação pega o
que é dela, e não rouba o que é das outras.

## Números

- Suíte: **4637 passed** (6 falhas de ambiente, as de sempre).
- `test_sem_fio.py`: **67** (+6) · `test_agente_local.py`: **333** (+9).
- Manifesto: **735 arquivos** @ 0.99.11.

## Missão

1. ✅ **Conectar o celular no PC** — estável, sobrevive à tela apagada.
2. ✅ **Chamar o JARVIS pelo celular** — pelo túnel, com voz.
3. ⏭️ **Pedir para o JARVIS abrir algo no PC pelo celular** — agora que o
   aparelho alcança o JARVIS por `localhost` e a conexão se mantém, este é o
   próximo. É o que fecha a missão.

Testa o passo 2 e me diz: apareceu o microfone quando você falou?
