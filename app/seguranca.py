"""Autenticacao, sessao, CSRF e autorizacao por perfil/recurso/servidor.

- Sessao no servidor (tabela `sessao`): o cookie assinado guarda so o identificador; logout revoga no banco.
- Expiracao absoluta e por inatividade; requisicoes de polling (cabecalho X-Polling) nao renovam a inatividade.
- CSRF: token por sessao, exigido em toda requisicao que altera estado.
- Permissoes verificadas no backend a cada requisicao; esconder botao nao e controle de acesso.
"""
import functools
import secrets
import time
import uuid

from flask import abort, current_app, g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import db
from .auditoria import registrar

PAPEIS = ('Admin', 'Operador', 'Leitor')

# Matriz da secao 7 do enunciado.
PERMISSOES = {
    'consultar':   {'Admin', 'Operador', 'Leitor'},   # metricas, estado e logs autorizados
    'operar':      {'Admin', 'Operador'},             # iniciar/parar/reiniciar no escopo atribuido
    'enviar':      {'Admin', 'Operador'},             # arquivos/mensagens de teste
    'configurar':  {'Admin'},                         # alterar configuracoes de servicos
    'usuarios':    {'Admin'},                         # criar usuarios e atribuir permissoes
    'auditoria':   {'Admin', 'Operador'},             # Admin: global; Operador: proprias acoes
    'tarefas_novos': {'Admin', 'Operador'},           # tarefas permitidas dos novos servicos
}
# Acoes que exigem que o servidor esteja no escopo atribuido ao usuario (Admin tem escopo global).
COM_ESCOPO = {'operar', 'enviar', 'tarefas_novos'}

SENHA_FALSA = generate_password_hash(secrets.token_hex(16))  # tempo constante quando o usuario nao existe


def _e_api():
    return request.path.startswith('/api/')


def pode(usuario, permissao, servidor='debian'):
    if usuario is None or usuario['papel'] not in PERMISSOES[permissao]:
        return False
    if permissao in COM_ESCOPO and usuario['papel'] != 'Admin':
        return servidor in [s.strip() for s in (usuario['escopo'] or '').split(',')]
    return True


def negar(recurso, acao, motivo):
    registrar(recurso, acao, 'recusada', {'motivo': motivo, 'rota': request.path})
    if _e_api():
        return jsonify({'erro': 'Ação não autorizada para o seu perfil.'}), 403
    abort(403)


def exige(permissao, recurso, servidor='debian'):
    def deco(f):
        @functools.wraps(f)
        def interno(*a, **kw):
            if g.usuario is None:
                if _e_api():
                    return jsonify({'erro': 'Sessão expirada. Entre novamente.', 'codigo': 'sessao_expirada'}), 401
                return redirect(url_for('auth.login'))
            if not pode(g.usuario, permissao, servidor):
                return negar(recurso, f'{request.method} {request.endpoint}', f'perfil {g.usuario["papel"]} sem {permissao}')
            return f(*a, **kw)
        return interno
    return deco


def login_exigido(f):
    return exige('consultar', 'console')(f)


# --------------------------------------------------------------------- ciclo da requisicao

