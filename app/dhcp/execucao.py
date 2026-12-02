"""Tarefas do modulo DHCP executadas pelo worker (via sudo -n /usr/local/sbin/console-dhcp)."""
import json
import subprocess

from .. import db, remoto
from ..erros import ErroOperacao

UNIDADE = 'kea-dhcp4-server'


def _efetivar(con, v):
    reservas = json.loads(v['estado'])
    with db.transacao(con):
        con.execute('UPDATE dhcp_versao SET atual = 0 WHERE atual = 1')
        con.execute("UPDATE dhcp_versao SET situacao = 'aplicada', atual = 1, motivo = NULL WHERE id = ?", (v['id'],))
        con.execute('DELETE FROM dhcp_reserva')
        for r in reservas:
            con.execute('INSERT INTO dhcp_reserva (mac, ip, hostname, descricao) VALUES (?, ?, ?, ?)',
                        (r['mac'], r['ip'], r['hostname'], r['descricao']))


def aplicar(con, t, p, segredo):
    v = con.execute('SELECT * FROM dhcp_versao WHERE numero = ?', (p['versao'],)).fetchone()
    rc, out, err = remoto.executar('dhcp', ['aplicar', v['sha256']], entrada=v['conteudo'], timeout=90)
    if rc == 0 and f"OK sha256={v['sha256']}" in out:
        _efetivar(con, v)
        return {'versao': v['numero'], 'saida': remoto.resumo(out, 300)}
    situacao = 'recusada' if rc == 3 else 'falha'
    con.execute('UPDATE dhcp_versao SET situacao = ?, motivo = ? WHERE id = ?', (situacao, remoto.resumo(out + err, 400), v['id']))
    texto = ('Configuração recusada na validação (kea-dhcp4 -t/política); a configuração válida anterior continua ativa. '
             if rc == 3 else 'Falha ao ativar; a configuração anterior foi restaurada. ')
    raise ErroOperacao(texto + remoto.resumo(out + err, 300), {'versao': v['numero'], 'codigo': rc})


def reconciliar_aplicar(con, t, p):
    v = con.execute('SELECT * FROM dhcp_versao WHERE numero = ?', (p['versao'],)).fetchone()
    rc, out, _ = remoto.executar('dhcp', ['instalado'], timeout=20)
    if rc != 0:
        return None, None
    if out.strip() == v['sha256']:
        _efetivar(con, v)
        return 'concluida', {'versao': v['numero'], 'reconciliado': 'configuração instalada confere'}
    con.execute("UPDATE dhcp_versao SET situacao = 'falha', motivo = ? WHERE id = ?", ('Reconciliação: versão não instalada.', v['id']))
    return 'falha', {'versao': v['numero'], 'reconciliado': 'versão não instalada'}


ESPERADO = {'start': 'active', 'restart': 'active', 'stop': 'inactive'}


def _estado():
    return subprocess.run(['systemctl', 'is-active', UNIDADE], capture_output=True, text=True, timeout=10).stdout.strip()


def servico(con, t, p, segredo):
    antes = _estado()
    rc, out, err = remoto.executar('dhcp', ['servico', p['acao']], timeout=60)
    depois = _estado()
    res = {'acao': p['acao'], 'antes': antes, 'depois': depois}
    if rc != 0 or depois != ESPERADO[p['acao']]:
        raise ErroOperacao(f"Verificação posterior: {UNIDADE} está '{depois}' (esperado '{ESPERADO[p['acao']]}'). "
                           + remoto.resumo(out + err, 200), res)
    return res


def reconciliar_servico(con, t, p):
    depois = _estado()
    return ('concluida' if depois == ESPERADO[p['acao']] else 'falha'), {'estado_atual': depois}


HANDLERS = {'dhcp.aplicar': aplicar, 'dhcp.servico': servico}
RECONCILIAR = {'dhcp.aplicar': reconciliar_aplicar, 'dhcp.servico': reconciliar_servico}
