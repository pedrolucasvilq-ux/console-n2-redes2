"""Telas e API do modulo DNS (incremento 1)."""
import json
import re
import subprocess

from flask import Blueprint, g, jsonify, render_template, request

from .. import coletas, db, tarefas
from ..auditoria import registrar
from ..seguranca import exige, login_exigido
from . import config

bp = Blueprint('dns', __name__)
RECURSO = 'dns'
RE_CONSULTA = re.compile(r'^[A-Za-z0-9.-]{1,253}$')
TIPOS_CONSULTA = ('A', 'MX', 'CNAME', 'TXT', 'SOA', 'NS', 'PTR', 'ANY')


def _atuais(con):
    return [{'chave': r['chave'], 'nome': r['nome'], 'tipo': r['tipo'], 'valor': r['valor'],
             'prioridade': r['prioridade'], 'ttl': r['ttl'], 'ptr': bool(r['ptr'])}
            for r in con.execute('SELECT * FROM dns_registro')]


def _enfileirar_versao(con, registros, origem, chave_req, detalhes):
    repetida = con.execute('SELECT id FROM tarefa WHERE chave = ?', (chave_req or '',)).fetchone()
    if repetida:
        return jsonify({'tarefa': repetida['id'], 'repetida': True}), 202
    try:
        registros = config.validar_conjunto(registros)
    except config.ErroValidacao as e:
        registrar(RECURSO, 'zona_solicitar', 'recusada', {**detalhes, 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    atual = con.execute('SELECT estado FROM dns_versao WHERE atual = 1').fetchone()
    if atual and json.loads(atual['estado']) == registros:
        return jsonify({'erro': 'Nenhuma alteração em relação à zona em vigor.'}), 400
    try:
        with db.transacao(con):
            ultimo = con.execute('SELECT MAX(numero), MAX(serial) FROM dns_versao').fetchone()
            numero = (ultimo[0] or 0) + 1
            serial = config.proximo_serial(ultimo[1])
            tid, nova = tarefas.criar(con, 'dns.aplicar', RECURSO, {'versao': numero}, chave_req)
            if nova:
                direta, reversa = config.gerar_zonas(registros, serial, numero)
                _, sha = config.pacote(direta, reversa, serial)
                con.execute('INSERT INTO dns_versao (numero, serial, estado, direta, reversa, sha256, situacao, origem, '
                            'usuario, tarefa_id, criada) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                            (numero, serial, json.dumps(registros), direta, reversa, sha, 'pendente', origem,
                             g.usuario['username'], tid, db.agora_iso()))
                registrar(RECURSO, 'zona_solicitar', 'solicitada',
                          {**detalhes, 'versao': numero, 'serial': serial, 'origem': origem, 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        registrar(RECURSO, 'zona_solicitar', 'recusada', {**detalhes, 'motivo': str(e)})
        code = 409 if isinstance(e, tarefas.Ocupado) else 400
        return jsonify({'erro': str(e)}), code
    return jsonify({'tarefa': tid}), 202


@bp.get('/dns')
@login_exigido
def pagina():
    return render_template('dns.html', tipos=config.TIPOS, zona=config.ZONA, tipos_consulta=TIPOS_CONSULTA)


@bp.get('/api/dns/estado')
@login_exigido
def api_estado():
    con = db.get()
    col = coletas.ler(con, 'dns')
    dados = dict(col['dados'] or {})
    dados.pop('logs', None)
    if col['desatualizado']:
        dados['named'] = 'desconhecido'
    versoes = [dict(r) for r in con.execute(
        'SELECT numero, serial, situacao, atual, motivo, origem, usuario, criada FROM dns_versao ORDER BY numero DESC LIMIT 30')]
    aberta = con.execute("SELECT id, tipo, situacao FROM tarefa WHERE recurso = 'dns' AND situacao IN "
                         "('solicitada', 'em_execucao', 'desconhecido')").fetchone()
    registros = config.validar_conjunto(_atuais(con)) if versoes else []
    return jsonify({'coleta': {k: col[k] for k in ('coletado_em', 'idade_s', 'desatualizado', 'fonte', 'erro')},
                    'servidor': dados, 'zona': config.ZONA, 'zona_reversa': config.ZONA_REVERSA,
                    'registros': registros, 'aplicada': any(v['atual'] for v in versoes),
                    'semente': config.SEMENTE, 'versoes': versoes,
                    'tarefa_aberta': dict(aberta) if aberta else None})


@bp.get('/api/dns/versoes/<int:numero>')
@login_exigido
def api_versao(numero):
    v = db.get().execute('SELECT numero, serial, situacao, origem, usuario, criada, direta, reversa, motivo '
                         'FROM dns_versao WHERE numero = ?', (numero,)).fetchone()
    if v is None:
        return jsonify({'erro': 'Versão não encontrada.'}), 404
    return jsonify(dict(v))


@bp.post('/api/dns/inicializar')
@exige('configurar', RECURSO)
def api_inicializar():
    d = request.get_json(silent=True) or {}
    con = db.get()
    if con.execute("SELECT 1 FROM dns_versao WHERE situacao = 'aplicada'").fetchone():
        return jsonify({'erro': 'As zonas já foram inicializadas.'}), 409
    registros = [config.validar_registro(r) for r in config.SEMENTE]
    return _enfileirar_versao(con, registros, 'configuração inicial', d.get('chave'), {'inicial': True})


@bp.post('/api/dns/registros')
@exige('configurar', RECURSO)
def api_salvar():
    d = request.get_json(silent=True) or {}
    con = db.get()
    try:
        novo = config.validar_registro(d)
    except config.ErroValidacao as e:
        registrar(RECURSO, 'registro_salvar', 'recusada', {'nome': d.get('nome'), 'tipo': d.get('tipo'), 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    atuais = _atuais(con)
    antigo = next((r for r in atuais if r['chave'] == d.get('substituir')), None) if d.get('substituir') else None
    if d.get('substituir') and antigo is None:
        return jsonify({'erro': 'O registro a alterar não existe mais (a zona mudou). Recarregue a página.'}), 409
    registros = [r for r in atuais if r['chave'] != (antigo or {}).get('chave')] + [novo]
    acao = 'alterado' if antigo else 'criado'
    return _enfileirar_versao(con, registros, f"registro {novo['nome']} {novo['tipo']} {acao}", d.get('chave'),
                              {'antes': antigo, 'depois': novo})


@bp.post('/api/dns/registros/<chave_reg>/remover')
@exige('configurar', RECURSO)
def api_remover(chave_reg):
    d = request.get_json(silent=True) or {}
    con = db.get()
    atuais = _atuais(con)
    alvo = next((r for r in atuais if r['chave'] == chave_reg), None)
    if alvo is None:
        return jsonify({'erro': 'Registro não encontrado.'}), 404
    return _enfileirar_versao(con, [r for r in atuais if r['chave'] != chave_reg],
                              f"registro {alvo['nome']} {alvo['tipo']} removido", d.get('chave'), {'removido': alvo})


@bp.post('/api/dns/versoes/<int:numero>/restaurar')
@exige('configurar', RECURSO)
def api_restaurar(numero):
    d = request.get_json(silent=True) or {}
    con = db.get()
    v = con.execute('SELECT * FROM dns_versao WHERE numero = ?', (numero,)).fetchone()
    if v is None:
        return jsonify({'erro': 'Versão não encontrada.'}), 404
    if v['situacao'] != 'aplicada':
        return jsonify({'erro': 'Só é possível restaurar versões que chegaram a ser aplicadas.'}), 400
    return _enfileirar_versao(con, json.loads(v['estado']), f'restauração da versão {numero}', d.get('chave'),
                              {'restaurar_versao': numero, 'serial_antigo': v['serial']})


@bp.post('/api/dns/servico')
@exige('operar', RECURSO)
def api_servico():
    d = request.get_json(silent=True) or {}
    acao = d.get('acao')
    if acao not in ('start', 'stop', 'restart') or d.get('servidor') != 'debian':
        return jsonify({'erro': 'Ação ou servidor inválido.'}), 400
    con = db.get()
    try:
        with db.transacao(con):
            tid, nova = tarefas.criar(con, 'dns.servico', RECURSO, {'acao': acao}, d.get('chave'))
            if nova:
                registrar(RECURSO, f'servico_{acao}', 'solicitada', {'servidor': 'debian', 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        return jsonify({'erro': str(e)}), 409 if isinstance(e, tarefas.Ocupado) else 400
    return jsonify({'tarefa': tid}), 202


@bp.post('/api/dns/consultar')
@login_exigido
def api_consultar():
    """Consulta real ao servidor (dig), so leitura. Mostra o cabecalho: NXDOMAIN fica visivel."""
    d = request.get_json(silent=True) or {}
    nome = str(d.get('nome') or '').strip()
    tipo = str(d.get('tipo') or 'A').upper()
    tcp = bool(d.get('tcp'))
    reverso = tipo == 'PTR'
    if tipo not in TIPOS_CONSULTA or not RE_CONSULTA.match(nome) or nome.startswith('-'):
        return jsonify({'erro': 'Nome ou tipo inválido para consulta.'}), 400
    cmd = ['dig', '@192.168.100.10', '+time=3', '+tries=1', '+nocookie']
    if tcp:
        cmd.append('+tcp')
    cmd += (['-x', nome] if reverso else [nome, tipo])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        saida = r.stdout or r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        saida = f'(falha ao executar dig: {type(e).__name__})'
    status = re.search(r'status: ([A-Z]+)', saida)
    registrar(RECURSO, 'consultar', status.group(1) if status else 'sem_resposta',
              {'nome': nome, 'tipo': tipo, 'tcp': tcp})
    return jsonify({'comando': ' '.join(cmd), 'status': status.group(1) if status else None, 'saida': saida[-4000:]})


@bp.get('/api/dns/logs')
@login_exigido
def api_logs():
    col = coletas.ler(db.get(), 'dns')
    linhas = list(reversed((col['dados'] or {}).get('logs', [])))
    q = (request.args.get('q') or '').strip().lower()[:80]
    if q:
        linhas = [l for l in linhas if q in l.lower()]
    pagina = max(1, min(int(request.args.get('pagina', 1) or 1), 1000))
    total = len(linhas)
    registrar(RECURSO, 'logs_consultar', 'ok', {'q': q, 'pagina': pagina})
    return jsonify({'linhas': linhas[(pagina - 1) * 40: pagina * 40], 'total': total, 'pagina': pagina,
                    'paginas': max(1, -(-total // 40)), 'idade_s': col['idade_s'], 'desatualizado': col['desatualizado']})
