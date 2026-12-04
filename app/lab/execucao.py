"""Tarefas do laboratorio executadas pelo worker: provisionar, iniciar, desligar, excluir, reconciliar."""
import json
import socket
import subprocess
import time

from .. import coletas, db, segredos
from ..erros import ErroOperacao
from . import agente
from .config import PORTA_RDP, PRONTIDAO_TIMEOUT_S


def mudar_estado(con, inst_id, novo, detalhe=None, **campos):
    atual = con.execute('SELECT estado FROM lab_instancia WHERE id = ?', (inst_id,)).fetchone()
    sets = ', '.join(f'{k} = ?' for k in campos)
    con.execute(f"UPDATE lab_instancia SET estado = ?, atualizada = ?{', ' + sets if sets else ''} WHERE id = ?",
                (novo, db.agora_iso(), *campos.values(), inst_id))
    con.execute('INSERT INTO lab_evento (instancia_id, instante, de, para, detalhe) VALUES (?, ?, ?, ?, ?)',
                (inst_id, db.agora_iso(), atual['estado'] if atual else None, novo, (detalhe or '')[:500]))


def _inst(con, inst_id):
    return con.execute('SELECT * FROM lab_instancia WHERE id = ?', (inst_id,)).fetchone()


def _rdp_responde(ip):
    try:
        with socket.create_connection((ip, PORTA_RDP), timeout=3):
            return True
    except OSError:
        return False


def aguardar_prontidao(con, inst, limite_s=PRONTIDAO_TIMEOUT_S):
    """VM ligada nao e desktop disponivel: espera o IP (concessao do Kea para o MAC da instancia) e o RDP responder."""
    t0 = time.monotonic()
    ip = None
    while time.monotonic() - t0 < limite_s:
        coletas.coletar_dhcp(con)   # o worker esta ocupado com esta tarefa: atualiza as concessoes aqui
        dados = coletas.ler(con, 'dhcp')['dados'] or {}
        c = next((x for x in dados.get('concessoes', []) if x.get('mac') == inst['mac'] and x.get('ativa')), None)
        if c:
            ip = c['ip']
            if _rdp_responde(ip):
                return ip, round(time.monotonic() - t0, 1)
        time.sleep(5)
    raise ErroOperacao(f'Desktop não ficou disponível em {limite_s} s (IP obtido: {ip or "nenhum"}; RDP sem resposta).')


def _limpar(con, inst, motivo):
    """Recuperacao: remove so o que pertence a esta operacao e libera a reserva (estado falha)."""
    removido = 'nada criado no host'
    try:
        if inst['uuid']:
            agente.chamar('POST', '/excluir', {'uuid': inst['uuid'], 'dono': inst['dono']}, timeout=180)
            removido = f"clone {inst['uuid']} removido"
        else:
            r = agente.chamar('POST', '/operacao', {'operacao': inst['operacao']}, timeout=60)
            if r.get('existe'):
                agente.chamar('POST', '/excluir', {'uuid': r['instancia']['uuid'], 'dono': inst['dono']}, timeout=180)
                removido = f"clone parcial {r['instancia']['uuid']} da operação removido"
    except Exception as e:  # nao conseguiu limpar: fica registrado para acao manual
        removido = f'limpeza pendente ({type(e).__name__}: {e})'
    mudar_estado(con, inst['id'], 'falha', f'{motivo} | recuperação: {removido}', erro=f'{motivo} | {removido}'[:500])
    return removido


