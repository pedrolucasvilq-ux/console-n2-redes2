# Evidências — migração do cliente para DHCP (02/12/2026, Ubuntu `servidor-teste`, MAC 08:00:27:2d:dd:fb, v3.2.0)

Horários em UTC.

| Arquivo | Teste | Resultado |
|---|---|---|
| `rede-antes*.txt`, `rede-antes.conexao` | estado da N1 | conexão `lab-static`, IPv4 manual 192.168.100.20/24, sem DNS |
| `dhcp-antes*.txt` | antes da migração | manual .20/24, DNS 192.168.100.10, domínio empresa.test (configurado na etapa de DNS) |
| `dhcp-depois-20261202-104437.txt` | T-DHCP-01 | método `auto`; IP .20 pela reserva; servidor DHCP .10; DNS .10; domínio empresa.test; concessão de 600 s; sem gateway (rede isolada); `site.empresa.test` resolve |
| `prova-dhcp-20261202-104935.txt` | T-DHCP-02 | (1) .20 pela reserva → (2) reserva removida sem renovar: continua .20 até o vencimento → (3) renovação: **.100** do pool → (4) reserva restaurada + renovação: volta a **.20** |
