# 0.99.30 — a janela funcionou. Eu a fechei.

Sua frase de nove palavras entregou tudo:

> **abriu imagens no segundo que gerei mas se fechou**

## A boa notícia primeiro

**A 0.99.29 funcionou.** O `opengl` desenhou a imagem. O PC está bem. A imagem
apareceu de verdade.

## O que fechou a janela fui eu

O que você viu fechar no terceiro segundo não foi o scrcpy: **era o meu código.**

Eu tinha esta linha na lista de "renderizador com problema":

```
D3D11VA not available: the renderer is not Direct3D 11
```

Só que essa linha **não é erro**. Ela quer dizer apenas: "não vou usar a placa de
vídeo para decodificar, vou usar o processador". É um aviso de rotina — o scrcpy
imprime isso **também com `opengl`**, que estava mostrando a sua imagem
perfeitamente.

Eu li esse aviso como falha. Contei 3 segundos, matei a janela que estava
funcionando e te respondi:

> *"não resolveu. Atualize o driver de vídeo do PC"*

**A sua máquina nunca teve defeito. Eu te mandei atualizar um driver por causa de
um erro meu.**

## O que mudou

| | antes | agora |
|---|---|---|
| `D3D11VA not available` | contava como falha | **é aviso**, ignorado |
| um solavanco no vídeo | matava a janela | só conta o erro **repetido** (2×) |
| próxima vez que você clicar | repete tudo de novo | **abre direto** com o `opengl` |
| quando nada funciona | "atualize o driver do PC" | mostra o que o scrcpy disse |

O ponto 3 importa para você: **o JARVIS agora lembra** que neste PC o `opengl` é
o que desenha. Na próxima vez ele não abre a janela preta, não espera, não fecha
nada — já sai com o certo.

## O que fazer

1. `atualizar.bat` + **Ctrl+F5**
2. Confirme **`v0.99.30`** no topo
3. **Espelhar**

A janela deve abrir **com imagem e ficar aberta**. Embaixo deve aparecer:
*"Renderizador do PC: **opengl** — ... Já ficou guardado: as próximas abrem direto
assim."*

## O que eu errei três versões seguidas

| versão | erro |
|---|---|
| até 0.99.28 | eu não lia o que o scrcpy dizia |
| 0.99.29 | eu li — e li **demais**: tratei aviso como falha e matei a janela boa |
| 0.99.30 | leio o que é falha de verdade, e deixo viva a janela que desenha |

O erro tem sempre a mesma forma: **agir sobre o programa em vez de olhar o que
ele mostra**. Abrir não é resultado. Desenhar é. Aviso não é erro.

Desta vez o teste automatizado reproduz a sua frase: a segunda janela é montada
com as linhas exatas do seu console e o teste falha se ela for fechada.

---

**0.99.30** · 215 testes no celular · 273 no front · interface recompilada
