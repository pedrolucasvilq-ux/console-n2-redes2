"""Telas e API do laboratorio virtual (incremento 3)."""
import uuid as uuidlib

from flask import Blueprint, g, jsonify, render_template, request

from .. import coletas, db, segredos, tarefas
from ..auditoria import registrar
from ..seguranca import exige, login_exigido
from . import config
from .execucao import mudar_estado

bp = Blueprint('lab', __name__)
RECURSO = 'lab'
VISIVEIS = ('solicitada', 'em_criacao', 'iniciando', 'disponivel', 'desligada', 'falha', 'em_exclusao')


def _reservado(con):
    q = 'SELECT COALESCE(SUM(memoria_mb), 0), COALESCE(SUM(cpus), 0) FROM lab_instancia WHERE estado IN (%s)' % \
        ','.join('?' * len(config.RESERVAM))
    m, c = con.execute(q, config.RESERVAM).fetchone()
    return {'memoria_mb': m, 'cpus': c}


def _do_usuario(con, dono):
    q = 'SELECT COUNT(*), COALESCE(SUM(memoria_mb), 0) FROM lab_instancia WHERE dono = ? AND estado IN (%s)' % \
        ','.join('?' * len(config.ATIVOS))
    n, m = con.execute(q, (dono, *config.ATIVOS)).fetchone()
    return {'instancias': n, 'memoria_mb': m}


def _pode_ver(inst):
    return g.usuario['papel'] == 'Admin' or inst['dono'] == g.usuario['username']


def _negar_dono(inst, acao):
    registrar(RECURSO, acao, 'recusada', {'instancia': inst['nome'], 'dono': inst['dono'], 'motivo': 'não é o proprietário'})
    return jsonify({'erro': 'Ação não autorizada: a instância pertence a outro usuário.'}), 403


def _publico(r):
    d = dict(r)
    d.pop('senha', None)
    d.pop('operacao', None)
    return d


@bp.get('/lab')
@login_exigido
def pagina():
    return render_template('lab.html', imagens=list(config.IMAGENS.values()), perfis=config.PERFIS,
                           autorizados=config.PERFIS_POR_PAPEL.get(g.usuario['papel'], ()),
                           capacidade=config.CAPACIDADE, cota=config.COTA_POR_USUARIO)


@bp.get('/api/lab/estado')
@login_exigido
def api_estado():
    con = db.get()
    col = coletas.ler(con, 'lab')
    inv = col['dados'] or {}
    if g.usuario['papel'] == 'Admin':
        rows = con.execute('SELECT * FROM lab_instancia WHERE estado IN (%s) ORDER BY id DESC' % ','.join('?' * len(VISIVEIS)),
                           VISIVEIS).fetchall()
    else:
        rows = con.execute('SELECT * FROM lab_instancia WHERE dono = ? AND estado IN (%s) ORDER BY id DESC'
                           % ','.join('?' * len(VISIVEIS)), (g.usuario['username'], *VISIVEIS)).fetchall()
    medidas = {i['uuid']: i for i in inv.get('instancias', [])}
    instancias = []
    for r in rows:
        d = _publico(r)
        m = medidas.get(r['uuid']) or {}
        d['host_estado'] = 'desconhecido' if col['desatualizado'] else m.get('estado', 'ausente')
        d['memoria_medida_mb'] = m.get('memoria_medida_mb')
        d['cpu_medida_pct'] = m.get('cpu_medida_pct')
        d['eventos'] = [dict(e) for e in con.execute(
            'SELECT instante, de, para, detalhe FROM lab_evento WHERE instancia_id = ? ORDER BY id DESC LIMIT 8', (r['id'],))]
        aberta = con.execute("SELECT id, tipo, situacao FROM tarefa WHERE recurso = ? AND situacao IN "
                             "('solicitada','em_execucao','desconhecido')", (f"lab-{r['id']}",)).fetchone()
        d['tarefa_aberta'] = dict(aberta) if aberta else None
        instancias.append(d)
    return jsonify({'coleta': {k: col[k] for k in ('coletado_em', 'idade_s', 'desatualizado', 'fonte', 'erro')},
                    'host': inv.get('host'), 'virtualbox': inv.get('virtualbox'), 'imagem_base': inv.get('imagem_base'),
                    'capacidade': config.CAPACIDADE, 'reservado': _reservado(con),
                    'minha_cota': {**_do_usuario(con, g.usuario['username']), 'limite': config.COTA_POR_USUARIO},
                    'instancias': instancias})


