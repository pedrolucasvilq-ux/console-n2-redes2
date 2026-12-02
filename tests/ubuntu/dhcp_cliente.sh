#!/bin/bash
# Cliente DHCP no Ubuntu (enp0s3, NetworkManager, conexao "lab-static"). Migracao controlada (8.2).
#   bash dhcp_cliente.sh migrar     -> registra a configuracao atual e passa de IP fixo para DHCP
#   bash dhcp_cliente.sh mostrar    -> endereco, rota, DNS e a concessao (inclui o servidor que respondeu)
#   bash dhcp_cliente.sh renovar    -> pede o endereco de novo (desconecta e reconecta a conexao)
#   bash dhcp_cliente.sh prova      -> roteiro: reserva reconhecida, remocao nao revoga, renovacao muda, restauracao
#   bash dhcp_cliente.sh desfazer   -> volta ao IP fixo anterior (192.168.100.20, DNS 192.168.100.10)
# Use pelo console da VM (janela do VirtualBox): a rede cai por alguns segundos na migracao e nas renovacoes.
IF=enp0s3
DIR=~/evidencias; mkdir -p "$DIR"
TS=$(date +%Y%m%d-%H%M%S)
CON=$(nmcli -t -f NAME,DEVICE con show --active | awk -F: -v i="$IF" '$2==i {print $1; exit}')
[ -n "$CON" ] || CON=lab-static

mostrar() {
    echo "--- $(date -Is)  conexao=$CON  MAC=$(cat /sys/class/net/$IF/address)"
    ip -br -4 addr show "$IF"
    echo "rota: $(ip route | tr '\n' ';')"
    nmcli -g ipv4.method con show "$CON" | sed 's/^/metodo: /'
    nmcli -f DHCP4 dev show "$IF" | grep -E 'dhcp_server_identifier|ip_address|dhcp_lease_time|domain_name_servers|domain_name |expiry|routers' \
        || echo "(sem concessao DHCP: IP fixo)"
    (command -v resolvectl >/dev/null && resolvectl status "$IF" | grep -E 'Current DNS|DNS Servers|DNS Domain') || true
    getent hosts site.empresa.test | sed 's/^/resolve site: /'
}

migrar() {
    sudo -v || exit 1
    nmcli con show "$CON" | grep -E '^ipv4\.(method|addresses|gateway|dns|dns-search|ignore-auto-dns):' | tee "$DIR/dhcp-antes-$TS.txt"
    cp "$DIR/dhcp-antes-$TS.txt" "$DIR/dhcp-antes.txt"
    echo "configuracao anterior registrada em $DIR/dhcp-antes-$TS.txt"
    sudo nmcli con mod "$CON" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns "" ipv4.dns-search "" ipv4.ignore-auto-dns no
    sudo nmcli con up "$CON" >/dev/null && sleep 3
    mostrar | tee "$DIR/dhcp-depois-$TS.txt"
}

renovar() { sudo nmcli con down "$CON" >/dev/null; sleep 1; sudo nmcli con up "$CON" >/dev/null; sleep 3; mostrar; }

desfazer() {
    sudo nmcli con mod "$CON" ipv4.method manual ipv4.addresses 192.168.100.20/24 ipv4.gateway "" \
        ipv4.dns 192.168.100.10 ipv4.dns-search empresa.test ipv4.ignore-auto-dns yes
    sudo nmcli con up "$CON" >/dev/null && mostrar
}

pausa() { echo; echo ">>> $1"; read -r -p ">>> Pressione Enter quando a tarefa aparecer como CONCLUIDA no console... " _; }

prova() {
    sudo -v || exit 1
    OUT="$DIR/prova-dhcp-$TS.txt"
    { echo "PROVA DHCP - cliente $(hostname)"; echo; echo "=== 1. Estado atual (deve ser .20 pela reserva)"; mostrar; } 2>&1 | tee "$OUT"
    pausa "No console: DHCP > Reservas > REMOVA a reserva do Ubuntu."
    { echo; echo "=== 2. Reserva removida, SEM renovar: a concessao continua (.20) ate o cliente pedir de novo"; mostrar; } 2>&1 | tee -a "$OUT"
    echo; read -r -p ">>> Enter para RENOVAR agora (o Ubuntu pede o endereco de novo)... " _
    { echo; echo "=== 3. Depois de renovar: sem reserva, recebe IP da faixa dinamica (.100-.150)"; renovar; } 2>&1 | tee -a "$OUT"
    pausa "No console: DHCP > Versoes > RESTAURE a versao que tinha a reserva do Ubuntu."
    echo; read -r -p ">>> Enter para RENOVAR de novo... " _
    { echo; echo "=== 4. Reserva restaurada + renovacao: volta a .20"; renovar; } 2>&1 | tee -a "$OUT"
    echo; echo "relatorio: $OUT"
}

case "$1" in
    migrar) migrar ;; mostrar) mostrar ;; renovar) renovar ;; prova) prova ;; desfazer) desfazer ;;
    *) echo "uso: bash dhcp_cliente.sh migrar|mostrar|renovar|prova|desfazer"; exit 2 ;;
esac
