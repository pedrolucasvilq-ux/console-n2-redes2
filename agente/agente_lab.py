"""Agente do laboratorio virtual (executa no Windows, host fisico do VirtualBox).

Recebe do backend (Debian, 192.168.56.10) solicitacoes autenticadas e executa operacoes DELIMITADAS com o
VBoxManage: inventariar, criar instancia (clone ligado da imagem-base), iniciar, desligar, excluir e consultar.
Nao executa comandos livres: cada operacao valida nome/UUID/perfil e chama o VBoxManage com argumentos separados.

Seguranca:
- escuta so no endereco host-only (192.168.56.1) e aceita so a origem configurada (192.168.56.10);
- cada requisicao e assinada com HMAC-SHA256 (chave compartilhada) sobre metodo, caminho, horario e corpo;
  horario fora de +-60 s ou assinatura repetida sao recusados (protecao contra repeticao);
- nunca opera a imagem-base nem VMs que nao tenham a marca lab/papel=instancia;
- uma operacao por vez (servidor de thread unica) e timeout em cada chamada ao VBoxManage.

Uso:  py -3 agente_lab.py            (configuracao em agente.json na mesma pasta; log em agente.log)
Somente biblioteca padrao do Python.
"""
import base64
import ctypes
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

PASTA = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(PASTA, 'agente.json'), encoding='utf-8'))
CHAVE = open(os.path.join(PASTA, CFG.get('arquivo_chave', 'lab-agente.key')), 'rb').read().strip()
VBOX = CFG.get('vboxmanage', r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe')
BASE = CFG.get('imagem_base', 'BASE-LAB-DEBIAN')
SNAPSHOT = CFG.get('snapshot', 'v1')
REDE = CFG.get('rede_interna', 'lab')
ORIGENS = set(CFG.get('origens_permitidas', ['192.168.56.10']))
PERFIS = {p['nome']: p for p in CFG.get('perfis', [
    {'nome': 'P1', 'cpus': 1, 'memoria_mb': 1024}, {'nome': 'P2', 'cpus': 2, 'memoria_mb': 2048}])}
RE_NOME = re.compile(r'^lab-[a-z0-9][a-z0-9-]{2,26}$')   # vira o hostname da instancia (<= 31)
RE_UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
RE_OP = re.compile(r'^[A-Za-z0-9-]{8,64}$')
RE_DONO = re.compile(r'^[a-z][a-z0-9_.-]{1,29}$')
VISTAS = {}  # assinaturas recentes (anti-repeticao)

logging.basicConfig(filename=os.path.join(PASTA, 'agente.log'), level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('agente')


class Recusa(Exception):
    def __init__(self, codigo, msg):
        super().__init__(msg)
        self.codigo = codigo


def vbox(*args, timeout=120, checar=True):
    r = subprocess.run([VBOX, *args], capture_output=True, text=True, timeout=timeout,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if checar and r.returncode != 0:
        raise RuntimeError(f'VBoxManage {args[0]} falhou: {(r.stderr or r.stdout).strip()[-300:]}')
    return r.stdout


def info(nome_ou_uuid):
    try:
        out = vbox('showvminfo', nome_ou_uuid, '--machinereadable', timeout=30)
    except RuntimeError:
        return None
    d = {}
    for linha in out.splitlines():
        if '=' in linha:
            k, v = linha.split('=', 1)
            d[k.strip('"')] = v.strip('"')
    return d


def extra(vm, chave):
    out = vbox('getextradata', vm, chave, timeout=30, checar=False)
    return out.split('Value:', 1)[1].strip() if 'Value:' in out else ''


def instancias():
    """Somente VMs marcadas como instancia do laboratorio (nunca a base nem as VMs do projeto)."""
    saida = []
    for linha in vbox('list', 'vms', timeout=30).splitlines():
        m = re.match(r'^"(.+)" \{([0-9a-f-]{36})\}$', linha.strip())
        if not m or not m.group(1).startswith('lab-'):
            continue
        uuid = m.group(2)
        if extra(uuid, 'lab/papel') != 'instancia':
            continue
        d = info(uuid) or {}
        saida.append({'uuid': uuid, 'nome': m.group(1), 'estado': d.get('VMState', 'desconhecido'),
                      'cpus': int(d.get('cpus', 0) or 0), 'memoria_mb': int(d.get('memory', 0) or 0),
                      'mac': ':'.join(re.findall('..', d.get('macaddress1', '').lower())),
                      'dono': extra(uuid, 'lab/dono'), 'operacao': extra(uuid, 'lab/operacao'),
                      'imagem': extra(uuid, 'lab/imagem')})
    return saida


def exigir_instancia(uuid):
    if not RE_UUID.match(uuid or ''):
        raise Recusa(400, 'UUID invalido')
    if info(uuid) is None:   # ja nao existe no host (ex.: removida na recuperacao): 404, nao 403
        raise Recusa(404, 'instancia nao encontrada no host')
    if extra(uuid, 'lab/papel') != 'instancia':
        raise Recusa(403, 'a VM nao e uma instancia do laboratorio; operacao recusada')
    d = info(uuid)
    if d is None or not d.get('name', '').startswith('lab-'):
        raise Recusa(404, 'instancia nao encontrada')
    return d


# ------------------------------------------------------------------ medicoes reais do host

class _MEM(ctypes.Structure):
    _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]


def _tempos():
    o, k, u = (ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong())
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(o), ctypes.byref(k), ctypes.byref(u))
    return o.value, k.value + u.value


def host():
    m = _MEM()
    m.dwLength = ctypes.sizeof(_MEM)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    o1, t1 = _tempos()
    time.sleep(0.5)
    o2, t2 = _tempos()
    cpu = round(100.0 * (1 - (o2 - o1) / max(1, t2 - t1)), 1)
    livre_disco = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetDiskFreeSpaceExW(os.path.expanduser('~'), None, None, ctypes.byref(livre_disco))
    return {'cpus_logicas': os.cpu_count(), 'cpu_uso_pct': cpu,
            'memoria_total_mb': m.ullTotalPhys // 2**20, 'memoria_livre_mb': m.ullAvailPhys // 2**20,
            'disco_livre_gb': round(livre_disco.value / 2**30, 1), 'hostname': socket.gethostname(),
            'fonte': 'Win32 GlobalMemoryStatusEx/GetSystemTimes/GetDiskFreeSpaceEx'}


def consumo_processos_vm():
    """Consumo MEDIDO por instancia no host: RAM (working set) do processo VirtualBoxVM.exe identificado pelo UUID
    na linha de comando, e CPU pelo VBoxManage metrics (carga do processo da VM)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='VirtualBoxVM.exe' OR Name='VBoxHeadless.exe'\" | "
          "ForEach-Object { $_.CommandLine + '|' + $_.WorkingSetSize }")
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, text=True,
                       timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    ram = {}
    for linha in r.stdout.splitlines():
        m = re.search(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}).*\|(\d+)\s*$', linha)
        if m:
            ram[m.group(1)] = int(m.group(2)) // 2**20
    cpu = {}
    out = vbox('metrics', 'query', '*', 'CPU/Load/User,CPU/Load/Kernel', timeout=30, checar=False)
    for linha in out.splitlines():
        p = linha.split()
        if len(p) >= 3 and p[1].startswith('CPU/Load/') and p[-1].endswith('%'):
            try:
                cpu[p[0]] = round(cpu.get(p[0], 0) + float(p[-1].rstrip('%')), 1)
            except ValueError:
                pass
    return ram, cpu


# ------------------------------------------------------------------ operacoes

def op_inventario(_d):
    insts = instancias()
    ram, cpu = consumo_processos_vm()
    for i in insts:
        i['memoria_medida_mb'] = ram.get(i['uuid'])
        i['cpu_medida_pct'] = cpu.get(i['nome'])
    base = info(BASE) or {}
    return {'host': host(), 'virtualbox': vbox('--version', timeout=20).strip(),
            'imagem_base': {'nome': BASE, 'existe': bool(base), 'estado': base.get('VMState'),
                            'snapshot': base.get('CurrentSnapshotName'), 'versao': extra(BASE, 'lab/versao') if base else ''},
            'instancias': insts, 'perfis': list(PERFIS.values())}


ALFABETO_SENHA = 'abcdefghjkmnpqrstuvwxyz23456789'   # sem caracteres que se confundem (0/o, 1/l/i)


def gerar_senha():
    """16 caracteres aleatorios em 4 grupos (ex.: k7mq-x3vt-9pah-2ndw), ~79 bits; facil de digitar no cliente."""
    return '-'.join(''.join(secrets.choice(ALFABETO_SENHA) for _ in range(4)) for _ in range(4))


def op_criar(d):
    nome, perfil, dono, op = d.get('nome', ''), d.get('perfil', ''), d.get('dono', ''), d.get('operacao', '')
    if not RE_NOME.match(nome) or perfil not in PERFIS or not RE_DONO.match(dono) or not RE_OP.match(op):
        raise Recusa(400, 'parametros invalidos')
    for i in instancias():  # idempotencia: repetir a operacao devolve a instancia ja criada
        if i['operacao'] == op:
            log.info('criar repetido op=%s -> %s', op, i['uuid'])
            return {**i, 'repetida': True, 'senha': None}
    if info(nome) is not None:
        raise Recusa(409, 'ja existe uma VM com esse nome')
    base = info(BASE)
    if base is None or base.get('VMState') != 'poweroff':
        raise Recusa(409, 'imagem-base ausente ou ligada; a base deve permanecer desligada')
    p = PERFIS[perfil]
    senha = gerar_senha()
    dmi = 'lab:' + nome + ':' + base64.b64encode(senha.encode()).decode()
    criada = False
    try:
        vbox('clonevm', BASE, '--snapshot', SNAPSHOT, '--options', 'link', '--name', nome, '--register', timeout=180)
        criada = True
        vbox('modifyvm', nome, '--cpus', str(p['cpus']), '--memory', str(p['memoria_mb']), '--nic1', 'intnet',
             '--intnet1', REDE, '--macaddress1', 'auto', '--nic2', 'none', '--description',
             f'Instancia do laboratorio. Dono: {dono}. Operacao: {op}.')
        for k, v in (('lab/papel', 'instancia'), ('lab/dono', dono), ('lab/operacao', op), ('lab/perfil', perfil),
                     ('lab/imagem', f"{extra(BASE, 'lab/imagem')} v{extra(BASE, 'lab/versao')}")):
            vbox('setextradata', nome, k, v, timeout=30)
        vbox('setextradata', nome, 'VBoxInternal/Devices/pcbios/0/Config/DmiSystemSerial', 'string:' + dmi, timeout=30)
    except Exception:
        if criada:  # limpa so o que pertence a esta operacao
            vbox('unregistervm', nome, '--delete', timeout=120, checar=False)
            log.warning('criar falhou op=%s; clone parcial %s removido', op, nome)
        raise
    i = next(x for x in instancias() if x['nome'] == nome)
    log.info('criada %s uuid=%s dono=%s perfil=%s op=%s', nome, i['uuid'], dono, perfil, op)
    return {**i, 'senha': senha}


def op_iniciar(d):
    uuid = d.get('uuid', '')
    vm = exigir_instancia(uuid)
    if vm.get('VMState') != 'running':
        vbox('startvm', uuid, '--type', 'headless', timeout=90)
    vbox('metrics', 'setup', '--period', '5', '--samples', '1', uuid, timeout=30, checar=False)
    log.info('iniciada %s', uuid)
    return {'uuid': uuid, 'estado': (info(uuid) or {}).get('VMState')}


def op_desligar(d):
    uuid = d.get('uuid', '')
    vm = exigir_instancia(uuid)
    if vm.get('VMState') == 'running':
        vbox('controlvm', uuid, 'acpipowerbutton', timeout=30, checar=False)
        for _ in range(45):  # desligamento ordenado; forca so se nao responder
            time.sleep(2)
            if (info(uuid) or {}).get('VMState') == 'poweroff':
                break
        else:
            vbox('controlvm', uuid, 'poweroff', timeout=30, checar=False)
    log.info('desligada %s', uuid)
    return {'uuid': uuid, 'estado': (info(uuid) or {}).get('VMState')}


def op_excluir(d):
    uuid, dono = d.get('uuid', ''), d.get('dono', '')
    vm = exigir_instancia(uuid)
    if dono and extra(uuid, 'lab/dono') != dono:
        raise Recusa(403, 'dono informado nao confere com a instancia')
    if vm.get('VMState') in ('running', 'paused', 'stuck'):
        vbox('controlvm', uuid, 'poweroff', timeout=30, checar=False)
        time.sleep(2)
    vbox('unregistervm', uuid, '--delete', timeout=120)
    log.info('excluida %s (%s)', uuid, vm.get('name'))
    return {'uuid': uuid, 'excluida': True}


def op_limpar_dmi(d):
    uuid = d.get('uuid', '')
    exigir_instancia(uuid)
    vbox('setextradata', uuid, 'VBoxInternal/Devices/pcbios/0/Config/DmiSystemSerial', timeout=30)
    return {'uuid': uuid, 'dmi': 'removido (vale para os proximos boots)'}


def op_operacao(d):
    op = d.get('operacao', '')
    if not RE_OP.match(op):
        raise Recusa(400, 'operacao invalida')
    achada = next((i for i in instancias() if i['operacao'] == op), None)
    return {'existe': achada is not None, 'instancia': achada}


ROTAS = {('GET', '/inventario'): op_inventario, ('POST', '/criar'): op_criar, ('POST', '/iniciar'): op_iniciar,
         ('POST', '/desligar'): op_desligar, ('POST', '/excluir'): op_excluir, ('POST', '/limpar-dmi'): op_limpar_dmi,
         ('POST', '/operacao'): op_operacao}


class Manipulador(BaseHTTPRequestHandler):
    server_version = 'agente-lab/1.0'

    def log_message(self, fmt, *args):
        log.info('%s %s', self.client_address[0], fmt % args)

    def _responder(self, codigo, corpo):
        dados = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _processar(self, metodo):
        try:
            if self.client_address[0] not in ORIGENS:
                raise Recusa(403, 'origem nao autorizada')
            tamanho = min(int(self.headers.get('Content-Length') or 0), 65536)
            corpo = self.rfile.read(tamanho) if tamanho else b''
            ts = self.headers.get('X-Lab-Tempo', '')
            assinatura = self.headers.get('X-Lab-Assinatura', '')
            if not ts.isdigit() or abs(time.time() - int(ts)) > 60:
                raise Recusa(401, 'horario ausente ou fora da janela')
            esperado = hmac.new(CHAVE, f'{metodo}\n{self.path}\n{ts}\n'.encode() + corpo, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(esperado, assinatura):
                raise Recusa(401, 'assinatura invalida')
            agora = time.time()
            for k in [k for k, v in VISTAS.items() if agora - v > 120]:
                VISTAS.pop(k, None)
            if assinatura in VISTAS:
                raise Recusa(401, 'requisicao repetida')
            VISTAS[assinatura] = agora
            fn = ROTAS.get((metodo, self.path))
            if fn is None:
                raise Recusa(404, 'operacao inexistente')
            d = json.loads(corpo or b'{}')
            self._responder(200, fn(d))
        except Recusa as e:
            log.warning('recusa %s %s %s: %s', self.client_address[0], metodo, self.path, e)
            self._responder(e.codigo, {'erro': str(e)})
        except subprocess.TimeoutExpired:
            log.error('timeout em %s %s', metodo, self.path)
            self._responder(504, {'erro': 'tempo esgotado no VBoxManage; estado desconhecido'})
        except Exception as e:
            log.exception('falha em %s %s', metodo, self.path)
            self._responder(500, {'erro': f'{type(e).__name__}: {str(e)[:300]}'})

    def do_GET(self):
        self._processar('GET')

    def do_POST(self):
        self._processar('POST')


if __name__ == '__main__':
    endereco = (CFG.get('escutar', '192.168.56.1'), int(CFG.get('porta', 8765)))
    print(f'Agente do laboratorio em http://{endereco[0]}:{endereco[1]} (origens: {", ".join(sorted(ORIGENS))}). '
          f'Log: {os.path.join(PASTA, "agente.log")}. Ctrl+C para parar.')
    log.info('agente iniciado em %s:%s', *endereco)
    try:
        HTTPServer(endereco, Manipulador).serve_forever()
    except KeyboardInterrupt:
        log.info('agente encerrado')
        sys.exit(0)
