"""Trilha de auditoria persistente (somente insercao). Nunca grava senhas, tokens, chaves nem corpos de mensagens."""
import json
import re

from flask import g, has_request_context, request

from . import db

CHAVES_PROIBIDAS = re.compile(r'senha|password|passwd|token|segredo|secret|csrf|chave_privada|corpo|body', re.I)


def sanitizar(valor, nivel=0):
    if nivel > 4:
        return '...'
    if isinstance(valor, dict):
        return {k: ('<omitido>' if CHAVES_PROIBIDAS.search(str(k)) else sanitizar(v, nivel + 1))
                for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [sanitizar(v, nivel + 1) for v in list(valor)[:50]]
    if isinstance(valor, str):
        return valor[:500]
    return valor


def registrar(recurso, acao, resultado, detalhes=None, usuario=None, papel=None, correlacao=None, con=None):
    ip = None
    if has_request_context():
        u = getattr(g, 'usuario', None)
        if usuario is None and u is not None:
            usuario, papel = u['username'], u['papel']
        correlacao = correlacao or getattr(g, 'correlacao', None)
        ip = request.remote_addr
    con = con or db.get()
    con.execute(
        'INSERT INTO auditoria (instante, usuario, papel, recurso, acao, resultado, correlacao, ip, detalhes) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (db.agora_iso(), usuario or 'anonimo', papel or '-', recurso, acao, resultado, correlacao, ip,
         json.dumps(sanitizar(detalhes), ensure_ascii=False) if detalhes is not None else None))
