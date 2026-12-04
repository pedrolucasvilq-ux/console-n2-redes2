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
| D-09a-leitor-servicos-desatualizado | D-09 | 3.4.2 | leitor abre Serviços da base com o agente do Windows desligado | todos "desconhecido", coleta 32 s, DESATUALIZADO; sem botões de ação para o Leitor (interface) |
| D-09b-curl-agente-38s-sem-resposta | D-09 | — | `curl` do Debian para o agente desligado | 38 s sem resposta (pacotes descartados) → causa confirmada |
| D-09c-saude-v3.4.4-coleta-5s | D-09 | 3.4.4 | `/saude` com o agente ainda desligado | versão 3.4.4, worker_ok true, última coleta 5,2 s |
| D-09d-journal-coleta-lab-espera-crescente | D-09 | 3.4.4 | `journalctl … grep "coleta lab"` | falha 1x (6 s) → próxima em 30 s; 2x → 60 s |
| T-BASE-08-upload-ftp-hash-integro | T-BASE-08 | 3.4.4 | upload de `prova.txt` pelo painel | 3138 bytes; listagem FTP presente; HTTP 200; SHA-256 original = FTP = site |
