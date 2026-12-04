# ADR-004 — Serviço exclusivo: arquivos em rede (opção 9) com Samba

**Situação:** aceita e validada pelo professor (opção 9)

## Contexto
A opção 9 pede "exportações NFS ou SMB, permissões e cotas; provar acesso permitido/negado e medir
leitura/escrita concorrente". Os clientes do cenário são estações de usuários (Ubuntu e, numa empresa
real, Windows).

## Alternativas
1. **NFSv4.** Muito bom entre Linux, mas a autenticação por usuário exige Kerberos para não depender do UID do cliente. Sem ele, o "acesso negado por usuário" é fraco (`sec=sys` confia no cliente).
2. **Samba (SMB2/3).** Autenticação por usuário e senha no servidor, `valid users` e `write list` por usuário/grupo, criptografia SMB3 por compartilhamento, `full_audit` e clientes nativos no Windows e Linux.

## Escolha
Samba. As cotas são cotas de disco Linux (usrquota/grpquota) em um **disco loop dedicado de 2 GiB**
(`/srv/arquivos`). Assim, encher um compartilhamento não enche o disco do sistema.

## Justificativa
- O acesso negado é verificável por usuário, sem confiar no cliente (casos N1–N3).
- A criptografia por compartilhamento permite a comparação do experimento (`encrypt = off` × `required`).
- A cota é imposta pelo kernel, e o cliente recebe `NT_STATUS_DISK_FULL` (caso Q2).

## Consequências
- (+) Atende o enunciado com prova forte de autorização.
- (−) Arquivos de usuário removido ficam no disco (retenção deliberada).
- (−) Achado do experimento: a listagem anônima de compartilhamentos continuava exposta por `map to guest` e `[homes]` herdados da configuração original. Está documentado como limitação em [08](../08-servico-exclusivo.md).
