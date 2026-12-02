"""Tarefas do modulo DNS executadas pelo worker (via sudo -n /usr/local/sbin/console-dns)."""
import json
import subprocess

from .. import db, remoto
from ..erros import ErroOperacao
from . import config


def _efetivar(con, v):
    registros = json.loads(v['estado'])
    with db.transacao(con):
        con.execute('UPDATE dns_versao SET atual = 0 WHERE atual = 1')
        con.execute("UPDATE dns_versao SET situacao = 'aplicada', atual = 1, motivo = NULL WHERE id = ?", (v['id'],))
        con.execute('DELETE FROM dns_registro')
        for r in registros:
            con.execute('INSERT INTO dns_registro (chave, nome, tipo, valor, prioridade, ttl, ptr) VALUES (?, ?, ?, ?, ?, ?, ?)',
                        (r['chave'], r['nome'], r['tipo'], r['valor'], r['prioridade'], r['ttl'], int(r['ptr'])))


def aplicar(con, t, p, segredo):
    v = con.execute('SELECT * FROM dns_versao WHERE numero = ?', (p['versao'],)).fetchone()
    texto, sha = config.pacote(v['direta'], v['reversa'], v['serial'])
    rc, out, err = remoto.executar('dns', ['aplicar', sha], entrada=texto, timeout=90)
    if rc == 0 and f'OK sha256={sha}' in out:
        _efetivar(con, v)
        return {'versao': v['numero'], 'serial': v['serial'], 'saida': remoto.resumo(out, 300)}
    situacao = 'recusada' if rc == 3 else 'falha'
    con.execute('UPDATE dns_versao SET situacao = ?, motivo = ? WHERE id = ?', (situacao, remoto.resumo(out + err, 400), v['id']))
    texto_erro = ('Zona recusada na validação (named-checkzone/política); a versão válida anterior continua no ar. '
                  if rc == 3 else 'Falha ao carregar; as zonas anteriores foram restauradas. ')
    raise ErroOperacao(texto_erro + remoto.resumo(out + err, 300), {'versao': v['numero'], 'codigo': rc})


def reconciliar_aplicar(con, t, p):
    v = con.execute('SELECT * FROM dns_versao WHERE numero = ?', (p['versao'],)).fetchone()
    _, sha = config.pacote(v['direta'], v['reversa'], v['serial'])
    rc, out, _ = remoto.executar('dns', ['instalado'], timeout=20)
    if rc != 0:
        return None, None
    if out.strip() == sha:
        _efetivar(con, v)
        return 'concluida', {'versao': v['numero'], 'reconciliado': 'zonas instaladas conferem'}
    con.execute("UPDATE dns_versao SET situacao = 'falha', motivo = ? WHERE id = ?", ('Reconciliação: versão não instalada.', v['id']))
    return 'falha', {'versao': v['numero'], 'reconciliado': 'versão não instalada'}


ESPERADO = {'start': 'active', 'restart': 'active', 'stop': 'inactive'}


def _estado():
    return subprocess.run(['systemctl', 'is-active', 'named'], capture_output=True, text=True, timeout=10).stdout.strip()


def servico(con, t, p, segredo):
    antes = _estado()
    rc, out, err = remoto.executar('dns', ['servico', p['acao']], timeout=60)
    depois = _estado()
    res = {'acao': p['acao'], 'antes': antes, 'depois': depois}
    if rc != 0 or depois != ESPERADO[p['acao']]:
        raise ErroOperacao(f"Verificação posterior: named está '{depois}' (esperado '{ESPERADO[p['acao']]}'). "
                           + remoto.resumo(out + err, 200), res)
    return res


def reconciliar_servico(con, t, p):
    depois = _estado()
    return ('concluida' if depois == ESPERADO[p['acao']] else 'falha'), {'estado_atual': depois}


HANDLERS = {'dns.aplicar': aplicar, 'dns.servico': servico}
RECONCILIAR = {'dns.aplicar': reconciliar_aplicar, 'dns.servico': reconciliar_servico}
