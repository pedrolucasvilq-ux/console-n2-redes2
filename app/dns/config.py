"""Regras do modulo DNS: validacao de registros e geracao das zonas direta e reversa (funcoes puras, testadas).

Zona direta empresa.test e reversa 100.168.192.in-addr.arpa. SOA, NS e ns1 sao fixos (infraestrutura);
o console gerencia registros A, CNAME, MX e TXT. PTRs sao gerados a partir dos registros A marcados,
garantindo coerencia entre direta e reversa.
"""
import hashlib
import ipaddress
import json
import re
from datetime import date

ZONA = 'empresa.test'
ZONA_REVERSA = '100.168.192.in-addr.arpa'
REDE = ipaddress.IPv4Network('192.168.100.0/24')
SERVIDOR_IP = '192.168.100.10'
TIPOS = ('A', 'CNAME', 'MX', 'TXT')
RESERVADOS = {'ns1'}            # registro de infraestrutura gerado pelo console, nao editavel
RE_ROTULO = r'[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?'
RE_NOME = re.compile(rf'^(@|{RE_ROTULO}(\.{RE_ROTULO})*)$')
RE_TXT = re.compile(r'^[A-Za-z0-9 .,:;=/_+@()-]{1,200}$')

SEMENTE = [  # configuracao inicial proposta (aplicada pelo botao "Aplicar configuracao inicial")
    {'nome': 'servidor', 'tipo': 'A', 'valor': '192.168.100.10', 'ptr': True},
    {'nome': 'site', 'tipo': 'A', 'valor': '192.168.100.10'},
    {'nome': 'mail', 'tipo': 'A', 'valor': '192.168.100.10'},
    {'nome': 'console', 'tipo': 'A', 'valor': '192.168.100.10'},
    {'nome': '@', 'tipo': 'MX', 'valor': 'mail', 'prioridade': 10},
    {'nome': 'ubuntu', 'tipo': 'A', 'valor': '192.168.100.20', 'ptr': True},
    {'nome': 'www', 'tipo': 'CNAME', 'valor': 'site'},
]


class ErroValidacao(ValueError):
    pass


def chave(r):
    base = f"{r['nome']}|{r['tipo']}|{r['valor']}|{r.get('prioridade') or ''}"
    return hashlib.sha1(base.encode()).hexdigest()[:12]


def _alvo(valor):
    """Alvo de CNAME/MX: nome relativo da zona (sem ponto final) ou FQDN dentro de empresa.test."""
    v = str(valor or '').strip().lower().rstrip('.')
    if v.endswith('.' + ZONA):
        v = v[: -len(ZONA) - 1]
    if v == ZONA:
        v = '@'
    if not RE_NOME.match(v):
        raise ErroValidacao(f'Alvo inválido: {valor!r}.')
    return v


def validar_registro(d):
    nome = str(d.get('nome') or '').strip().lower().rstrip('.')
    if nome.endswith('.' + ZONA):
        nome = nome[: -len(ZONA) - 1]
    if nome == ZONA:
        nome = '@'
    if not RE_NOME.match(nome) or len(nome) > 200:
        raise ErroValidacao('Nome inválido: use rótulos com letras minúsculas, números e hífen (ou @ para a zona).')
    if nome in RESERVADOS:
        raise ErroValidacao(f'O nome {nome!r} é de infraestrutura e não pode ser alterado pelo console.')
    tipo = str(d.get('tipo') or '').upper()
    if tipo not in TIPOS:
        raise ErroValidacao(f'Tipo não autorizado. Use: {", ".join(TIPOS)}.')
    try:
        ttl = int(d.get('ttl') or 300)
    except (TypeError, ValueError):
        raise ErroValidacao('TTL deve ser um número inteiro.')
    if not 60 <= ttl <= 86400:
        raise ErroValidacao('TTL entre 60 e 86400 segundos.')
    prioridade, ptr = None, False
    valor = str(d.get('valor') or '').strip()
    if tipo == 'A':
        try:
            ip = ipaddress.IPv4Address(valor)
        except ValueError:
            raise ErroValidacao('Valor de A deve ser um IPv4.')
        if ip not in REDE or ip in (REDE.network_address, REDE.broadcast_address):
            raise ErroValidacao('Registros A autorizados apenas na rede do laboratório 192.168.100.0/24.')
        valor = str(ip)
        ptr = bool(d.get('ptr'))
    elif tipo == 'CNAME':
        if nome == '@':
            raise ErroValidacao('A própria zona (@) não pode ser CNAME.')
        valor = _alvo(valor)
        if valor == nome:
            raise ErroValidacao('CNAME não pode apontar para si mesmo.')
    elif tipo == 'MX':
        valor = _alvo(valor)
        try:
            prioridade = int(d.get('prioridade') if d.get('prioridade') not in (None, '') else 10)
        except (TypeError, ValueError):
            raise ErroValidacao('Prioridade do MX deve ser inteira.')
        if not 0 <= prioridade <= 65535:
            raise ErroValidacao('Prioridade do MX entre 0 e 65535.')
    elif tipo == 'TXT':
        if not RE_TXT.match(valor):
            raise ErroValidacao('TXT: 1 a 200 caracteres (letras, números, espaço e . , : ; = / _ + @ ( ) -).')
    r = {'nome': nome, 'tipo': tipo, 'valor': valor, 'prioridade': prioridade, 'ttl': ttl, 'ptr': ptr}
    r['chave'] = chave(r)
    return r


