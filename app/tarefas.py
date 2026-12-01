"""Fila de tarefas persistida no banco.

Estados: solicitada -> em_execucao -> concluida | falha | desconhecido.
- A `chave` (gerada no navegador) torna a solicitacao idempotente: repetir devolve a mesma tarefa.
- O indice unico parcial `ux_tarefa_aberta` impede duas tarefas abertas no mesmo recurso.
- `desconhecido` significa que a execucao remota pode ter ocorrido; o worker reconcilia antes de liberar o recurso.
"""
import json
import re
import sqlite3
import uuid

from flask import g

from . import db, segredos

ABERTAS = ('solicitada', 'em_execucao', 'desconhecido')
TERMINAIS = ('concluida', 'falha')
RE_CHAVE = re.compile(r'^[A-Za-z0-9-]{16,64}$')


class Ocupado(Exception):
    def __init__(self, tarefa_id):
        super().__init__(f'Já existe uma tarefa aberta neste serviço (#{tarefa_id}). Aguarde a conclusão.')
        self.tarefa_id = tarefa_id


class ChaveInvalida(ValueError):
    pass


def criar(con, tipo, recurso, parametros, chave, segredo=None, servidor='debian'):
    """Deve ser chamada dentro de db.transacao(con). Retorna (id, criada_agora)."""
    if not RE_CHAVE.match(chave or ''):
        raise ChaveInvalida('Identificador da solicitação ausente ou inválido. Recarregue a página.')
    existente = con.execute('SELECT id FROM tarefa WHERE chave = ?', (chave,)).fetchone()
    if existente:
        return existente['id'], False
    u = g.usuario
    try:
        cur = con.execute(
            'INSERT INTO tarefa (chave, tipo, recurso, servidor, parametros, segredo, situacao, usuario, papel, '
            'correlacao, criada) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (chave, tipo, recurso, servidor, json.dumps(parametros, ensure_ascii=False),
             segredos.cifrar(segredo) if segredo else None, 'solicitada', u['username'], u['papel'],
             getattr(g, 'correlacao', None) or uuid.uuid4().hex[:12], db.agora_iso()))
    except sqlite3.IntegrityError:
        aberta = con.execute(
            'SELECT id FROM tarefa WHERE recurso = ? AND situacao IN (?, ?, ?)', (recurso, *ABERTAS)).fetchone()
        raise Ocupado(aberta['id'] if aberta else '?')
    return cur.lastrowid, True


def como_dict(row):
    if row is None:
        return None
    d = dict(row)
    d.pop('segredo', None)
    for campo in ('parametros', 'resultado'):
        if d.get(campo):
            try:
                d[campo] = json.loads(d[campo])
            except ValueError:
                pass
    return d
