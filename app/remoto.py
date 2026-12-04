"""Camada de comunicacao com o sistema: unica forma de o worker obter privilegio.

Executa somente scripts fixos via `sudo -n`, com argumentos ja validados e passados como lista
(sem shell). O sudoers permite apenas esses caminhos para a conta tecnica `consolexec`."""
import subprocess

SCRIPTS = {
    'samba': '/usr/local/sbin/console-samba',
    'sistema': '/usr/local/sbin/console-sistema',
    'dns': '/usr/local/sbin/console-dns',
    'dhcp': '/usr/local/sbin/console-dhcp',
    'base': '/usr/local/sbin/console-base',
}


def executar(nome, args, entrada=None, timeout=60):
    """Retorna (codigo, stdout, stderr). Deixa subprocess.TimeoutExpired subir: resultado desconhecido."""
    cmd = ['sudo', '-n', SCRIPTS[nome], *[str(a) for a in args]]
    r = subprocess.run(cmd, input=entrada, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def resumo(texto, limite=600):
    texto = (texto or '').strip()
    return texto[-limite:]