def validar_conjunto(registros):
    """Regras entre registros: duplicidade, exclusividade de CNAME, alvos existentes, um PTR por IP."""
    vistos, por_nome, ptrs = set(), {}, {}
    for r in registros:
        if r['chave'] in vistos:
            raise ErroValidacao(f"Registro duplicado: {r['nome']} {r['tipo']} {r['valor']}.")
        vistos.add(r['chave'])
        por_nome.setdefault(r['nome'], []).append(r)
        if r['tipo'] == 'A' and r['ptr']:
            if r['valor'] in ptrs:
                raise ErroValidacao(f"O IP {r['valor']} já tem PTR ({ptrs[r['valor']]}). Desmarque o PTR de um deles.")
            ptrs[r['valor']] = r['nome']
    nomes_com_a = {r['nome'] for r in registros if r['tipo'] == 'A'} | {'ns1'}
    nomes_cname = {r['nome'] for r in registros if r['tipo'] == 'CNAME'}
    for nome, lista in por_nome.items():
        if any(x['tipo'] == 'CNAME' for x in lista) and len(lista) > 1:
            raise ErroValidacao(f'{nome!r} tem CNAME e outros registros; CNAME deve ser exclusivo.')
        if nome in RESERVADOS:
            raise ErroValidacao(f'{nome!r} é reservado.')
    for r in registros:
        if r['tipo'] == 'MX' and r['valor'] not in nomes_com_a:
            raise ErroValidacao(f"O MX aponta para {r['valor']!r}, que não tem registro A (MX não pode apontar para CNAME).")
        if r['tipo'] == 'CNAME' and r['valor'] not in nomes_com_a | nomes_cname and r['valor'] not in por_nome:
            raise ErroValidacao(f"O CNAME {r['nome']!r} aponta para {r['valor']!r}, que não existe na zona.")
    return sorted(registros, key=lambda r: (r['nome'] != '@', r['nome'], r['tipo'], r['valor']))


def proximo_serial(ultimo, hoje=None):
    """Formato AAAAMMDDnn; nunca volta (restaurar gera serial NOVO, senao secundarios/caches ignorariam)."""
    base = int((hoje or date.today()).strftime('%Y%m%d')) * 100
    return max(base, int(ultimo or 0) + 1)


def _soa(serial):
    return [f'$TTL 300',
            f'@\tIN\tSOA\tns1.{ZONA}. admin.{ZONA}. ( {serial} 3600 600 86400 300 )',
            f'@\tIN\tNS\tns1.{ZONA}.']


def _fqdn(alvo):
    return f'{ZONA}.' if alvo == '@' else f'{alvo}.{ZONA}.'


def gerar_zonas(registros, serial, numero):
    cab = [f'; Gerado pelo console-n2 - versao {numero}, serial {serial}. Nao editar: sera sobrescrito.']
    direta = cab + [f'$ORIGIN {ZONA}.'] + _soa(serial) + [f'ns1\tIN\tA\t{SERVIDOR_IP}']
    reversa = cab + [f'$ORIGIN {ZONA_REVERSA}.'] + _soa(serial)
    for r in registros:
        if r['tipo'] == 'A':
            direta.append(f"{r['nome']}\t{r['ttl']}\tIN\tA\t{r['valor']}")
            if r['ptr']:
                reversa.append(f"{r['valor'].split('.')[-1]}\t{r['ttl']}\tIN\tPTR\t{_fqdn(r['nome'])}")
        elif r['tipo'] == 'CNAME':
            direta.append(f"{r['nome']}\t{r['ttl']}\tIN\tCNAME\t{_fqdn(r['valor'])}")
        elif r['tipo'] == 'MX':
            direta.append(f"{r['nome']}\t{r['ttl']}\tIN\tMX\t{r['prioridade']} {_fqdn(r['valor'])}")
        elif r['tipo'] == 'TXT':
            direta.append(f"{r['nome']}\t{r['ttl']}\tIN\tTXT\t\"{r['valor']}\"")
    return '\n'.join(direta) + '\n', '\n'.join(reversa) + '\n'


def pacote(direta, reversa, serial):
    """Conteudo enviado ao script privilegiado (JSON canonico) e seu sha256."""
    texto = json.dumps({'serial': serial, 'direta': direta, 'reversa': reversa}, sort_keys=True, ensure_ascii=True)
    return texto, hashlib.sha256(texto.encode()).hexdigest()
