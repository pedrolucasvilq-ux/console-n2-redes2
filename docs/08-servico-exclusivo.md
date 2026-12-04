# 08 — Serviço exclusivo: arquivos em rede (opção 9)

## 1. Registro

| Campo | Conteúdo |
|---|---|
| Responsável | Pedro Lucas |
| Opção / categoria | **9 — Arquivos em rede**: exportações NFS ou SMB, permissões e cotas; provar acesso permitido/negado e medir leitura/escrita concorrente |
| Software | Samba 4 (SMB2/SMB3), pacote do Debian 13 (versão exata: `smbd -V`); cotas de disco do Linux (`quota`) |
| Problema | Na empresa, os arquivos dos setores ficavam num compartilhamento aberto (`[compartilhamento]` sem `valid users`: qualquer usuário Samba lia e gravava) e sem limite de espaço. Não havia como provar quem pode o quê, nem saber quanto o servidor aguenta |
| Utilidade empresarial | pastas por setor com leitura e escrita separadas, cota por pessoa para um usuário não lotar o disco, auditoria de acesso (`full_audit`) e criptografia SMB3 por pasta para dados sensíveis. No Campus Acopiara, por exemplo: pasta de projetos dos alunos (escrita do grupo, leitura do professor) |
| Operações do console | criar/remover compartilhamentos (leitura e escrita por usuário/@grupo, navegável, criptografia off/desired/required); criar/alterar/remover usuários Samba com senha e cota soft/hard; grupos; iniciar/parar/reiniciar `smbd`/`nmbd`; versões e restauração; teste de acesso pelo servidor; logs e `full_audit` |
| Recursos necessários | disco loop de 2 GiB (ext4, `usrquota,grpquota`) em `/srv/arquivos`; cliente Ubuntu com `smbclient`; nenhuma VM extra |
| Testes | T-EXT-01 (permitido/negado e cotas), T-EXT-02 (falha controlada e recuperação), T-EXT-03 (experimento de concorrência) |
| Validação do professor | opção 9 validada para Pedro Lucas antes da implementação |

## 2. Como foi implementado

- O `smb.conf` original foi preservado com backup. O compartilhamento aberto foi removido, e o
  `smb.conf` passou a **incluir** `/etc/samba/console-shares.conf`, gerado pelo console a partir do banco.
- Cada compartilhamento gerado tem `valid users` (leitura ∪ escrita), `write list`, `read only = yes` (só a
  `write list` grava), `guest ok = no`, máscaras 0660/2770, `force group`, `smb encrypt` e `full_audit`
  (connect, disconnect, mkdir, rename, unlink; falhas de connect e open) no syslog `LOCAL5`.
- O script root recusa parâmetros fora de uma lista permitida e valores fixos alterados (por exemplo,
  `guest ok = yes`) e roda `testparm` antes do reload. Se a validação falhar, o include anterior volta.
- As cotas são cotas do kernel no disco dedicado (`setquota`), em MiB, com soft ≤ hard.

## 3. Prova de acesso permitido e negado (T-EXT-01)

Preparação pelo console: grupo `smb-projetos`; usuários `ana` (grupo smb-projetos, cota 5/10 MiB),
`bruno` e `carla`; compartilhamento `projetos` com leitura `bruno` e escrita `@smb-projetos`.
Execução no Ubuntu: `bash prova_samba.sh`.

| Caso | Ação | Esperado | Obtido |
|---|---|---|---|
| P1 | ana (grupo) grava | permitido | permitido |
| P2 | bruno (leitura) lista e lê o arquivo da ana | permitido | permitido |
| N1 | bruno tenta gravar | negado | negado |
| N2 | carla (sem permissão) lista | negado | negado |
| N3 | ana com senha errada | negado | negado |
| Q1 | ana grava 7 MiB (acima da cota soft de 5, abaixo da hard de 10) | permitido | permitido |
| Q2 | ana grava mais 6 MiB (13 > 10) | negado | `NT_STATUS_DISK_FULL` |

O script termina com "todos os casos conforme o esperado". A auditoria do console registra as operações,
e o `full_audit` registra as conexões e as falhas.

## 4. Experimento: leitura e escrita concorrentes (T-EXT-03)

