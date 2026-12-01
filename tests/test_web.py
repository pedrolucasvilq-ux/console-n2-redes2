"""Autorizacao, sessao, CSRF, tarefas e auditoria (requisitos T-SEG, T-AUD e secao 6)."""
import sqlite3
import uuid

import pytest

from app import db


def chave():
    return str(uuid.uuid4())


def test_login_logout_e_sessao_revogada(cliente):
    cl = cliente('admin')
    assert cl.get('/api/metrics').status_code in (200, 500)  # psutil pode faltar dado no CI, mas nao 401
    cookie_antigo = cl.c.get_cookie('console_sessao').value
    cl.post('/logout')
    assert cl.get('/api/tarefas').status_code == 401
    # reaproveitar o cookie antigo depois do logout nao funciona (sessao revogada no servidor)
    cl.c.set_cookie('console_sessao', cookie_antigo)
    assert cl.get('/api/tarefas').status_code == 401


def test_senha_errada_e_bloqueio(cliente, app):
    cl = cliente()
    for _ in range(5):
        r = cl.login('admin', 'errada')
        assert r.status_code == 401
        assert 'inválidos' in r.get_data(as_text=True)
    r = cl.login('admin')  # senha certa, mas bloqueado
    assert 'Muitas tentativas' in r.get_data(as_text=True)


def test_csrf_obrigatorio(cliente):
    cl = cliente('admin')
    r = cl.post('/api/samba/grupos', {'nome': 'smb-x', 'chave': chave()}, csrf=False)
    assert r.status_code == 400


@pytest.mark.parametrize('usuario,esperado', [('leitor', 403), ('operador', 403), ('admin', 202)])
def test_matriz_configurar_samba(cliente, usuario, esperado):
    r = cliente(usuario).post('/api/samba/grupos', {'nome': 'smb-projetos', 'chave': chave()})
    assert r.status_code == esperado


@pytest.mark.parametrize('usuario,esperado', [('leitor', 403), ('oper2', 403), ('operador', 202), ('admin', 202)])
def test_operar_exige_escopo_do_servidor(cliente, usuario, esperado):
    r = cliente(usuario).post('/api/samba/servico', {'acao': 'restart', 'servidor': 'debian', 'chave': chave()})
    assert r.status_code == esperado


def test_recusa_e_auditada(cliente, app):
    cliente('leitor').post('/api/samba/servico', {'acao': 'stop', 'servidor': 'debian', 'chave': chave()})
    con = db.abrir(app.config['DB_PATH'])
    ev = con.execute("SELECT * FROM auditoria WHERE resultado = 'recusada' AND usuario = 'leitor'").fetchone()
    assert ev is not None and 'senha' not in (ev['detalhes'] or '')


def test_tarefa_idempotente_e_sem_concorrencia(cliente):
    cl = cliente('admin')
    k = chave()
    r1 = cl.post('/api/samba/servico', {'acao': 'restart', 'servidor': 'debian', 'chave': k})
    r2 = cl.post('/api/samba/servico', {'acao': 'restart', 'servidor': 'debian', 'chave': k})
    assert r1.status_code == r2.status_code == 202
    assert r1.get_json()['tarefa'] == r2.get_json()['tarefa']      # repeticao nao duplica
    r3 = cl.post('/api/samba/servico', {'acao': 'stop', 'servidor': 'debian', 'chave': chave()})
    assert r3.status_code == 409                                     # outra operacao no mesmo servico aguarda


def test_senha_nao_fica_em_claro(cliente, app):
    cl = cliente('admin')
    con = db.abrir(app.config['DB_PATH'])
    con.execute("INSERT INTO samba_grupo (nome, criado_em) VALUES ('smb-projetos', 'x')")
    r = cl.post('/api/samba/usuarios', {'nome': 'ana', 'senha': 'SenhaSecreta9', 'grupos': ['smb-projetos'],
                                        'cota_soft_mb': 80, 'cota_hard_mb': 100, 'chave': chave()})
    assert r.status_code == 202, r.get_json()
    t = con.execute('SELECT * FROM tarefa WHERE id = ?', (r.get_json()['tarefa'],)).fetchone()
    assert b'SenhaSecreta9' not in (t['segredo'] or b'') and 'SenhaSecreta9' not in t['parametros']
    despejo = '\n'.join(con.iterdump())
    assert 'SenhaSecreta9' not in despejo


def test_auditoria_imutavel(app, cliente):
    cliente('admin')
    con = db.abrir(app.config['DB_PATH'])
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("UPDATE auditoria SET resultado = 'adulterado'")
    with pytest.raises(sqlite3.DatabaseError):
        con.execute('DELETE FROM auditoria')


def test_operador_ve_so_a_propria_auditoria(cliente):
    cliente('admin').post('/api/samba/grupos', {'nome': 'smb-a', 'chave': chave()})
    eventos = cliente('operador').get('/api/auditoria').get_json()['eventos']
    assert eventos and all(e['usuario'] == 'operador' for e in eventos)
    assert cliente('leitor').get('/api/auditoria').status_code == 403


def test_nova_versao_samba_e_nao_muda_estado_antes_de_aplicar(cliente, app):
    con = db.abrir(app.config['DB_PATH'])
    con.execute("INSERT INTO samba_usuario (nome, grupos, cota_soft_mb, cota_hard_mb, criado_em) VALUES ('ana', '[]', 80, 100, 'x')")
    cl = cliente('admin')
    r = cl.post('/api/samba/compartilhamentos', {'nome': 'projetos', 'leitura': [], 'escrita': ['ana'], 'chave': chave()})
    assert r.status_code == 202, r.get_json()
    v = con.execute('SELECT * FROM samba_versao').fetchone()
    assert v['situacao'] == 'pendente' and 'path = /srv/arquivos/projetos' in v['conteudo']
    assert con.execute('SELECT COUNT(*) FROM samba_compartilhamento').fetchone()[0] == 0
    r = cl.post('/api/samba/compartilhamentos', {'nome': '../x', 'escrita': ['ana'], 'chave': chave()})
    assert r.status_code == 400


def test_sessao_expirada_api_retorna_401(cliente, app):
    cl = cliente('admin')
    con = db.abrir(app.config['DB_PATH'])
    con.execute('UPDATE sessao SET ultimo = ultimo - 99999')
    assert cl.get('/api/tarefas').status_code == 401


def test_paginas_renderizam(cliente):
    cl = cliente('admin')
    for url in ('/', '/samba', '/tarefas', '/auditoria', '/usuarios'):
        r = cl.get(url)
        assert r.status_code == 200, url
        assert 'Servidor: debian' in r.get_data(as_text=True)
    assert cliente('leitor').get('/usuarios').status_code == 403
