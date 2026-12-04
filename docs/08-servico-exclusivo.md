# 08 — Serviço exclusivo: arquivos em rede (opção 9)

## 1. Registro

| Campo | Conteúdo |
|---|---|
| Responsável | Pedro Lucas |
| Opção / categoria | **9 — Arquivos em rede**: exportações NFS ou SMB, permissões e cotas; provar acesso permitido/negado e medir leitura/escrita concorrente |
| Software | Samba 4.22.11 (SMB2/SMB3), pacote do Debian 13 (`4.22.11+dfsg-0+deb13u1`); cotas de disco do Linux (`quota`) |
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
| N1 | bruno tenta gravar | negado | `NT_STATUS_ACCESS_DENIED` |
| N2 | carla (sem permissão) lista | negado | `NT_STATUS_ACCESS_DENIED` |
| N3 | ana com senha errada | negado | `NT_STATUS_LOGON_FAILURE` |
| Q1 | ana grava 7 MiB (acima da cota soft de 5, abaixo da hard de 10) | permitido | permitido |
| Q2 | ana grava mais 6 MiB (13 > 10) | negado | `NT_STATUS_DISK_FULL` |

Os códigos obtidos foram: N1 e N2 `NT_STATUS_ACCESS_DENIED`, N3 `NT_STATUS_LOGON_FAILURE`, Q2 `NT_STATUS_DISK_FULL`. Também se comprovou a integridade: o conteúdo lido pelo bruno é igual ao gravado pela ana. Saída completa: [`evidencias/samba/prova-samba-20261202-091410.txt`](../evidencias/samba/prova-samba-20261202-091410.txt). A auditoria do console registra as operações,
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
| Versões | `smbclient` 4.23.6 (Ubuntu); servidor com o console v3.0.x |

### Resultados

Dados completos: [`evidencias/samba/experimento-smb-20261202-092002.csv`](../evidencias/samba/experimento-smb-20261202-092002.csv)
(48 rodadas, executado em 02/12/2026 às 09:20 UTC, **0 falhas de transferência**).

![Vazão agregada do Samba por número de clientes](img/experimento-smb.png)

Vazão agregada em MiB/s. Mediana de 3 repetições, com mínimo e máximo entre parênteses:

| N | Escrita, off | Escrita, required | Leitura, off | Leitura, required |
|---|---|---|---|---|
| 1 | **188** (176–193) | **155** (15–172) | **262** (221–271) | **227** (213–246) |
| 2 | **219** (210–284) | **217** (189–251) | **306** (292–311) | **291** (274–296) |
| 4 | **244** (207–273) | **247** (45–255) | **292** (220–388) | **318** (318–333) |
| 8 | **242** (22–266) | **32** (26–68) | **384** (359–396) | **363** (350–374) |

**Por que a mediana.** Algumas rodadas tiveram uma parada de vários segundos. Exemplos: escrita off com
N = 8, repetição 3, que levou 11,5 s contra cerca de 1 s nas outras; e required com N = 1, repetição 3,
que levou 2,1 s contra 0,2 s. A média é muito sensível a esses casos. A média da escrita off com N = 8
dá 177 MiB/s, mas a mediana é 242. A primeira leitura deste experimento usou a média e concluiu,
**erradamente**, que a vazão "caía" com 8 clientes. Com os dados completos, essa conclusão foi corrigida.

### Análise
- **Saturação confirmada.** Sem criptografia, a escrita vai de 188 (N = 1) para 219 (N = 2) e 244 MiB/s (N = 4), e fica em 242 com N = 8. Dobrar os clientes de 1 para 2 rendeu só +16%, e de 4 para 8 não rendeu nada. A partir de cerca de 4 clientes, o gargalo é o servidor (2 vCPUs, um `smbd` por sessão, disco virtual), e não o cliente.
- **Criptografia: sem custo visível até 4 clientes, colapso com 8.** Com N ≤ 4, as medianas com e sem `required` ficam dentro da variação uma da outra (por exemplo, 247 × 244 com N = 4). Com N = 8, a escrita cifrada cai para **32 MiB/s, −87%** em relação a 242, e isso aconteceu **nas 3 repetições** (26 a 68). Sem criptografia, só 1 em 3. A hipótese "a criptografia reduz a vazão, mais na escrita" se confirma **só sob carga alta**. Com pouca carga, este ambiente não mostra diferença mensurável.
- **Causa provável das paradas** (inferência, não medida diretamente): cada rodada de escrita com N = 8 manda 256 MiB. As escritas rápidas iniciais (~190 MiB/s, acima do esperado para um disco virtual) indicam que os dados entram primeiro no cache de páginas do Debian. Quando o volume de páginas sujas passa do limite do kernel, as gravações esperam a descarga para o disco loop, e isso aparece como uma parada de segundos. Com a criptografia exigida, o servidor ainda gasta CPU com AES em 8 sessões nas mesmas 2 vCPUs, e a parada passa a acontecer em todas as repetições. Para confirmar, seria preciso repetir com `vmstat 1` no Debian, observando as colunas `wa` e `bo`.
- **Leitura.** A leitura cresce até N = 8 (384 MiB/s) e a criptografia custa pouco (−5% a −13% nas medianas). Os arquivos lidos tinham acabado de ser gravados, então vieram do cache de RAM do servidor. O resultado mede rede virtual e CPU, não o disco. Isso é uma limitação do método.
- **Precisão.** Cada rodada com N = 1 dura cerca de 0,15 s. Com tempos tão curtos, o relógio e o início das sessões pesam no resultado, o que explica parte da variação. Os números servem para comparar as condições entre si neste ambiente, não como desempenho absoluto de um servidor real.

