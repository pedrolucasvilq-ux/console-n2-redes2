# Evidências

Cada evidência tem no nome o ID do teste de [docs/06-testes.md](../docs/06-testes.md) e, no arquivo ou
no índice abaixo, **versão, ambiente, ação e resultado**. Antes de versionar, confira que nenhuma senha,
chave ou conteúdo pessoal de e-mail aparece. Recorte ou tarje o que for preciso.

Ambiente padrão: LAB (Debian `servidor-debian` 192.168.100.10, Ubuntu `servidor-teste` 192.168.100.20,
VirtualBox 7.2.16 no Windows 11).

| Pasta | Teste | Arquivo esperado | Versão | Ação → resultado |
|---|---|---|---|---|
| `base/` | T-BASE-00 a 07 | ver [base/README.md](base/README.md) (21 capturas) | 3.4.0–3.4.2 | inclui os defeitos D-06 e D-07 e os retestes |
| `dns/` | T-DNS-01/02 | saída do `dns_cliente.sh` (`.txt`) e capturas | 3.1.0 | consultas e seriais |
| `dhcp/` | T-DHCP-01/02 | saída do `dhcp_cliente.sh` e capturas | 3.2.0 | concessão, reserva, renovação |
| `lab/` | T-VDI-01..05 | ver [lab/README.md](lab/README.md); faltam criação, RDP, cota e P2 negado | 3.3.0–3.4.0 | — |
| `samba/` | T-EXT-01 | saída do `prova_samba.sh` | 3.0.x | P1–Q2 conforme |
| `samba/` | T-EXT-03 | `experimento-smb-*.csv` + saída resumida | 3.0.x | vazões |
| `samba/` | T-EXT-02 | capturas do roteiro de falha controlada | — | pendente |
| `seguranca/` | T-SEG, T-AUD | capturas | — | pendente |
| `deploy/` | T-DEP | `setup.log`, `saude.json`, `pytest.txt` | 3.4.2 | pendente |
