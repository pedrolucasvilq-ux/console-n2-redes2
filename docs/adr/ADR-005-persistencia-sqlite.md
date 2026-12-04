# ADR-005 — Persistência em SQLite

**Situação:** aceita (v3.0.0)

## Contexto
Os dados da aplicação (usuários, sessões, tarefas, auditoria, versões, instâncias) são pequenos, com um
único servidor e dois processos (web e worker). A base da N1 já usava SQLite (SQLAlchemy).

## Alternativas
PostgreSQL (mais um serviço para administrar e proteger); SQLite com ORM; **SQLite com `sqlite3` da
biblioteca padrão e migrações SQL numeradas**.

## Escolha
SQLite em modo WAL, com migrações `NNN_*.sql` controladas por `PRAGMA user_version` e transações
`BEGIN IMMEDIATE` para as seções críticas (criação de tarefa, admissão do laboratório).

## Justificativa
- Zero serviços extras, e o backup é um arquivo (`.backup`).
- O índice único parcial e os gatilhos (auditoria imutável) ficam no próprio banco, sem depender da aplicação.
- As migrações só acrescentam, o que mantém a compatibilidade ao reverter o código.

## Consequências
- (+) Simples de implantar e de reproduzir.
- (−) Escrita serializada. Suficiente para o volume do laboratório, não para muitos usuários simultâneos.
- (−) O web e o worker compartilham o arquivo pelo grupo `console` (0660). A v3.0.0 errou essa permissão (D-01).
