# 07 — Implantação, atualização e operação

Convenção: cada bloco indica **[máquina · usuário]**.

## 1. Pré-requisitos

| Item | Versão usada |
|---|---|
| Debian | 13 (trixie), com a base da N1 já instalada: Apache 2.4, vsftpd, Postfix, Dovecot, OpenSSH |
| Python | 3 do Debian 13 (`python3-venv`) |
| Pacotes instalados pelo setup | `python3-venv quota samba smbclient openssl sudo bind9 bind9-dnsutils kea-dhcp4-server tcpdump` |
| Dependências Python | `requirements.txt` (faixas aceitas) e [`requirements.lock`](../requirements.lock) (versões exatas da implantação: Flask 3.1.3, gunicorn 23.0.0, cryptography 51.0.0, psutil 7.2.2…) |
| Rede | interfaces da [02](02-infraestrutura.md); Internet pela NAT durante a instalação |
| Host | VirtualBox 7.2.x e Python 3 no Windows (para o agente) |

## 2. Implantação a partir de clone limpo

**[Debian · pedro]**
```bash
sudo apt-get install -y git
git clone https://github.com/pedrolucasvilq-ux/console-n2-redes2.git console-n2
cd console-n2
git checkout entrega-n2         # tag de avaliação; conferir com: git describe --tags
sudo bash deploy/setup.sh
```

O setup pede duas coisas, uma única vez:
1. a senha do `ftpuser` (vai para `/etc/console-n2/console.env`);
2. as senhas dos usuários `admin`, `operador` e `leitor` do console (mínimo de 10 caracteres, com letras e números).

| Passo do setup | Faz | Confere |
|---|---|---|
| 1 | pacotes | — |
| 2 | contas `console`, `consolexec`, grupo `smb-usuarios` | `id console consolexec` |
| 3 | para a v2 (porta 5000) e guarda a cópia em `/root/backup-console` | — |
| 4 | código em `/opt/console-n2`, venv, `requirements.lock` | lista de pacotes |
| 5 | `/etc/console-n2`: `console.env`, `segredos.key`, TLS | impressão digital SHA-256 do certificado |
| 6 | scripts `console-*` e sudoers | `visudo -cf`; `sudo -l -U consolexec` |
| 7 | disco loop de 2 GiB com quotas em `/srv/arquivos` | `findmnt`, `quotaon -p` |
| 8 | Samba: backup, remove `[compartilhamento]` aberto, include gerenciado | `testparm: OK` |
| 8b | BIND: opções restritas, zonas iniciais | `named-checkconf: OK`; SOA |
| 8c | Kea: configuração inicial **sem interfaces** (só se ainda não for do console) | `kea-dhcp4 -t: OK` |
| 8d | chave do agente; cópia temporária em `/home/pedro/lab-agente.key` | — |
| 8e | conta `consolessh`, chave do executor, `known_hosts` | `SSH por chave: OK` |
| 9 | migrações e usuários do console; permissões 0660 do banco | `app.cli listar` |
| 10 | unidades systemd e teste de saúde | `active active` e `/saude` com `"worker_ok":true` |

