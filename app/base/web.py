"""Servicos da base: ciclo de vida, configuracao basica versionada, fila do Postfix, SSH por chave, Apache,
listagem/download por FTP e historico IMAP das caixas de teste."""
import ftplib
import imaplib
import io
import time
import urllib.request
from email import message_from_bytes
from email.header import decode_header, make_header

from flask import Blueprint, current_app, g, jsonify, render_template, request, send_file

from .. import coletas, db, tarefas
from ..auditoria import registrar
from ..modules import ftp_service
from ..seguranca import exige, login_exigido
from . import config

bp = Blueprint('base', __name__)


def _criar_tarefa(tipo, recurso, params, chave, acao, detalhes):
    con = db.get()
    try:
        with db.transacao(con):
            tid, nova = tarefas.criar(con, tipo, recurso, params, chave)
            if nova:
                registrar(recurso.split('-')[0], acao, 'solicitada', {**detalhes, 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        registrar('base', acao, 'recusada', {**detalhes, 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 409 if isinstance(e, tarefas.Ocupado) else 400
    return jsonify({'tarefa': tid}), 202


@bp.get('/servicos')
@login_exigido
def pagina():
    return render_template('servicos.html', unidades=config.UNIDADES, parametros=config.PARAMETROS,
                           consequencias=config.CONSEQUENCIAS, caixas=config.caixas_permitidas(g.usuario['username']))


@bp.get('/api/base/estado')
@login_exigido
def api_estado():
    con = db.get()
    col = coletas.ler(con, 'base')
    dados = col['dados'] or {}
    if col['desatualizado']:
        for s in dados.get('servicos', {}).values():
            s['estado'] = 'desconhecido'
    versoes = {}
    for s in config.PARAMETROS:
        versoes[s] = [dict(r) for r in con.execute(
            'SELECT id, valor, anterior, situacao, atual, motivo, origem, usuario, criada FROM base_config_versao '
            'WHERE servico = ? ORDER BY id DESC LIMIT 10', (s,))]
    abertas = [dict(r) for r in con.execute("SELECT id, tipo, recurso, situacao FROM tarefa WHERE recurso LIKE 'base-%' "
                                            "AND situacao IN ('solicitada','em_execucao','desconhecido')")]
    return jsonify({'coleta': {k: col[k] for k in ('coletado_em', 'idade_s', 'desatualizado', 'fonte', 'erro')},
                    'dados': dados, 'versoes': versoes, 'tarefas_abertas': abertas})


@bp.post('/api/base/servico')
@exige('operar', 'base')
def api_servico():
    d = request.get_json(silent=True) or {}
    u, acao = d.get('unidade'), d.get('acao')
    if u not in config.UNIDADES or acao not in ('start', 'stop', 'restart') or d.get('servidor') != 'debian':
        return jsonify({'erro': 'Serviço, ação ou servidor inválido.'}), 400
    return _criar_tarefa('base.servico', f'base-{u}', {'unidade': u, 'acao': acao}, d.get('chave'),
                         f'servico_{acao}', {'unidade': u, 'servidor': 'debian'})


@bp.post('/api/base/config')
@exige('configurar', 'base')
def api_config():
    d = request.get_json(silent=True) or {}
    s = d.get('servico')
    try:
        valor = config.validar_valor(s, d.get('valor'))
    except config.ErroValidacao as e:
        registrar('base', 'config_solicitar', 'recusada', {'servico': s, 'valor': d.get('valor'), 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    return _enfileirar_config(s, valor, d.get('chave'), d.get('origem') or 'alteração pelo painel')


def _enfileirar_config(s, valor, chave, origem):
    con = db.get()
    repetida = con.execute('SELECT id FROM tarefa WHERE chave = ?', (chave or '',)).fetchone()
    if repetida:
        return jsonify({'tarefa': repetida['id'], 'repetida': True}), 202
    col = coletas.ler(con, 'base')
    anterior = ((col['dados'] or {}).get('configs') or {}).get(s)
    if anterior == valor:
        return jsonify({'erro': 'O valor informado já está em vigor.'}), 400
    p = config.PARAMETROS[s]
    try:
        with db.transacao(con):
            cur = con.execute('INSERT INTO base_config_versao (servico, parametro, valor, anterior, situacao, origem, usuario, '
                              "criada) VALUES (?, ?, ?, ?, 'pendente', ?, ?, ?)",
                              (s, p['parametro'], valor, anterior, origem, g.usuario['username'], db.agora_iso()))
            vid = cur.lastrowid
            tid, _ = tarefas.criar(con, 'base.config', f'base-{s}', {'versao': vid}, chave)
            con.execute('UPDATE base_config_versao SET tarefa_id = ? WHERE id = ?', (tid, vid))
            registrar(s, 'config_solicitar', 'solicitada',
                      {'parametro': p['parametro'], 'antes': anterior, 'depois': valor, 'origem': origem, 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        return jsonify({'erro': str(e)}), 409 if isinstance(e, tarefas.Ocupado) else 400
    return jsonify({'tarefa': tid}), 202


@bp.post('/api/base/config/<int:vid>/restaurar')
@exige('configurar', 'base')
def api_restaurar(vid):
    d = request.get_json(silent=True) or {}
    v = db.get().execute('SELECT * FROM base_config_versao WHERE id = ?', (vid,)).fetchone()
    if v is None:
        return jsonify({'erro': 'Versão não encontrada.'}), 404
    alvo = v['anterior'] if d.get('usar') == 'anterior' else v['valor']
    if alvo is None or alvo == 0:
        return jsonify({'erro': 'Não há valor válido para restaurar nessa versão.'}), 400
    try:
        valor = config.validar_valor(v['servico'], alvo)
    except config.ErroValidacao as e:
        return jsonify({'erro': str(e)}), 400
    return _enfileirar_config(v['servico'], valor, d.get('chave'), f'restauração (versão #{vid}, valor {valor})')


@bp.post('/api/base/ssh')
@exige('operar', 'ssh')
def api_ssh():
    d = request.get_json(silent=True) or {}
    op = d.get('operacao')
    if op not in config.OPERACOES_SSH:
        return jsonify({'erro': 'Operação não permitida.'}), 400
    return _criar_tarefa('base.ssh', f'base-ssh-op', {'operacao': op}, d.get('chave'), f'ssh_{op}', {'operacao': op})


@bp.get('/api/base/http')
@login_exigido
def api_http():
    """Resposta HTTP real do Apache (site) e do diretorio de arquivos publicados."""
    saida = []
    for url in ('http://192.168.100.10/', current_app.config['HTTP_ARQUIVOS'].rstrip('/') + '/'):
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                saida.append({'url': url, 'status': r.status, 'servidor': r.headers.get('Server'),
                              'ms': round((time.perf_counter() - t0) * 1000, 1)})
        except Exception as e:
            saida.append({'url': url, 'status': getattr(e, 'code', None), 'erro': f'{type(e).__name__}: {str(e)[:80]}',
                          'ms': round((time.perf_counter() - t0) * 1000, 1)})
    return jsonify(saida)


# ------------------------------------------------------------------ FTP: listagem e download pelo backend (protocolo FTP)

def _ftp():
    cfg = current_app.config
    f = ftplib.FTP(cfg['FTP_HOST'], timeout=10)
    f.login(cfg['FTP_USUARIO'], cfg['FTP_SENHA'])
    if cfg['FTP_PASTA']:
        f.cwd(cfg['FTP_PASTA'])
    return f


@bp.get('/api/ftp/lista')
@login_exigido
def api_ftp_lista():
    try:
        with _ftp() as f:
            # vsftpd nao implementa MLSD/OPTS MLST (responde 501): usa NLST + SIZE + MDTM.
            f.voidcmd('TYPE I')                      # SIZE exige modo binario no vsftpd
            itens = []
            for nome in f.nlst()[:500]:
                nome = nome.rsplit('/', 1)[-1]
                try:
                    tamanho = f.size(nome)           # diretorio -> 550: ignorado (so arquivos)
                except ftplib.error_perm:
                    continue
                try:
                    modificado = f.voidcmd(f'MDTM {nome}').split()[-1]
                except ftplib.error_perm:
                    modificado = None
                itens.append({'nome': nome, 'tamanho': int(tamanho or 0), 'modificado': modificado})
    except ftplib.all_errors as e:
        return jsonify({'erro': f'FTP indisponível: {type(e).__name__}: {str(e)[:100]}'}), 502
    registrar('ftp', 'listar', 'ok', {'quantidade': len(itens)})
    return jsonify(sorted(itens, key=lambda x: x.get('modificado') or '', reverse=True)[:100])


@bp.get('/api/ftp/baixar/<nome>')
@login_exigido
def api_ftp_baixar(nome):
    try:
        nome = ftp_service.validar_nome(nome)   # impede caminhos fora do diretorio permitido
    except ftp_service.ErroFTP as e:
        registrar('ftp', 'baixar', 'recusada', {'nome': nome[:100], 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    buf = io.BytesIO()
    try:
        with _ftp() as f:
            f.retrbinary(f'RETR {nome}', buf.write)
    except ftplib.all_errors as e:
        return jsonify({'erro': f'Falha no download por FTP: {str(e)[:100]}'}), 502
    registrar('ftp', 'baixar', 'ok', {'nome': nome, 'bytes': buf.tell()})
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=nome)


# ------------------------------------------------------------------ IMAP: historico das caixas de teste atribuidas

def _txt(valor):
    try:
        return str(make_header(decode_header(valor or '')))[:150]
    except Exception:
        return (valor or '')[:150]


@bp.post('/api/email/caixa')
@login_exigido
def api_caixa():
    d = request.get_json(silent=True) or {}
    caixa = str(d.get('caixa') or '').strip()
    permitidas = config.caixas_permitidas(g.usuario['username'])
    if caixa not in permitidas:   # Admin NAO le qualquer caixa: so as atribuidas a ele
        registrar('email', 'caixa_consultar', 'recusada', {'caixa': caixa, 'motivo': 'caixa não atribuída ao usuário'})
        return jsonify({'erro': 'Essa caixa não está atribuída ao seu usuário.'}), 403
    pasta = 'Sent' if d.get('pasta') == 'enviados' else 'INBOX'
    try:
        imap = imaplib.IMAP4(current_app.config['SMTP_HOST'], 143, timeout=10)
        imap.login(caixa, d.get('senha') or '')
        try:
            if imap.select(pasta, readonly=True)[0] != 'OK':
                return jsonify({'erro': f'Pasta {pasta} inexistente.'}), 404
            _, ids = imap.search(None, 'ALL')
            ultimos = ids[0].split()[-15:]
            mensagens = []
            for i in reversed(ultimos):
                _, dados = imap.fetch(i, '(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM TO DATE MESSAGE-ID)])')
                m = message_from_bytes(dados[0][1])
                mensagens.append({'assunto': _txt(m['Subject']), 'de': _txt(m['From']), 'para': _txt(m['To']),
                                  'data': _txt(m['Date']), 'message_id': _txt(m['Message-ID'])})
        finally:
            imap.logout()
    except (imaplib.IMAP4.error, OSError) as e:
        registrar('email', 'caixa_consultar', 'falha', {'caixa': caixa, 'pasta': pasta, 'erro': str(e)[:100]})
        return jsonify({'erro': f'IMAP: {type(e).__name__}: {str(e)[:100]}'}), 502
    registrar('email', 'caixa_consultar', 'ok', {'caixa': caixa, 'pasta': pasta, 'quantidade': len(mensagens)})
    return jsonify({'caixa': caixa, 'pasta': pasta, 'mensagens': mensagens})
