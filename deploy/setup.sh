#!/bin/bash
# Instala/atualiza o console-n2 v3 no Debian. Idempotente: pode ser executado de novo para atualizar.
# Executar no Debian, a partir da pasta do pacote:   sudo bash deploy/setup.sh
# Maquina: Debian (servidor-debian, 192.168.100.10). Usuario: qualquer administrador com sudo.
set -euo pipefail
umask 022

ORIGEM="$(cd "$(dirname "$0")/.." && pwd)"
DESTINO=/opt/console-n2
DADOS=/var/lib/console-n2
ETC=/etc/console-n2
IMG=/var/lib/samba-console/arquivos.img
BASE=/srv/arquivos
GER=/etc/samba/console-shares.conf
TS=$(date +%Y%m%d-%H%M%S)

passo() { echo; echo "==> $*"; }
[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo."; exit 1; }
grep -q 'ID=debian' /etc/os-release || { echo "Este script e para o Debian."; exit 1; }

passo "1/10 Pacotes do sistema"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv quota samba smbclient openssl sudo bind9 bind9-dnsutils kea-dhcp4-server tcpdump >/dev/null
echo "ok"

passo "2/10 Contas tecnicas (console = web sem sudo; consolexec = worker com sudo restrito)"
getent group console >/dev/null || groupadd --system console
id console >/dev/null 2>&1 || useradd --system --gid console --home-dir "$DADOS" --no-create-home --shell /usr/sbin/nologin console
id consolexec >/dev/null 2>&1 || useradd --system --gid console --home-dir "$DADOS" --no-create-home --shell /usr/sbin/nologin consolexec
usermod -aG systemd-journal consolexec
getent group smb-usuarios >/dev/null || groupadd smb-usuarios
id console consolexec

passo "3/10 Parar a versao antiga (porta 5000, debug ligado) e guardar copia"
if systemctl list-unit-files console-n2.service >/dev/null 2>&1 && systemctl cat console-n2.service >/dev/null 2>&1; then
    systemctl disable --now console-n2.service 2>/dev/null || true
    mv /etc/systemd/system/console-n2.service "/root/console-n2.service.v2-$TS" 2>/dev/null || true
    systemctl daemon-reload
    echo "servico console-n2 (v2) parado e desativado"
fi
if [ -d "$DESTINO" ] && [ ! -f "$DESTINO/wsgi.py" ]; then
    mkdir -p /root/backup-console
    mv "$DESTINO" "/root/backup-console/console-n2-v2-$TS"
    chmod -R go-rwx /root/backup-console
    echo "versao 2 movida para /root/backup-console/console-n2-v2-$TS (inclui a chave ssh_keys/id_console: guardada so para root)"
fi

passo "4/10 Codigo e ambiente Python em $DESTINO"
mkdir -p "$DESTINO"
rm -rf "$DESTINO/app"
cp -a "$ORIGEM/app" "$ORIGEM/wsgi.py" "$ORIGEM/requirements.txt" "$DESTINO/"
[ -x "$DESTINO/venv/bin/gunicorn" ] || { rm -rf "$DESTINO/venv"; python3 -m venv "$DESTINO/venv"; }
"$DESTINO/venv/bin/pip" install -q --upgrade pip
"$DESTINO/venv/bin/pip" install -q -r "$DESTINO/requirements.txt"
"$DESTINO/venv/bin/pip" freeze > "$DESTINO/requirements.lock"
chown -R root:root "$DESTINO"; chmod -R u=rwX,go=rX "$DESTINO"
cat "$DESTINO/requirements.lock"

passo "5/10 Configuracao e segredos em $ETC (fora do Git)"
install -d -o root -g console -m 0750 "$ETC" "$ETC/tls"
install -d -o console -g console -m 2770 "$DADOS"
if [ ! -f "$ETC/console.env" ]; then
    SK=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
    read -r -s -p "Senha do usuario FTP de teste (ftpuser) do vsftpd: " FTPS; echo
    sed -e "s|^CONSOLE_SECRET_KEY=.*|CONSOLE_SECRET_KEY=$SK|" -e "s|^FTP_SENHA=.*|FTP_SENHA=$FTPS|" \
        "$ORIGEM/config/console.env.example" > "$ETC/console.env"
    unset FTPS SK
fi
[ -f "$ETC/segredos.key" ] || "$DESTINO/venv/bin/python" -c \
    'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())' > "$ETC/segredos.key"
if [ ! -f "$ETC/tls/console.key" ]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 825 -subj "/CN=console.empresa.test" \
        -addext "subjectAltName=DNS:console.empresa.test,IP:192.168.100.10,IP:192.168.56.10" \
        -keyout "$ETC/tls/console.key" -out "$ETC/tls/console.crt" 2>/dev/null
fi
chown root:console "$ETC/console.env" "$ETC/segredos.key" "$ETC/tls/console.key" "$ETC/tls/console.crt"
chmod 0640 "$ETC/console.env" "$ETC/segredos.key" "$ETC/tls/console.key"; chmod 0644 "$ETC/tls/console.crt"
openssl x509 -in "$ETC/tls/console.crt" -noout -subject -fingerprint -sha256

passo "6/10 Executores privilegiados e sudoers"
install -o root -g root -m 0755 "$ORIGEM/infra/sbin/console-samba" /usr/local/sbin/console-samba
install -o root -g root -m 0755 "$ORIGEM/infra/sbin/console-sistema" /usr/local/sbin/console-sistema
install -o root -g root -m 0755 "$ORIGEM/infra/sbin/console-dns" /usr/local/sbin/console-dns
install -o root -g root -m 0755 "$ORIGEM/infra/sbin/console-dhcp" /usr/local/sbin/console-dhcp
install -o root -g root -m 0755 "$ORIGEM/infra/sbin/console-base" /usr/local/sbin/console-base
install -o root -g root -m 0755 "$ORIGEM/infra/sbin/console-ssh-op" /usr/local/sbin/console-ssh-op
install -o root -g root -m 0440 "$ORIGEM/infra/sudoers/console-n2" /etc/sudoers.d/console-n2.novo
if visudo -cf /etc/sudoers.d/console-n2.novo; then mv /etc/sudoers.d/console-n2.novo /etc/sudoers.d/console-n2
else rm -f /etc/sudoers.d/console-n2.novo; echo "sudoers invalido; abortando"; exit 1; fi
sudo -l -U consolexec | tail -3

passo "7/10 Disco de arquivos com cotas ($IMG -> $BASE, 2 GiB, ext4 usrquota/grpquota)"
if ! findmnt -n "$BASE" >/dev/null; then
    install -d -m 0700 "$(dirname "$IMG")"
    if [ ! -f "$IMG" ]; then
        fallocate -l 2G "$IMG"
        mkfs.ext4 -q -F -L arquivos -O quota -E quotatype=usrquota:grpquota "$IMG"
    fi
    mkdir -p "$BASE"
    grep -q "^$IMG " /etc/fstab || echo "$IMG $BASE ext4 loop,usrquota,grpquota,nodev,nosuid,noexec 0 2" >> /etc/fstab
    systemctl daemon-reload
    mount "$BASE"
fi
quotaon -ug "$BASE" 2>/dev/null || true
chown root:smb-usuarios "$BASE"; chmod 0750 "$BASE"
findmnt "$BASE"; quotaon -pug "$BASE" || true

passo "8/10 Samba: copia de seguranca, remocao do compartilhamento aberto e include gerenciado"
cp -a /etc/samba/smb.conf "/etc/samba/smb.conf.antes-console-$TS"
python3 - <<'PY'
import re
p = '/etc/samba/smb.conf'
linhas = open(p).read().splitlines()
saida, pular = [], False
for l in linhas:
    m = re.match(r'\s*\[([^\]]+)\]', l)
    if m:
        # [compartilhamento] nao tinha "valid users": qualquer usuario Samba entrava e gravava. Removido.
        pular = m.group(1).strip().lower() == 'compartilhamento'
    if not pular:
        saida.append(l)
inc = 'include = /etc/samba/console-shares.conf'
if not any(x.strip() == inc for x in saida):
    saida += ['', '# Compartilhamentos gerenciados pelo console-n2 (nao editar o arquivo incluido)', inc]
open(p, 'w').write('\n'.join(saida) + '\n')
PY
[ -f "$GER" ] || printf '# Gerado pelo console-n2 - versao 0 (vazia).\n' > "$GER"
chmod 0644 "$GER"
testparm -s --suppress-prompt /etc/samba/smb.conf >/dev/null 2>/tmp/testparm.$$ && grep -q 'Loaded services file OK' /tmp/testparm.$$ \
    && echo "testparm: OK" || { cat /tmp/testparm.$$; echo "testparm falhou; restaurando smb.conf"; cp -a "/etc/samba/smb.conf.antes-console-$TS" /etc/samba/smb.conf; exit 1; }
rm -f /tmp/testparm.$$
systemctl is-active --quiet smbd && smbcontrol smbd reload-config || systemctl restart smbd nmbd
systemctl is-active smbd

passo "8b/10 DNS (BIND 9): opcoes restritas a rede do laboratorio e zonas gerenciadas"
install -d -o root -g bind -m 0755 /etc/bind/zonas
if ! grep -q 'console-n2' /etc/bind/named.conf.options; then
    cp -a /etc/bind/named.conf.options "/etc/bind/named.conf.options.antes-console-$TS"
    install -o root -g bind -m 0644 "$ORIGEM/infra/bind/named.conf.options" /etc/bind/named.conf.options
fi
if ! grep -q 'empresa.test' /etc/bind/named.conf.local; then
    cp -a /etc/bind/named.conf.local "/etc/bind/named.conf.local.antes-console-$TS"
    install -o root -g bind -m 0644 "$ORIGEM/infra/bind/named.conf.local" /etc/bind/named.conf.local
fi
for z in db.empresa.test db.192.168.100; do   # zonas minimas (serial 1) so na primeira instalacao
    [ -f "/etc/bind/zonas/$z" ] || install -o root -g bind -m 0644 "$ORIGEM/infra/bind/$z.inicial" "/etc/bind/zonas/$z"
done
named-checkconf -z >/dev/null && echo "named-checkconf: OK"
systemctl enable --now named >/dev/null 2>&1 || true
systemctl reload-or-restart named
sleep 2; systemctl is-active named
dig @127.0.0.1 +short empresa.test SOA

passo "8c/10 DHCP (Kea): instalado SEM interfaces; a ativacao na enp0s8 e feita pelo console apos verificar o segmento"
KEAU=$(stat -c %U /var/lib/kea)
# So instala a configuracao inicial se o Kea ainda nao foi ativado pelo console (a ativa contem enp0s8).
if ! grep -qE 'console-n2|enp0s8' /etc/kea/kea-dhcp4.conf 2>/dev/null; then
    [ -f /etc/kea/kea-dhcp4.conf ] && cp -a /etc/kea/kea-dhcp4.conf "/etc/kea/kea-dhcp4.conf.antes-console-$TS"
    install -o root -g "$KEAU" -m 0640 "$ORIGEM/infra/kea/kea-dhcp4.conf.inicial" /etc/kea/kea-dhcp4.conf
fi
runuser -u "$KEAU" -- kea-dhcp4 -t /etc/kea/kea-dhcp4.conf >/dev/null && echo "kea-dhcp4 -t (como $KEAU): OK"
systemctl enable --now kea-dhcp4-server >/dev/null 2>&1 || true
systemctl restart kea-dhcp4-server; sleep 2; systemctl is-active kea-dhcp4-server

passo "8d/10 Laboratorio virtual: chave compartilhada com o agente do Windows"
grep -q '^LAB_AGENTE_URL=' "$ETC/console.env" || printf '\nLAB_AGENTE_URL=http://192.168.56.1:8765\nLAB_AGENTE_CHAVE=%s/lab-agente.key\n' "$ETC" >> "$ETC/console.env"
if [ ! -f "$ETC/lab-agente.key" ]; then
    python3 -c 'import secrets; print(secrets.token_hex(32))' > "$ETC/lab-agente.key"
    chown root:console "$ETC/lab-agente.key"; chmod 0640 "$ETC/lab-agente.key"
    DONO=${SUDO_USER:-root}
    install -o "$DONO" -m 0600 "$ETC/lab-agente.key" "/home/$DONO/lab-agente.key" 2>/dev/null || true
    echo "Chave nova gerada. Copia temporaria para levar ao Windows: /home/$DONO/lab-agente.key (apague depois do scp)."
else
    echo "Chave do agente ja existe (mantida)."
fi

passo "8e/10 Base: conta SSH restrita (chave do executor + comando forcado) e caixas de teste"
grep -q '^CONSOLE_CAIXAS=' "$ETC/console.env" || printf '\n# Caixas de teste por usuario do console (Admin NAO le qualquer caixa)\nCONSOLE_CAIXAS=admin=pedro;operador=suporte\n' >> "$ETC/console.env"
grep -qE '^Include /etc/ssh/sshd_config.d/\*\.conf' /etc/ssh/sshd_config || echo "ATENCAO: sshd_config sem Include de sshd_config.d (MaxAuthTries pelo console nao tera efeito)"
id consolessh >/dev/null 2>&1 || useradd --system --home-dir /var/lib/consolessh --no-create-home --shell /bin/sh consolessh
passwd -l consolessh >/dev/null 2>&1 || true
install -d -o consolexec -g console -m 0700 "$DADOS/ssh"
[ -f "$DADOS/ssh/id_ed25519" ] || runuser -u consolexec -- ssh-keygen -q -t ed25519 -N '' -C 'console-n2 executor' -f "$DADOS/ssh/id_ed25519"
install -d -o root -g root -m 0755 /var/lib/consolessh /var/lib/consolessh/.ssh
printf 'restrict,command="/usr/local/sbin/console-ssh-op",from="192.168.100.10,127.0.0.1" %s\n' "$(cat "$DADOS/ssh/id_ed25519.pub")" > /var/lib/consolessh/.ssh/authorized_keys
chmod 0644 /var/lib/consolessh/.ssh/authorized_keys
ssh-keyscan -t ed25519 192.168.100.10 2>/dev/null > "$DADOS/ssh/known_hosts"
chown consolexec:console "$DADOS/ssh/known_hosts"; chmod 0644 "$DADOS/ssh/known_hosts"
ssh-keygen -l -f "$DADOS/ssh/known_hosts"
runuser -u consolexec -- ssh -i "$DADOS/ssh/id_ed25519" -o UserKnownHostsFile="$DADOS/ssh/known_hosts" -o StrictHostKeyChecking=yes \
    -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=5 consolessh@192.168.100.10 identidade && echo "SSH por chave: OK" || echo "ATENCAO: teste SSH por chave falhou"

passo "9/10 Banco de dados (migracoes) e usuarios do console"
cd "$DESTINO"
runuser -u console -- env CONSOLE_DB="$DADOS/console.db" venv/bin/python -m app.cli migrar
if ! runuser -u console -- env CONSOLE_DB="$DADOS/console.db" venv/bin/python -m app.cli listar | grep -q 'Admin'; then
    echo "Defina as senhas dos tres perfis (minimo 10 caracteres, com letras e numeros):"
    for par in "admin Admin" "operador Operador" "leitor Leitor"; do
        runuser -u console -- env CONSOLE_DB="$DADOS/console.db" venv/bin/python -m app.cli usuario $par
    done
fi
runuser -u console -- env CONSOLE_DB="$DADOS/console.db" venv/bin/python -m app.cli listar
# web (console) e worker (consolexec) compartilham o banco pelo grupo `console`: arquivos 0660
chown console:console "$DADOS"/console.db*
chmod 0660 "$DADOS"/console.db*

passo "10/10 Servicos systemd e teste de saude"
install -o root -g root -m 0644 "$ORIGEM/infra/systemd/console-web.service" "$ORIGEM/infra/systemd/console-worker.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now console-web console-worker >/dev/null
systemctl restart console-web console-worker
sleep 8
systemctl is-active console-web console-worker
curl -sk --max-time 5 https://127.0.0.1:8443/saude; echo
echo
echo "Pronto. Acesse pelo navegador do Ubuntu ou do Windows: https://192.168.100.10:8443"
echo "(certificado autoassinado: o navegador vai avisar; confira a impressao digital SHA-256 mostrada no passo 5)"
