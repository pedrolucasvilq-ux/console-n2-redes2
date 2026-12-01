"""Tarefas do sistema base executadas pelo worker."""
import subprocess

from .. import remoto
from ..erros import ErroOperacao


def hostname(con, t, p, segredo):
    rc, out, err = remoto.executar('sistema', ['hostname', p['hostname']], timeout=30)
    if rc != 0:
        raise ErroOperacao(remoto.resumo(out + err, 300) or 'Falha ao alterar o hostname.')
    atual = subprocess.run(['hostnamectl', '--static'], capture_output=True, text=True, timeout=10).stdout.strip()
    if atual != p['hostname']:
        raise ErroOperacao(f'Verificação posterior falhou: hostname atual é {atual!r}.')
    return {'hostname': atual}


def reconciliar_hostname(con, t, p):
    atual = subprocess.run(['hostnamectl', '--static'], capture_output=True, text=True, timeout=10).stdout.strip()
    return ('concluida', {'hostname': atual}) if atual == p['hostname'] else ('falha', {'hostname_atual': atual})


HANDLERS = {'sistema.hostname': hostname}
RECONCILIAR = {'sistema.hostname': reconciliar_hostname}
