"""Regras do modulo DHCP (Kea DHCPv4): validacao de reservas e geracao da configuracao (funcoes puras, testadas).

Decisoes (ver ADR): escuta so na interface interna enp0s8; sub-rede 192.168.100.0/24; faixa dinamica .100-.150;
infraestrutura fixa fora da faixa (Debian .10); entrega DNS 192.168.100.10 e dominio empresa.test;
NAO anuncia gateway (o Debian nao roteia; a comunicacao interna nao exige).
"""
import hashlib
import ipaddress
import json
import re

INTERFACE = 'enp0s8'
REDE = ipaddress.IPv4Network('192.168.100.0/24')
FAIXA = (ipaddress.IPv4Address('192.168.100.100'), ipaddress.IPv4Address('192.168.100.150'))
INFRA = {'192.168.100.10': 'Debian (servidor, IP estático)'}
DNS = '192.168.100.10'
DOMINIO = 'empresa.test'
TEMPOS = {'valid-lifetime': 600, 'renew-timer': 150, 'rebind-timer': 450}   # curtos para a demonstracao
ARQUIVO_CONCESSOES = '/var/lib/kea/kea-leases4.csv'
RE_HOST = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')
RE_DESC = re.compile(r'^[\w .,()/:-]{0,80}$')


class ErroValidacao(ValueError):
    pass


def normalizar_mac(valor):
    hexs = re.sub(r'[:\-.]', '', str(valor or '').strip().lower())
    if not re.fullmatch(r'[0-9a-f]{12}', hexs):
        raise ErroValidacao('MAC inválido (use o formato 08:00:27:2d:dd:fb).')
    if int(hexs[:2], 16) & 1 or hexs in ('0' * 12, 'f' * 12):
        raise ErroValidacao('MAC multicast, broadcast ou nulo não pode ser reservado.')
    return ':'.join(hexs[i:i + 2] for i in range(0, 12, 2))


def validar_reserva(d):
    mac = normalizar_mac(d.get('mac'))
    try:
        ip = ipaddress.IPv4Address(str(d.get('ip') or '').strip())
    except ValueError:
        raise ErroValidacao('Endereço IPv4 inválido.')
    if ip not in REDE or ip in (REDE.network_address, REDE.broadcast_address):
        raise ErroValidacao('O IP deve pertencer a 192.168.100.0/24 (exceto endereço de rede e broadcast).')
    if str(ip) in INFRA:
        raise ErroValidacao(f'IP de infraestrutura reservado: {INFRA[str(ip)]}.')
    if FAIXA[0] <= ip <= FAIXA[1]:
        raise ErroValidacao('IP dentro da faixa dinâmica (.100–.150): reserve fora da faixa para evitar conflito.')
    hostname = str(d.get('hostname') or '').strip().lower()
    if hostname and not RE_HOST.match(hostname):
        raise ErroValidacao('Hostname inválido (letras minúsculas, números e hífen).')
    descricao = str(d.get('descricao') or '').strip()
    if not RE_DESC.match(descricao):
        raise ErroValidacao('Descrição: até 80 caracteres simples.')
    return {'mac': mac, 'ip': str(ip), 'hostname': hostname, 'descricao': descricao}


def validar_conjunto(reservas):
    macs, ips = set(), set()
    for r in reservas:
        if r['mac'] in macs:
            raise ErroValidacao(f"MAC {r['mac']} com mais de uma reserva.")
        if r['ip'] in ips:
            raise ErroValidacao(f"IP {r['ip']} reservado para mais de um MAC.")
        macs.add(r['mac'])
        ips.add(r['ip'])
    return sorted(reservas, key=lambda r: ipaddress.IPv4Address(r['ip']))


def gerar_conf(reservas):
    conf = {'Dhcp4': {
        'interfaces-config': {'interfaces': [INTERFACE]},
        'lease-database': {'type': 'memfile', 'persist': True, 'name': ARQUIVO_CONCESSOES, 'lfc-interval': 3600},
        'authoritative': True,
        **TEMPOS,
        'option-data': [
            {'name': 'domain-name-servers', 'data': DNS},
            {'name': 'domain-name', 'data': DOMINIO},
            {'name': 'domain-search', 'data': DOMINIO},
        ],
        'subnet4': [{
            'id': 1,
            'subnet': str(REDE),
            'pools': [{'pool': f'{FAIXA[0]} - {FAIXA[1]}'}],
            'reservations': [
                {'hw-address': r['mac'], 'ip-address': r['ip'], **({'hostname': r['hostname']} if r['hostname'] else {})}
                for r in reservas],
        }],
        'loggers': [{'name': 'kea-dhcp4', 'output-options': [{'output': 'stdout'}], 'severity': 'INFO'}],
    }}
    return json.dumps(conf, indent=2, ensure_ascii=True) + '\n'


def sha256(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def resumo_parametros():
    return {'interface': INTERFACE, 'sub_rede': str(REDE), 'faixa': f'{FAIXA[0]} – {FAIXA[1]}', 'dns': DNS,
            'dominio': DOMINIO, 'gateway': 'não anunciado (Debian não roteia)', **TEMPOS,
            'infraestrutura_fora_da_faixa': INFRA}
