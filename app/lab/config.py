"""Politica do laboratorio virtual: catalogo, perfis, capacidade, cotas e estados (funcoes puras, testadas).

Inventario do host (registrado em 03/12/2026): Ryzen 5 5500 (6 nucleos/12 threads), 15,9 GiB RAM, 202 GB livres,
VirtualBox 7.2.16. Estrutura existente: Debian 2 vCPU/4 GiB, Ubuntu 2 vCPU/2 GiB (reduzido de 4 GiB).
Margem para Windows ~6 GiB. Sobra ~3,9 GiB => capacidade do laboratorio: 3 GiB e 3 vCPUs (P2 + P1 ou 3 x P1).
vCPU nao e nucleo fisico novo: os 3 vCPUs do laboratorio compartilham os mesmos nucleos do host.
"""
import re

IMAGENS = {
    'debian13-xfce-xrdp': {
        'id': 'debian13-xfce-xrdp', 'versao': 1, 'vm_base': 'BASE-LAB-DEBIAN', 'snapshot': 'v1',
        'sha256': 'D03043C32A68D8936E8D347E862D1ED2F7EC99D6077C9B753A0A899F653146B6',
        'descricao': 'Debian 13 + Xfce + xrdp (RDP 3389); usuario aluno; senha propria por instancia',
        'persistencia': 'persistente por instância: /home/aluno fica no disco da instância até a exclusão',
    },
}
PERFIS = {
    'P1': {'nome': 'P1', 'cpus': 1, 'memoria_mb': 1024, 'uso': 'desktop leve (navegador, editor)'},
    'P2': {'nome': 'P2', 'cpus': 2, 'memoria_mb': 2048, 'uso': 'compilação e ferramentas mais pesadas'},
}
PERFIS_POR_PAPEL = {'Admin': ('P1', 'P2'), 'Operador': ('P1',), 'Leitor': ()}
CAPACIDADE = {'memoria_mb': 3072, 'cpus': 3}
COTA_POR_USUARIO = {'instancias': 1, 'memoria_mb': 2048}
# Estados que mantem CPU/memoria reservadas. Desligada libera CPU/RAM (o disco continua ocupado ate excluir).
RESERVAM = ('solicitada', 'em_criacao', 'iniciando', 'disponivel', 'em_exclusao')
ATIVOS = ('solicitada', 'em_criacao', 'iniciando', 'disponivel', 'desligada', 'em_exclusao')   # contam na cota
PRONTIDAO_TIMEOUT_S = 300
PORTA_RDP = 3389


class Recusa(ValueError):
    def __init__(self, msg, codigo=409):
        super().__init__(msg)
        self.codigo = codigo


def nome_instancia(dono, numero):
    base = re.sub(r'[^a-z0-9-]', '-', dono.lower()).strip('-')[:14] or 'user'
    return f'lab-{base}-{numero:03d}'


def admitir(papel, perfil, reservado, do_usuario):
    """Decide a admissao. `reservado` = {'memoria_mb','cpus'} somando instancias que reservam recursos;
    `do_usuario` = {'instancias','memoria_mb'} das instancias ativas do solicitante. Levanta Recusa."""
    if perfil not in PERFIS:
        raise Recusa('Perfil inexistente.', 400)
    if perfil not in PERFIS_POR_PAPEL.get(papel, ()):
        raise Recusa(f'O perfil {perfil} não é autorizado para o papel {papel}.', 403)
    p = PERFIS[perfil]
    if do_usuario['instancias'] + 1 > COTA_POR_USUARIO['instancias']:
        raise Recusa(f"Cota excedida: no máximo {COTA_POR_USUARIO['instancias']} instância(s) por usuário. "
                     'Exclua a instância atual para criar outra.')
    if do_usuario['memoria_mb'] + p['memoria_mb'] > COTA_POR_USUARIO['memoria_mb']:
        raise Recusa(f"Cota de memória excedida ({COTA_POR_USUARIO['memoria_mb']} MiB por usuário).")
    return checar_capacidade(p, reservado)


def checar_capacidade(p, reservado):
    livre_mem = CAPACIDADE['memoria_mb'] - reservado['memoria_mb']
    livre_cpu = CAPACIDADE['cpus'] - reservado['cpus']
    if p['memoria_mb'] > livre_mem or p['cpus'] > livre_cpu:
        raise Recusa(f"Sem capacidade no host agora: livres {livre_mem} MiB e {livre_cpu} vCPU; o perfil pede "
                     f"{p['memoria_mb']} MiB e {p['cpus']} vCPU. Tente mais tarde ou use um perfil menor.")
    return True
