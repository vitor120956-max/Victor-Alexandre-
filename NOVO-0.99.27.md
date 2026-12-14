# 0.99.27 — três imagens, três defeitos meus

Você não escreveu nada. Mandou três imagens. Elas bastaram.

## O que eu vi

1. O aviso **"Abri o espelhamento — `...h265... --keep-active`"**;
2. a página **Máquina sem nenhuma linha com o número do scrcpy**;
3. a janela **SM-A346M preta**, outra vez.

Reproduzi as três aqui, no código. **Nenhuma era o celular.**

## Defeito 1 — o cache que guardava a falha

Eu medir a versão **uma vez e guardar** estava certo. Guardar **inclusive quando
a medição falhou** foi o erro.

A primeira medição acontece quando o antivírus está escaneando o `scrcpy.exe`
recém-baixado — e ela estoura. Eu gravava "não tem versão" no arquivo. E como a
data do arquivo nunca mais muda, **ficava assim para sempre**: a tela sem número
e o espelhamento recusado.

**Agora:** falha não se guarda. Tenta de novo no próximo pedido.

## Defeito 2 — a recusa que dependia de duas coisas

Para recusar o scrcpy velho eu exigia **duas** medições: a versão do scrcpy e o
Android do aparelho. A segunda é um comando no celular — o mais frágil dos dois.
Quando ele falha, eu concluía "não é Android 16" e **abria a janela preta assim
mesmo**.

É exatamente o que o seu aviso mostra: 3.3.1 na mão, janela preta aberta.

**Agora:** uma versão abaixo da 3.3.4 recusa sozinha. O Android só muda o texto.
E o que já foi lido do seu aparelho fica lembrado — um comando que falhe depois
não apaga o que já se sabia.

> A suíte me corrigiu aqui: a primeira versão da minha correção era larga demais
> e quebrou 14 testes de aparelho antigo. Recusar num Android 13 seria inventar
> defeito. O critério voltou a ser estreito.

## Defeito 3 — a versão que você nunca via

Isto é o mais sério dos três, porque é o que fez você achar que nada funcionava.

A versão existe no rodapé da barra lateral. Na sua tela (1024 px), esse rodapé
fica **atrás da barra de tarefas do Windows**. O aviso do topo? Estava
`display: none` abaixo de 1240 px.

**O único lugar que diria "a tela que você vê é a 0.99.24, o servidor é a
0.99.27" estava escondido justamente no seu monitor.**

Agora o topo mostra:

- `v0.99.27` — tudo certo;
- **`v0.99.27 · TELA v0.99.24 (velha)`**, em âmbar — a atualização não chegou, rode `atualizar.bat`.

## O que fazer

1. Rode `atualizar.bat` **e recarregue a página**.
2. Olhe o topo: tem de aparecer **v0.99.27**, sem o aviso âmbar.
3. Abra **Máquina**. A linha do scrcpy agora aparece **sempre**:
   - `scrcpy 3.3.1 — antigo para o Android 16` → clique em **atualizar o scrcpy**;
   - `scrcpy instalado — ainda não medi a versão` → idem;
   - `scrcpy 5.0.1 — versão que suporta o Android 16` → pode espelhar.
4. Se ainda vier janela preta **com a versão atualizada na tela**, me diga o
   número que aparece no topo. Aí é informação nova, e eu não chuto.

## O que eu preciso reconhecer

Quatro versões seguidas, quatro defeitos meus, todos da mesma família: **eu
trato o resultado da minha otimização como se fosse a verdade.**

O cache não é a verdade — o disco é. A recusa não é a verdade — o aparelho é.
E a tela que você vê não é a que eu commitei.

Por isso a versão agora fica no topo, à vista. Enquanto eu não puder ver o que
você está vendo, cada correção minha é uma aposta.

---

**0.99.27** · 4709 testes passando · 271 no front
