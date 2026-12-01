"""Integracao com o vsftpd: o arquivo vai SO pelo protocolo FTP (sem copia local pelo backend).

Evidencia gerada: hash do original, presenca na listagem FTP, hash baixado por FTP e hash obtido pelo site
(Apache). A integridade so e confirmada se os tres hashes coincidirem.
"""
import ftplib
import hashlib
import io
import re
import urllib.parse
import urllib.request

RE_NOME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')


class ErroFTP(Exception):
    pass


def validar_nome(nome):
    nome = (nome or '').strip()
    if not RE_NOME.match(nome) or '..' in nome:
        raise ErroFTP('Nome de arquivo inválido: use letras, números, ponto, hífen e sublinhado (máx. 100).')
    return nome


def _sha(dados):
    return hashlib.sha256(dados).hexdigest()


def enviar(dados, nome, host, usuario, senha, pasta, url_http):
    nome = validar_nome(nome)
    original = _sha(dados)
    etapas = {}
    try:
        with ftplib.FTP(host, timeout=10) as ftp:
            ftp.login(usuario, senha)
            etapas['login'] = 'ok'
            if pasta:
                ftp.cwd(pasta)
            ftp.storbinary(f'STOR {nome}', io.BytesIO(dados))
            etapas['envio'] = 'ok'
            listados = ftp.nlst()
            etapas['listagem'] = 'presente' if nome in [x.rsplit('/', 1)[-1] for x in listados] else 'ausente'
            buf = io.BytesIO()
            ftp.retrbinary(f'RETR {nome}', buf.write)
            hash_ftp = _sha(buf.getvalue())
    except ftplib.all_errors as e:
        raise ErroFTP(f'Falha no FTP após {list(etapas) or ["conexão"]}: {type(e).__name__}: {str(e)[:120]}')
    url = f'{url_http.rstrip("/")}/{urllib.parse.quote(nome)}'
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            hash_http = _sha(r.read())
            etapas['http'] = r.status
    except Exception as e:
        hash_http = None
        etapas['http'] = f'erro: {type(e).__name__}'
    return {
        'arquivo': nome, 'tamanho_bytes': len(dados), 'url_site': url, 'etapas': etapas,
        'hash_original': original, 'hash_ftp': hash_ftp, 'hash_http': hash_http,
        'integro_ftp': hash_ftp == original, 'integro_site': hash_http == original,
    }
