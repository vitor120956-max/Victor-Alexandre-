# JARVIS 0.105.43 — Conselho multi-IA e catálogo de projetos

## Escopo

A 0.105.43 reúne a primeira tela do Conselho multi-IA e as fichas de pesquisa solicitadas para Blender Anything, Caramel-2, Awesome Free AI APIs e Claude Code. As fichas não instalam ou conectam programas. O Conselho oferece respostas paralelas com avaliador ou redator→crítico→síntese; chamadas a provedores remotos exigem confirmação explícita em cada rodada.

## Mudanças

- `GET /api/ai/conselho/catalogo` lista provedores/modelos sem retornar credenciais; `POST /api/ai/conselho` valida os participantes e exige `confirmar_remoto=true` antes de qualquer chamada remota.
- A página `/conselho-ia` permite selecionar modelos e modos, destaca ordem/papéis no fluxo sequencial, mostra a síntese e as saídas, e pede confirmação antes de conteúdo chegar a API remota. Não acrescenta memória, histórico, arquivos, ferramentas nem chamadas de skills.
- O cliente OpenAI-compatible aceita configuração efêmera explícita para que o Conselho use mais de um provedor sem trocar o `.env`/provedor ativo.
- A skill `sistema.ferramenta-externa` passa a pesquisar Blender Anything, Caramel-2, Awesome Free AI APIs (`alihesari/awesome-free-ai-apis`) e Claude Code (`anthropics/claude-code`). As fichas documentam dependências, licenças consultadas, privacidade e o que não foi integrado/testado. O diretório de APIs não garante cotas gratuitas; cada provedor deve ser reavaliado.
- A lista do manifesto de atualização passa a ignorar `.cache/`, evitando que mídias e arquivos temporários de revisão sejam publicados ou baixados como conteúdo do produto.

## Limites e avisos

- Nenhuma API remota real foi chamada; os testes de serviço/API usam provedores falsos.
- Blender Anything, Caramel-2 e Claude Code não foram instalados nem executados. Caramel-2 não tem suporte a português confirmado. Os termos dos pesos/modelos devem ser verificados separadamente.
- A operação automatizada de sites de outras IAs segue futura; cada envio deve mostrar o texto e exigir confirmação do usuário.
- Custos, cotas e disponibilidade dependem dos provedores; não se promete uso sem limitação.
- Build e publicação não são teste físico. Os testes pessoais de voz no YouTube ReVanced e envio de WhatsApp continuam pendentes.

## Validação e publicação

- `npm run test:web`: 664 testes em 33 arquivos passaram.
- `.venv/bin/python -m pytest server/tests -q`: suíte completa terminou com exit 0 (skips previstos; avisos de depreciação Starlette/Pillow).
- `npm run build:embutido`: passou; 179 arquivos, 2,20 MB; maior JS 495.712 bytes, abaixo do limite de 500.000.
- `npm audit --omit=dev`: zero vulnerabilidades.
- Manifesto de atualização: 1.106 arquivos, cerca de 135 KB; `.cache/` é excluído e não deve entrar no manifesto. `scripts/gerar-manifesto.py --conferir`, `scripts/gerar-inventario-skills.py --check` e `git diff --check` passaram.
- Testes de API/conselho usam fakes; nenhuma chamada remota foi feita.
- **Publicação assinada/CI Android ainda pendentes** nesta candidata. Preencher os links, identidades e resultado da continuidade do certificado somente depois do workflow concluir com sucesso.
