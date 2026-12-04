# Evidências — serviço exclusivo Samba (02/12/2026, cliente Ubuntu, smbclient 4.23.6, console v3.0.x)

| Arquivo | Teste | Resultado |
|---|---|---|
| `prova-samba-20261202-091410.txt` | T-EXT-01 | P1, P2, Q1 permitidos; N1, N2 `ACCESS_DENIED`; N3 `LOGON_FAILURE`; Q2 `DISK_FULL`; integridade OK |
| `experimento-smb-20261202-092002.csv` | T-EXT-03 | 48 rodadas (N = 1, 2, 4, 8 × off/required × escrita/leitura × 3); 0 falhas. Análise e gráfico em [docs/08](../../docs/08-servico-exclusivo.md#resultados) |
| `T-EXT-02a` a `T-EXT-02g` (.png) | T-EXT-02 | 04/12/2026, v3.4.2: prova OK → Parar (#51) → cliente `CONNECTION_REFUSED` → logs → Iniciar (#53) → cliente lista → prova OK |
