"""Worker: confirmacao antes de efetivar, recusa preserva versao valida, timeout -> desconhecido -> reconciliacao."""
import json
import subprocess
import uuid

from app import db, worker
from app.samba import execucao


def preparar(app, cliente):
    con = db.abrir(app.config['DB_PATH'])
    con.execute("INSERT INTO samba_usuario (nome, grupos, cota_soft_mb, cota_hard_mb, criado_em) VALUES ('ana', '[]', 80, 100, 'x')")
    r = cliente('admin').post('/api/samba/compartilhamentos',
                              {'nome': 'projetos', 'escrita': ['ana'], 'chave': str(uuid.uuid4())})
    assert r.status_code == 202
    return con, r.get_json()['tarefa']


def rodar(app, monkeypatch, resposta):
    monkeypatch.setattr(execucao.remoto, 'executar', resposta)
    with app.app_context():
        con = db.get()
        t = worker.pegar(con)
        worker.executar(con, t)
        return con.execute('SELECT * FROM tarefa WHERE id = ?', (t['id'],)).fetchone()


def test_aplicacao_confirmada_efetiva_estado(app, cliente, monkeypatch):
    con, tid = preparar(app, cliente)
    sha = con.execute('SELECT sha256 FROM samba_versao').fetchone()[0]
    t = rodar(app, monkeypatch, lambda nome, args, entrada=None, timeout=60: (0, f'OK sha256={sha} secoes=1', ''))
    assert t['situacao'] == 'concluida'
    assert tuple(con.execute('SELECT situacao, atual FROM samba_versao').fetchone()) == ('aplicada', 1)
    assert con.execute('SELECT nome FROM samba_compartilhamento').fetchone()[0] == 'projetos'


def test_recusa_mantem_versao_anterior(app, cliente, monkeypatch):
    con, tid = preparar(app, cliente)
    t = rodar(app, monkeypatch, lambda *a, **k: (3, 'ERRO etapa=validacao testparm recusou', ''))
    assert t['situacao'] == 'falha' and 'recusada' in t['erro']
    assert con.execute('SELECT situacao FROM samba_versao').fetchone()[0] == 'recusada'
    assert con.execute('SELECT COUNT(*) FROM samba_compartilhamento').fetchone()[0] == 0


def test_timeout_vira_desconhecido_e_reconcilia(app, cliente, monkeypatch):
    con, tid = preparar(app, cliente)
    sha = con.execute('SELECT sha256 FROM samba_versao').fetchone()[0]

    def resposta(nome, args, entrada=None, timeout=60):
        if args[0] == 'aplicar':
            raise subprocess.TimeoutExpired('console-samba', timeout)
        return 0, sha + '\n', ''      # 'instalado': o arquivo foi gravado apesar do timeout
    t = rodar(app, monkeypatch, resposta)
    assert t['situacao'] == 'concluida' and 'reconciliada' in t['erro']
    eventos = [r['resultado'] for r in con.execute("SELECT resultado FROM auditoria WHERE acao LIKE 'samba.aplicar%'")]
    assert 'desconhecido' in eventos and 'concluida' in eventos
    assert t['segredo'] is None
    assert json.loads(t['resultado'])['reconciliado']


def test_dns_aplicado_efetiva_registros(app, cliente, monkeypatch):
    from app.dns import config as dcfg, execucao as dexec
    r = cliente('admin').post('/api/dns/inicializar', {'chave': str(uuid.uuid4())})
    assert r.status_code == 202
    con = db.abrir(app.config['DB_PATH'])
    v = con.execute('SELECT * FROM dns_versao').fetchone()
    _, sha = dcfg.pacote(v['direta'], v['reversa'], v['serial'])
    monkeypatch.setattr(dexec.remoto, 'executar', lambda *a, **k: (0, f'OK sha256={sha} serial={v["serial"]}', ''))
    with app.app_context():
        c = db.get()
        t = worker.pegar(c)
        worker.executar(c, t)
    assert con.execute('SELECT situacao FROM tarefa').fetchone()[0] == 'concluida'
    assert con.execute('SELECT COUNT(*) FROM dns_registro').fetchone()[0] == len(dcfg.SEMENTE)
    estado = cliente('leitor').get('/api/dns/estado').get_json()
    assert estado['aplicada'] and any(x['nome'] == 'www' for x in estado['registros'])