@bp.post('/api/lab/instancias')
@exige('tarefas_novos', RECURSO)
def api_solicitar():
    """Admissao: verifica perfil autorizado, cota e capacidade e RESERVA na mesma transacao (BEGIN IMMEDIATE),
    para que solicitacoes concorrentes nao reservem a mesma capacidade."""
    d = request.get_json(silent=True) or {}
    perfil, imagem = d.get('perfil'), d.get('imagem', 'debian13-xfce-xrdp')
    if imagem not in config.IMAGENS:
        return jsonify({'erro': 'Imagem inexistente no catálogo.'}), 400
    con = db.get()
    repetida = con.execute('SELECT id FROM tarefa WHERE chave = ?', (d.get('chave') or '',)).fetchone()
    if repetida:
        return jsonify({'tarefa': repetida['id'], 'repetida': True}), 202
    u = g.usuario
    try:
        with db.transacao(con):
            config.admitir(u['papel'], perfil, _reservado(con), _do_usuario(con, u['username']))
            p = config.PERFIS[perfil]
            img = config.IMAGENS[imagem]
            numero = con.execute('SELECT COALESCE(MAX(id), 0) + 1 FROM lab_instancia').fetchone()[0]
            agora = db.agora_iso()
            cur = con.execute(
                'INSERT INTO lab_instancia (nome, dono, perfil, cpus, memoria_mb, imagem, operacao, estado, criada, atualizada) '
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'solicitada', ?, ?)",
                (config.nome_instancia(u['username'], numero), u['username'], perfil, p['cpus'], p['memoria_mb'],
                 f"{img['id']} v{img['versao']}", str(uuidlib.uuid4()), agora, agora))
            inst_id = cur.lastrowid
            con.execute("INSERT INTO lab_evento (instancia_id, instante, de, para, detalhe) VALUES (?, ?, NULL, 'solicitada', ?)",
                        (inst_id, agora, f"reserva de {p['cpus']} vCPU e {p['memoria_mb']} MiB"))
            tid, _ = tarefas.criar(con, 'lab.criar', f'lab-{inst_id}', {'instancia': inst_id}, d.get('chave'))
            registrar(RECURSO, 'instancia_solicitar', 'solicitada',
                      {'instancia_id': inst_id, 'perfil': perfil, 'imagem': imagem, 'tarefa': tid}, con=con)
    except config.Recusa as e:
        registrar(RECURSO, 'instancia_solicitar', 'recusada', {'perfil': perfil, 'motivo': str(e)})
        return jsonify({'erro': str(e)}), e.codigo
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        return jsonify({'erro': str(e)}), 400
    return jsonify({'tarefa': tid, 'instancia': inst_id}), 202


def _acao(inst_id, tipo, estados_validos, novo_estado=None, checar_capacidade=False):
    d = request.get_json(silent=True) or {}
    con = db.get()
    inst = con.execute('SELECT * FROM lab_instancia WHERE id = ?', (inst_id,)).fetchone()
    if inst is None or inst['estado'] == 'excluida':
        return jsonify({'erro': 'Instância não encontrada.'}), 404
    if not _pode_ver(inst):
        return _negar_dono(inst, tipo)
    if inst['estado'] not in estados_validos:
        return jsonify({'erro': f"Ação indisponível no estado '{inst['estado']}'."}), 409
    try:
        with db.transacao(con):
            if checar_capacidade:  # religar volta a reservar CPU/RAM
                config.checar_capacidade(config.PERFIS[inst['perfil']], _reservado(con))
            tid, nova = tarefas.criar(con, tipo, f'lab-{inst_id}', {'instancia': inst_id}, d.get('chave'))
            if nova and novo_estado:
                mudar_estado(con, inst_id, novo_estado, f'{tipo} solicitada por {g.usuario["username"]}')
            if nova:
                registrar(RECURSO, tipo, 'solicitada', {'instancia': inst['nome'], 'dono': inst['dono'], 'tarefa': tid}, con=con)
    except config.Recusa as e:
        registrar(RECURSO, tipo, 'recusada', {'instancia': inst['nome'], 'motivo': str(e)})
        return jsonify({'erro': str(e)}), e.codigo
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        return jsonify({'erro': str(e)}), 409
    return jsonify({'tarefa': tid}), 202


@bp.post('/api/lab/instancias/<int:inst_id>/iniciar')
@exige('tarefas_novos', RECURSO)
def api_iniciar(inst_id):
    return _acao(inst_id, 'lab.iniciar', ('desligada',), 'iniciando', checar_capacidade=True)


@bp.post('/api/lab/instancias/<int:inst_id>/desligar')
@exige('tarefas_novos', RECURSO)
def api_desligar(inst_id):
    return _acao(inst_id, 'lab.desligar', ('disponivel', 'iniciando'))


@bp.post('/api/lab/instancias/<int:inst_id>/excluir')
@exige('tarefas_novos', RECURSO)
def api_excluir(inst_id):
    return _acao(inst_id, 'lab.excluir', ('disponivel', 'desligada', 'falha'), 'em_exclusao')


@bp.post('/api/lab/instancias/<int:inst_id>/acesso')
@exige('tarefas_novos', RECURSO)
def api_acesso(inst_id):
    """Dados de conexao so para o proprietario (ou Admin) e so com o desktop verificado (estado disponivel)."""
    con = db.get()
    inst = con.execute('SELECT * FROM lab_instancia WHERE id = ?', (inst_id,)).fetchone()
    if inst is None or inst['estado'] == 'excluida':
        return jsonify({'erro': 'Instância não encontrada.'}), 404
    if not _pode_ver(inst):
        return _negar_dono(inst, 'acesso')
    if inst['estado'] != 'disponivel' or not inst['senha']:
        return jsonify({'erro': 'O desktop ainda não está disponível.'}), 409
    registrar(RECURSO, 'acesso_liberado', 'ok', {'instancia': inst['nome'], 'dono': inst['dono'], 'ip': inst['ip']})
    return jsonify({'endereco': inst['ip'], 'porta': config.PORTA_RDP, 'usuario': 'aluno',
                    'senha': segredos.decifrar(inst['senha']), 'cliente': f"remmina -c rdp://aluno@{inst['ip']}"})
