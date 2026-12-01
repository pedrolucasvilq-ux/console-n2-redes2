"""Visao geral, servicos da base (FTP, e-mail, SSH/hostname), logs e acompanhamento de tarefas."""
import re

from flask import Blueprint, current_app, g, jsonify, render_template, request

from .. import coletas, db, tarefas
from ..auditoria import registrar
from ..modules import email_service, ftp_service
from ..modules.metrics import get_system_metrics
from ..seguranca import exige, login_exigido

bp = Blueprint('painel', __name__)
RE_HOSTNAME = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')


@bp.get('/')
@login_exigido
def inicio():
    return render_template('dashboard.html')


@bp.get('/api/metrics')
@login_exigido
def api_metrics():
    con = db.get()
    sis = coletas.ler(con, 'sistema')
    servicos = (sis['dados'] or {}).get('servicos', [])
    if sis['desatualizado']:
        # sem comunicacao recente com o worker: nao afirmar que os servicos estao parados
        servicos = [{**s, 'estado': 'desconhecido'} for s in servicos]
    return jsonify({
        'metricas': get_system_metrics(host_http=current_app.config['SERVIDOR_IP']),
        'servicos': servicos,
        'servicos_coleta': {k: sis[k] for k in ('coletado_em', 'idade_s', 'desatualizado', 'fonte', 'erro')},
    })


@bp.get('/api/logs')
@login_exigido
def api_logs():
    """Logs dos servicos autorizados (coletados pelo worker), com filtro por texto/unidade e paginacao."""
    con = db.get()
    sis = coletas.ler(con, 'sistema')
    linhas = list(reversed((sis['dados'] or {}).get('logs', [])))
    texto = (request.args.get('q') or '').strip().lower()[:80]
    unidade = (request.args.get('unidade') or '').strip()[:30]
    if texto:
        linhas = [l for l in linhas if texto in l.lower()]
    if unidade:
        linhas = [l for l in linhas if f' {unidade}[' in l or f' {unidade}:' in l or f' systemd[1]: {unidade}' in l]
    por_pagina = 50
    pagina = max(1, min(int(request.args.get('pagina', 1) or 1), 1000))
    total = len(linhas)
    registrar('logs', 'consultar', 'ok', {'q': texto, 'unidade': unidade, 'pagina': pagina})
    return jsonify({'linhas': linhas[(pagina - 1) * por_pagina: pagina * por_pagina], 'total': total,
                    'pagina': pagina, 'paginas': max(1, -(-total // por_pagina)),
                    'coleta': {k: sis[k] for k in ('idade_s', 'desatualizado', 'fonte')}})


@bp.post('/api/ftp/upload')
@exige('enviar', 'ftp')
def api_ftp():
    arquivo = request.files.get('file')
    if arquivo is None or not arquivo.filename:
        return jsonify({'erro': 'Nenhum arquivo selecionado.'}), 400
    cfg = current_app.config
    try:
        nome = ftp_service.validar_nome(arquivo.filename)
        res = ftp_service.enviar(arquivo.read(), nome, cfg['FTP_HOST'], cfg['FTP_USUARIO'], cfg['FTP_SENHA'],
                                 cfg['FTP_PASTA'], cfg['HTTP_ARQUIVOS'])
    except ftp_service.ErroFTP as e:
        registrar('ftp', 'upload', 'falha', {'arquivo': arquivo.filename, 'erro': str(e)})
        return jsonify({'erro': str(e)}), 502
    ok = res['integro_ftp'] and res['integro_site']
    registrar('ftp', 'upload', 'ok' if ok else 'divergente',
              {k: res[k] for k in ('arquivo', 'tamanho_bytes', 'hash_original', 'hash_ftp', 'hash_http')})
    return jsonify(res)


@bp.post('/api/email/send')
@exige('enviar', 'email')
def api_email():
    d = request.get_json(silent=True) or {}
    try:
        res = email_service.enviar(d.get('sender'), d.get('password'), d.get('recipient'), d.get('subject'),
                                   d.get('body'), host=current_app.config['SMTP_HOST'])
    except email_service.ErroEmail as e:
        return jsonify({'erro': str(e)}), 400
    registrar('email', 'enviar_teste', 'ok' if res['smtp_aceito'] and res['imap_enviados'] else 'parcial',
              {'de': d.get('sender'), 'para': d.get('recipient'), 'identificador': res['identificador'],
               'smtp_aceito': res['smtp_aceito'], 'imap_enviados': res['imap_enviados']})
    return jsonify(res)


@bp.post('/api/ssh/hostname')
@exige('configurar', 'sistema')
def api_hostname():
    d = request.get_json(silent=True) or {}
    nome = (d.get('hostname') or '').strip().lower()
    if not RE_HOSTNAME.match(nome):
        return jsonify({'erro': 'Hostname inválido (letras minúsculas, números e hífen; até 63).'}), 400
    con = db.get()
    try:
        with db.transacao(con):
            tid, _ = tarefas.criar(con, 'sistema.hostname', 'sistema', {'hostname': nome}, d.get('chave'))
            registrar('sistema', 'hostname_solicitar', 'solicitada', {'hostname': nome, 'tarefa': tid}, con=con)
    except tarefas.ChaveInvalida as e:
        return jsonify({'erro': str(e)}), 400
    except tarefas.Ocupado as e:
        return jsonify({'erro': str(e), 'tarefa': e.tarefa_id}), 409
    return jsonify({'tarefa': tid}), 202


@bp.get('/api/tarefas/<int:tid>')
@login_exigido
def api_tarefa(tid):
    row = db.get().execute('SELECT * FROM tarefa WHERE id = ?', (tid,)).fetchone()
    if row is None:
        return jsonify({'erro': 'Tarefa não encontrada.'}), 404
    if g.usuario['papel'] != 'Admin' and row['usuario'] != g.usuario['username']:
        registrar('tarefas', 'consultar', 'recusada', {'tarefa': tid})
        return jsonify({'erro': 'Ação não autorizada para o seu perfil.'}), 403
    return jsonify(tarefas.como_dict(row))
