#!/bin/bash
# Cliente DNS no Ubuntu (192.168.100.20).
#   bash dns_cliente.sh configurar   -> passa a usar o DNS 192.168.100.10 (NetworkManager), sem apagar o hosts inteiro
#   bash dns_cliente.sh prova        -> roteiro do enunciado (8.1/12.1): consultas, NXDOMAIN, alteracao e restauracao
#   bash dns_cliente.sh desfazer     -> volta a configuracao de DNS anterior (arquivo salvo em ~/evidencias)
SERV=192.168.100.10
ZONA=empresa.test
IF=enp0s3
DIR=~/evidencias; mkdir -p "$DIR"
TS=$(date +%Y%m%d-%H%M%S)
CON=$(nmcli -t -f NAME,DEVICE con show --active | awk -F: -v i="$IF" '$2==i {print $1; exit}')

configurar() {
    [ -n "$CON" ] || { echo "Nenhuma conexao ativa do NetworkManager em $IF."; exit 1; }
    echo "Conexao: $CON"
    nmcli -f ipv4.method,ipv4.addresses,ipv4.dns,ipv4.dns-search,ipv4.ignore-auto-dns con show "$CON" | tee "$DIR/rede-antes-$TS.txt"
    echo "$CON" > "$DIR/rede-antes.conexao"; cp "$DIR/rede-antes-$TS.txt" "$DIR/rede-antes.txt"
    sudo nmcli con mod "$CON" ipv4.dns "$SERV" ipv4.dns-search "$ZONA" ipv4.ignore-auto-dns yes
    sudo nmcli con up "$CON" >/dev/null
    if grep -q "$ZONA" /etc/hosts; then
        sudo cp -a /etc/hosts "/etc/hosts.bak-dns-$TS"
        echo "Entradas de teste em /etc/hosts que mascarariam o DNS (removidas; copia em /etc/hosts.bak-dns-$TS):"
        grep -n "$ZONA" /etc/hosts
        sudo sed -i "/$ZONA/d" /etc/hosts
    else
        echo "/etc/hosts sem entradas de $ZONA (nada a remover)."
    fi
    command -v resolvectl >/dev/null && sudo resolvectl flush-caches 2>/dev/null
    echo "--- DNS em uso agora"
    (command -v resolvectl >/dev/null && resolvectl status "$IF" | grep -E 'DNS Servers|DNS Domain|Current DNS') || nmcli dev show "$IF" | grep DNS
}

desfazer() {
    local con; con=$(cat "$DIR/rede-antes.conexao")
    local dns; dns=$(awk '/ipv4.dns:/ {print $2}' "$DIR/rede-antes.txt"); [ "$dns" = "--" ] && dns=""
    local busca; busca=$(awk '/ipv4.dns-search:/ {print $2}' "$DIR/rede-antes.txt"); [ "$busca" = "--" ] && busca=""
    local ign; ign=$(awk '/ipv4.ignore-auto-dns:/ {print $2}' "$DIR/rede-antes.txt")
    sudo nmcli con mod "$con" ipv4.dns "$dns" ipv4.dns-search "$busca" ipv4.ignore-auto-dns "${ign:-no}"
    sudo nmcli con up "$con" >/dev/null && echo "Configuracao de DNS anterior restaurada em $con."
}

pausa() { echo; echo ">>> $1"; read -r -p ">>> Pressione Enter quando a tarefa aparecer como CONCLUIDA no console... " _; }
cab() { echo; echo "=== $*"; }
flush() { command -v resolvectl >/dev/null && sudo resolvectl flush-caches 2>/dev/null; }

prova() {
    OUT="$DIR/prova-dns-$TS.txt"
    sudo -v
    {
    echo "PROVA DNS - cliente real $(hostname) $(ip -br -4 addr show $IF | awk '{print $3}')  $(date -Is)"
    cab "1. Servidor DNS respondendo (dig @$SERV)"
    dig @$SERV site.$ZONA A +noall +answer
    dig @$SERV $ZONA MX +noall +answer
    dig @$SERV -x $SERV +noall +answer
    echo "--- por TCP:"; dig +tcp @$SERV site.$ZONA A +noall +answer +stats | grep -E 'IN|SERVER'
    cab "2. Resolvedor normal do sistema (sem @servidor) e acesso ao site por nome"
    grep -c "$ZONA" /etc/hosts | sed 's/^/entradas empresa.test em \/etc\/hosts: /'
    getent hosts site.$ZONA
    curl -s -o /dev/null -w 'HTTP %{http_code} de http://site.empresa.test/\n' --max-time 5 http://site.$ZONA/
    cab "3. Resposta negativa (NXDOMAIN no cabecalho)"
    dig @$SERV inexistente.$ZONA A | grep -E 'status:|SERVER'
    } 2>&1 | tee "$OUT"

    pausa "No console: DNS > Registros > crie  demo  A  192.168.100.10  e salve."
    flush
    { cab "4. Alteracao feita pelo console"
      dig @$SERV demo.$ZONA A +noall +answer
      dig @$SERV $ZONA SOA +short | awk '{print "serial agora: "$3}'
      getent hosts demo.$ZONA || echo "resolvedor do sistema ainda nao ve demo (cache?)"; } 2>&1 | tee -a "$OUT"

    pausa "No console: DNS > Registros > REMOVA o registro  demo  (A)."
    flush
    { cab "5. Depois da remocao: demo deve dar NXDOMAIN"
      dig @$SERV demo.$ZONA A | grep -E 'status:'
      getent hosts demo.$ZONA || echo "getent: demo.$ZONA nao resolve (esperado)"; } 2>&1 | tee -a "$OUT"

    pausa "No console: DNS > Versoes > RESTAURE a versao anterior a remocao (a que ainda tinha demo)."
    flush
    { cab "6. Depois da restauracao: demo volta, com serial NOVO"
      dig @$SERV demo.$ZONA A +noall +answer
      dig @$SERV $ZONA SOA +short | awk '{print "serial agora: "$3}'
      getent hosts demo.$ZONA; } 2>&1 | tee -a "$OUT"
    echo; echo "relatorio: $OUT"
}

case "$1" in
    configurar) configurar ;;
    prova) prova ;;
    desfazer) desfazer ;;
    *) echo "uso: bash dns_cliente.sh configurar|prova|desfazer"; exit 2 ;;
esac