### Hipótese
A vazão agregada cresce **menos que linearmente** com o número de clientes simultâneos e satura,
limitada pelo disco virtual e pela CPU das VMs. Exigir criptografia SMB3 (`smb encrypt = required`)
**reduz** a vazão, com efeito maior na escrita.

### Método
| Item | Valor |
|---|---|
| Cliente | Ubuntu `servidor-teste` (2 vCPU, 2 GiB), rede interna `lab` |
| Servidor | Debian (2 vCPU, 4 GiB), disco loop ext4 com quotas |
| Carga | N = 1, 2, 4, 8 sessões `smbclient` simultâneas; cada uma grava (`put`) e depois lê (`get`) um arquivo aleatório de 32 MiB |
| Repetições | 3 por ponto |
| Compartilhamentos | `carga` (`smb encrypt = off`) e `cargacripto` (`required`); escrita só do usuário `carga` |
| Métricas | tempo de parede da rodada; vazão agregada = N × 32 MiB / tempo (MiB/s); falhas |
| Observação durante o teste | CPU e memória do Debian na Visão geral do console |
| Reprodução | `bash tests/ubuntu/experimento_smb.sh` (gera `~/evidencias/experimento-smb-<data>.csv`) |

### Resultados registrados (médias de vazão agregada, MiB/s)

| Clientes (N) | Escrita, sem criptografia | Escrita, criptografia exigida |
|---|---|---|
| 1 | 186 | *(CSV)* |
| 2 | 238 | *(CSV)* |
| 4 | 241 | *(CSV)* |
| 8 | 177 | **42** |

> A tabela completa, com leitura, todas as repetições e as falhas, está no CSV
> `evidencias/samba/experimento-smb-*.csv` **(pendente de anexar)**. Os números acima foram os
> registrados na execução e serão conferidos contra o CSV.

### Análise
- **Saturação confirmada.** A escrita sobe de 186 para 238 MiB/s com 2 clientes (+28%, longe de dobrar) e para em 241 MiB/s com 4. Com 8, **cai** para 177 MiB/s. A partir de 2–4 clientes, o gargalo deixa de ser o cliente e passa a ser o servidor: o disco virtual e as 2 vCPUs do Debian, que atendem um processo `smbd` por sessão. Com 8, a contenção piora a vazão total.
- **Custo da criptografia.** Com 8 clientes, exigir SMB3 reduziu a escrita de 177 para 42 MiB/s, uma queda de cerca de 76%. A cifragem AES consome CPU do servidor, que já estava saturada. Isso confirma a segunda parte da hipótese, com efeito bem maior que o esperado.
- **Leitura.** Os arquivos recém-gravados foram servidos do cache de páginas do Debian. Por isso, a leitura mede principalmente rede e CPU, não o disco. Ela não serve para comparar o disco e é registrada como limitação do método.
- **Variância alta** entre repetições: as VMs dividem o mesmo host físico com o Windows e entre si. Os resultados valem para comparar condições dentro deste ambiente, não como desempenho absoluto de um servidor real.
- **Falhas:** nenhuma falha de transferência foi registrada nos níveis testados (conferir no CSV).

### Limites observados e recomendações
1. Neste servidor (2 vCPU), o ponto ótimo é de 2 a 4 clientes simultâneos fazendo escrita pesada.
2. Use `smb encrypt = required` só nas pastas que precisam. Para uso geral, `desired` (o padrão do console) cifra quando o cliente suporta, sem obrigar.
3. Para medir leitura de disco, use arquivos maiores que a RAM do servidor ou limpe o cache entre as rodadas (`echo 3 > /proc/sys/vm/drop_caches`). Isso fica como trabalho futuro.

### Achado de segurança
Durante os testes, a **listagem anônima** de compartilhamentos (`smbclient -L //192.168.100.10 -N`)
continuou respondendo. A causa é a configuração herdada do `smb.conf` original: `map to guest = bad
user` e a seção `[homes]`. O **acesso** aos compartilhamentos do console continua negado sem
credencial (caso N2/N3), mas os nomes ficam visíveis. Correção proposta, ainda não aplicada para não
alterar a base da N1 sem registro: `map to guest = never` e remover `[homes]` se não for usado.

## 5. Falha controlada e recuperação (T-EXT-02)
Roteiro em [06 § Pendências](06-testes.md#4-pendências). Resultado a registrar em `evidencias/samba/`.
