"""Usuarios do console, auditoria e lista de tarefas."""
import json
import re

from flask import Blueprint, g, jsonify, render_template, request
from werkzeug.security import generate_password_hash

from .. import db, tarefas
from ..auditoria import registrar
from ..seguranca import PAPEIS, exige, login_exigido, validar_senha_nova

bp = Blueprint('admin', __name__)
RE_LOGIN = re.compile(r'^[a-z][a-z0-9_.-]{2,29}$')
SERVIDORES = ('debian',)


# ------------------------------------------------------------------ usuarios

@bp.get('/usuarios')
@exige('usuarios', 'usuarios')
def usuarios():
    return render_template('usuarios.html', papeis=PAPEIS, servidores=SERVIDORES)


@bp.get('/api/usuarios')
@exige('usuarios', 'usuarios')
def api_usuarios():
    rows = db.get().execute(
        'SELECT u.id, u.username, u.papel, u.escopo, u.ativo, u.criado_em, '
        '(SELECT COUNT(*) FROM sessao s WHERE s.usuario_id = u.id AND s.revogada = 0) AS sessoes '
        'FROM usuario u ORDER BY u.username').fetchall()
    return jsonify([dict(r) for r in rows])


def _escopo(lista):
    lista = [s for s in (lista or []) if s in SERVIDORES]
    return ','.join(lista)


@bp.post('/api/usuarios')
@exige('usuarios', 'usuarios')
def api_usuario_criar():
    d = request.get_json(silent=True) or {}
    login = (d.get('username') or '').strip().lower()
    papel = d.get('papel')
    if not RE_LOGIN.match(login):
        return jsonify({'erro': 'Login inválido (3 a 30: letras minúsculas, números, ponto, hífen).'}), 400
    if papel not in PAPEIS:
        return jsonify({'erro': 'Perfil inválido.'}), 400
    erro = validar_senha_nova(d.get('senha'))
    if erro:
        return jsonify({'erro': erro}), 400
    con = db.get()
    if con.execute('SELECT 1 FROM usuario WHERE username = ?', (login,)).fetchone():
        return jsonify({'erro': 'Já existe um usuário com esse login.'}), 409
    escopo = _escopo(d.get('escopo'))
    with db.transacao(con):
        con.execute('INSERT INTO usuario (username, senha_hash, papel, escopo, criado_em) VALUES (?, ?, ?, ?, ?)',
                    (login, generate_password_hash(d['senha']), papel, escopo, db.agora_iso()))
        registrar('usuarios', 'criar', 'ok', {'login': login, 'papel': papel, 'escopo': escopo}, con=con)
    return jsonify({'ok': True}), 201


@bp.post('/api/usuarios/<int:uid>')
@exige('usuarios', 'usuarios')
def api_usuario_alterar(uid):
    d = request.get_json(silent=True) or {}
    con = db.get()
    u = con.execute('SELECT * FROM usuario WHERE id = ?', (uid,)).fetchone()
    if u is None:
        return jsonify({'erro': 'Usuário não encontrado.'}), 404
    novo = {'papel': d.get('papel', u['papel']), 'escopo': _escopo(d['escopo']) if 'escopo' in d else u['escopo'],
            'ativo': int(bool(d.get('ativo', u['ativo'])))}
    if novo['papel'] not in PAPEIS:
        return jsonify({'erro': 'Perfil inválido.'}), 400
    if uid == g.usuario['id'] and (novo['papel'] != 'Admin' or not novo['ativo']):
        return jsonify({'erro': 'Você não pode remover o próprio acesso de administrador.'}), 400
    senha = d.get('senha')
    if senha:
        erro = validar_senha_nova(senha)
        if erro:
            return jsonify({'erro': erro}), 400
    diff = {k: {'antes': u[k], 'depois': v} for k, v in novo.items() if u[k] != v}
    with db.transacao(con):
        con.execute('UPDATE usuario SET papel = ?, escopo = ?, ativo = ? WHERE id = ?',
                    (novo['papel'], novo['escopo'], novo['ativo'], uid))
        if senha:
            con.execute('UPDATE usuario SET senha_hash = ? WHERE id = ?', (generate_password_hash(senha), uid))
            diff['senha'] = 'redefinida'
        if senha or diff or d.get('revogar_sessoes'):
            # mudanca de permissao/senha derruba as sessoes abertas desse usuario
            con.execute('UPDATE sessao SET revogada = 1 WHERE usuario_id = ? AND id != ?',
                        (uid, _sid_atual()))
        registrar('usuarios', 'alterar', 'ok', {'login': u['username'], 'mudancas': diff}, con=con)
    return jsonify({'ok': True})


def _sid_atual():
    from flask import session
    return session.get('sid', '')


# ------------------------------------------------------------------ auditoria

@bp.get('/auditoria')
@exige('auditoria', 'auditoria')
def auditoria():
    return render_template('auditoria.html')


@bp.get('/api/auditoria')
@exige('auditoria', 'auditoria')
def api_auditoria():
    filtros, args = [], []
    if g.usuario['papel'] != 'Admin':
        filtros.append('usuario = ?')            # operador consulta somente as proprias acoes
        args.append(g.usuario['username'])
    elif request.args.get('usuario'):
        filtros.append('usuario = ?')
        args.append(request.args['usuario'][:50])
    for campo in ('recurso', 'resultado'):
        if request.args.get(campo):
            filtros.append(f'{campo} = ?')
            args.append(request.args[campo][:40])
    if request.args.get('q'):
        filtros.append('(acao LIKE ? OR detalhes LIKE ? OR correlacao = ?)')
        q = request.args['q'][:60]
        args += [f'%{q}%', f'%{q}%', q]
    where = ('WHERE ' + ' AND '.join(filtros)) if filtros else ''
    pagina = max(1, min(int(request.args.get('pagina', 1) or 1), 10000))
    con = db.get()
    total = con.execute(f'SELECT COUNT(*) FROM auditoria {where}', args).fetchone()[0]
    rows = con.execute(f'SELECT * FROM auditoria {where} ORDER BY id DESC LIMIT 50 OFFSET ?',
                       args + [(pagina - 1) * 50]).fetchall()
    registrar('auditoria', 'consultar', 'ok', {'filtros': dict(request.args)})
    eventos = []
    for r in rows:
        e = dict(r)
        e['detalhes'] = json.loads(e['detalhes']) if e['detalhes'] else None
        eventos.append(e)
    return jsonify({'eventos': eventos, 'total': total, 'pagina': pagina, 'paginas': max(1, -(-total // 50))})


# ------------------------------------------------------------------ tarefas

@bp.get('/tarefas')
@login_exigido
def tarefas_pagina():
    return render_template('tarefas.html')


@bp.get('/api/tarefas')
@login_exigido
def api_tarefas():
    con = db.get()
    if g.usuario['papel'] == 'Admin':
        rows = con.execute('SELECT * FROM tarefa ORDER BY id DESC LIMIT 100').fetchall()
    else:
        rows = con.execute('SELECT * FROM tarefa WHERE usuario = ? ORDER BY id DESC LIMIT 100',
                           (g.usuario['username'],)).fetchall()
    return jsonify([tarefas.como_dict(r) for r in rows])
