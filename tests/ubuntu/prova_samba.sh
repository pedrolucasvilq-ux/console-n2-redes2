#!/bin/bash
# Prova no CLIENTE REAL (Ubuntu 192.168.100.20) do servico exclusivo (opcao 9): acesso permitido/negado e cotas.
# Uso (no Ubuntu):  bash prova_samba.sh
# Pre-requisitos (criados pelo console): compartilhamento "projetos" (leitura: bruno; escrita: @smb-projetos),
# usuarios ana (grupo smb-projetos, cota 5/10 MiB), bruno e carla (sem acesso).
SERV=192.168.100.10
COMP=projetos
TS=$(date +%Y%m%d-%H%M%S)
DIR=~/evidencias; mkdir -p "$DIR"
OUT="$DIR/prova-samba-$TS.txt"
TMP=$(mktemp -d); chmod 700 "$TMP"; trap 'rm -rf "$TMP"' EXIT

cred() {  # cria arquivo de credenciais temporario (0600); a senha nao aparece na tela nem no relatorio
    local u=$1; local s
    read -r -s -p "Senha SMB de $u: " s; echo
    printf 'username = %s\npassword = %s\ndomain = WORKGROUP\n' "$u" "$s" > "$TMP/$u"; chmod 600 "$TMP/$u"
}
smb() {  # smb <usuario> <comandos>  -> imprime status
    smbclient "//$SERV/$COMP" -A "$TMP/$1" -m SMB3 -c "$2" 2>&1
}
caso() {  # caso <id> <descricao> <esperado> <usuario> <comandos>
    local saida status r
    saida=$(smb "$4" "$5"); r=$?
    status=$(grep -oE 'NT_STATUS_[A-Z_]+' <<<"$saida" | sort -u | tr '\n' ' ')
    if [ $r -eq 0 ] && [ -z "$status" ]; then obtido=PERMITIDO; else obtido=NEGADO; fi
    [ "$obtido" = "$3" ] && veredito=OK || veredito=DIVERGENTE
    printf '%-4s %-55s esperado=%-9s obtido=%-9s %s %s\n' "$1" "$2" "$3" "$obtido" "$veredito" "$status" | tee -a "$OUT"
}

{
echo "PROVA SAMBA (opcao 9) - cliente real"
echo "data: $(date -Is)  cliente: $(hostname) $(ip -br -4 addr show enp0s3 | awk '{print $3}')  servidor: $SERV"
echo "smbclient: $(smbclient --version)"
echo "--- compartilhamentos anunciados (anonimo, so listagem)"
smbclient -L "//$SERV" -N -m SMB3 2>&1 | grep -E 'Disk|NT_STATUS' || true
echo "--- casos"
} | tee "$OUT"

cred ana; cred bruno; cred carla
printf 'username = ana\npassword = senha-errada-de-proposito\n' > "$TMP/errada"; chmod 600 "$TMP/errada"
echo "arquivo de teste $TS" > "$TMP/teste.txt"

caso P1 "ana (grupo smb-projetos) grava arquivo"              PERMITIDO ana   "put $TMP/teste.txt prova-ana-$TS.txt"
caso P2 "bruno (somente leitura) lista e le o arquivo da ana" PERMITIDO bruno "ls; get prova-ana-$TS.txt $TMP/lido.txt"
caso N1 "bruno (somente leitura) tenta gravar"                NEGADO    bruno "put $TMP/teste.txt prova-bruno-$TS.txt"
caso N2 "carla (sem permissao) tenta listar"                  NEGADO    carla "ls"
caso N3 "ana com senha errada"                                NEGADO    errada "ls"
cmp -s "$TMP/teste.txt" "$TMP/lido.txt" && echo "     integridade: conteudo lido pelo bruno == gravado pela ana (OK)" | tee -a "$OUT"

echo "--- cotas da ana (flexivel 5 MiB, rigida 10 MiB)" | tee -a "$OUT"
head -c $((7*1024*1024)) /dev/urandom > "$TMP/7m.bin"
head -c $((6*1024*1024)) /dev/urandom > "$TMP/6m.bin"
caso Q1 "ana grava 7 MiB (passa da cota flexivel, abaixo da rigida)" PERMITIDO ana "put $TMP/7m.bin cota-7m-$TS.bin"
echo "     -> agora o console mostra a ana 'acima da cota flexivel' (aba Usuarios, grupos e cotas)" | tee -a "$OUT"
caso Q2 "ana grava mais 6 MiB (total 13 MiB > cota rigida 10)"    NEGADO    ana "put $TMP/6m.bin cota-6m-$TS.bin"

echo "--- limpeza (remove os arquivos de cota; mantem prova-ana)" | tee -a "$OUT"
smb ana "rm cota-7m-$TS.bin; rm cota-6m-$TS.bin" >/dev/null 2>&1 || true
echo "relatorio: $OUT"
grep -c DIVERGENTE "$OUT" >/dev/null && echo "ATENCAO: ha casos divergentes" || echo "todos os casos conforme o esperado"
