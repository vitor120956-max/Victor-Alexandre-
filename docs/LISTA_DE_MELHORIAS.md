# Lista de Melhorias

Itens anotados pelo dono para melhorar **depois** — não estão sendo consertados
agora. Cada item tem o sintoma observado e a direção da melhoria. Ao resolver
um item, marque-o como resolvido e registre o commit.

---

## 1. `[3/4]` demora muito para carregar e subir (2026-12-30)

**Sintoma:** o `iniciar-jarvis.bat` trava na etapa `[3/4] Procurando versao
nova (so o que mudou)...` por muito tempo antes de continuar. O dono relatou
que o JARVIS "tinha ficado muito tempo preso nessa parte dps ele mandou o
resto".

**Exemplo de saída observada:**
```
  [3/4] Procurando versao nova (so o que mudou)...
  Já é a última versão (0.105.75).
  (já está na última versão)
```

**Direção da melhoria (não implementada):**
- O `[3/4]` roda o updater (`server.atualizacao --auto`), que faz rede (sonda
  de rota +, se necessário, download do delta via API/raw) antes de subir. A
  demora vem dessa etapa de rede — especialmente quando o raw está bloqueado e
  o updater faz tentativas com timeout.
- Melhoria a considerar: mostrar feedback **imediato** no `[3/4]` (um texto
  rodando, "verificando..." / "bailando delta...") e reduzir o timeout da sonda
  de rota para não travar parecendo congelado.
- Outra opção: pular o `[3/4]` quando já está na última versão (o updater já
  devolve "já é a última versão") e ir direto para o `[4/4]`, sem aparentar
  travamento.

**Status:** pendiente.