def criar(con, t, p, segredo):
    inst = _inst(con, p['instancia'])
    mudar_estado(con, inst['id'], 'em_criacao', 'clonando a imagem-base (clone ligado)')
    try:
        r = agente.chamar('POST', '/criar', {'nome': inst['nome'], 'perfil': inst['perfil'], 'dono': inst['dono'],
                                             'operacao': inst['operacao']}, timeout=240)
    except agente.ErroAgente as e:
        removido = _limpar(con, inst, f'criação recusada: {e}')
        raise ErroOperacao(f'Criação falhou: {e}. Recuperação: {removido}.')
    if not r.get('senha'):
        con.execute('UPDATE lab_instancia SET uuid = ? WHERE id = ?', (r['uuid'], inst['id']))
        removido = _limpar(con, _inst(con, inst['id']), 'clone encontrado sem credencial registrada (operação repetida)')
        raise ErroOperacao(f'Operação repetida sem credencial; instância descartada ({removido}). Solicite de novo.')
    mudar_estado(con, inst['id'], 'iniciando', f"clone {r['uuid']} criado; iniciando em modo headless",
                 uuid=r['uuid'], mac=r['mac'], senha=segredos.cifrar(r['senha']))
    inst = _inst(con, inst['id'])
    try:
        agente.chamar('POST', '/iniciar', {'uuid': inst['uuid']}, timeout=120)
        ip, segundos = aguardar_prontidao(con, inst)
    except (ErroOperacao, agente.ErroAgente) as e:
        removido = _limpar(con, inst, str(e))
        raise ErroOperacao(f'{e} Recuperação: {removido}.')
    mudar_estado(con, inst['id'], 'disponivel', f'RDP respondeu em {ip}:{PORTA_RDP} após {segundos} s', ip=ip,
                 pronta_em_s=segundos, erro=None)
    try:
        agente.chamar('POST', '/limpar-dmi', {'uuid': inst['uuid']}, timeout=60)
    except Exception:
        pass
    return {'instancia': inst['nome'], 'uuid': inst['uuid'], 'ip': ip, 'pronta_em_s': segundos}


def reconciliar_criar(con, t, p):
    inst = _inst(con, p['instancia'])
    try:
        removido = _limpar(con, inst, 'tempo esgotado na criação (reconciliação)')
    except Exception:
        return None, None
    return 'falha', {'reconciliado': removido}


def iniciar(con, t, p, segredo):
    inst = _inst(con, p['instancia'])
    try:
        agente.chamar('POST', '/iniciar', {'uuid': inst['uuid']}, timeout=120)
        ip, segundos = aguardar_prontidao(con, inst)
    except (ErroOperacao, agente.ErroAgente) as e:
        try:
            agente.chamar('POST', '/desligar', {'uuid': inst['uuid']}, timeout=120)
        except Exception:
            pass
        mudar_estado(con, inst['id'], 'desligada', f'início falhou: {e}', erro=str(e)[:500])
        raise ErroOperacao(f'{e} A instância foi desligada e a reserva liberada.')
    mudar_estado(con, inst['id'], 'disponivel', f'RDP respondeu em {ip}:{PORTA_RDP} após {segundos} s', ip=ip, erro=None)
    return {'instancia': inst['nome'], 'ip': ip, 'pronta_em_s': segundos}


def desligar(con, t, p, segredo):
    inst = _inst(con, p['instancia'])
    try:
        r = agente.chamar('POST', '/desligar', {'uuid': inst['uuid']}, timeout=150)
    except agente.ErroAgente as e:
        raise ErroOperacao(f'Desligamento falhou: {e}')
    if r.get('estado') != 'poweroff':
        raise ErroOperacao(f"Verificação posterior: a VM está '{r.get('estado')}'.")
    mudar_estado(con, inst['id'], 'desligada', 'desligada pelo console; CPU/RAM liberadas (disco mantido)')
    return {'instancia': inst['nome'], 'estado': 'desligada'}


def excluir(con, t, p, segredo):
    inst = _inst(con, p['instancia'])
    if inst['uuid']:
        try:
            agente.chamar('POST', '/excluir', {'uuid': inst['uuid'], 'dono': inst['dono']}, timeout=180)
        except agente.ErroAgente as e:
            if e.codigo != 404:
                mudar_estado(con, inst['id'], 'falha', f'exclusão falhou: {e}', erro=str(e)[:500])
                raise ErroOperacao(f'Exclusão falhou: {e}')
    mudar_estado(con, inst['id'], 'excluida', 'VM e disco da instância removidos (imagem-base intacta)', senha=None, ip=None)
    return {'instancia': inst['nome'], 'excluida': True}