def antes_da_requisicao():
    g.correlacao = request.headers.get('X-Correlacao', '')[:32] or uuid.uuid4().hex[:12]
    g.usuario = None
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    sid = session.get('sid')
    if sid:
        con = db.get()
        row = con.execute(
            'SELECT s.id AS sid, s.criada, s.ultimo, u.* FROM sessao s JOIN usuario u ON u.id = s.usuario_id '
            'WHERE s.id = ? AND s.revogada = 0 AND u.ativo = 1', (sid,)).fetchone()
        agora = time.time()
        cfg = current_app.config
        if row is None:
            session.pop('sid', None)
        elif agora - row['criada'] > cfg['SESSAO_ABSOLUTA_S'] or agora - row['ultimo'] > cfg['SESSAO_INATIVIDADE_S']:
            con.execute('UPDATE sessao SET revogada = 1 WHERE id = ?', (sid,))
            registrar('console', 'sessao_expirada', 'ok', usuario=row['username'], papel=row['papel'])
            session.pop('sid', None)
        else:
            g.usuario = row
            if request.headers.get('X-Polling') != '1':
                con.execute('UPDATE sessao SET ultimo = ? WHERE id = ?', (agora, sid))
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        enviado = request.headers.get('X-CSRF-Token') or request.form.get('csrf', '')
        if not secrets.compare_digest(enviado, session.get('csrf', '')):
            registrar('console', 'csrf_invalido', 'recusada', {'rota': request.path})
            if _e_api():
                return jsonify({'erro': 'Token de segurança inválido. Recarregue a página.'}), 400
            abort(400)
    return None


def depois_da_requisicao(resp):
    resp.headers['X-Correlacao'] = getattr(g, 'correlacao', '')
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'same-origin'
    resp.headers['Content-Security-Policy'] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "frame-ancestors 'none'; form-action 'self'")
    if request.path.startswith('/api/'):
        resp.headers['Cache-Control'] = 'no-store'
    return resp


# --------------------------------------------------------------------- login

def bloqueado(con, username, ip):
    cfg = current_app.config
    desde = time.time() - cfg['LOGIN_JANELA_S']
    por_usuario = con.execute('SELECT COUNT(*) FROM login_tentativa WHERE username = ? AND sucesso = 0 AND instante > ?',
                              (username, desde)).fetchone()[0]
    por_ip = con.execute('SELECT COUNT(*) FROM login_tentativa WHERE ip = ? AND sucesso = 0 AND instante > ?',
                         (ip, desde)).fetchone()[0]
    return por_usuario >= cfg['LOGIN_MAX_FALHAS'] or por_ip >= cfg['LOGIN_MAX_FALHAS'] * 3


def autenticar(username, senha):
    """Retorna (usuario|None, mensagem_para_tela). Mensagens nao revelam se o usuario existe."""
    con = db.get()
    ip = request.remote_addr
    username = (username or '').strip()[:50]
    if bloqueado(con, username, ip):
        registrar('console', 'login', 'bloqueado', {'username': username}, usuario=username)
        return None, 'Muitas tentativas. Aguarde alguns minutos e tente novamente.'
    u = con.execute('SELECT * FROM usuario WHERE username = ? AND ativo = 1', (username,)).fetchone()
    ok = check_password_hash(u['senha_hash'] if u else SENHA_FALSA, senha or '') and u is not None
    con.execute('INSERT INTO login_tentativa (username, ip, instante, sucesso) VALUES (?, ?, ?, ?)',
                (username, ip, time.time(), int(ok)))
    if not ok:
        registrar('console', 'login', 'falha', {'username': username}, usuario=username)
        return None, 'Usuário ou senha inválidos.'
    sid = secrets.token_urlsafe(32)
    agora = time.time()
    con.execute('INSERT INTO sessao (id, usuario_id, criada, ultimo, ip) VALUES (?, ?, ?, ?, ?)',
                (sid, u['id'], agora, agora, ip))
    session.clear()
    session['sid'] = sid
    session['csrf'] = secrets.token_urlsafe(32)
    registrar('console', 'login', 'ok', usuario=u['username'], papel=u['papel'])
    return u, None


def encerrar():
    sid = session.get('sid')
    if sid:
        db.get().execute('UPDATE sessao SET revogada = 1 WHERE id = ?', (sid,))
    if g.usuario is not None:
        registrar('console', 'logout', 'ok')
    session.clear()


def validar_senha_nova(senha):
    senha = senha or ''
    if len(senha) < 10 or len(senha) > 128:
        return 'A senha deve ter entre 10 e 128 caracteres.'
    if senha.isdigit() or senha.isalpha():
        return 'Use letras e números (ou outros símbolos) na senha.'
    return None
