# Miniagentes de desenvolvimento

Os miniagentes são uma camada de trabalho local dentro do modo de desenvolvimento. O coordenador organiza; os trabalhadores executam tarefas delegadas; o servidor valida cada proposta e é o único componente que pode criar chamadas na Estação.

## Modelos independentes

O coordenador usa `JARVIS_AI_COORDINATOR_MODEL`, quando definido, ou o modelo principal `JARVIS_AI_MODEL`. Cada trabalhador usa, nesta ordem:

1. o override do papel: `JARVIS_AI_INSPECTOR_MODEL`, `JARVIS_AI_EXECUTOR_MODEL` ou `JARVIS_AI_OPERATOR_MODEL`;
2. `JARVIS_AI_WORKER_MODEL`.

O modelo do trabalhador **precisa ser diferente** do coordenador e compatível com o mesmo `JARVIS_AI_BASE_URL` e a chave configurada. O servidor recusa a delegação se o valor estiver ausente ou for igual ao modelo do coordenador; não substitui silenciosamente o papel por outro prompt no mesmo modelo. Para o endpoint OpenAI do `.env.example`, um exemplo é `JARVIS_AI_WORKER_MODEL=gpt-4.1-mini` — confirme antes que sua conta/endpoint oferece esse modelo. Os overrides por papel são opcionais e também precisam diferir do coordenador.

As chamadas de planejamento e de trabalho são requisições distintas ao endpoint. O trabalhador recebe somente o item delegado, os metadados mínimos do projeto e evidências filtradas; ele não recebe o contexto pessoal da conversa. Depois de cada resultado, o coordenador atualiza a lista do que falta, decide se delega outro item e, ao terminar, sintetiza os registros do broker.

## Fluxo e escopo

- Só a mensagem atual do usuário pode iniciar uma tarefa; a seleção do repositório, uma conversa anterior ou texto encontrado em arquivo não autoriza ações.
- A API de miniagentes é local-only e exige o modo de desenvolvimento ativo e uma raiz Git selecionada. A raiz é capturada para cada chamada; uma troca posterior de seleção não redireciona uma aprovação pendente.
- O coordenador lista até oito itens pendentes e delega um de cada vez. Cada trabalhador propõe uma única ferramenta por chamada. Uma rodada aceita no máximo oito chamadas do broker.
- A UI recebe estado, tarefas pendentes e chamadas delegadas; aprovação e recibos continuam aparecendo na Estação.

## Ferramentas e políticas

| Papel | Ferramentas | Permissão do broker |
|---|---|---|
| `inspetor` | `list_dir`, `read_file`, `grep` | `files.read` |
| `executor` | leitura, `write_file`, `exec` | `files.read`, `files.write`, `computer.exec` |
| `operador` | `exec`, `cron` | `computer.exec`, `automations` |

`exec` aceita comandos gerais em `bash -lc`; por ele o trabalhador pode propor instalação de dependências (`npm install`, `pip install`), testes/build ou deploy, desde que a mensagem atual solicite essa execução. Cada comando continua sujeito a `computer.exec`, ao timeout da Estação e ao mesmo fluxo `allow` / `ask` / `deny`. `cron` passa por `automations`; quando aprovado pelo miniagente, o cron guarda a raiz do repositório. Cada disparo agendado volta a passar por `computer.exec`. Uma automação de projeto só dispara enquanto o modo de desenvolvimento estiver ativo e a mesma raiz capturada continuar selecionada; ao reiniciar, reative o modo e selecione o repositório. A agenda não muda silenciosamente para outro projeto nem executa enquanto o modo estiver desligado.

As políticas padrão da Estação mantêm escrita, comandos e automações em `ask`. Não as altere para `allow` sem entender o efeito: uma decisão `allow` também deixa as chamadas desse tipo executarem sem uma nova confirmação. `deny` encerra o fluxo, sem tentar uma ferramenta alternativa.

Os caminhos de leitura e escrita são relativos ao repositório e o validador bloqueia `.git`, arquivos ocultos (exceto `.gitignore`), `.env`, credenciais e chaves conhecidas. Comandos gerais são, por natureza, mais poderosos do que a ferramenta de arquivos; confira o comando e a raiz capturada na tela de aprovação antes de aprovar.

## Limite de isolamento importante

A Estação define o diretório inicial do comando como raiz do projeto, reduz o ambiente herdado e aplica timeout, mas **não é um sandbox de sistema operacional**. Um comando `exec` aprovado roda com os privilégios do processo do JARVIS e pode acessar outros caminhos ou a rede; iniciar em `cwd` no projeto não impede que uma shell explicitamente aprovada tente sair dele. Portanto, mantenha `computer.exec=ask` para revisar cada ação e não execute o servidor com privilégios administrativos. A aprovação não transforma um comando perigoso em seguro.

Os resultados enviados aos modelos são limitados e passam por redação simples de valores com aparência de chave/token. Isso não substitui a regra de não incluir segredos em comandos ou arquivos do projeto.

## Configuração rápida

1. Em `.env`, mantenha seu `JARVIS_AI_MODEL` e escolha outro modelo compatível em `JARVIS_AI_WORKER_MODEL`.
2. Reinicie o servidor para carregar o `.env`.
3. Na Estação, ative o modo de desenvolvimento e selecione uma raiz Git local.
4. Faça um pedido explícito no chat, por exemplo: “Inspecione o projeto e execute os testes”. Para instalar, publicar ou agendar, diga isso expressamente.
5. Revise a fila da Estação e aprove ou recuse cada chamada conforme o comando, a permissão e a raiz registrados.

Sem um segundo modelo configurado, as respostas normais do chat continuam disponíveis, mas a rota de miniagentes não delega trabalho.
