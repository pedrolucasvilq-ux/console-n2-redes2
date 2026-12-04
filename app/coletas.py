"""Coletas periodicas feitas pelo worker (que tem os privilegios) e lidas pelo painel.

Cada coleta guarda origem (`fonte`), horario (`coletado_em`) e erro. O painel calcula a idade e marca
como desatualizada apos 3 ciclos sem atualizacao. Falha de comunicacao nao significa servico parado:
nesse caso o estado mostrado e 'desconhecido'.
"""
import json
import subprocess
import time

from . import remoto

SERVICOS_BASE = [
    {'nome': 'Apache • HTTP', 'unidade': 'apache2', 'porta': 80},
    {'nome': 'vsftpd • FTP', 'unidade': 'vsftpd', 'porta': 21},
    {'nome': 'Postfix • SMTP', 'unidade': 'postfix', 'porta': 25},
    {'nome': 'Dovecot • IMAP', 'unidade': 'dovecot', 'porta': 143},
    {'nome': 'OpenSSH • SSH', 'unidade': 'ssh', 'porta': 22},
    {'nome': 'Samba • SMB', 'unidade': 'smbd', 'porta': 445},
    {'nome': 'BIND 9 • DNS', 'unidade': 'named', 'porta': 53},
    {'nome': 'Kea • DHCPv4', 'unidade': 'kea-dhcp4-server', 'porta': 67},
]
ESTADOS = {'active': 'ativo', 'inactive': 'inativo', 'failed': 'falha', 'activating': 'iniciando',
           'deactivating': 'parando', 'reloading': 'recarregando'}


def gravar(con, recurso, dados, fonte, erro=None):
    con.execute('INSERT INTO coleta (recurso, dados, coletado_em, fonte, erro) VALUES (?, ?, ?, ?, ?) '
                'ON CONFLICT(recurso) DO UPDATE SET dados = excluded.dados, coletado_em = excluded.coletado_em, '
                'fonte = excluded.fonte, erro = excluded.erro',
                (recurso, json.dumps(dados, ensure_ascii=False), time.time(), fonte, erro))


INTERVALOS = {'sistema': 5, 'samba': 10, 'dns': 10, 'dhcp': 10, 'base': 10, 'lab': 10}


def ler(con, recurso, intervalo_s=None):
    intervalo_s = intervalo_s or INTERVALOS.get(recurso, 10)
    row = con.execute('SELECT * FROM coleta WHERE recurso = ?', (recurso,)).fetchone()
    if row is None:
        return {'dados': None, 'coletado_em': None, 'idade_s': None, 'desatualizado': True,
                'fonte': None, 'erro': 'Nenhuma coleta ainda (o worker está ligado?).'}
    idade = time.time() - row['coletado_em']
    return {'dados': json.loads(row['dados']), 'coletado_em': row['coletado_em'], 'idade_s': round(idade, 1),
            'desatualizado': idade > 3 * intervalo_s, 'fonte': row['fonte'], 'erro': row['erro']}


# ------------------------------------------------------------------ executadas pelo worker

def coletar_sistema(con):
    servicos = []
    for s in SERVICOS_BASE:
        try:
            r = subprocess.run(['systemctl', 'is-active', s['unidade']], capture_output=True, text=True, timeout=5)
            bruto = r.stdout.strip() or 'unknown'
        except Exception:
            bruto = 'unknown'
        servicos.append({**s, 'estado': ESTADOS.get(bruto, 'desconhecido'), 'bruto': bruto})
    try:
        r = subprocess.run(['journalctl', '--no-pager', '-o', 'short-iso', '-n', '300',
                            *sum([['-u', s['unidade']] for s in SERVICOS_BASE], []),
                            '-u', 'console-web', '-u', 'console-worker'],
                           capture_output=True, text=True, timeout=10)
        logs = [l for l in r.stdout.splitlines() if l and not l.startswith('--')]
    except Exception as e:
        logs = [f'(erro ao ler o journal: {type(e).__name__})']
    gravar(con, 'sistema', {'servicos': servicos, 'logs': logs[-300:]},
           'systemctl is-active + journalctl (worker, conta consolexec)')


