# JARVIS 0.99.8 — o erro era meu, e agora ele te procura

## Por que o Conectar falhou de novo

Você perguntou *"vc o atualizou? pq ainda deu os mesmos problemas"* — e fez a
pergunta certa. **Sim, eu atualizei. E o erro era meu.**

A linha estava assim:

```js
executeSkill('celular.sem-fio', { acao: 'conectar', endereco: serial, confirmado: true })
```

O `confirmado: true` ia **dentro dos parâmetros**. Mas o servidor lê isso de
**fora**, num terceiro argumento separado. Então ele recebia `false` sempre e
recusava com *"Confirme a gravação"* — exatamente o que você viu, duas versões
seguidas.

**Por que eu não peguei:** testei o servidor, que estava certo. Não testei a
chamada que a tela faz. É o mesmo erro de sempre — conferir a peça em vez do
caminho inteiro.

**Provado agora:** com o payload antigo, o servidor responde
`CONFIRMATION_REQUIRED`. Com o novo, passa e chega ao `adb`. Mesma tela, mesma
skill, terceiro argumento.

## O que você pediu: os dois

### 1. Ele te procura sozinho

Até agora, o "aviso" rodava num relógio **dentro do navegador**: aba fechada,
nada acontece. Isso não é um assistente — é uma tela com timer.

Agora o relógio vive no **servidor**, de minuto em minuto:

- **Bom dia** entre 7h e 11h, uma vez por dia. Ligou o PC ao meio-dia? Não
  recebe o resumo da manhã como se fosse cedo.
- **Cutucada no prazo**: o compromisso que está chegando e o que já passou.
- **Não repete** — nem quando a API reinicia. O que já foi avisado fica no disco.
- **Espera por você**: se você abrir a tela só à noite, o aviso da manhã está
  lá, esperando.

### 2. A tela de panorama

Menu → **Panorama**. Mostra:

- **Ele procurou você** — os avisos que ele tomou sozinho, com o botão "Marcar
  como visto"
- **Hoje** — quantas coisas atrasadas, quantas chegando, quantas hoje
- **Atrasado** e **Chegando** — as listas, com data e hora

Atualiza sozinha a cada dois minutos.

## Sobre a segunda IA

Você perguntou antes se precisa de Groq ou Gemini. **Não precisa** — já tem
oito, com troca automática quando um falha. O que faltava não era raciocínio:
era **agir sozinho**. É isso que a 0.99.8 começa a resolver.

## O que ainda falta

O aviso hoje fica **na tela**. Para ele te alcançar no celular, o pareamento
precisa fechar — e é o próximo passo depois que você confirmar que o Conectar
está funcionando.

4609 testes passando.
