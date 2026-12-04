"""Cliente do agente do Windows: requisicoes assinadas com HMAC-SHA256 (metodo, caminho, horario e corpo)."""
import hashlib
import hmac
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request

URL = os.environ.get('LAB_AGENTE_URL', 'http://192.168.56.1:8765')
ARQ_CHAVE = os.environ.get('LAB_AGENTE_CHAVE', '/etc/console-n2/lab-agente.key')


class ErroAgente(Exception):
    def __init__(self, msg, codigo=None):
        super().__init__(msg)
        self.codigo = codigo


def _chave():
    with open(ARQ_CHAVE, 'rb') as f:
        return f.read().strip()


def chamar(metodo, caminho, dados=None, timeout=60):
    corpo = json.dumps(dados or {}).encode() if metodo == 'POST' else b''
    ts = str(int(time.time()))
    assinatura = hmac.new(_chave(), f'{metodo}\n{caminho}\n{ts}\n'.encode() + corpo, hashlib.sha256).hexdigest()
    req = urllib.request.Request(URL + caminho, data=corpo if metodo == 'POST' else None, method=metodo,
                                 headers={'Content-Type': 'application/json', 'X-Lab-Tempo': ts,
                                          'X-Lab-Assinatura': assinatura})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get('erro', '')
        except ValueError:
            msg = ''
        if e.code == 504:  # o agente esgotou o tempo no VBoxManage: efeito desconhecido
            raise subprocess.TimeoutExpired('agente', timeout)
        raise ErroAgente(f'agente recusou ({e.code}): {msg}', e.code)
    except (socket.timeout, TimeoutError):
        raise subprocess.TimeoutExpired('agente', timeout)
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise subprocess.TimeoutExpired('agente', timeout)
        raise ErroAgente(f'agente inacessível: {e.reason}')


def inventario(timeout=40):
    return chamar('GET', '/inventario', timeout=timeout)
