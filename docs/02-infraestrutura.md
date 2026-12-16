# 02 — Infraestrutura e máquinas virtuais

> Inventário conferido em 04/12/2026 (disco do Ubuntu em 15/12/2026) com os comandos da [seção 7](#7-coleta-do-inventário)
> (`VBoxManage showvminfo`, `lsblk`, `ip -br addr`, `lsb_release`).

## 1. Host físico

| Item | Valor |
|---|---|
| Sistema | Windows 11 |
| CPU | AMD Ryzen 5 5500 (6 núcleos / 12 threads) |
| RAM | 15,9 GiB |
| Disco livre (03/12/2026) | ~202 GB |
| Hipervisor | Oracle VirtualBox 7.2.16 r174877 |
| Python (agente do laboratório) | Python 3 com o launcher `pyw` |
| Agente do laboratório | `C:\lab-agente\agente_lab.py`, porta 8765 na interface host-only 192.168.56.1 |

## 2. Máquinas virtuais

| VM (VirtualBox) | Hostname | SO | vCPU | RAM | Papel |
|---|---|---|---|---|---|
| `Debian 1` | `servidor-debian` | Debian 13.6 (trixie), kernel 6.12.107, Python 3.13.5 | 2 | 4069 MiB | servidor: console, base, DNS, DHCP, Samba |
| `Ubuntu 1` | `servidor-teste` | Ubuntu 26.04.1 LTS (Desktop) | 2 | 2048 MiB (era 4 GiB na N1) | cliente de prova (SMB, DNS, DHCP, RDP) |
| `BASE-LAB-DEBIAN` | — | Debian 13 + Xfce + xrdp | 1 | 1536 MiB (os clones recebem a RAM do perfil) | imagem-base do laboratório; snapshot `v1`; **nunca é ligada pelo console** |
| `lab-<dono>-NNN` | igual ao nome | clone vinculado da base | 1 ou 2 | 1 ou 2 GiB | instâncias sob demanda (criadas e excluídas pelo console) |

### Adaptadores e endereçamento

| VM | Adaptador | Modo VirtualBox | Interface | Endereço | Uso |
|---|---|---|---|---|---|
| Debian | 1 | NAT | `enp0s3` | 10.0.2.15/24 (DHCP do VirtualBox) | saída para a Internet (pacotes) |
| Debian | 2 | Rede interna `lab` | `enp0s8` | **192.168.100.10/24** (fixo) | serviços para os clientes; DHCP do Kea só aqui |
| Debian | 3 | Host-only | `enp0s9` | **192.168.56.10/24** (fixo, perfil NM `hostonly`) | administração a partir do Windows (SSH 22, console 8443) |
| Ubuntu | 1 | Rede interna `lab` | `enp0s3` | **192.168.100.20** (reserva DHCP por MAC) | cliente |
| Instâncias `lab-*` | 1 | Rede interna `lab` | — | pool 192.168.100.100–150 (DHCP) | desktop remoto (RDP 3389) |
| Host Windows | — | Host-only | VirtualBox Host-Only | **192.168.56.1** | agente do laboratório (8765) |

### Sub-redes

| Rede | Faixa | Gateway | DNS | Observação |
|---|---|---|---|---|
| `lab` (interna) | 192.168.100.0/24 | **nenhum** (rede isolada) | 192.168.100.10 | `.10` servidor, `.20` Ubuntu (reserva), `.100–.150` pool DHCP |
| host-only | 192.168.56.0/24 | — | — | só administração; o DHCP do VirtualBox não é usado pelo Debian |
| NAT | 10.0.2.0/24 | 10.0.2.2 | do VirtualBox | só o Debian |

### Versões dos serviços no Debian (04/12/2026)

| Serviço | Versão |
|---|---|
| Samba | 4.22.11-Debian-4.22.11+dfsg-0+deb13u1 |
| BIND | 9.20.30-1~deb13u1-Debian |
| Kea DHCPv4 | 2.6.3 |
| Apache | 2.4.68 (Debian) |
| Python | 3.13.5 |
| Cliente Ubuntu: smbclient | 4.23.6-Ubuntu |

### MACs e discos

| VM | Adaptador | Modo | MAC | Observação |
|---|---|---|---|---|
| Debian 1 | 1 | NAT | `08:00:27:28:FA:C9` | `enp0s3` 10.0.2.15 |
| Debian 1 | 2 | intnet `lab` | `08:00:27:98:5B:16` | `enp0s8` 192.168.100.10; origem das respostas DHCP |
| Debian 1 | 3 | host-only | `08:00:27:F4:8F:4D` | `enp0s9` 192.168.56.10 |
| Ubuntu 1 | 1 | intnet `lab` | `08:00:27:2D:DD:FB` | chave da reserva DHCP → 192.168.100.20 |
| BASE-LAB-DEBIAN | 1 | intnet `lab` | `08:00:27:8C:D4:ED` | cada clone recebe um MAC novo do VirtualBox; o worker acha o IP pela concessão desse MAC |

| VM | Disco (SATA 0-0) | Partições / uso |
|---|---|---|
| Debian 1 | `Debian-disk002.vdi`, 20 GiB | `sda1` 18,9 GiB `/`, `sda5` 1,1 GiB swap; mais o loop `arquivos.img` de 2 GiB em `/srv/arquivos` |
| Ubuntu 1 | `Ubuntu-disk002.vdi`, 25 GiB | disco único `sda` de 25 GiB (`lsblk`, 15/12/2026) |
| BASE-LAB-DEBIAN | disco diferencial do snapshot (`Snapshots/{2deb5518…}.vdi`) | os clones vinculados herdam o snapshot `v1` |

## 3. Topologia, fluxos e portas

```mermaid
flowchart TB
  subgraph HOST["Host Windows 11 — VirtualBox 7.2.16"]
    BR[Navegador / PowerShell]
    AG["agente_lab.py<br/>192.168.56.1:8765"]
  end
  subgraph HO["Host-only 192.168.56.0/24"]
  end
  subgraph LAB["Rede interna lab 192.168.100.0/24 (sem gateway)"]
    DEB["servidor-debian<br/>.10 (lab) · .56.10 (host-only)<br/>console 8443 · SSH 22 · HTTP 80 · FTP 21<br/>SMTP 25 · IMAP 143 · DNS 53 · DHCP 67 · SMB 445"]
    UBU["servidor-teste (Ubuntu)<br/>.20 por reserva"]
    INST["lab-*-NNN<br/>.100–.150 · RDP 3389"]
  end
  BR -- "HTTPS 8443, SSH 22" --> DEB
  DEB -- "HTTP+HMAC 8765 (worker)" --> AG
  AG -- "VBoxManage" --> INST
  UBU -- "SMB 445, DNS 53, DHCP 67/68, HTTP 80,<br/>FTP 21, HTTPS 8443" --> DEB
  INST -- "DHCP 67/68, DNS 53" --> DEB
  UBU -- "RDP 3389 (Remmina)" --> INST
  DEB -. "NAT (apt)" .-> NET((Internet))
```

### Tabela de portas e regras de acesso

| Porta | Serviço | Escuta em | Quem acessa | Restrição |
|---|---|---|---|---|
| 8443/tcp | console (Gunicorn/TLS) | todas | navegador (Windows pela host-only, Ubuntu pela lab) | login + papel |
| 22/tcp | OpenSSH | todas | admin pelo Windows; worker (`consolessh`) | `consolessh` só por chave, `from=` 192.168.100.10/127.0.0.1, comando forçado |
| 80/tcp | Apache | todas | clientes | site e `/arquivos/` |
| 21/tcp | vsftpd | todas | backend do console | usuário `ftpuser` |
| 25/tcp, 143/tcp | Postfix, Dovecot | todas | backend do console, clientes de e-mail | autenticação IMAP |
| 53/udp,tcp | BIND 9 | 127.0.0.1 e 192.168.100.10 | rede lab | `allow-query` e `allow-recursion` limitados à rede do laboratório |
| 67/udp | Kea DHCPv4 | **só `enp0s8`** | rede lab | nunca na NAT nem na host-only |
| 445/tcp (139) | Samba | todas | Ubuntu | `valid users` por compartilhamento; cotas |
| 8765/tcp | agente do laboratório | 192.168.56.1 | só o worker do Debian | HMAC-SHA256, timestamp ±60 s, anti-replay |
| 3389/tcp | xrdp nas instâncias | instância | Ubuntu (rede lab) | usuário `aluno` com senha própria por instância |

## 4. Dependências entre serviços

```mermaid
flowchart LR
  KEA[Kea DHCP] -->|entrega DNS .10| CLI[clientes]
  BIND[BIND 9] -->|resolve empresa.test| CLI
  KEA -->|concessão do MAC → IP| LABW[worker do laboratório]
  AGT[agente Windows] --> LABW
  W[console-web] --> DB[(SQLite)]
  WK[console-worker] --> DB
  WK --> SUDO[scripts console-*]
  SUDO --> SMB[Samba] & BIND & KEA & BASE[Apache/vsftpd/Postfix/Dovecot/SSH]
  SMB --> DISK["/srv/arquivos (loop ext4 + quotas)"]
```

- O **laboratório depende do DHCP**, porque a prontidão usa a concessão do MAC da instância, e do agente.
- O **Samba depende do disco loop** montado com `usrquota,grpquota`. Sem a montagem, as cotas não valem.
- O **worker** é necessário para qualquer alteração. Sem ele, o painel só consulta, e as tarefas ficam "solicitada".

## 5. O que mudou desde a N1

| Item | N1 | Agora | Tipo |
|---|---|---|---|
| Console | Flask dev server na porta 5000, debug ligado, `SECRET_KEY` fixo | Gunicorn + TLS na 8443, contas técnicas, segredos gerados | alterado |
| Ubuntu | IP fixo 192.168.100.20, 4 GiB | DHCP com reserva → .20, 2 GiB | alterado |
| Debian `enp0s9` host-only | — | 192.168.56.10 para administração | acrescentado |
| Compartilhamento Samba `[compartilhamento]` | aberto a qualquer usuário Samba | removido; compartilhamentos gerenciados em `/etc/samba/console-shares.conf` | alterado |
| BIND 9, Kea, disco de cotas, conta `consolessh` | — | instalados pelo setup | acrescentado |
| VM `BASE-LAB-DEBIAN` e agente | — | criados para o laboratório | acrescentado |
| Apache, vsftpd, Postfix, Dovecot, SSH | instalados | **preservados** (o setup não os reinstala) | preservado |

## 6. Migração do cliente para DHCP e reversão

### Migração (feita em 02/12/2026, v3.2.0; evidências em `evidencias/dhcp/`)
1. **Console (Admin):** em DHCP, *Ativar* o escopo na `enp0s8` (pool .100–.150, DNS .10, sem gateway).
2. **Console:** criar a reserva `MAC do Ubuntu → 192.168.100.20`, hostname `servidor-teste`.
3. **Ubuntu (vboxuser):** trocar a conexão para automática:
   ```bash
   nmcli con show                       # conexao ativa: lab-static em 02/12 (apos reiniciar apareceu netplan-enp0s3)
   sudo nmcli con mod "<conexao>" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns ""
   sudo nmcli con up "<conexao>"
   ip -4 addr show enp0s3; resolvectl status enp0s3
   ```
4. **Conferência:** `bash tests/ubuntu/dhcp_cliente.sh` (endereço, máscara, DNS e servidor DHCP) e
   `bash tests/ubuntu/dns_cliente.sh` (resolução por `empresa.test`).

### Uso do DNS interno
O Kea entrega `domain-name-servers = 192.168.100.10`. O Ubuntu resolve `*.empresa.test` pelo BIND. O
nome `seusite.com`, usado na N1, continua no `/etc/hosts` do Ubuntu.

### Reversão para IP fixo
No Ubuntu:
```bash
sudo nmcli con mod "<conexao>" ipv4.method manual ipv4.addresses 192.168.100.20/24 ipv4.dns 192.168.100.10
sudo nmcli con up "<conexao>"
```
No console, a reserva pode continuar, porque não conflita. Para desligar o DHCP: *DHCP → Parar*. O
servidor volta ao estado da N1 sem perder a configuração versionada.

## 7. Coleta do inventário

No **host Windows** (PowerShell), para confirmar vCPU, RAM, discos, NICs e MACs:
```powershell
$vb = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
foreach ($v in "Debian 1","Ubuntu 1","BASE-LAB-DEBIAN") { "== $v"; & $vb showvminfo $v --machinereadable | Select-String '^(cpus|memory|nic\d|macaddress\d|intnet\d|hostonlyadapter\d|"SATA)' }
& $vb --version
```
No **Debian**:
```bash
cat /etc/debian_version; uname -r; ip -br addr; lsblk -o NAME,SIZE,MOUNTPOINT
smbd -V; named -v; kea-dhcp4 -V | head -1; apache2 -v | head -1; python3 -V
```
No **Ubuntu**: `lsb_release -d; ip -br link`.

## 8. Recriação das VMs

**Obtenção das bases em local autorizado** (os discos das VMs não vão para o Git):

| Base | Onde obter | Verificação |
|---|---|---|
| Debian 13 (servidor e base do laboratório) | imagem *netinst* amd64 em https://www.debian.org/distrib/ | conferir o `SHA256SUMS` publicado junto da imagem |
| Ubuntu Desktop 26.04 LTS (cliente) | https://ubuntu.com/download/desktop | conferir o `SHA256SUMS` publicado pela Canonical |
| VirtualBox 7.2.16 | https://www.virtualbox.org/wiki/Downloads | instalador oficial da Oracle |
| Imagem-base do laboratório (`BASE-LAB-DEBIAN`, snapshot `v1`) | construída pela receita `infra/lab/preparar-base.sh` | SHA-256 do disco registrado em `app/lab/config.py` (`D03043C3…F653146B6`) e mostrado no catálogo do console |


1. **Debian:** instalar Debian 13 com 2 vCPU, 4 GiB, os 3 adaptadores da seção 2 e IPs fixos na
   `enp0s8` e na `enp0s9`. Instalar a base da N1 (Apache, vsftpd, Postfix, Dovecot, SSH). Em seguida,
   clonar o repositório e rodar `sudo bash deploy/setup.sh` ([07](07-implantacao-operacao.md)).
2. **Ubuntu:** Ubuntu Desktop, 2 vCPU, 2 GiB, adaptador 1 na rede interna `lab`, IPv4 automático.
   Depois `sudo apt install smbclient remmina remmina-plugin-rdp`. Para instalar pacotes, troque
   temporariamente o adaptador para NAT e volte para `lab` depois.
3. **Base do laboratório:** seguir `infra/lab/preparar-base.sh` (Debian 13 + Xfce + xrdp, usuário
   `aluno`, unidade `lab-primeiro-boot`). Desligar e tirar o snapshot `v1`. O SHA-256 do disco está
   registrado em `app/lab/config.py`.
4. **Agente:** copiar `/home/pedro/lab-agente.key` (cópia temporária criada pelo setup) para o Windows com
   `scp` e rodar `agente/instalar-agente.ps1`. Ele cria `C:\lab-agente` com o `agente_lab.py`, o
   `agente.json` (a partir do `.example`) e a chave legível só pelo usuário atual. Apague a cópia
   temporária no Debian e inicie o agente com
   `Start-Process pyw -ArgumentList '-3','C:\lab-agente\agente_lab.py' -WindowStyle Hidden`
   (sem executar como administrador).

Os discos das VMs **não** são versionados. Este documento e os scripts são a receita de construção.
