# Evidências — laboratório virtual

| Arquivo | Teste | Versão / data | Ação | Resultado |
|---|---|---|---|---|
| T-VDI-01a-p1-solicitada-tarefa57 | T-VDI-01 | 3.4.4, 14/12 | admin solicita P1 | tarefa #57 solicitada; `lab-admin-006`; capacidade 1024/3072; cota 1/1 |
| T-VDI-01b-p1-disponivel-40.9s-prontidao-36.2s | T-VDI-01 | 3.4.4, 14/12 | acompanhar até disponível | concluída em 40,9 s; prontidão 36,2 s; IP 192.168.100.100; RAM livre do host 4855 → 3982 MiB |
| T-VDI-01c-dados-acesso-senha-tarjada | T-VDI-01 | 3.4.4, 14/12 | Acessar | endereço :3389, usuário `aluno`, senha (tarjada na evidência); liberação auditada sem a senha |
| T-VDI-01d-rdp-remmina-desktop-xfce-hostname-proprio | T-VDI-01 | 3.4.4, 14/12 | Remmina no Ubuntu | desktop Xfce; terminal `aluno@lab-admin-006` |
| T-VDI-02-cota-excedida-segunda-p1 | T-VDI-02 | 3.4.4, 14/12 | segunda P1 do admin | "Cota excedida"; nada reservado |
| T-VDI-04a-exclusao-403-D04 | T-VDI-04 | agente anterior à correção, 04/12 | excluir `lab-admin-001` | 403 → defeito D-04 |
| T-VDI-04b-vm-ausente-no-virtualbox | T-VDI-04 | 04/12 | `VBoxManage list vms` | a VM já não existia; com o agente corrigido (404), a exclusão foi concluída |
| T-VDI-04c-operador-p2-nao-autorizado-sem-instancia-alheia | T-VDI-04 | 3.4.4, 14/12 | operador abre o laboratório | P2 "não autorizado"; nenhuma instância (a do admin não aparece) |
| T-VDI-04d-excluida-tarefa58-D10-acesso-ainda-visivel | T-VDI-04 | 3.4.4, 14/12 | admin exclui | tarefa #58 em 2,3 s; lista vazia; quadro de acesso ainda visível → D-10 (senha tarjada) |
| T-VDI-04e-reteste-D10-excluida-sem-dados-acesso | D-10 | 3.4.5, 14/12 | P1 → Acessar → Excluir | tarefa #60 concluída (2,6 s); o quadro de acesso sumiu |
| T-VDI-04f-virtualbox-so-vms-do-projeto | T-VDI-04 | 14/12 | `VBoxManage list vms` | só Debian 1, Ubuntu 1 e BASE-LAB-DEBIAN: a exclusão removeu a instância e preservou a base |