def reconciliar_por_estado(con, t, p):
    """Timeout em iniciar/desligar/excluir: consulta o host antes de concluir."""
    inst = _inst(con, p['instancia'])
    try:
        inv = agente.inventario()
    except Exception:
        return None, None
    vm = next((i for i in inv['instancias'] if i['uuid'] == inst['uuid']), None)
    if t['tipo'] == 'lab.excluir':
        if vm is None:
            mudar_estado(con, inst['id'], 'excluida', 'reconciliação: VM não existe mais no host', senha=None, ip=None)
            return 'concluida', {'reconciliado': 'excluída'}
        return 'falha', {'reconciliado': 'VM ainda existe'}
    if vm is None:
        mudar_estado(con, inst['id'], 'falha', 'reconciliação: VM ausente no host')
        return 'falha', {'reconciliado': 'VM ausente'}
    novo = 'iniciando' if vm['estado'] == 'running' else 'desligada'
    mudar_estado(con, inst['id'], novo, f"reconciliação: host informa {vm['estado']}")
    return ('concluida' if (t['tipo'] == 'lab.desligar') == (novo == 'desligada') else 'falha'), {'estado_host': vm['estado']}


HANDLERS = {'lab.criar': criar, 'lab.iniciar': iniciar, 'lab.desligar': desligar, 'lab.excluir': excluir}
RECONCILIAR = {'lab.criar': reconciliar_criar, 'lab.iniciar': reconciliar_por_estado,
               'lab.desligar': reconciliar_por_estado, 'lab.excluir': reconciliar_por_estado}


# A coleta do laboratorio roda no mesmo laco do worker que as outras coletas. Com o agente fora do ar
# (ex.: firewall descartando pacotes), cada tentativa esperava ate 40 s e atrasava as coletas da base,
# do Samba etc., que apareciam como DESATUALIZADO (defeito D-09). Agora: timeout curto na coleta e
# espera crescente (30 s -> 60 s -> ... -> 300 s) entre tentativas enquanto o agente falhar.
COLETA_TIMEOUT_S = 6
_ESPERA = {'falhas': 0, 'proxima': 0.0}


def espera_apos_falha(falhas):
    return min(300, 30 * 2 ** (falhas - 1)) if falhas > 0 else 0


def coletar(con):
    """Coleta periodica: indicadores reais do host e das instancias + reconciliacao banco x host."""
    if time.monotonic() < _ESPERA['proxima']:
        return
    try:
        inv = agente.inventario(timeout=COLETA_TIMEOUT_S)
    except Exception as e:
        _ESPERA['falhas'] += 1
        espera = espera_apos_falha(_ESPERA['falhas'])
        _ESPERA['proxima'] = time.monotonic() + espera
        if _ESPERA['falhas'] in (1, 2, 4) or _ESPERA['falhas'] % 10 == 0:   # registra sem inundar o journal
            print(f"[worker] coleta lab falhou ({_ESPERA['falhas']}x): {type(e).__name__}: {str(e)[:150]}; "
                  f"proxima tentativa em {espera} s", flush=True)
        erro = f'{type(e).__name__}: {e}'[:300]
        if con.execute("SELECT 1 FROM coleta WHERE recurso = 'lab'").fetchone():
            con.execute("UPDATE coleta SET erro = ? WHERE recurso = 'lab'", (erro,))
        else:
            coletas.gravar(con, 'lab', {}, 'agente do Windows', erro=erro)
            con.execute("UPDATE coleta SET coletado_em = 0 WHERE recurso = 'lab'")
        return
    if _ESPERA['falhas']:
        print(f"[worker] coleta lab: agente respondeu de novo apos {_ESPERA['falhas']} falha(s)", flush=True)
    _ESPERA['falhas'], _ESPERA['proxima'] = 0, 0.0
    coletas.gravar(con, 'lab', inv, 'agente do Windows (Win32 + VBoxManage + tasklist/CIM)')
    no_host = {i['uuid']: i for i in inv.get('instancias', [])}
    abertas = {r['recurso'] for r in con.execute(
        "SELECT recurso FROM tarefa WHERE recurso LIKE 'lab-%' AND situacao IN ('solicitada','em_execucao','desconhecido')")}
    for inst in con.execute("SELECT * FROM lab_instancia WHERE estado IN ('disponivel', 'desligada')").fetchall():
        if f"lab-{inst['id']}" in abertas or not inst['uuid']:
            continue
        vm = no_host.get(inst['uuid'])
        if vm is None:
            mudar_estado(con, inst['id'], 'falha', 'reconciliação: VM não encontrada no host', erro='VM ausente no host')
        elif inst['estado'] == 'disponivel' and vm['estado'] != 'running':
            mudar_estado(con, inst['id'], 'desligada', f"reconciliação: host informa {vm['estado']} (desligada fora do console?)")
