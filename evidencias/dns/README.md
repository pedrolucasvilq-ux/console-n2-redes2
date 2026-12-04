# Evidências — DNS (02/12/2026, cliente Ubuntu `servidor-teste`, script `tests/ubuntu/dns_cliente.sh`, v3.1.0)

Horários dos arquivos em UTC.

| Arquivo | Teste | Resultado |
|---|---|---|
| `prova-dns-20261202-101716.txt` | T-DNS-01 (1ª execução) | A, MX e PTR por UDP e TCP; resolvedor do sistema sem `/etc/hosts`; HTTP 200 por nome; NXDOMAIN. No passo 4, o resolvedor ainda **não** via `demo` (serial 2026120200; o próprio script registrou "cache?"; a causa não foi apurada: a alteração podia ainda não estar aplicada, ou o resolvedor local guardava a resposta negativa). Execução repetida abaixo, já com sucesso |
| `prova-dns-20261202-102109.txt` | T-DNS-01 e T-DNS-02 | `demo` criado pelo console → resolve (serial 2026120201) → removido → NXDOMAIN → restaurado → resolve com serial **novo** 2026120203 |
