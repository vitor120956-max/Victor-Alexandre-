# JARVIS Android 0.105.58 — robustez do OCR local no formulário Google Cloud

## Motivo

O reteste físico da 0.105.57 confirmou falha segura: a Acessibilidade e o OCR local não localizaram um campo Nome do projeto; a skill parou sem digitar nem clicar. O formulário continuou com o valor padrão e não há confirmação de projeto ou OAuth. Esta correção não presume a causa exata do erro anterior.

## Melhorias implementadas

- O parser local compõe trechos OCR das palavras/elementos da mesma linha e de até três linhas adjacentes no mesmo bloco, para tolerar que o ML Kit divida o rótulo ou o valor do campo.
- A identificação do rótulo aceita variantes normalizadas portuguesas (“nome do projeto”, “nome projeto”, “nome de projeto”) e inglês (“project name”). Exige um único rótulo, um único valor esperado/padrão (por exemplo, “My Project 98541”) e proximidade geométrica; duplicidade/ambiguidade encerra sem toque.
- O OCR pode realizar no máximo duas capturas pontuais após confirmar a página e falhar em localizar o campo pela Acessibilidade; a segunda tentativa é espaçada para permitir estabilização do formulário. Cada imagem continua apenas em RAM, com buffers descartados, sem arquivo, upload ou Google Lens.
- O gesto segue limitado ao retângulo do valor reconhecido. Depois dele, a automação ainda exige um único campo editável compatível e verifica o nome antes de qualquer ação semântica. OCR não aciona “Criar”; ambiguidade ou ausência de controle editável encerra a skill sem digitar nem criar.

## Validação e limites

- A versão 0.105.58 é candidata; CI Android [51994054161](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51994054161) passou nas variantes Debug e unsigned Release. Ainda não foi publicada como release assinada nem testada no aparelho.
- Os testes focados Android, manifesto/atualização e versão única/verificação passaram; manifesto em dia e `git diff --check` passaram. `npm run build:embutido` passou (1.753 módulos, 118 chunks, 179 arquivos, 2,20 MB).
- A suíte Python completa excedeu o limite de execução do ambiente e não foi contada como aprovada. Durante a tentativa, uma versão antiga no selo do `.bat` foi encontrada e corrigida; `server/tests/test_celular.py` passou depois da correção.
- A CI Android [51994054161](https://github.com/vitor120956-max/Victor-Alexandre-/actions/runs/51994054161) valida a compilação Java/API do ML Kit nas variantes Debug e unsigned Release. Só um novo reteste assistido no aparelho dirá se a localização funciona no Chrome desse dispositivo; nenhuma criação ou OAuth é assumida.
- Não repetir a 0.105.57. Login, MFA, consentimento e etapas de criação/autorizações do Google continuam sob controle humano. Acessibilidade deve ficar desligada durante instalação e ser reativada apenas para reteste assistido.
- Patch preservado: `review-8780f80-fe995d5.patch`.
