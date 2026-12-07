# 0.99.29 — o console entregou o culpado

**Primeiro: a atualização chegou.** O print mostra `v0.99.28` no topo da tela. A
entrega da 0.99.28 funcionou.

Depois você mandou o **console do scrcpy** — e ele entregou o culpado em seis
linhas:

```
INFO: Renderer: direct3d
INFO: D3D11VA not available: the renderer is not Direct3D 11
INFO: D3D11VA interop unavailable
INFO: Interop: software
INFO: Video decoding: software
ERROR: Frame update failed          ← repetia sem parar
```

## O que isso quer dizer, sem jargão

O scrcpy **estava rodando**. O celular **estava conectado**. A imagem **estava
chegando** — o scrcpy até diz que decodificou o quadro.

O que falhou foi o **desenho**: o jeito padrão que o scrcpy usa para pintar a
janela no Windows (Direct3D 9) não funciona neste PC. Ele recebe a imagem e não
consegue colocá-la na tela. Resultado: janela preta, com a versão certa.

**Não era o celular. Não era a versão. Não era o Android 16.** Era o PC.

## O meu erro

```python
subprocess.Popen(argumentos)      # abre e vai embora
return {"aberto": True, "resposta": "Abri o espelhamento..."}
```

Eu abria o scrcpy e **não lia o que ele dizia**. Nenhuma daquelas seis linhas
chegava até mim. Por isso, cinco versões seguidas, eu respondia "abri, a janela
deve aparecer" enquanto você olhava uma tela preta — e eu procurava o defeito no
aparelho, na versão, no cache, no build, em tudo menos em **ouvir**.

**Você era o único lendo a saída. Por isso você sabia mais do que eu.**

## O que eu mudei

O JARVIS agora:

1. **lê a saída** do scrcpy nos primeiros segundos;
2. se vê `Frame update failed`, **fecha** a janela que não desenha e **reabre
   sozinho** com outro renderizador (`opengl`);
3. se o OpenGL também falhar, tenta `software`;
4. diz na resposta **qual renderizador** usou, e mostra na tela;
5. se nada funcionar, o próximo passo que ele indica é **driver de vídeo do
   PC** — não mexer no celular.

## O que fazer

1. Rode **`atualizar.bat`** e dê **Ctrl+F5**.
2. Confirme **`v0.99.29`** no topo.
3. Clique em **Espelhar**.
4. A janela deve abrir **com imagem**. Embaixo, na página, vai aparecer:
   *"Renderizador do PC: **opengl** — o padrão do Windows (Direct3D 9) abria a
   janela sem imagem neste PC."*

Se **ainda** vier preta, agora eu tenho o que me falta: a resposta vai trazer a
saída do scrcpy. Me mande esse texto e o problema passa a ser o driver da placa
de vídeo — e aí eu te digo exatamente o que fazer, sem chutar.

---

**0.99.29** · 4714 testes passando · 273 no front · interface recompilada com `build:embutido`
