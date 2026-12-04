# Evidências — laboratório virtual

| Arquivo | Teste | Versão | Ação | Resultado |
|---|---|---|---|---|
| T-VDI-04a-exclusao-403-D04 | T-VDI-04 | agente anterior à correção | excluir `lab-admin-001` | 403 "a VM não é uma instância" → defeito D-04 |
| T-VDI-04b-vm-ausente-no-virtualbox | T-VDI-04 | — | `VBoxManage list vms` | a VM já não existia no host; com o agente corrigido (404), a exclusão foi concluída |

Capturas de criação, acesso RDP, cota, P2 negado ao operador e tempos (03–04/12) a acrescentar.
