"""Laboratorio virtual: admissao (perfil, cota, capacidade), dono, prontidao, recuperacao e reconciliacao."""
import uuid

import pytest

from app import db, segredos, worker
from app.lab import config, execucao


def chave():
    return str(uuid.uuid4())


def test_politica_de_admissao():
    vazio = {'memoria_mb': 0, 'cpus': 0}
    sem = {'instancias': 0, 'memoria_mb': 0}
    assert config.admitir('Admin', 'P2', vazio, sem)
    with pytest.raises(config.Recusa) as e:
        config.admitir('Operador', 'P2', vazio, sem)          # perfil nao autorizado para o papel
    assert e.value.codigo == 403
    with pytest.raises(config.Recusa):
        config.admitir('Admin', 'P1', vazio, {'instancias': 1, 'memoria_mb': 1024})   # cota
    with pytest.raises(config.Recusa):
        config.admitir('Admin', 'P2', {'memoria_mb': 2048, 'cpus': 2}, sem)          # sem capacidade
    assert config.admitir('Admin', 'P1', {'memoria_mb': 2048, 'cpus': 2}, sem)        # P2 + P1 cabe
    assert config.nome_instancia('pedro.lucas', 7) == 'lab-pedro-lucas-007'


def test_api_reserva_cota_e_dono(cliente, app):
    adm, op = cliente('admin'), cliente('operador')
    assert cliente('leitor').post('/api/lab/instancias', {'perfil': 'P1', 'chave': chave()}).status_code == 403
    assert op.post('/api/lab/instancias', {'perfil': 'P2', 'chave': chave()}).status_code == 403
    r = op.post('/api/lab/instancias', {'perfil': 'P1', 'chave': chave()})
    assert r.status_code == 202, r.get_json()
    assert op.post('/api/lab/instancias', {'perfil': 'P1', 'chave': chave()}).status_code == 409   # cota de 1
    r = adm.post('/api/lab/instancias', {'perfil': 'P2', 'chave': chave()})
    assert r.status_code == 202                                     # 1024 + 2048 = 3072 (capacidade cheia)
    con = db.abrir(app.config['DB_PATH'])
    con.execute("INSERT INTO usuario (username, senha_hash, papel, escopo, criado_em) "
                "SELECT 'adm2', senha_hash, 'Admin', 'debian', 'x' FROM usuario WHERE username = 'admin'")
    cl2 = cliente()
    cl2.login('adm2', 'Admin12345x')
    import re
    cl2.csrf = re.search(r'name="csrf" content="([^"]+)"', cl2.c.get('/').get_data(as_text=True)).group(1)
    r = cl2.post('/api/lab/instancias', {'perfil': 'P1', 'chave': chave()})
    assert r.status_code == 409 and 'capacidade' in r.get_json()['erro']   # recusa sem capacidade
    inst_op = con.execute("SELECT id FROM lab_instancia WHERE dono = 'operador'").fetchone()['id']
    assert cliente('oper2').post(f'/api/lab/instancias/{inst_op}/excluir', {'chave': chave()}).status_code == 403
    estado_op = op.get('/api/lab/estado').get_json()
    assert all(i['dono'] == 'operador' for i in estado_op['instancias'])
    assert estado_op['reservado'] == {'memoria_mb': 3072, 'cpus': 3}
    assert op.post(f'/api/lab/instancias/{inst_op}/acesso', {}).status_code == 409    # ainda nao disponivel


class AgenteFalso:
    def __init__(self, falhar_inicio=False):
        self.chamadas = []
        self.falhar_inicio = falhar_inicio

    def __call__(self, metodo, caminho, dados=None, timeout=60):
        self.chamadas.append(caminho)
        if caminho == '/criar':
            return {'uuid': '11111111-2222-3333-4444-555555555555', 'mac': '08:00:27:aa:bb:cc', 'senha': 'SenhaDesk123'}
        if caminho == '/iniciar' and self.falhar_inicio:
            raise execucao.agente.ErroAgente('VBoxManage startvm falhou')
        return {'estado': 'poweroff', 'existe': False}


