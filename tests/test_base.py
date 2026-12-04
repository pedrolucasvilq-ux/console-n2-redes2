"""Servicos da base: faixas validadas, permissoes, caixas atribuidas e versionamento das configuracoes."""
import json
import uuid

import pytest

from app import coletas, db, worker
from app.base import config, execucao


def chave():
    return str(uuid.uuid4())


def test_faixas_validadas():
    assert config.validar_valor('ssh', '4') == 4
    for s, v in (('ssh', 0), ('ssh', 11), ('vsftpd', 51), ('postfix', 'x'), ('apache2', 5)):
        with pytest.raises(config.ErroValidacao):
            config.validar_valor(s, v)


def test_caixas_por_usuario(monkeypatch):
    monkeypatch.setenv('CONSOLE_CAIXAS', 'admin=pedro;operador=suporte,teste2;x=../etc')
    assert config.caixas_permitidas('admin') == ['pedro']
    assert config.caixas_permitidas('operador') == ['suporte', 'teste2']
    assert config.caixas_permitidas('leitor') == []
    assert config.caixas_permitidas('x') == []


def test_permissoes(cliente):
    assert cliente('leitor').post('/api/base/servico', {'unidade': 'ssh', 'acao': 'stop', 'servidor': 'debian', 'chave': chave()}).status_code == 403
    assert cliente('operador').post('/api/base/config', {'servico': 'ssh', 'valor': 3, 'chave': chave()}).status_code == 403
    assert cliente('operador').post('/api/base/servico', {'unidade': 'vsftpd', 'acao': 'restart', 'servidor': 'debian', 'chave': chave()}).status_code == 202
    assert cliente('admin').post('/api/base/servico', {'unidade': 'bash', 'acao': 'start', 'servidor': 'debian', 'chave': chave()}).status_code == 400
    assert cliente('admin').post('/api/base/ssh', {'operacao': 'rm -rf /', 'chave': chave()}).status_code == 400
    assert cliente('admin').get('/servicos').status_code == 200


def test_admin_nao_le_caixa_nao_atribuida(cliente, monkeypatch):
    monkeypatch.setenv('CONSOLE_CAIXAS', 'admin=pedro')
    r = cliente('admin').post('/api/email/caixa', {'caixa': 'suporte', 'senha': 'x'})
    assert r.status_code == 403


def test_ftp_baixar_recusa_caminho(cliente):
    assert cliente('admin').get('/api/ftp/baixar/..%2Fetc%2Fpasswd').status_code in (400, 404)


def test_config_versionada_e_confirmada(app, cliente, monkeypatch):
    con = db.abrir(app.config['DB_PATH'])
    coletas.gravar(con, 'base', {'configs': {'ssh': 6}}, 'teste')
    r = cliente('admin').post('/api/base/config', {'servico': 'ssh', 'valor': 3, 'chave': chave()})
    assert r.status_code == 202, r.get_json()
    v = con.execute('SELECT * FROM base_config_versao').fetchone()
    assert (v['anterior'], v['valor'], v['situacao']) == (6, 3, 'pendente')
    monkeypatch.setattr(execucao.remoto, 'executar', lambda *a, **k: (0, 'OK servico=ssh valor=3', ''))
    monkeypatch.setattr(execucao, 'ssh_executar', lambda op, timeout=15: (0, 'hostname=servidor-debian', ''))
    with app.app_context():
        c = db.get()
        t = worker.pegar(c)
        worker.executar(c, t)
    t = con.execute('SELECT * FROM tarefa').fetchone()
    assert t['situacao'] == 'concluida' and json.loads(t['resultado'])['nova_conexao_ssh'] == 'hostname=servidor-debian'
    assert con.execute('SELECT situacao, atual FROM base_config_versao').fetchone()[0] == 'aplicada'


def test_ssh_sem_nova_conexao_restaura(app, cliente, monkeypatch):
    con = db.abrir(app.config['DB_PATH'])
    coletas.gravar(con, 'base', {'configs': {'ssh': 6}}, 'teste')
    cliente('admin').post('/api/base/config', {'servico': 'ssh', 'valor': 2, 'chave': chave()})
    chamadas = []
    monkeypatch.setattr(execucao.remoto, 'executar', lambda nome, args, **k: (chamadas.append(args), (0, 'OK', ''))[1])
    monkeypatch.setattr(execucao, 'ssh_executar', lambda op, timeout=15: (255, '', 'Permission denied'))
    with app.app_context():
        c = db.get()
        worker.executar(c, worker.pegar(c))
    assert ['restaurar', 'ssh'] in chamadas
    assert con.execute('SELECT situacao FROM base_config_versao').fetchone()[0] == 'falha'


def test_ftp_lista_sem_mlsd(cliente, monkeypatch):
    """vsftpd responde 501 a MLSD/OPTS MLST: a listagem usa NLST + SIZE + MDTM e ignora diretorios."""
    import ftplib
    from app.base import web

    class FTPFalso:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def mlsd(self, *a, **k): raise ftplib.error_perm('501 Option not understood.')
        def voidcmd(self, cmd):
            if cmd.startswith('MDTM'):
                return '213 20261204070000'
            return '200 ok'
        def nlst(self): return ['teste.txt', 'pasta']
        def size(self, nome):
            if nome == 'pasta':
                raise ftplib.error_perm('550 Could not get file size.')
            return 12

    monkeypatch.setattr(web, '_ftp', lambda: FTPFalso())
    r = cliente('admin').get('/api/ftp/lista')
    assert r.status_code == 200
    assert r.get_json() == [{'nome': 'teste.txt', 'tamanho': 12, 'modificado': '20261204070000'}]