**Agente do laboratório.** Ver o passo 4 da recriação em
[02 §8](02-infraestrutura.md#8-recriação-das-vms).

**Primeira configuração pelo console (Admin):**
1. DNS → *Inicializar*.
2. DHCP → *Ativar* (confirmando que não há outro servidor DHCP na rede `lab`), e depois a reserva do Ubuntu.
3. Samba → grupo `smb-projetos`, usuários `ana`, `bruno`, `carla`, `carga` e compartilhamentos `projetos`, `carga`, `cargacripto`.

**Teste de saúde [Debian · pedro]:**
```bash
systemctl is-active console-web console-worker smbd named kea-dhcp4-server
curl -sk https://127.0.0.1:8443/saude; echo
```

## 3. Versão implantada

| Identificação | Valor |
|---|---|
| Tag de avaliação | **`entrega-n2`**: commit final com código, documentação e evidências. O hash é obtido com `git rev-parse --short entrega-n2` e informado ao professor junto com a URL (um documento não pode conter o hash do próprio commit) |
| Versão da aplicação demonstrada | **3.4.5**, tag `v3.4.5`, commit `65be106`. Os commits entre `v3.4.5` e `entrega-n2` só mudam documentação e evidências |
| Implantada nas VMs | `Debian 1` com v3.4.5 (rodapé e `/saude`); reprodução no clone `Debian-reproducao` a partir de `v3.4.5` (T-DEP) |

Como conferir na máquina:

- **Código:** `git -C ~/console-n2 describe --tags` e `git rev-parse --short HEAD`.
- **Aplicação:** rodapé do menu (`v3.4.5`) e `/saude` → `"versao"`.
- **Banco:** `sudo python3 -c "import sqlite3; print(sqlite3.connect('/var/lib/console-n2/console.db').execute('PRAGMA user_version').fetchone()[0])"` → `5`.

## 4. Atualização

**[Debian · pedro]**
```bash
cd ~/console-n2
# antes: backup da §5
git fetch --tags && git checkout <nova-tag>
sudo bash deploy/setup.sh                           # idempotente: preserva segredos, banco e configs ativas
curl -sk https://127.0.0.1:8443/saude; echo
```
Durante o desenvolvimento, a atualização foi feita pelo pacote `.tgz` (`scp` + `tar` + setup), com o
mesmo efeito.

## 5. Backup

**[Debian · pedro]**
```bash
TS=$(date +%Y%m%d-%H%M%S); D=/root/backup-console/$TS
sudo mkdir -p $D
sudo python3 -c "import sqlite3,sys; s=sqlite3.connect('/var/lib/console-n2/console.db'); d=sqlite3.connect(sys.argv[1]); s.backup(d)" $D/console.db
sudo tar czf $D/etc.tgz /etc/console-n2 /etc/samba/smb.conf /etc/samba/console-shares.conf \
     /etc/bind/zonas /etc/bind/named.conf.local /etc/bind/named.conf.options /etc/kea/kea-dhcp4.conf \
     /etc/ssh/sshd_config.d/99-console.conf /etc/dovecot/conf.d/99-console.conf /etc/vsftpd.conf
sudo chmod -R go-rwx /root/backup-console
```
- O backup contém segredos (`/etc/console-n2`). Ele fica só em `/root` e **nunca** vai para o Git.
- Os arquivos em `/srv/arquivos` (dados dos usuários Samba) são copiados à parte: `sudo tar czf $D/arquivos.tgz /srv/arquivos`.

## Reversão

1. Backup (§5).
2. **[Debian · pedro]**
   ```bash
   cd ~/console-n2 && git checkout <tag-anterior> && sudo bash deploy/setup.sh
   ```
3. **Compatibilidade do banco:** as migrações só **acrescentam** tabelas. Um código anterior ignora as
   tabelas novas e roda sobre o banco atual. Por isso **não** se faz downgrade do esquema. Se for
   necessário voltar o banco inteiro, pare os serviços e restaure:
   ```bash
   sudo systemctl stop console-web console-worker
   sudo cp /root/backup-console/<TS>/console.db /var/lib/console-n2/console.db
   sudo chown console:console /var/lib/console-n2/console.db*; sudo chmod 0660 /var/lib/console-n2/console.db*
   sudo systemctl start console-web console-worker
   ```
4. **Configurações dos serviços:** restaure pela própria interface (*Versões → restaurar*), que valida
   antes de aplicar. Pelo backup, use `tar xzf etc.tgz -C /` seguido do reload do serviço.

## 6. Evidência de reprodução (T-DEP, 14/12/2026)

| Item | Execução |
|---|---|
| Máquina | `Debian-reproducao`: clone completo (`VBoxManage clonevm --mode machine`) da VM `Debian 1`, com o adaptador 2 movido para a rede interna isolada `lab-repro`. A VM original ficou desligada durante o teste (mesmo IP host-only) |
| Limpeza | `systemctl disable --now console-web console-worker`; remoção de `/opt/console-n2`, `/etc/console-n2`, `/var/lib/console-n2`, sudoers, `/usr/local/sbin/console-*` e unidades systemd. Conferido: `/etc/console-n2` inexistente |
| Código | o repositório chegou por um *git bundle* completo (cópia fiel do GitHub privado, com histórico e tags): `git clone console-n2-completo.bundle` → `git checkout v3.4.5` |
| Instalação | `sudo bash deploy/setup.sh 2>&1 \| tee ~/setup.log`: passos 1 a 10 concluídos |
| Resultado | `console-web` e `console-worker` ativos; `/saude` → `{"aplicacao":"ok","banco":"ok","versao":"3.4.5","worker_ok":true,"worker_ultima_coleta_s":2.1}`; `smbd`, `named` e `kea-dhcp4-server` ativos; `pytest` no clone, com dependências instaladas do zero num venv: **84 passed** |
| Evidências | `evidencias/deploy/T-DEP-01` a `T-DEP-04` |

**Validado:** instalação de pacotes, contas técnicas, geração de segredos e TLS, scripts privilegiados e
sudoers, migrações do banco (do zero), usuários iniciais, unidades systemd, saúde do worker e testes
automatizados.

**Continua manual ou fora do teste:**
- a base da N1 (Apache, vsftpd, Postfix, Dovecot, SSH) já existia no clone, porque é pré-requisito;
- as configurações já existentes de BIND, Kea e Samba e o disco de cotas foram **reaproveitadas** pelo setup, que é idempotente e não as sobrescreve;
- as senhas iniciais são digitadas;
- a VM base do laboratório e o agente no Windows não foram reproduzidos;
- a instalação não foi feita a partir do GitHub pela rede, porque o repositório é privado. O bundle é uma cópia byte a byte do mesmo histórico.

## 7. Manual operacional

### Iniciar e parar
| O quê | Como |
|---|---|
| Console | **[Debian]** `sudo systemctl start\|stop\|restart console-web console-worker` |
| Serviços gerenciados | pelo painel (Admin/Operador), que é o caminho preferido porque fica auditado; ou `systemctl` como contingência |
| Agente | **[Windows]** iniciar: `Start-Process pyw -ArgumentList '-3','C:\lab-agente\agente_lab.py' -WindowStyle Hidden`. Parar: `Get-Process pythonw \| Stop-Process`. Conferir: `Get-Process pythonw` |
| Ordem de ligar | Debian → (agente) → Ubuntu. Desligar as VMs pelo sistema, sem salvar o estado |

### Consultar logs
| Fonte | Onde |
|---|---|
| Serviços | painel → aba Logs de cada módulo; ou `journalctl -u <unidade> -n 100` |
| Console | `journalctl -u console-web -u console-worker -n 200` |
| Tarefas | página *Tarefas* (situação, erro, duração) |
| Auditoria | página *Auditoria* (Admin) |
| Samba (full_audit) | `journalctl -t smbd_audit` |
| Agente | `C:\lab-agente\agente.log` |

### Diagnóstico de falhas comuns
| Sintoma | Causa provável | Ação |
|---|---|---|
| Painel com "desatualizado" | worker parado | `systemctl status console-worker`; `/saude` |
| Tarefa parada em "solicitada" | worker parado | iniciar o worker |
| Tarefa "desconhecido" | timeout | aguardar a reconciliação; se persistir, ver logs do worker e o estado real |
| 409 "tarefa aberta" | outra operação no mesmo recurso | aguardar ou ver *Tarefas* |
| Laboratório: "agente indisponível" | `pythonw` não está rodando, ou o firewall | iniciar o agente; checar a regra da porta 8765 |
| Laboratório: 403 da VM | VM sem a marca `lab/papel` | não é instância; remover pelo VirtualBox se for resto de teste |
| Instância não fica "disponível" | sem concessão DHCP ou xrdp | DHCP → Concessões; console da instância no VirtualBox |
| Ubuntu sem IP | DHCP parado ou reserva errada | DHCP → estado/reservas; no Ubuntu, `sudo nmcli con up <conexao>` |
| `ssh`/`scp` do Windows recusado | SSH parado | painel → OpenSSH → Iniciar (não usa SSH) |
| Banco somente leitura | permissão | `sudo chmod 0660 /var/lib/console-n2/console.db*` |

### Restaurar configurações
Painel → módulo → *Versões* → *restaurar*. Isso cria uma nova versão validada. Para o Kea e o Samba
também existem as cópias `.antes-console-<data>` feitas pelo setup.

### Recuperar acesso
| Perdeu | Recuperação |
|---|---|
| Senha de um usuário do console | outro Admin redefine em *Usuários*; ou **[Debian]** (redefine a senha e revoga as sessões) `cd /opt/console-n2 && sudo -u console env CONSOLE_DB=/var/lib/console-n2/console.db venv/bin/python -m app.cli usuario <nome> <Papel>` |
| SSH | painel → OpenSSH → Iniciar; contingência: console da VM no VirtualBox |
| Console inteiro fora | console da VM → `systemctl restart console-web console-worker` → `/saude` |
| Login bloqueado | aguardar 15 min (janela de tentativas) |

### Repetir os testes
| Teste | Onde · usuário | Comando |
|---|---|---|
| Automatizados | Debian ou dev | `python3 -m pytest -q tests` |
| Samba | Ubuntu · vboxuser | `bash prova_samba.sh` e `bash experimento_smb.sh` |
| DNS / DHCP | Ubuntu · vboxuser | `bash dns_cliente.sh`, `bash dhcp_cliente.sh` |
| Base, laboratório | navegador | tabelas de [06](06-testes.md) |

Para levar os scripts ao Ubuntu (que não tem Internet), publique-os temporariamente em
`/srv/portal/arquivos` e baixe com `wget http://192.168.100.10/arquivos/<script>`. Depois do uso, remova
do site.
