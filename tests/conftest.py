import importlib.machinery
import importlib.util
import pathlib
import re
import sys

import pytest
from cryptography.fernet import Fernet
from werkzeug.security import generate_password_hash

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from app import create_app, db  # noqa: E402

SENHAS = {'admin': 'Admin12345x', 'operador': 'Oper12345x', 'leitor': 'Leitor1234x', 'oper2': 'Oper2x12345'}


def carregar_script(nome):
    caminho = RAIZ / 'infra' / 'sbin' / nome
    loader = importlib.machinery.SourceFileLoader(nome.replace('-', '_'), str(caminho))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def app(tmp_path):
    chave = tmp_path / 'segredos.key'
    chave.write_bytes(Fernet.generate_key())
    caminho = tmp_path / 'console.db'
    db.migrar(str(caminho))
    con = db.abrir(str(caminho))
    for login, papel, escopo in (('admin', 'Admin', 'debian'), ('operador', 'Operador', 'debian'),
                                 ('leitor', 'Leitor', 'debian'), ('oper2', 'Operador', '')):
        con.execute('INSERT INTO usuario (username, senha_hash, papel, escopo, criado_em) VALUES (?, ?, ?, ?, ?)',
                    (login, generate_password_hash(SENHAS[login]), papel, escopo, db.agora_iso()))
    con.close()
    return create_app({'TESTING': True, 'DB_PATH': str(caminho), 'CHAVE_SEGREDOS': str(chave)})


class Cliente:
    def __init__(self, app):
        self.c = app.test_client()
        self.csrf = None

    def _token(self):
        html = self.c.get('/login').get_data(as_text=True)
        m = re.search(r'name="csrf" value="([^"]+)"', html)
        self.csrf = m.group(1)

    def login(self, usuario, senha=None):
        self._token()
        return self.c.post('/login', data={'username': usuario, 'password': senha or SENHAS[usuario], 'csrf': self.csrf})

    def post(self, url, json=None, csrf=True):
        if self.csrf is None:
            self._token()
        h = {'X-CSRF-Token': self.csrf} if csrf else {}
        return self.c.post(url, json=json if json is not None else {}, headers=h)

    def get(self, url):
        return self.c.get(url)


@pytest.fixture
def cliente(app):
    def fazer(usuario=None):
        cl = Cliente(app)
        if usuario:
            r = cl.login(usuario)
            assert r.status_code == 302, r.get_data(as_text=True)
            # o login troca o token CSRF da sessao
            html = cl.c.get('/').get_data(as_text=True)
            cl.csrf = re.search(r'name="csrf" content="([^"]+)"', html).group(1)
        return cl
    return fazer
