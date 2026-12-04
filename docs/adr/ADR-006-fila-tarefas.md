# ADR-006 — Fila de tarefas idempotente e reconciliação

**Situação:** aceita (v3.0.0)

## Contexto
O enunciado (seção 6) pede registrar a solicitação antes de executar, impedir repetição acidental e
operações concorrentes, e, em timeout, indicar resultado desconhecido e reconciliar.

## Alternativas
Execução síncrona na requisição HTTP (simples, mas o timeout do navegador esconde o resultado); fila
externa (Redis, Celery: mais serviços); **tabela `tarefa` no próprio SQLite**, consumida por um worker.

## Escolha
Tabela `tarefa` com:
- `chave` única gerada no navegador (idempotência);
- índice único parcial `ux_tarefa_aberta(recurso)` para as situações abertas (uma operação por recurso);
- estados `solicitada → em_execucao → concluida | falha | desconhecido`;
- funções de reconciliação por tipo.

## Justificativa
- A repetição do mesmo POST devolve a mesma tarefa.
- O banco garante a exclusão mútua, mesmo com corrida entre requisições.
- "desconhecido" não libera o recurso até se verificar o estado real (por exemplo, a VM existe? o arquivo aplicado é a versão nova?).
- O painel só mostra sucesso depois da confirmação do worker.

## Consequências
- (+) Comportamento previsível em falhas, comprovado em T-VDI-03.
- (−) Latência extra de polling (~1 s) nas operações.