def coletar_samba(con):
    try:
        rc, out, err = remoto.executar('samba', ['coletar'], timeout=20)
        if rc != 0:
            raise RuntimeError(remoto.resumo(out + err, 200))
        gravar(con, 'samba', json.loads(out), 'console-samba coletar (testparm, smbstatus, repquota, journal)')
    except Exception as e:
        anterior = con.execute('SELECT dados FROM coleta WHERE recurso = ?', ('samba',)).fetchone()
        # mantem os dados antigos (que ficarao marcados como desatualizados) e registra o erro
        if anterior:
            con.execute('UPDATE coleta SET erro = ? WHERE recurso = ?', (f'{type(e).__name__}: {e}'[:300], 'samba'))
        else:
            gravar(con, 'samba', {}, 'console-samba coletar', erro=f'{type(e).__name__}: {e}'[:300])
            con.execute('UPDATE coleta SET coletado_em = 0 WHERE recurso = ?', ('samba',))


def coletar_dns(con):
    try:
        rc, out, err = remoto.executar('dns', ['coletar'], timeout=20)
        if rc != 0:
            raise RuntimeError(remoto.resumo(out + err, 200))
        gravar(con, 'dns', json.loads(out), 'console-dns coletar (systemctl, ss, dig SOA, named-checkconf, journal)')
    except Exception as e:
        if con.execute('SELECT 1 FROM coleta WHERE recurso = ?', ('dns',)).fetchone():
            con.execute('UPDATE coleta SET erro = ? WHERE recurso = ?', (f'{type(e).__name__}: {e}'[:300], 'dns'))
        else:
            gravar(con, 'dns', {}, 'console-dns coletar', erro=f'{type(e).__name__}: {e}'[:300])
            con.execute('UPDATE coleta SET coletado_em = 0 WHERE recurso = ?', ('dns',))


def coletar_dhcp(con):
    try:
        rc, out, err = remoto.executar('dhcp', ['coletar'], timeout=25)
        if rc != 0:
            raise RuntimeError(remoto.resumo(out + err, 200))
        gravar(con, 'dhcp', json.loads(out), 'console-dhcp coletar (systemctl, ss, kea-dhcp4 -t, memfile de concessões, journal)')
    except Exception as e:
        if con.execute('SELECT 1 FROM coleta WHERE recurso = ?', ('dhcp',)).fetchone():
            con.execute('UPDATE coleta SET erro = ? WHERE recurso = ?', (f'{type(e).__name__}: {e}'[:300], 'dhcp'))
        else:
            gravar(con, 'dhcp', {}, 'console-dhcp coletar', erro=f'{type(e).__name__}: {e}'[:300])
            con.execute('UPDATE coleta SET coletado_em = 0 WHERE recurso = ?', ('dhcp',))


def coletar_base(con):
    try:
        rc, out, err = remoto.executar('base', ['coletar'], timeout=40)
        if rc != 0:
            raise RuntimeError(remoto.resumo(out + err, 200))
        dados = json.loads(out)
        from .base.execucao import identidade_host
        dados['ssh_identidade_host'] = identidade_host()
        gravar(con, 'base', dados, 'console-base coletar (systemctl, ss, postconf/doveconf/sshd -T, postqueue -j)')
    except Exception as e:
        if con.execute("SELECT 1 FROM coleta WHERE recurso = 'base'").fetchone():
            con.execute("UPDATE coleta SET erro = ? WHERE recurso = 'base'", (f'{type(e).__name__}: {e}'[:300],))
        else:
            gravar(con, 'base', {}, 'console-base coletar', erro=f'{type(e).__name__}: {e}'[:300])
            con.execute("UPDATE coleta SET coletado_em = 0 WHERE recurso = 'base'")
