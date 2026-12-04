# Registros de decisão arquitetural (ADR)

| ADR | Decisão | Situação |
|---|---|---|
| [ADR-001](ADR-001-execucao-privilegiada.md) | Comunicação remota e execução privilegiada: fila + worker com sudo restrito; SSH por chave só para operações de leitura | aceita |
| [ADR-002](ADR-002-dns-dhcp.md) | DNS com BIND 9 e DHCP com Kea, configurações geradas e versionadas pelo console | aceita |
| [ADR-003](ADR-003-provisionamento-vms.md) | Provisionamento do laboratório por agente HTTP+HMAC no host e clones vinculados | aceita |
| [ADR-004](ADR-004-servico-exclusivo-samba.md) | Serviço exclusivo: arquivos em rede com Samba (SMB), não NFS | aceita |
| [ADR-005](ADR-005-persistencia-sqlite.md) | Persistência em SQLite com migrações numeradas | aceita |
| [ADR-006](ADR-006-fila-tarefas.md) | Fila de tarefas idempotente com estado "desconhecido" e reconciliação | aceita |
