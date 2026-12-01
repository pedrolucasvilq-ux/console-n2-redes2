"""Regras do modulo Samba (opcao 9): validacao de entradas e geracao da configuracao gerenciada.

Funcoes puras (sem banco nem sistema), cobertas por testes automatizados. O script privilegiado
`console-samba` aplica uma politica equivalente antes de gravar qualquer coisa (defesa em profundidade).
"""
import hashlib
import re

BASE = '/srv/arquivos'
GRUPO_BASE = 'smb-usuarios'
RE_COMP = re.compile(r'^[a-z][a-z0-9_-]{1,30}$')
RE_USR = re.compile(r'^[a-z][a-z0-9_-]{2,30}$')
RE_GRP = re.compile(r'^smb-[a-z0-9-]{2,28}$')
RE_COMENTARIO = re.compile(r'^[\w .,()/:-]{0,80}$')
RESERVADOS = {'global', 'homes', 'printers', 'print$', 'ipc$', 'netlogon', 'sysvol', 'compartilhado', 'compartilhamento'}
USUARIOS_PROIBIDOS = {'root', 'pedro', 'smbuser', 'ftpuser', 'suporte', 'console', 'consolexec', 'nobody', 'admin',
                      'daemon', 'www-data', 'bin', 'sys', 'sync', 'games', 'man', 'mail', 'news'}
CRIPTOGRAFIA = ('off', 'desired', 'required')
COTA_MAX_MB = 1536          # disco de arquivos tem 2 GiB; deixa margem para o sistema de arquivos


class ErroValidacao(ValueError):
    pass


def _principais(lista, usuarios, grupos, campo):
    saida = []
    for p in lista or []:
        p = str(p).strip().lower()
        if not p:
            continue
        if p.startswith('@'):
            if p[1:] not in grupos:
                raise ErroValidacao(f'{campo}: grupo {p[1:]!r} não existe.')
        elif p not in usuarios:
            raise ErroValidacao(f'{campo}: usuário {p!r} não existe no Samba do console.')
        saida.append(p)
    return sorted(set(saida))


def validar_compartilhamento(d, usuarios, grupos):
    nome = str(d.get('nome') or '').strip().lower()
    if not RE_COMP.match(nome):
        raise ErroValidacao('Nome do compartilhamento: 2 a 31 caracteres, começando por letra (a-z, 0-9, _ e -).')
    if nome in RESERVADOS:
        raise ErroValidacao(f'O nome {nome!r} é reservado.')
    comentario = str(d.get('comentario') or '').strip()
    if not RE_COMENTARIO.match(comentario):
        raise ErroValidacao('Comentário: até 80 caracteres (letras, números, espaço e . , ( ) / : -).')
    leitura = _principais(d.get('leitura'), usuarios, grupos, 'Leitura')
    escrita = _principais(d.get('escrita'), usuarios, grupos, 'Escrita')
    if not leitura and not escrita:
        raise ErroValidacao('Defina ao menos um usuário ou grupo com acesso.')
    cripto = d.get('criptografia', 'desired')
    if cripto not in CRIPTOGRAFIA:
        raise ErroValidacao('Criptografia deve ser off, desired ou required.')
    return {'nome': nome, 'comentario': comentario, 'leitura': leitura, 'escrita': escrita,
            'navegavel': bool(d.get('navegavel', True)), 'criptografia': cripto}


def validar_usuario(d, grupos, existentes, novo=True):
    nome = str(d.get('nome') or '').strip().lower()
    if novo:
        if not RE_USR.match(nome) or nome in USUARIOS_PROIBIDOS:
            raise ErroValidacao('Nome de usuário: 3 a 31 caracteres (a-z, 0-9, _ e -), começando por letra; '
                                'nomes do sistema são proibidos.')
        if nome in existentes:
            raise ErroValidacao(f'O usuário {nome!r} já existe.')
    elif nome not in existentes:
        raise ErroValidacao(f'O usuário {nome!r} não existe.')
    gs = sorted(set(str(x).strip().lower() for x in (d.get('grupos') or []) if str(x).strip()))
    for gname in gs:
        if gname not in grupos:
            raise ErroValidacao(f'Grupo {gname!r} não existe.')
    try:
        soft, hard = int(d.get('cota_soft_mb', 0)), int(d.get('cota_hard_mb', 0))
    except (TypeError, ValueError):
        raise ErroValidacao('Cotas devem ser números inteiros (MiB).')
    if not (1 <= hard <= COTA_MAX_MB) or not (1 <= soft <= hard):
        raise ErroValidacao(f'Cotas: 1 ≤ flexível ≤ rígida ≤ {COTA_MAX_MB} MiB.')
    out = {'nome': nome, 'grupos': gs, 'cota_soft_mb': soft, 'cota_hard_mb': hard,
           'habilitado': bool(d.get('habilitado', True))}
    if novo:
        out['senha'] = validar_senha_smb(d.get('senha'))
    return out


def validar_senha_smb(senha):
    senha = senha or ''
    if not (8 <= len(senha) <= 64) or any(ord(c) < 32 or ord(c) == 127 for c in senha):
        raise ErroValidacao('Senha do Samba: 8 a 64 caracteres, sem caracteres de controle.')
    return senha


def validar_grupo(nome, existentes):
    nome = str(nome or '').strip().lower()
    if not RE_GRP.match(nome):
        raise ErroValidacao('Grupo: deve começar por "smb-" e ter 2 a 28 caracteres depois (a-z, 0-9, -).')
    if nome == GRUPO_BASE or nome in existentes:
        raise ErroValidacao(f'O grupo {nome!r} já existe ou é reservado.')
    return nome


def normalizar_estado(estado):
    return sorted(({k: c[k] for k in ('nome', 'comentario', 'leitura', 'escrita', 'navegavel', 'criptografia')}
                   for c in estado), key=lambda c: c['nome'])


def gerar_conf(estado, numero):
    linhas = [f'# Gerado pelo console-n2 - versao {numero}.',
              '# Nao editar: alteracoes manuais sao sobrescritas pela proxima versao aplicada pelo console.', '']
    for c in normalizar_estado(estado):
        validos = sorted(set(c['leitura']) | set(c['escrita']))
        linhas.append(f"[{c['nome']}]")
        if c['comentario']:
            linhas.append(f"   comment = {c['comentario']}")
        linhas += [
            f"   path = {BASE}/{c['nome']}",
            f"   browseable = {'yes' if c['navegavel'] else 'no'}",
            '   read only = yes',
            '   guest ok = no',
            f"   valid users = {' '.join(validos)}",
        ]
        if c['escrita']:
            linhas.append(f"   write list = {' '.join(c['escrita'])}")
        linhas += [
            f'   force group = {GRUPO_BASE}',
            '   create mask = 0660',
            '   force create mode = 0660',
            '   directory mask = 2770',
            '   force directory mode = 2770',
            f"   smb encrypt = {c['criptografia']}",
            '   vfs objects = full_audit',
            '   full_audit:prefix = %u|%I|%S',
            '   full_audit:success = connect disconnect mkdirat renameat unlinkat',
            '   full_audit:failure = connect openat',
            '   full_audit:facility = LOCAL5',
            '   full_audit:priority = NOTICE',
            '',
        ]
    return '\n'.join(linhas) + '\n'


def sha256(texto):
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def diferencas(antes, depois):
    """Diferenca sanitizada entre dois compartilhamentos (para auditoria)."""
    antes = antes or {}
    return {k: {'antes': antes.get(k), 'depois': v} for k, v in (depois or {}).items() if antes.get(k) != v}
