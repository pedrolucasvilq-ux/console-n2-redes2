"""Telas e API do modulo Samba (opcao 9 - arquivos em rede)."""
import json

from flask import Blueprint, g, jsonify, render_template, request

from .. import coletas, db, tarefas
from ..auditoria import registrar
from ..seguranca import exige, login_exigido
from . import config

bp = Blueprint('samba', __name__)
RECURSO = 'samba'


def _usuarios(con):
    return {r['nome']: r for r in con.execute('SELECT * FROM samba_usuario ORDER BY nome')}


def _grupos(con):
    return [r['nome'] for r in con.execute('SELECT nome FROM samba_grupo ORDER BY nome')]


def _estado_atual(con):
    return [{'nome': r['nome'], 'comentario': r['comentario'], 'leitura': json.loads(r['leitura']),
             'escrita': json.loads(r['escrita']), 'navegavel': bool(r['navegavel']), 'criptografia': r['criptografia']}
            for r in con.execute('SELECT * FROM samba_compartilhamento ORDER BY nome')]


def _resposta_erro(e):
    if isinstance(e, tarefas.Ocupado):
        return jsonify({'erro': str(e), 'tarefa': e.tarefa_id}), 409
    return jsonify({'erro': str(e)}), 400


def _enfileirar(con, tipo, parametros, chave, acao_auditoria, detalhes, segredo=None):
    try:
        with db.transacao(con):
            tid, nova = tarefas.criar(con, tipo, RECURSO, parametros, chave, segredo=segredo)
            if nova:
                registrar(RECURSO, acao_auditoria, 'solicitada', {**detalhes, 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        registrar(RECURSO, acao_auditoria, 'recusada', {**detalhes, 'motivo': str(e)})
        return _resposta_erro(e)
    return jsonify({'tarefa': tid}), 202


def _enfileirar_versao(con, estado, origem, chave, detalhes):
    """Cria versao candidata + tarefa de aplicacao na mesma transacao. O banco so muda o estado
    efetivo (tabela samba_compartilhamento) depois que o script confirmar a aplicacao."""
    repetida = con.execute('SELECT id FROM tarefa WHERE chave = ?', (chave or '',)).fetchone()
    if repetida:  # mesma solicitacao enviada de novo: devolve a tarefa original, sem nova versao
        return jsonify({'tarefa': repetida['id'], 'repetida': True}), 202
    estado = config.normalizar_estado(estado)
    if estado == config.normalizar_estado(_estado_atual(con)):
        return jsonify({'erro': 'Nenhuma alteração em relação à configuração aplicada.'}), 400
    try:
        with db.transacao(con):
            numero = (con.execute('SELECT COALESCE(MAX(numero), 0) FROM samba_versao').fetchone()[0]) + 1
            tid, nova = tarefas.criar(con, 'samba.aplicar', RECURSO, {'versao': numero}, chave)
            if nova:
                conteudo = config.gerar_conf(estado, numero)
                con.execute('INSERT INTO samba_versao (numero, estado, conteudo, sha256, situacao, origem, usuario, '
                            'tarefa_id, criada) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                            (numero, json.dumps(estado, ensure_ascii=False), conteudo, config.sha256(conteudo),
                             'pendente', origem, g.usuario['username'], tid, db.agora_iso()))
                registrar(RECURSO, 'configuracao_solicitar', 'solicitada',
                          {**detalhes, 'versao': numero, 'origem': origem, 'tarefa': tid}, con=con)
    except (tarefas.Ocupado, tarefas.ChaveInvalida) as e:
        registrar(RECURSO, 'configuracao_solicitar', 'recusada', {**detalhes, 'motivo': str(e)})
        return _resposta_erro(e)
    return jsonify({'tarefa': tid}), 202


# ------------------------------------------------------------------ paginas e consultas

@bp.get('/samba')
@login_exigido
def pagina():
    return render_template('samba.html', criptografias=config.CRIPTOGRAFIA, cota_max=config.COTA_MAX_MB)


@bp.get('/api/samba/estado')
@login_exigido
def api_estado():
    con = db.get()
    col = coletas.ler(con, 'samba')
    dados = col['dados'] or {}
    if col['desatualizado']:
        dados = {**dados, 'smbd': 'desconhecido', 'nmbd': 'desconhecido'}
    usuarios = [{**dict(r), 'grupos': json.loads(r['grupos']), 'habilitado': bool(r['habilitado'])}
                for r in _usuarios(con).values()]
    versoes = [dict(r) for r in con.execute(
        'SELECT id, numero, situacao, atual, motivo, origem, usuario, tarefa_id, criada, sha256 '
        'FROM samba_versao ORDER BY numero DESC LIMIT 30')]
    aberta = con.execute("SELECT id, tipo, situacao FROM tarefa WHERE recurso = 'samba' AND situacao IN "
                         "('solicitada', 'em_execucao', 'desconhecido')").fetchone()
    dados.pop('logs', None)
    return jsonify({
        'coleta': {k: col[k] for k in ('coletado_em', 'idade_s', 'desatualizado', 'fonte', 'erro')},
        'servidor': dados,
        'compartilhamentos': _estado_atual(con),
        'usuarios': usuarios,
        'grupos': _grupos(con),
        'versoes': versoes,
        'tarefa_aberta': dict(aberta) if aberta else None,
    })


@bp.get('/api/samba/versoes/<int:numero>')
@login_exigido
def api_versao(numero):
    v = db.get().execute('SELECT numero, situacao, origem, usuario, criada, sha256, conteudo, motivo '
                         'FROM samba_versao WHERE numero = ?', (numero,)).fetchone()
    if v is None:
        return jsonify({'erro': 'Versão não encontrada.'}), 404
    return jsonify(dict(v))


@bp.get('/api/samba/logs')
@login_exigido
def api_logs():
    col = coletas.ler(db.get(), 'samba')
    linhas = list(reversed((col['dados'] or {}).get('logs', [])))
    q = (request.args.get('q') or '').strip().lower()[:80]
    if q:
        linhas = [l for l in linhas if q in l.lower()]
    pagina = max(1, min(int(request.args.get('pagina', 1) or 1), 1000))
    total = len(linhas)
    registrar(RECURSO, 'logs_consultar', 'ok', {'q': q, 'pagina': pagina})
    return jsonify({'linhas': linhas[(pagina - 1) * 40: pagina * 40], 'total': total, 'pagina': pagina,
                    'paginas': max(1, -(-total // 40)), 'idade_s': col['idade_s'], 'desatualizado': col['desatualizado']})


# ------------------------------------------------------------------ compartilhamentos (Admin)

@bp.post('/api/samba/compartilhamentos')
@exige('configurar', RECURSO)
def api_salvar_compartilhamento():
    d = request.get_json(silent=True) or {}
    con = db.get()
    try:
        c = config.validar_compartilhamento(d, set(_usuarios(con)), set(_grupos(con)))
    except config.ErroValidacao as e:
        registrar(RECURSO, 'compartilhamento_salvar', 'recusada', {'nome': d.get('nome'), 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    atual = _estado_atual(con)
    anterior = next((x for x in atual if x['nome'] == c['nome']), None)
    novo = [x for x in atual if x['nome'] != c['nome']] + [c]
    origem = f"compartilhamento {c['nome']} {'alterado' if anterior else 'criado'}"
    return _enfileirar_versao(con, novo, origem, d.get('chave'),
                              {'compartilhamento': c['nome'], 'diferencas': config.diferencas(anterior, c)})


@bp.post('/api/samba/compartilhamentos/<nome>/remover')
@exige('configurar', RECURSO)
def api_remover_compartilhamento(nome):
    d = request.get_json(silent=True) or {}
    con = db.get()
    atual = _estado_atual(con)
    if not any(x['nome'] == nome for x in atual):
        return jsonify({'erro': 'Compartilhamento não encontrado.'}), 404
    novo = [x for x in atual if x['nome'] != nome]
    return _enfileirar_versao(con, novo, f'compartilhamento {nome} removido', d.get('chave'),
                              {'compartilhamento': nome, 'remocao': True,
                               'dados': 'pasta e arquivos mantidos em disco (retenção)'})


@bp.post('/api/samba/versoes/<int:numero>/restaurar')
@exige('configurar', RECURSO)
def api_restaurar(numero):
    d = request.get_json(silent=True) or {}
    con = db.get()
    v = con.execute('SELECT * FROM samba_versao WHERE numero = ?', (numero,)).fetchone()
    if v is None:
        return jsonify({'erro': 'Versão não encontrada.'}), 404
    estado = json.loads(v['estado'])
    usuarios, grupos = set(_usuarios(con)), set(_grupos(con))
    try:
        estado = [config.validar_compartilhamento(c, usuarios, grupos) for c in estado]
    except config.ErroValidacao as e:
        msg = f'A versão {numero} referencia usuários/grupos que não existem mais: {e}'
        registrar(RECURSO, 'versao_restaurar', 'recusada', {'versao': numero, 'motivo': msg})
        return jsonify({'erro': msg}), 400
    return _enfileirar_versao(con, estado, f'restauração da versão {numero}', d.get('chave'),
                              {'restaurar_versao': numero})


# ------------------------------------------------------------------ usuarios e grupos (Admin)

@bp.post('/api/samba/usuarios')
@exige('configurar', RECURSO)
def api_criar_usuario():
    d = request.get_json(silent=True) or {}
    con = db.get()
    try:
        u = config.validar_usuario(d, set(_grupos(con)), set(_usuarios(con)), novo=True)
    except config.ErroValidacao as e:
        registrar(RECURSO, 'usuario_criar', 'recusada', {'nome': d.get('nome'), 'motivo': str(e)})
        return jsonify({'erro': str(e)}), 400
    senha = u.pop('senha')
    return _enfileirar(con, 'samba.usuario_criar', u, d.get('chave'), 'usuario_criar', u, segredo=senha)


@bp.post('/api/samba/usuarios/<nome>')
@exige('configurar', RECURSO)
def api_alterar_usuario(nome):
    d = request.get_json(silent=True) or {}
    con = db.get()
    existentes = _usuarios(con)
    try:
        u = config.validar_usuario({**d, 'nome': nome}, set(_grupos(con)), set(existentes), novo=False)
    except config.ErroValidacao as e:
        return jsonify({'erro': str(e)}), 400
    antes = existentes[nome]
    antes_d = {'grupos': json.loads(antes['grupos']), 'cota_soft_mb': antes['cota_soft_mb'],
               'cota_hard_mb': antes['cota_hard_mb'], 'habilitado': bool(antes['habilitado'])}
    diff = config.diferencas(antes_d, {k: u[k] for k in antes_d})
    if not diff:
        return jsonify({'erro': 'Nenhuma alteração.'}), 400
    return _enfileirar(con, 'samba.usuario_alterar', u, d.get('chave'), 'usuario_alterar',
                       {'usuario': nome, 'diferencas': diff})


@bp.post('/api/samba/usuarios/<nome>/senha')
@exige('configurar', RECURSO)
def api_senha_usuario(nome):
    d = request.get_json(silent=True) or {}
    con = db.get()
    if nome not in _usuarios(con):
        return jsonify({'erro': 'Usuário não encontrado.'}), 404
    try:
        senha = config.validar_senha_smb(d.get('senha'))
    except config.ErroValidacao as e:
        return jsonify({'erro': str(e)}), 400
    return _enfileirar(con, 'samba.usuario_senha', {'nome': nome}, d.get('chave'), 'usuario_senha',
                       {'usuario': nome}, segredo=senha)


@bp.post('/api/samba/usuarios/<nome>/remover')
@exige('configurar', RECURSO)
def api_remover_usuario(nome):
    d = request.get_json(silent=True) or {}
    con = db.get()
    if nome not in _usuarios(con):
        return jsonify({'erro': 'Usuário não encontrado.'}), 404
    em_uso = [c['nome'] for c in _estado_atual(con) if nome in c['leitura'] + c['escrita']]
    if em_uso:
        return jsonify({'erro': f'O usuário ainda tem acesso a: {", ".join(em_uso)}. Retire-o antes de remover.'}), 409
    return _enfileirar(con, 'samba.usuario_remover', {'nome': nome}, d.get('chave'), 'usuario_remover',
                       {'usuario': nome})


@bp.post('/api/samba/grupos')
@exige('configurar', RECURSO)
def api_criar_grupo():
    d = request.get_json(silent=True) or {}
    con = db.get()
    try:
        nome = config.validar_grupo(d.get('nome'), set(_grupos(con)))
    except config.ErroValidacao as e:
        return jsonify({'erro': str(e)}), 400
    return _enfileirar(con, 'samba.grupo_criar', {'nome': nome}, d.get('chave'), 'grupo_criar', {'grupo': nome})


@bp.post('/api/samba/grupos/<nome>/remover')
@exige('configurar', RECURSO)
def api_remover_grupo(nome):
    d = request.get_json(silent=True) or {}
    con = db.get()
    if nome not in _grupos(con):
        return jsonify({'erro': 'Grupo não encontrado.'}), 404
    membros = [n for n, r in _usuarios(con).items() if nome in json.loads(r['grupos'])]
    em_uso = [c['nome'] for c in _estado_atual(con) if f'@{nome}' in c['leitura'] + c['escrita']]
    if membros or em_uso:
        return jsonify({'erro': f'Grupo em uso (membros: {membros or "-"}; compartilhamentos: {em_uso or "-"}).'}), 409
    return _enfileirar(con, 'samba.grupo_remover', {'nome': nome}, d.get('chave'), 'grupo_remover', {'grupo': nome})


# ------------------------------------------------------------------ operacao (Admin e Operador com escopo)

@bp.post('/api/samba/servico')
@exige('operar', RECURSO)
def api_servico():
    d = request.get_json(silent=True) or {}
    acao = d.get('acao')
    if acao not in ('start', 'stop', 'restart'):
        return jsonify({'erro': 'Ação inválida.'}), 400
    if d.get('servidor') != 'debian':
        return jsonify({'erro': 'Servidor inválido.'}), 400
    return _enfileirar(db.get(), 'samba.servico', {'acao': acao}, d.get('chave'), f'servico_{acao}',
                       {'servidor': 'debian', 'unidades': 'smbd nmbd'})


@bp.post('/api/samba/testar')
@exige('tarefas_novos', RECURSO)
def api_testar():
    d = request.get_json(silent=True) or {}
    con = db.get()
    usuario = str(d.get('usuario') or '').strip().lower()
    comp = str(d.get('compartilhamento') or '').strip().lower()
    acao = d.get('acao')
    if not config.RE_USR.match(usuario) or not config.RE_COMP.match(comp) or acao not in ('ler', 'escrever'):
        return jsonify({'erro': 'Parâmetros inválidos para o teste.'}), 400
    if comp not in [c['nome'] for c in _estado_atual(con)]:
        return jsonify({'erro': 'Compartilhamento não existe.'}), 404
    try:
        senha = config.validar_senha_smb(d.get('senha'))
    except config.ErroValidacao as e:
        return jsonify({'erro': str(e)}), 400
    return _enfileirar(con, 'samba.testar_acesso', {'usuario': usuario, 'compartilhamento': comp, 'acao': acao},
                       d.get('chave'), 'testar_acesso', {'usuario': usuario, 'compartilhamento': comp, 'acao': acao},
                       segredo=senha)
