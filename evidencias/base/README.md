# Evidências — serviços da base (04/12/2026, ambiente LAB, navegador do Windows → https://192.168.56.10:8443, usuário admin)

| Arquivo | Teste | Versão | Ação | Resultado |
|---|---|---|---|---|
| T-BASE-00-visao-geral-8-servicos | regressão | 3.4.0 | Visão geral | 8 serviços ativos (Apache, vsftpd, Postfix, Dovecot, SSH, Samba, BIND, Kea) |
| T-BASE-01a/b/c | T-BASE-01 | 3.4.0 | abrir Serviços da base | 5 serviços ativos com porta e boot; max_clients 0, 9 MiB, 10, MaxAuthTries 6; fila 0; identidade do host fixada |
| T-BASE-02a/b/c | T-BASE-02 | 3.4.0 | SSH por chave: identidade, estado, disco | tarefas #39, #40, #41 concluídas (433, 663, 441 ms) |
| T-BASE-03a/b/c | T-BASE-03 | 3.4.0 | Parar SSH → testar → Iniciar | parado e refused OK; **Iniciar falhou** (tarefa #45, `/run/sshd`) → defeito D-06 |
| T-BASE-03d/e/f | T-BASE-03 | 3.4.1 | reteste | parado (#46) → refused (#47) → iniciado (#48, 573 ms) |
| T-BASE-04a/b | T-BASE-04 | 3.4.1 | MaxAuthTries = 3 | tarefa #49 concluída (2889 ms); em vigor 3 depois da coleta seguinte |
| T-BASE-05 | T-BASE-05 | 3.4.1 | restaurar a versão #1 | tarefa #50; versão #2 "restauração"; em vigor 6 |
| T-BASE-06a | T-BASE-06 | 3.4.1 | Testar HTTP | `/` 200 em 14,6 ms; `/arquivos/` 200 em 1,5 ms |
| T-BASE-06b | T-BASE-06 | 3.4.1 | Listar FTP | `501 Option not understood` → defeito D-07 |
| T-BASE-06c | T-BASE-06 | 3.4.2 | reteste: listar e baixar | 5 arquivos; `dhcp_cliente.sh` baixado (3,6 KB = 3716 bytes) |
| T-BASE-07a | T-BASE-07 | 3.4.2 | IMAP, caixa pedro | 2 mensagens, incluindo "Teste do console N2" |
| T-BASE-07b | T-BASE-07 | 3.4.2 | operador abre o histórico | caixa atribuída: `suporte` |
