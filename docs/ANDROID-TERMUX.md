# JARVIS no celular com Termux

## O que esta configuração faz

O APK Android do JARVIS é um **cliente**: ele mostra a interface servida pelo backend Python do repositório (`server/`, iniciado por `iniciar.py`). O APK não contém uma cópia desse backend. Termux também não está embutido no APK; é um ambiente separado que pode executar o backend no mesmo telefone.

Com o backend rodando no próprio aparelho, o JARVIS Android conecta em `http://127.0.0.1:8000`. Esse endereço é o loopback do telefone — não é o endereço do PC. A tela **Servidor → Neste celular** configura essa URL. Em uma instalação nova, ela também é o padrão, para não depender de um endereço de PC perdido ao desinstalar o app.

## Estado e limites

- **Experimental e ainda não validado no Galaxy A34.** O backend tem código e dependências com pressupostos de PC/Linux. Algumas skills de Windows, ADB, captura de tela e integrações do host não funcionarão no Android.
- O Termux é iniciado separadamente pelo usuário. O JARVIS não inicia processos ocultos, não instala Termux e não inicia o servidor automaticamente no boot.
- O servidor escuta somente `127.0.0.1`, portanto esta configuração não o expõe ao Wi-Fi. Não mude para `0.0.0.0` neste uso local.
- O estado criado pelo backend fica na pasta `storage/` do clone no Termux, salvo configuração diferente. **Isso não sincroniza automaticamente com o Google Drive.** O uso de Drive para computador descrito em `docs/GOOGLE-DRIVE.md` é uma integração do PC; montar uma pasta do Drive ou autenticar a API do Drive no Android é outro trabalho.
- As consultas que dependem de provedores externos ainda precisam de internet. Não coloque tokens de API dentro da URL do servidor.
- Android pode suspender ou encerrar o Termux. Para a sessão atual, mantenha o Termux em primeiro plano e evite otimização de bateria para o Termux. A permissão de notificações do JARVIS é independente; se o Termux oferecer uma notificação persistente de serviço, ela pertence ao Termux.

## Preparação — Termux e Debian

O método recomendado para este backend é Debian em `proot-distro`, em vez de tentar compilar todas as dependências Python diretamente para Android. Isso não requer root nem desbloqueio do bootloader.

1. Instale/abra Termux de uma fonte oficial mantida pelo projeto (F-Droid ou GitHub; não misture APKs de fontes diferentes).
2. No shell do Termux, instale o ambiente Linux:

   ```sh
   pkg update -y
   pkg install proot-distro git -y
   proot-distro install debian
   proot-distro login debian
   ```

3. Já dentro do Debian, instale o Git e clone o servidor do GitHub:

   ```sh
   apt update
   apt install -y git
   git clone --depth 1 --branch arena/2d0bf311-victor-alexandre https://github.com/vitor120956-max/Victor-Alexandre-.git ~/JARVIS
   cd ~/JARVIS
   bash scripts/termux-install.sh
   ```

   O instalador mostra uma confirmação antes de instalar as dependências e verifica se o backend importa. A instalação pode falhar ou consumir bastante armazenamento/rede; não ignore erros nem instale binários aleatórios. O suporte completo ainda precisa ser ensaiado no dispositivo. O branch acima é o branch de trabalho atual; depois que estas alterações forem incorporadas a `main`, use `--branch main`.

4. Para puxar alterações publicadas no mesmo branch, pare primeiro o servidor e rode:

   ```sh
   cd ~/JARVIS
   bash scripts/termux-update.sh
   ```

   O atualizador só aceita `git pull --ff-only` e para se houver alterações locais, para não descartá-las. Depois inicie o backend novamente:

   ```sh
   bash scripts/termux-start.sh
   ```

   Deixe essa sessão aberta. A mensagem do Uvicorn deve mostrar `127.0.0.1:8000`. Para encerrar, use `Ctrl+C`.

5. Abra o JARVIS Android, toque em **SERVIDOR → Neste celular**. Se a tela já mostrar `192.168...`, substitua pelo modo **Neste celular**; esse IP é do PC e não serve quando o PC está desligado.

## Recuperação depois de desinstalar

A desinstalação apaga preferências privadas do Android, inclusive qualquer URL personalizada. O APK agora volta a sugerir `http://127.0.0.1:8000` e oferece o botão **Neste celular**, mas o processo Termux precisa ser iniciado à parte. Para um backend em outro host, anote o domínio HTTPS num lugar seguro antes de desinstalar; não use um IP privado do PC para acesso fora de casa.

## Diagnóstico

- `ERR_CONNECTION_ABORTED` ou página indisponível em `127.0.0.1:8000`: confira se o comando de início está rodando no Termux/Debian e se o Uvicorn não encerrou com erro.
- `127.0.0.1` funciona no navegador Android, mas não no app: confirme que escolheu **Neste celular** no app e que não há caminho/porta diferente.
- Falha em `pip install`: guarde o texto do erro; não é possível concluir compatibilidade Termux apenas porque o APK compilou.
- Não aparecem memórias/arquivos que estavam no PC/Drive: são dados distintos. O backend do telefone tem seu próprio `storage/`; a sincronização/migração precisa ser configurada e testada separadamente.
