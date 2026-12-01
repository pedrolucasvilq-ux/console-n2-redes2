"""Acesso ao SQLite: conexao por requisicao, transacoes explicitas e migracoes numeradas."""
import pathlib
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from flask import current_app, g

PASTA_MIGRACOES = pathlib.Path(__file__).parent / 'migracoes'


def abrir(caminho):
    con = sqlite3.connect(caminho, timeout=15, isolation_level=None)  # autocommit; BEGIN explicito quando preciso
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    con.execute('PRAGMA busy_timeout = 15000')
    return con


def get():
    if 'db' not in g:
        g.db = abrir(current_app.config['DB_PATH'])
    return g.db


def fechar(_erro=None):
    con = g.pop('db', None)
    if con is not None:
        con.close()


@contextmanager
def transacao(con):
    """BEGIN IMMEDIATE: reserva a escrita no inicio, evitando que duas requisicoes leiam o mesmo estado e gravem por cima."""
    con.execute('BEGIN IMMEDIATE')
    try:
        yield con
    except BaseException:
        con.execute('ROLLBACK')
        raise
    else:
        con.execute('COMMIT')


def migrar(caminho):
    con = abrir(caminho)
    try:
        con.execute('PRAGMA journal_mode = WAL')
        atual = con.execute('PRAGMA user_version').fetchone()[0]
        aplicadas = []
        for arq in sorted(PASTA_MIGRACOES.glob('[0-9][0-9][0-9]_*.sql')):
            numero = int(arq.name[:3])
            if numero > atual:
                con.executescript(f'BEGIN;\n{arq.read_text()}\nPRAGMA user_version = {numero};\nCOMMIT;')
                aplicadas.append(arq.name)
        return aplicadas
    finally:
        con.close()


def agora_iso():
    return datetime.now().astimezone().isoformat(timespec='seconds')