def _criar_e_executar(app, cliente, monkeypatch, agente_falso, pronto=True):
    r = cliente('admin').post('/api/lab/instancias', {'perfil': 'P1', 'chave': chave()})
    assert r.status_code == 202
    monkeypatch.setattr(execucao.agente, 'chamar', agente_falso)
    if pronto:
        monkeypatch.setattr(execucao, 'aguardar_prontidao', lambda con, inst, limite_s=0: ('192.168.100.101', 42.0))
    with app.app_context():
        con = db.get()
        t = worker.pegar(con)
        worker.executar(con, t)
        return con.execute('SELECT * FROM tarefa WHERE id = ?', (t['id'],)).fetchone(), \
            con.execute('SELECT * FROM lab_instancia').fetchone()


def test_provisionamento_ate_disponivel(app, cliente, monkeypatch):
    ag = AgenteFalso()
    t, inst = _criar_e_executar(app, cliente, monkeypatch, ag)
    assert t['situacao'] == 'concluida'
    assert inst['estado'] == 'disponivel' and inst['ip'] == '192.168.100.101' and inst['pronta_em_s'] == 42.0
    assert b'SenhaDesk123' not in inst['senha']                      # senha cifrada no banco
    assert ag.chamadas == ['/criar', '/iniciar', '/limpar-dmi']
    with app.app_context():
        assert segredos.decifrar(inst['senha']) == 'SenhaDesk123'
    con = db.abrir(app.config['DB_PATH'])
    estados = [r['para'] for r in con.execute('SELECT para FROM lab_evento ORDER BY id')]
    assert estados == ['solicitada', 'em_criacao', 'iniciando', 'disponivel']
    a = cliente('admin').post(f"/api/lab/instancias/{inst['id']}/acesso", {}).get_json()
    assert a['senha'] == 'SenhaDesk123' and a['endereco'] == '192.168.100.101'
    aud = con.execute("SELECT detalhes FROM auditoria WHERE acao = 'acesso_liberado'").fetchone()['detalhes']
    assert 'SenhaDesk123' not in aud


def test_falha_no_inicio_limpa_e_libera_reserva(app, cliente, monkeypatch):
    ag = AgenteFalso(falhar_inicio=True)
    t, inst = _criar_e_executar(app, cliente, monkeypatch, ag, pronto=False)
    assert t['situacao'] == 'falha' and 'Recuperação' in t['erro']
    assert inst['estado'] == 'falha'
    assert '/excluir' in ag.chamadas                                  # removeu so o clone desta operacao
    assert cliente('admin').get('/api/lab/estado').get_json()['reservado'] == {'memoria_mb': 0, 'cpus': 0}


def test_reconciliacao_detecta_desligamento_fora_do_console(app, cliente, monkeypatch):
    _criar_e_executar(app, cliente, monkeypatch, AgenteFalso())
    monkeypatch.setattr(execucao.agente, 'inventario', lambda **k: {
        'host': {}, 'instancias': [{'uuid': '11111111-2222-3333-4444-555555555555', 'estado': 'poweroff'}]})
    with app.app_context():
        con = db.get()
        execucao.coletar(con)
        assert con.execute('SELECT estado FROM lab_instancia').fetchone()[0] == 'desligada'


def test_coleta_lab_com_agente_fora_nao_trava_as_outras(app, monkeypatch):
    """D-09: agente inacessivel -> timeout curto e espera crescente; o laco das coletas nao fica preso."""
    import time
    from app import db
    from app.lab import agente, execucao
    chamadas = []

    def inv(timeout=40):
        chamadas.append(timeout)
        raise agente.ErroAgente('agente inacessível: timed out')

    monkeypatch.setattr(agente, 'inventario', inv)
    execucao._ESPERA.update(falhas=0, proxima=0.0)
    with app.app_context():
        con = db.get()
        execucao.coletar(con)
        execucao.coletar(con)          # dentro da espera: nao chama o agente de novo
    assert chamadas == [execucao.COLETA_TIMEOUT_S]
    assert execucao._ESPERA['proxima'] > time.monotonic() + 20
    assert [execucao.espera_apos_falha(n) for n in (1, 2, 3, 5, 9)] == [30, 60, 120, 300, 300]
    execucao._ESPERA.update(falhas=0, proxima=0.0)
