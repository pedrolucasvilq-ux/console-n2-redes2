"""Console Integrado N2 (IFCE) - fabrica da aplicacao Flask.

Configuracao por variaveis de ambiente (arquivo /etc/console-n2/console.env, fora do Git).
"""
import os

from flask import Flask, jsonify, render_template, request

VERSAO = '3.4.3'


def _env_int(nome, padrao):
    return int(os.environ.get(nome, padrao))


def create_app(config=None):
    app = Flask(__name__, template_folder='templates', static_folder='static')
    config = config or {}
    teste = config.get('TESTING', False)
    secret = os.environ.get('CONSOLE_SECRET_KEY')
    if not secret and not teste:
        raise RuntimeError('CONSOLE_SECRET_KEY ausente: configure /etc/console-n2/console.env')
    app.config.update(
        SECRET_KEY=secret or 'teste',
        DB_PATH=os.environ.get('CONSOLE_DB', '/var/lib/console-n2/console.db'),
        CHAVE_SEGREDOS=os.environ.get('CONSOLE_CHAVE_SEGREDOS', '/etc/console-n2/segredos.key'),
        SERVIDOR_NOME='debian',
        SERVIDOR_IP=os.environ.get('CONSOLE_SERVIDOR_IP', '192.168.100.10'),
        SESSION_COOKIE_NAME='console_sessao',
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=not teste,
        SESSION_COOKIE_SAMESITE='Strict',
        SESSAO_ABSOLUTA_S=_env_int('CONSOLE_SESSAO_ABSOLUTA_S', 8 * 3600),
        SESSAO_INATIVIDADE_S=_env_int('CONSOLE_SESSAO_INATIVIDADE_S', 30 * 60),
        LOGIN_MAX_FALHAS=_env_int('CONSOLE_LOGIN_MAX_FALHAS', 5),
        LOGIN_JANELA_S=_env_int('CONSOLE_LOGIN_JANELA_S', 15 * 60),
        MAX_CONTENT_LENGTH=_env_int('CONSOLE_UPLOAD_MAX_BYTES', 10 * 1024 * 1024),
        COLETA_INTERVALO_S=5,
        FTP_HOST=os.environ.get('FTP_HOST', '192.168.100.10'),
        FTP_USUARIO=os.environ.get('FTP_USUARIO', ''),
        FTP_SENHA=os.environ.get('FTP_SENHA', ''),
        FTP_PASTA=os.environ.get('FTP_PASTA', 'arquivos'),
        HTTP_ARQUIVOS=os.environ.get('HTTP_ARQUIVOS', 'http://192.168.100.10/arquivos'),
        SMTP_HOST=os.environ.get('SMTP_HOST', '192.168.100.10'),
        VERSAO=VERSAO,
    )
    app.config.update(config)

    from . import db, seguranca
    app.teardown_appcontext(db.fechar)
    app.before_request(seguranca.antes_da_requisicao)
    app.after_request(seguranca.depois_da_requisicao)

    from .rotas.auth import bp as bp_auth
    from .rotas.painel import bp as bp_painel
    from .rotas.admin import bp as bp_admin
    from .samba.web import bp as bp_samba
    from .dns.web import bp as bp_dns
    from .dhcp.web import bp as bp_dhcp
    from .lab.web import bp as bp_lab
    from .base.web import bp as bp_base
    for bp in (bp_auth, bp_painel, bp_admin, bp_samba, bp_dns, bp_dhcp, bp_lab, bp_base):
        app.register_blueprint(bp)

    @app.context_processor
    def contexto():
        from flask import g, session
        return {'usuario': g.get('usuario'), 'csrf_token': session.get('csrf', ''), 'versao': VERSAO,
                'servidor_nome': app.config['SERVIDOR_NOME'], 'servidor_ip': app.config['SERVIDOR_IP'],
                'pode': lambda perm: seguranca.pode(g.get('usuario'), perm)}

    def _erro(codigo, texto):
        if request.path.startswith('/api/'):
            return jsonify({'erro': texto}), codigo
        return render_template('erro.html', codigo=codigo, texto=texto), codigo

    app.register_error_handler(400, lambda e: _erro(400, 'Requisição inválida.'))
    app.register_error_handler(403, lambda e: _erro(403, 'Acesso não autorizado para o seu perfil.'))
    app.register_error_handler(404, lambda e: _erro(404, 'Página não encontrada.'))
    app.register_error_handler(413, lambda e: _erro(413, 'Arquivo maior que o limite permitido.'))
    app.register_error_handler(500, lambda e: _erro(500, 'Erro interno. O evento foi registrado no log do servidor.'))
    return app
