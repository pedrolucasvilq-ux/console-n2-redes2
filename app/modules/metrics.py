"""Metricas do servidor Debian onde o console executa. Cada valor informa fonte, unidade e horario."""
import socket
import time
from datetime import datetime

import psutil


def get_system_metrics(caminho_disco='/srv/portal/arquivos', host_http='192.168.100.10'):
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    try:
        disco = psutil.disk_usage(caminho_disco)
    except OSError:
        disco = psutil.disk_usage('/')
        caminho_disco = '/'
    uptime_s = int(time.time() - psutil.boot_time())

    # Latencia: tempo de conexao TCP ao Apache (porta 80). Nao e a latencia de toda a aplicacao.
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host_http, 80), timeout=3):
            latencia_ms = round((time.perf_counter() - t0) * 1000, 2)
    except OSError:
        latencia_ms = None

    return {
        'cpu': {'valor': cpu, 'unidade': '%', 'fonte': 'psutil.cpu_percent (0,5 s) no Debian'},
        'memoria': {'usado': round(mem.used / 2**30, 2), 'total': round(mem.total / 2**30, 2), 'unidade': 'GiB',
                    'fonte': 'psutil.virtual_memory no Debian'},
        'disco': {'usado': round(disco.used / 2**30, 2), 'total': round(disco.total / 2**30, 2), 'unidade': 'GiB',
                  'caminho': caminho_disco, 'fonte': f'psutil.disk_usage({caminho_disco})'},
        'uptime': {'valor': uptime_s, 'unidade': 's', 'fonte': 'psutil.boot_time'},
        'latencia': {'valor': latencia_ms, 'unidade': 'ms',
                     'fonte': f'conexão TCP de saúde a {host_http}:80 (Apache)'},
        'coletado_em': datetime.now().astimezone().isoformat(timespec='seconds'),
    }
