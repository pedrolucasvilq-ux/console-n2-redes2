# Evidências

Cada evidência tem no nome o ID do teste de [docs/06-testes.md](../docs/06-testes.md) e, no arquivo ou
no índice abaixo, **versão, ambiente, ação e resultado**. Antes de versionar, confira que nenhuma senha,
chave ou conteúdo pessoal de e-mail aparece. Recorte ou tarje o que for preciso.

Ambiente padrão: LAB (Debian `servidor-debian` 192.168.100.10, Ubuntu `servidor-teste` 192.168.100.20,
VirtualBox 7.2.16 no Windows 11).

| Pasta | Teste | Arquivo esperado | Versão | Ação → resultado |
|---|---|---|---|---|
| `base/` | T-BASE-00 a 07 | ver [base/README.md](base/README.md) (21 capturas) | 3.4.0–3.4.2 | inclui os defeitos D-06 e D-07 e os retestes |
| `dns/` | T-DNS-01/02 | ver [dns/README.md](dns/README.md) | 3.1.0 | consultas, NXDOMAIN, seriais |
| `dhcp/` | T-DHCP-01/02 | ver [dhcp/README.md](dhcp/README.md) | 3.2.0 | migração, reserva, renovação |
| `lab/` | T-VDI-01..04 | ver [lab/README.md](lab/README.md) | 3.4.0–3.4.5 | criação, RDP, cota, isolamento do operador, exclusão (D-04, D-10) |
| `samba/` | T-EXT-01, T-EXT-03 | ver [samba/README.md](samba/README.md) | 3.0.x | prova e CSV do experimento |
| `samba/` | T-EXT-02 | `T-EXT-02a…g` | 3.4.2 | falha controlada e recuperação |
| `seguranca/` | T-SEG, T-AUD | ver [seguranca/README.md](seguranca/README.md) | 3.4.4 | 403 no backend; trilha após logout/login |
| `deploy/` | T-DEP | ver [deploy/README.md](deploy/README.md) | 3.4.5 | reprodução no clone: setup, saúde, serviços, pytest |
