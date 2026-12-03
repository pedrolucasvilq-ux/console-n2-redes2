#!/bin/bash
# Prepara a imagem-base do laboratorio virtual (executar DENTRO da VM BASE-LAB-DEBIAN, uma vez, com sudo).
#   sudo bash preparar-base.sh
# Instala o desktop remoto (xrdp + Xfce), a personalizacao de primeira inicializacao e limpa identidade/segredos.
# Ao final a VM e DESLIGADA. Depois disso a base nao e mais ligada: novas versoes = nova imagem.
set -euo pipefail
VERSAO="${VERSAO:-1}"
[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo."; exit 1; }

echo "==> 1/6 Rede: enp0s3 por DHCP (na base: NAT para baixar pacotes; no clone: IP do Kea na rede interna 'lab')"
if systemctl is-active --quiet NetworkManager; then
    # O NetworkManager gerencia a rede (instalado com o Xfce). Perfil fixo e persistente para a enp0s3.
    nmcli -t -f NAME con show | grep -qx lab || \
        nmcli con add type ethernet ifname enp0s3 con-name lab ipv4.method auto ipv6.method disabled \
            connection.autoconnect yes connection.autoconnect-priority 100 ipv4.dhcp-send-hostname yes >/dev/null
    nmcli con up lab >/dev/null
elif ! grep -q 'iface enp0s3 inet dhcp' /etc/network/interfaces; then
    printf '\nallow-hotplug enp0s3\niface enp0s3 inet dhcp\n' >> /etc/network/interfaces
    ifup enp0s3 || true
fi
sleep 3
ip -br -4 addr show enp0s3
getent hosts deb.debian.org >/dev/null || { echo "ERRO: sem internet pela enp0s3 (NAT). Verifique a placa 1 da VM."; exit 1; }

echo "==> 2/6 Pacotes (xrdp, xorgxrdp)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq xrdp xorgxrdp ssl-cert >/dev/null
adduser xrdp ssl-cert >/dev/null
systemctl enable xrdp xrdp-sesman >/dev/null
echo "xfce4-session" > /etc/skel/.xsession
install -o aluno -g aluno -m 0644 /etc/skel/.xsession /home/aluno/.xsession

echo "==> 3/6 Personalizacao de primeira inicializacao"
cat > /usr/local/sbin/lab-primeiro-boot <<'EOF'
#!/bin/bash
# Executa uma vez em cada instancia clonada. Le os dados da instancia no serial DMI definido pelo agente
# (VBoxInternal/Devices/pcbios/0/Config/DmiSystemSerial = "lab:<hostname>:<senha em base64>"),
# legivel so pelo root no convidado. Gera identidade propria e define a credencial do aluno.
set -u
MARCA=/var/lib/lab-primeiro-boot.feito
LOG=/var/log/lab-primeiro-boot.log
[ -e "$MARCA" ] && exit 0
DADOS=$(cat /sys/class/dmi/id/product_serial 2>/dev/null || true)
case "$DADOS" in
    lab:*) ;;
    *) echo "$(date -Is) sem dados de instancia no DMI; nada alterado" >> "$LOG"; exit 0 ;;
esac
HOST=$(echo "$DADOS" | cut -d: -f2)
SENHA=$(echo "$DADOS" | cut -d: -f3- | base64 -d 2>/dev/null || true)
if ! [[ "$HOST" =~ ^[a-z0-9][a-z0-9-]{0,30}$ ]] || [ ${#SENHA} -lt 10 ]; then
    echo "$(date -Is) dados de instancia invalidos; nada alterado" >> "$LOG"; exit 1
fi
echo "$HOST" > /etc/hostname
hostname "$HOST"
sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t$HOST/" /etc/hosts
rm -f /etc/ssh/ssh_host_*
ssh-keygen -A >/dev/null 2>&1
make-ssl-cert generate-default-snakeoil --force-overwrite >/dev/null 2>&1
echo "aluno:$SENHA" | chpasswd
usermod -U aluno 2>/dev/null || true
touch "$MARCA"
echo "$(date -Is) instancia $HOST personalizada (hostname, chaves SSH, certificado xrdp, senha do aluno)" >> "$LOG"
EOF
chmod 0755 /usr/local/sbin/lab-primeiro-boot
cat > /etc/systemd/system/lab-primeiro-boot.service <<'EOF'
[Unit]
Description=Personalizacao da instancia do laboratorio (primeira inicializacao)
DefaultDependencies=no
After=local-fs.target systemd-remount-fs.service
Before=network-pre.target ssh.service xrdp.service
Wants=network-pre.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/lab-primeiro-boot
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
systemctl enable lab-primeiro-boot >/dev/null

echo "==> 4/6 Identificacao da imagem"
cat > /etc/lab-imagem <<EOF
imagem=debian13-xfce-xrdp
versao=$VERSAO
preparada_em=$(date -Is)
desktop_remoto=xrdp (RDP, porta 3389)
persistencia=persistente por instancia: dados em /home/aluno ficam no disco da instancia ate a exclusao
EOF

echo "==> 5/6 Limpeza de identidade, segredos e dados pessoais"
truncate -s 0 /etc/machine-id          # cada clone gera um machine-id novo no primeiro boot
rm -f /var/lib/dbus/machine-id && ln -s /etc/machine-id /var/lib/dbus/machine-id
rm -f /etc/ssh/ssh_host_*              # regeneradas por instancia
rm -f /var/lib/dhcp/*.leases /var/lib/NetworkManager/*.lease /var/lib/NetworkManager/internal-*
rm -rf /home/aluno/.ssh /root/.ssh /home/aluno/.cache/* /tmp/* /var/tmp/*
: > /home/aluno/.bash_history; : > /root/.bash_history 2>/dev/null || true
rm -f /var/lib/lab-primeiro-boot.feito /var/log/lab-primeiro-boot.log
usermod -L aluno                       # senha temporaria da instalacao deixa de valer; cada clone recebe a sua
gpasswd -d aluno sudo >/dev/null 2>&1 || true   # usuario do desktop nao e administrador
apt-get clean
journalctl --rotate >/dev/null 2>&1 && journalctl --vacuum-time=1s >/dev/null 2>&1 || true

echo "==> 6/6 Pronto. Imagem versao $VERSAO. Desligando em 5 s (a base nao deve ser ligada de novo)."
cat /etc/lab-imagem
sync; sleep 5; systemctl poweroff
