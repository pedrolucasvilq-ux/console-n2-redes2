#!/bin/bash
# Experimento (secao 8.5): leitura e escrita concorrentes no Samba, com e sem criptografia SMB3.
#
# Hipotese: a vazao agregada cresce menos que linearmente com o numero de clientes simultaneos e satura
# (limitada pelo disco virtual e pela CPU das VMs); exigir criptografia SMB3 (smb encrypt = required)
# reduz a vazao, com efeito maior na escrita.
#
# Metodo: no Ubuntu, N = 1, 2, 4, 8 sessoes smbclient simultaneas, cada uma grava (put) e depois le (get)
# um arquivo de TAM_MIB; 3 repeticoes por ponto; compartilhamentos "carga" (smb encrypt = off) e
# "cargacripto" (smb encrypt = required), ambos com escrita so para o usuario "carga".
# Metricas: tempo de parede da rodada, vazao agregada (MiB/s) = N*TAM / tempo, falhas.
# Durante a execucao, acompanhe CPU/memoria do Debian no painel (Visao geral).
#
# Uso (no Ubuntu):  bash experimento_smb.sh
SERV=192.168.100.10
TAM_MIB=${TAM_MIB:-32}
REPS=${REPS:-3}
NIVEIS=${NIVEIS:-"1 2 4 8"}
TS=$(date +%Y%m%d-%H%M%S)
DIR=~/evidencias; mkdir -p "$DIR"
CSV="$DIR/experimento-smb-$TS.csv"
TMP=$(mktemp -d); chmod 700 "$TMP"; trap 'rm -rf "$TMP"' EXIT

read -r -s -p "Senha SMB do usuario carga: " S; echo
printf 'username = carga\npassword = %s\ndomain = WORKGROUP\n' "$S" > "$TMP/cred"; chmod 600 "$TMP/cred"; unset S
head -c $((TAM_MIB*1024*1024)) /dev/urandom > "$TMP/dados.bin"

echo "compartilhamento,criptografia,operacao,clientes,repeticao,tempo_s,vazao_agregada_mibs,falhas" > "$CSV"
echo "Experimento SMB  $(date -Is)  cliente=$(hostname)  arquivo=${TAM_MIB}MiB  reps=$REPS  niveis=$NIVEIS"

rodada() {  # rodada <comp> <op> <n>  -> "tempo falhas"
    local comp=$1 op=$2 n=$3 pids=() i falhas=0 t0 t1 cmd
    t0=$(date +%s.%N)
    for ((i=1; i<=n; i++)); do
        if [ "$op" = escrita ]; then cmd="put $TMP/dados.bin c$i.bin"; else cmd="get c$i.bin /dev/null"; fi
        smbclient "//$SERV/$comp" -A "$TMP/cred" -m SMB3 -c "$cmd" > "$TMP/log.$i" 2>&1 &
        pids+=($!)
    done
    for ((i=1; i<=n; i++)); do
        if ! wait "${pids[$((i-1))]}" || grep -q NT_STATUS "$TMP/log.$i"; then falhas=$((falhas+1)); fi
    done
    t1=$(date +%s.%N)
    rm -f "$TMP"/log.*
    awk -v a="$t0" -v b="$t1" -v f="$falhas" 'BEGIN { printf "%.3f %d\n", b - a, f }'
}

for comp in carga cargacripto; do
    cripto=$([ "$comp" = carga ] && echo off || echo required)
    for n in $NIVEIS; do
        for ((r=1; r<=REPS; r++)); do
            for op in escrita leitura; do
                read -r t f < <(rodada "$comp" "$op" "$n")
                v=$(awk -v n="$n" -v m="$TAM_MIB" -v t="$t" 'BEGIN { printf "%.1f", n * m / t }')
                printf '%s,%s,%s,%d,%d,%.3f,%.1f,%d\n' "$comp" "$cripto" "$op" "$n" "$r" "$t" "$v" "$f" | tee -a "$CSV"
            done
        done
        smbclient "//$SERV/$comp" -A "$TMP/cred" -m SMB3 -c "$(for ((i=1;i<=n;i++)); do printf 'rm c%d.bin; ' "$i"; done)" >/dev/null 2>&1
    done
done

echo
echo "RESUMO (media de $REPS repeticoes, vazao agregada em MiB/s)"
awk -F, 'NR>1 { k=$2" "$3" N="$4; s[k]+=$7; c[k]++; f[k]+=$8 }
         END { for (k in s) printf "%-26s %8.1f MiB/s  falhas=%d\n", k, s[k]/c[k], f[k] }' "$CSV" | sort -k1,1 -k2,2 -t' ' -V
echo "CSV: $CSV"