### Limites observados e recomendações
1. Neste servidor (2 vCPU), a escrita satura em **~240 MiB/s a partir de 4 clientes simultâneos**.
2. `smb encrypt = required` é seguro até cerca de 4 escritores simultâneos. Acima disso, o desempenho de escrita cai a ~1/8. Use `required` só nas pastas que precisam e `desired` (o padrão do console) nas outras, ou dê mais vCPUs ao servidor.
3. Trabalho futuro: arquivos de 256 MiB ou mais e 5 repetições, para reduzir o ruído; `drop_caches` entre as rodadas para medir a leitura de disco; `vmstat` durante as rodadas para confirmar a causa das paradas.

### Achado de segurança
Durante os testes, a **listagem anônima** de compartilhamentos (`smbclient -L //192.168.100.10 -N`)
continuou respondendo. A causa é a configuração herdada do `smb.conf` original: `map to guest = bad
user` e a seção `[homes]`. O **acesso** aos compartilhamentos do console continua negado sem
credencial (caso N2/N3), mas os nomes ficam visíveis. A listagem de 02/12 mostra `print$`, `compartilhado`, `carga`, `cargacripto`, `projetos` e `nobody`
(a seção `[homes]` mapeada para o convidado). O compartilhamento **`compartilhado`** não foi criado pelo
console. Ele é da base da N1 e foi **preservado**. A conferência de 04/12 (`testparm -s
--section-name=compartilhado`) mostra `valid users = smbuser`, `path = /srv/samba/compartilhado` e
`force group = sambagrp`, ou seja, está restrito ao usuário da N1 e **não** está aberto. Observação: o
`include` do console foi acrescentado no fim do `smb.conf`, então o `testparm` o mostra dentro da última
seção (`[compartilhado]`). Isso não muda o comportamento, porque o arquivo incluído começa com
comentários seguidos de seções próprias. Ainda assim, uma linha de parâmetro solta no início desse arquivo
seria aplicada a `[compartilhado]`. O gerador do console nunca escreve linhas assim. Correção proposta, ainda não aplicada para não alterar a base da N1
sem registro: `map to guest = never` e remover `[homes]` se não for usado.

## 5. Falha controlada e recuperação (T-EXT-02, 04/12/2026, v3.4.2)

| Passo | Onde | Resultado |
|---|---|---|
| 1. Linha de base | Ubuntu: `prova_samba.sh` | todos os casos conforme (20:14 UTC) |
| 2. Falha controlada | console: Samba → Parar (tarefa #51, 96 ms) | painel: smbd **inativo**, porta 445 **fechada**, configuração válida |
| 3. Efeito no cliente | Ubuntu: `smbclient //192.168.100.10/projetos -U ana -c ls` | `NT_STATUS_CONNECTION_REFUSED` |
| 4. Diagnóstico | console: aba Logs | histórico de paradas e inícios do `smbd`; a causa é o serviço parado, não a configuração |
| 5. Correção | console: Samba → Iniciar (tarefa #53, 94 ms) | smbd **ativo**, 445 **escutando** |
| 6. Reteste | Ubuntu: `smbclient … -c ls` e `prova_samba.sh` | listagem de `projetos`; prova completa conforme (20:24 UTC) |

Capturas em `evidencias/samba/T-EXT-02a…g`. A auditoria registra a parada e o início com usuário e
correlação (ver T-AUD).
