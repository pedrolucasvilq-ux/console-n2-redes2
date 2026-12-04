"""Executor de tarefas e coletor periodico (processo separado do web, conta tecnica `consolexec`).

Uso: python -m app.worker
- Pega uma tarefa 'solicitada' por vez (claim atomico) e executa o handler do tipo.
- Timeout => 'desconhecido' e reconciliacao antes de liberar o recurso.
- Ao iniciar, tarefas que estavam 'em_execucao' (worker interrompido) viram 'desconhecido' e sao reconciliadas.
- A cada 5 s coleta estado do sistema e do Samba para o painel.
"""
import json
import signal
import subprocess
import sys
import time
import traceback

from . import coletas, create_app, db, segredos
from .auditoria import registrar
from .erros import ErroOperacao
from .samba import execucao as samba_exec
from .sistema import execucao as sistema_exec
from .dns import execucao as dns_exec
from .dhcp import execucao as dhcp_exec
from .lab import execucao as lab_exec
from .base import execucao as base_exec

HANDLERS = {**samba_exec.HANDLERS, **sistema_exec.HANDLERS, **dns_exec.HANDLERS, **dhcp_exec.HANDLERS, **lab_exec.HANDLERS, **base_exec.HANDLERS}
RECONCILIAR = {**samba_exec.RECONCILIAR, **sistema_exec.RECONCILIAR, **dns_exec.RECONCILIAR, **dhcp_exec.RECONCILIAR, **lab_exec.RECONCILIAR, **base_exec.RECONCILIAR}
INTERVALO_RECONCILIACAO = 15
_parar = False
COLETORES = [(coletas.coletar_sistema, 'sistema'), (coletas.coletar_samba, 'samba'), (coletas.coletar_dns, 'dns'),
             (coletas.coletar_dhcp, 'dhcp'), (coletas.coletar_base, 'base'), (lab_exec.coletar, 'lab')]


def _sinal(*_):
    global _parar
    _parar = True


def log(msg):
    print(f'[worker] {msg}', flush=True)


def _finalizar(con, t, situacao, resultado=None, erro=None, t0=None):
    dur = int((time.monotonic() - t0) * 1000) if t0 else None
    con.execute('UPDATE tarefa SET situacao = ?, resultado = ?, erro = ?, segredo = NULL, terminada = ?, '
                'duracao_ms = COALESCE(?, duracao_ms) WHERE id = ?',
                (situacao, json.dumps(resultado, ensure_ascii=False) if resultado is not None else None,
                 erro, db.agora_iso(), dur, t['id']))
    registrar(t['recurso'], t['tipo'], situacao, {'tarefa': t['id'], 'resultado': resultado, 'erro': erro,
                                                   'duracao_ms': dur},
              usuario=t['usuario'], papel=t['papel'], correlacao=t['correlacao'], con=con)


def pegar(con):
    t = con.execute("SELECT * FROM tarefa WHERE situacao = 'solicitada' ORDER BY id LIMIT 1").fetchone()
    if t is None:
        return None
    cur = con.execute("UPDATE tarefa SET situacao = 'em_execucao', iniciada = ? WHERE id = ? AND situacao = 'solicitada'",
                      (db.agora_iso(), t['id']))
    return t if cur.rowcount == 1 else None


def executar(con, t):
    t0 = time.monotonic()
    log(f"tarefa #{t['id']} {t['tipo']} iniciada")
    try:
        segredo = segredos.decifrar(t['segredo']) if t['segredo'] else None
        res = HANDLERS[t['tipo']](con, t, json.loads(t['parametros']), segredo)
        _finalizar(con, t, 'concluida', res, None, t0)
    except subprocess.TimeoutExpired:
        _finalizar(con, t, 'desconhecido', None,
                   'Tempo esgotado: a operação pode ter ocorrido no servidor. Reconciliando antes de liberar.', t0)
        reconciliar(con, con.execute('SELECT * FROM tarefa WHERE id = ?', (t['id'],)).fetchone())
    except ErroOperacao as e:
        _finalizar(con, t, 'falha', e.resultado, str(e)[:800], t0)
    except Exception as e:
        traceback.print_exc()
        _finalizar(con, t, 'falha', None, f'Erro interno no worker ({type(e).__name__}).', t0)
    log(f"tarefa #{t['id']} terminada")


def reconciliar(con, t):
    fn = RECONCILIAR.get(t['tipo'])
    if fn is None:
        return
    try:
        situacao, res = fn(con, t, json.loads(t['parametros']))
    except Exception as e:
        log(f"reconciliação da tarefa #{t['id']} falhou: {type(e).__name__}: {e}")
        return
    if situacao:
        con.execute('UPDATE tarefa SET situacao = ?, resultado = ?, erro = COALESCE(erro, \'\') || ? WHERE id = ?',
                    (situacao, json.dumps(res, ensure_ascii=False), ' [reconciliada]', t['id']))
        registrar(t['recurso'], f"{t['tipo']}_reconciliacao", situacao, {'tarefa': t['id'], 'resultado': res},
                  usuario=t['usuario'], papel=t['papel'], correlacao=t['correlacao'], con=con)
        log(f"tarefa #{t['id']} reconciliada: {situacao}")


def main():
    signal.signal(signal.SIGTERM, _sinal)
    signal.signal(signal.SIGINT, _sinal)
    app = create_app()
    with app.app_context():
        con = db.get()
        presas = con.execute("SELECT * FROM tarefa WHERE situacao = 'em_execucao'").fetchall()
        for t in presas:  # worker anterior morreu no meio da execucao
            con.execute("UPDATE tarefa SET situacao = 'desconhecido', erro = ? WHERE id = ?",
                        ('Worker reiniciado durante a execução; reconciliando.', t['id']))
            reconciliar(con, con.execute('SELECT * FROM tarefa WHERE id = ?', (t['id'],)).fetchone())
        log(f'iniciado ({len(presas)} tarefa(s) reconciliadas no início)')
        ultima_rec = 0.0
        ultima = {}
        while not _parar:
            t = pegar(con)
            if t is not None:
                executar(con, t)
                continue
            agora = time.monotonic()
            if agora - ultima_rec >= INTERVALO_RECONCILIACAO:
                for d in con.execute("SELECT * FROM tarefa WHERE situacao = 'desconhecido'").fetchall():
                    reconciliar(con, d)
                ultima_rec = agora
            for coletor, recurso in COLETORES:   # cada coleta no seu intervalo; uma por volta do laco
                if agora - ultima.get(recurso, 0) >= coletas.INTERVALOS[recurso]:
                    try:
                        coletor(con)
                    except Exception as e:
                        log(f'coleta {recurso} falhou: {type(e).__name__}: {e}')
                    ultima[recurso] = time.monotonic()
                    break
            time.sleep(0.5)
    log('encerrado')
    return 0


if __name__ == '__main__':
    sys.exit(main())
