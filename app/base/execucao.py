"""Tarefas dos servicos da base executadas pelo worker."""
import json
import re
import subprocess

from .. import db, remoto
from ..erros import ErroOperacao
from . import config

CHAVE_SSH = '/var/lib/console-n2/ssh/id_ed25519'
KNOWN_HOSTS = '/var/lib/console-n2/ssh/known_hosts'
ALVO_SSH = 'consolessh@192.168.100.10'
ESPERADO = {'start': 'active', 'restart': 'active', 'stop': 'inactive'}


def _estado(unidade):
    return subprocess.run(['systemctl', 'is-active', unidade], capture_output=True, text=True, timeout=10).stdout.strip()


def ssh_executar(operacao, timeout=15):
    """Conexao REAL por chave, com verificacao estrita da identidade do host (known_hosts fixado no setup)."""
    if operacao not in config.OPERACOES_SSH:
        raise ErroOperacao('Operação SSH não permitida.')
    cmd = ['ssh', '-i', CHAVE_SSH, '-o', f'UserKnownHostsFile={KNOWN_HOSTS}', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', '-o', 'IdentitiesOnly=yes', ALVO_SSH, operacao]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def identidade_host():
    r = subprocess.run(['ssh-keygen', '-l', '-f', KNOWN_HOSTS], capture_output=True, text=True, timeout=10)
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


def servico(con, t, p, segredo):
    u = p['unidade']
    antes = _estado(u)
    rc, out, err = remoto.executar('base', ['servico', u, p['acao']], timeout=90)
    depois = _estado(u)
    res = {'unidade': u, 'acao': p['acao'], 'antes': antes, 'depois': depois}
    if rc != 0 or depois != ESPERADO[p['acao']]:
        raise ErroOperacao(f"Verificação posterior: {u} está '{depois}' (esperado '{ESPERADO[p['acao']]}'). "
                           + remoto.resumo(out + err, 250), res)
    if u == 'ssh' and p['acao'] != 'stop':  # confirma que voltou a aceitar conexoes de verdade
        rc2, saida, erro = ssh_executar('identidade')
        res['ssh_confirmado'] = rc2 == 0
        if rc2 != 0:
            raise ErroOperacao(f'SSH ativo, mas a nova conexão por chave falhou: {erro[-200:]}', res)
    return res


def reconciliar_servico(con, t, p):
    depois = _estado(p['unidade'])
    return ('concluida' if depois == ESPERADO[p['acao']] else 'falha'), {'estado_atual': depois}


def _efetivar(con, v):
    with db.transacao(con):
        con.execute('UPDATE base_config_versao SET atual = 0 WHERE servico = ? AND atual = 1', (v['servico'],))
        con.execute("UPDATE base_config_versao SET situacao = 'aplicada', atual = 1, motivo = NULL WHERE id = ?", (v['id'],))


def config_aplicar(con, t, p, segredo):
    v = con.execute('SELECT * FROM base_config_versao WHERE id = ?', (p['versao'],)).fetchone()
    rc, out, err = remoto.executar('base', ['config', v['servico'], v['valor']], timeout=90)
    if rc != 0:
        situacao = 'recusada' if rc == 3 else 'falha'
        con.execute('UPDATE base_config_versao SET situacao = ?, motivo = ? WHERE id = ?',
                    (situacao, remoto.resumo(out + err, 300), v['id']))
        raise ErroOperacao(('Recusada na validação; a configuração anterior continua ativa. ' if rc == 3 else
                            'Falha ao aplicar; a configuração anterior foi restaurada. ') + remoto.resumo(out + err, 250))
    res = {'servico': v['servico'], 'parametro': v['parametro'], 'valor': v['valor'], 'anterior': v['anterior']}
    if v['servico'] == 'ssh':  # o enunciado exige confirmar uma NOVA conexao depois da mudanca
        rc2, saida, erro = ssh_executar('identidade')
        if rc2 != 0:
            remoto.executar('base', ['restaurar', 'ssh'], timeout=60)
            con.execute("UPDATE base_config_versao SET situacao = 'falha', motivo = ? WHERE id = ?",
                        ('nova conexão SSH falhou; anterior restaurada', v['id']))
            raise ErroOperacao(f'Configuração aplicada, mas a nova conexão SSH falhou ({erro[-150:]}); anterior restaurada.')
        res['nova_conexao_ssh'] = saida.splitlines()[0] if saida else 'ok'
    _efetivar(con, v)
    return res


def reconciliar_config(con, t, p):
    v = con.execute('SELECT * FROM base_config_versao WHERE id = ?', (p['versao'],)).fetchone()
    rc, out, _ = remoto.executar('base', ['coletar'], timeout=40)
    if rc != 0:
        return None, None
    atual = json.loads(out)['configs'].get(v['servico'])
    if atual == v['valor']:
        _efetivar(con, v)
        return 'concluida', {'reconciliado': f'valor efetivo {atual}'}
    con.execute("UPDATE base_config_versao SET situacao = 'falha', motivo = ? WHERE id = ?",
                (f'reconciliação: valor efetivo {atual}', v['id']))
    return 'falha', {'reconciliado': f'valor efetivo {atual}'}


def ssh_operacao(con, t, p, segredo):
    rc, saida, erro = ssh_executar(p['operacao'])
    if rc != 0:
        raise ErroOperacao(f'Conexão SSH por chave falhou: {erro[-250:] or "sem detalhe"}',
                           {'identidade_esperada': identidade_host()})
    return {'operacao': p['operacao'], 'saida': saida[-2000:], 'alvo': ALVO_SSH,
            'host_verificado': identidade_host(), 'autenticacao': 'chave ed25519 (sem senha)'}


def reconciliar_ssh_op(con, t, p):
    return 'falha', {'reconciliado': 'operação de leitura não confirmada; repita'}


HANDLERS = {'base.servico': servico, 'base.config': config_aplicar, 'base.ssh': ssh_operacao}
RECONCILIAR = {'base.servico': reconciliar_servico, 'base.config': reconciliar_config, 'base.ssh': reconciliar_ssh_op}
