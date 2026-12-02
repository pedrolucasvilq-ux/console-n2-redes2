"""Telas e API do modulo DHCP (incremento 2)."""
import json

from flask import Blueprint, g, jsonify, render_template, request

from .. import coletas, db, tarefas
from ..auditoria import registrar
from ..seguranca import exige, login_exigido
from . import config

bp = Blueprint('dhcp', __name__)
RECURSO = 'dhcp'


def _atuais(con):
    return [dict(r) for r in con.execute('SELECT mac, ip, hostname, descricao FROM dhcp_reserva')]


def _enfileirar(con, reservas, origem, chave_req, detalhes):
    repetida = con.execute('SELECT id FROM tarefa WHERE chave = ?', (chave_req or '',)).fetchone()
    if repetida:
        return jsonify({'tarefa': repetida['id'], 'repetida': True}), 202
    try:
        reservas = config.validar_conjunto(reservas)
    except config.ErroValidacao as e:
        registrar(RECURSO, 'configuracao_solicitar', 'recusada', {**detalhes, 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    atual = con.execute('SELECT estado FROM dhcp_versao WHERE atual = 1').fetchone()
    if atual and json.loads(atual['estado']) == reservas:
        return jsonify({'erro': 'Nenhuma alteração em relação à configuração em vigor.'}), 400
    try:
        with db.transacao(con):
            numero = (con.execute('SELECT COALESCE(MAX(numero), 0) FROM dhcp_versao').fetchone()[0]) + 1
            tid, nova = tarefas.criar(con, 'dhcp.aplicar', RECURSO, {'versao': numero}, chave_req)
            if nova:
                conteudo = config.gerar_conf(reservas)
                con.execute('INSERT INTO dhcp_versao (numero, estado, conteudo, sha256, situacao, origem, usuario, '
                            'tarefa_id, criada) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                            (numero, json.dumps(reservas), conteudo, config.sha256(conteudo), 'pendente', origem,
                             g.usuario['username'], tid, db.agora_iso()))
                registrar(RECURSO, 'configuracao_solicitar', 'solicitada',
                          {**detalhes, 'versao': numero, 'origem': origem, 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        registrar(RECURSO, 'configuracao_solicitar', 'recusada', {**detalhes, 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 409 if isinstance(e, tarefas.Ocupado) else 400
    return jsonify({'tarefa': tid}), 202


@bp.get('/dhcp')
@login_exigido
def pagina():
    return render_template('dhcp.html', parametros=config.resumo_parametros())


@bp.get('/api/dhcp/estado')
@login_exigido
def api_estado():
    con = db.get()
    col = coletas.ler(con, 'dhcp')
    dados = dict(col['dados'] or {})
    dados.pop('logs', None)
    if col['desatualizado']:
        dados['kea'] = 'desconhecido'
    reservas = config.validar_conjunto(_atuais(con))
    por_mac = {r['mac']: r for r in reservas}
    for c in dados.get('concessoes', []):  # cruza concessao (realidade) com reserva (regra)
        r = por_mac.get(c.get('mac'))
        c['reserva'] = r['ip'] if r else None
        c['confere_reserva'] = bool(r) and r['ip'] == c.get('ip')
    versoes = [dict(r) for r in con.execute(
        'SELECT numero, situacao, atual, motivo, origem, usuario, criada, sha256 FROM dhcp_versao ORDER BY numero DESC LIMIT 30')]
    aberta = con.execute("SELECT id, tipo, situacao FROM tarefa WHERE recurso = 'dhcp' AND situacao IN "
                         "('solicitada', 'em_execucao', 'desconhecido')").fetchone()
    return jsonify({'coleta': {k: col[k] for k in ('coletado_em', 'idade_s', 'desatualizado', 'fonte', 'erro')},
                    'servidor': dados, 'parametros': config.resumo_parametros(), 'reservas': reservas,
                    'aplicada': any(v['atual'] for v in versoes), 'versoes': versoes,
                    'tarefa_aberta': dict(aberta) if aberta else None})


@bp.get('/api/dhcp/versoes/<int:numero>')
@login_exigido
def api_versao(numero):
    v = db.get().execute('SELECT numero, situacao, origem, usuario, criada, conteudo, motivo, sha256 '
                         'FROM dhcp_versao WHERE numero = ?', (numero,)).fetchone()
    return (jsonify(dict(v)), 200) if v else (jsonify({'erro': 'Versão não encontrada.'}), 404)


@bp.post('/api/dhcp/ativar')
@exige('configurar', RECURSO)
def api_ativar():
    """Primeira ativacao: so depois de verificar que nao ha outro DHCP no segmento (confirmacao explicita)."""
    d = request.get_json(silent=True) or {}
    con = db.get()
    if con.execute("SELECT 1 FROM dhcp_versao WHERE situacao = 'aplicada'").fetchone():
        return jsonify({'erro': 'O DHCP já foi ativado.'}), 409
    if d.get('sem_outro_dhcp') is not True:
        return jsonify({'erro': 'Confirme que verificou não haver outro servidor DHCP na rede interna.'}), 400
    return _enfileirar(con, [], 'ativação inicial na enp0s8', d.get('chave'), {'verificacao_segmento': 'confirmada pelo usuário'})


@bp.post('/api/dhcp/reservas')
@exige('configurar', RECURSO)
def api_salvar():
    d = request.get_json(silent=True) or {}
    con = db.get()
    try:
        nova = config.validar_reserva(d)
    except config.ErroValidacao as e:
        registrar(RECURSO, 'reserva_salvar', 'recusada', {'mac': d.get('mac'), 'ip': d.get('ip'), 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    atuais = _atuais(con)
    if not con.execute("SELECT 1 FROM dhcp_versao WHERE situacao = 'aplicada'").fetchone():
        return jsonify({'erro': 'Ative o DHCP antes de criar reservas.'}), 409
    substituir = d.get('substituir')
    antiga = next((r for r in atuais if r['mac'] == substituir), None) if substituir else None
    if substituir and antiga is None:
        return jsonify({'erro': 'A reserva a alterar não existe mais. Recarregue a página.'}), 409
    if not substituir and any(r['mac'] == nova['mac'] for r in atuais):
        return jsonify({'erro': 'Já existe reserva para esse MAC; use Editar.'}), 409
    col = coletas.ler(con, 'dhcp')
    for c in (col['dados'] or {}).get('concessoes', []):
        if c.get('ativa') and c.get('ip') == nova['ip'] and c.get('mac') != nova['mac']:
            return jsonify({'erro': f"Conflito: {nova['ip']} está concedido agora a outro cliente ({c.get('mac')})."}), 409
    reservas = [r for r in atuais if r['mac'] != (antiga or {}).get('mac')] + [nova]
    return _enfileirar(con, reservas, f"reserva {nova['mac']} → {nova['ip']} {'alterada' if antiga else 'criada'}",
                       d.get('chave'), {'antes': antiga, 'depois': nova})


@bp.post('/api/dhcp/reservas/<mac>/remover')
@exige('configurar', RECURSO)
def api_remover(mac):
    d = request.get_json(silent=True) or {}
    con = db.get()
    atuais = _atuais(con)
    alvo = next((r for r in atuais if r['mac'] == mac), None)
    if alvo is None:
        return jsonify({'erro': 'Reserva não encontrada.'}), 404
    return _enfileirar(con, [r for r in atuais if r['mac'] != mac], f"reserva {mac} removida", d.get('chave'),
                       {'removida': alvo, 'observacao': 'a concessão ativa não é revogada; vale na próxima solicitação'})


@bp.post('/api/dhcp/versoes/<int:numero>/restaurar')
@exige('configurar', RECURSO)
def api_restaurar(numero):
    d = request.get_json(silent=True) or {}
    con = db.get()
    v = con.execute('SELECT * FROM dhcp_versao WHERE numero = ?', (numero,)).fetchone()
    if v is None or v['situacao'] != 'aplicada':
        return jsonify({'erro': 'Só é possível restaurar versões que chegaram a ser aplicadas.'}), 400
    return _enfileirar(con, json.loads(v['estado']), f'restauração da versão {numero}', d.get('chave'),
                       {'restaurar_versao': numero})


@bp.post('/api/dhcp/servico')
@exige('operar', RECURSO)
def api_servico():
    d = request.get_json(silent=True) or {}
    acao = d.get('acao')
    if acao not in ('start', 'stop', 'restart') or d.get('servidor') != 'debian':
        return jsonify({'erro': 'Ação ou servidor inválido.'}), 400
    con = db.get()
    try:
        with db.transacao(con):
            tid, nova = tarefas.criar(con, 'dhcp.servico', RECURSO, {'acao': acao}, d.get('chave'))
            if nova:
                registrar(RECURSO, f'servico_{acao}', 'solicitada', {'servidor': 'debian', 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        return jsonify({'erro': str(e)}), 409 if isinstance(e, tarefas.Ocupado) else 400
    return jsonify({'tarefa': tid}), 202


@bp.get('/api/dhcp/logs')
@login_exigido
def api_logs():
    col = coletas.ler(db.get(), 'dhcp')
    linhas = list(reversed((col['dados'] or {}).get('logs', [])))
    q = (request.args.get('q') or '').strip().lower()[:80]
    if q:
        linhas = [l for l in linhas if q in l.lower()]
    pagina = max(1, min(int(request.args.get('pagina', 1) or 1), 1000))
    total = len(linhas)
    registrar(RECURSO, 'logs_consultar', 'ok', {'q': q, 'pagina': pagina})
    return jsonify({'linhas': linhas[(pagina - 1) * 40: pagina * 40], 'total': total, 'pagina': pagina,
                    'paginas': max(1, -(-total // 40)), 'idade_s': col['idade_s'], 'desatualizado': col['desatualizado']})
