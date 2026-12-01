from flask import Blueprint, current_app, g, jsonify, redirect, render_template, request, url_for

from .. import coletas, db, seguranca

bp = Blueprint('auth', __name__)


@bp.route('/login', methods=['GET', 'POST'])
def login():
    erro = None
    if request.method == 'POST':
        u, erro = seguranca.autenticar(request.form.get('username'), request.form.get('password'))
        if u is not None:
            return redirect(url_for('painel.inicio'))
    elif request.args.get('expirada'):
        erro = 'Sua sessão expirou. Entre novamente; nenhuma ação pendente foi executada.'
    elif g.usuario is not None:
        return redirect(url_for('painel.inicio'))
    return render_template('login.html', erro=erro), (401 if erro and request.method == 'POST' else 200)


@bp.post('/logout')
def logout():
    seguranca.encerrar()
    return redirect(url_for('auth.login'))


@bp.get('/saude')
def saude():
    """Teste de saude para implantacao: aplicacao, banco e idade da ultima coleta do worker."""
    con = db.get()
    con.execute('SELECT 1').fetchone()
    sis = coletas.ler(con, 'sistema')
    return jsonify({'aplicacao': 'ok', 'versao': current_app.config['VERSAO'], 'banco': 'ok',
                    'worker_ultima_coleta_s': sis['idade_s'], 'worker_ok': not sis['desatualizado']})
