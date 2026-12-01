"""Tarefas do modulo Samba executadas pelo worker (conta consolexec).

Operacoes privilegiadas passam por `sudo -n /usr/local/sbin/console-samba <subcomando>`; o teste de acesso
usa smbclient sem privilegio. O banco so reflete a mudanca depois da confirmacao do script.
"""
import json
import os
import re
import subprocess
import tempfile

from .. import db, remoto
from ..erros import ErroOperacao
from . import config

RE_STATUS = re.compile(r'NT_STATUS_[A-Z_]+')


def _falha_script(rc, out, err, padrao):
    msg = remoto.resumo(out + '\n' + err, 400) or padrao
    raise ErroOperacao(msg, {'codigo': rc})


# ------------------------------------------------------------------ configuracao versionada

def _efetivar_versao(con, v):
    estado = json.loads(v['estado'])
    with db.transacao(con):
        con.execute('UPDATE samba_versao SET atual = 0 WHERE atual = 1')
        con.execute("UPDATE samba_versao SET situacao = 'aplicada', atual = 1, motivo = NULL WHERE id = ?", (v['id'],))
        con.execute('DELETE FROM samba_compartilhamento')
        for c in estado:
            con.execute('INSERT INTO samba_compartilhamento (nome, comentario, leitura, escrita, navegavel, criptografia) '
                        'VALUES (?, ?, ?, ?, ?, ?)',
                        (c['nome'], c['comentario'], json.dumps(c['leitura']), json.dumps(c['escrita']),
                         int(c['navegavel']), c['criptografia']))


def aplicar(con, t, p, segredo):
    v = con.execute('SELECT * FROM samba_versao WHERE numero = ?', (p['versao'],)).fetchone()
    rc, out, err = remoto.executar('samba', ['aplicar', v['sha256']], entrada=v['conteudo'], timeout=90)
    if rc == 0 and f"OK sha256={v['sha256']}" in out:
        _efetivar_versao(con, v)
        return {'versao': v['numero'], 'sha256': v['sha256'], 'saida': remoto.resumo(out, 300)}
    situacao = 'recusada' if rc == 3 else 'falha'
    con.execute('UPDATE samba_versao SET situacao = ?, motivo = ? WHERE id = ?',
                (situacao, remoto.resumo(out + err, 400), v['id']))
    texto = ('Configuração recusada na validação; a versão válida anterior foi mantida. '
             if rc == 3 else 'Falha ao aplicar; a versão anterior foi restaurada. ')
    raise ErroOperacao(texto + remoto.resumo(out + err, 300), {'versao': v['numero'], 'codigo': rc})


def reconciliar_aplicar(con, t, p):
    v = con.execute('SELECT * FROM samba_versao WHERE numero = ?', (p['versao'],)).fetchone()
    rc, out, _ = remoto.executar('samba', ['instalado'], timeout=20)
    instalado = out.strip()
    if rc == 0 and instalado == v['sha256']:
        _efetivar_versao(con, v)
        return 'concluida', {'versao': v['numero'], 'reconciliado': 'configuração instalada confere'}
    if rc == 0:
        con.execute("UPDATE samba_versao SET situacao = 'falha', motivo = ? WHERE id = ?",
                    ('Reconciliação: a versão não está instalada.', v['id']))
        return 'falha', {'versao': v['numero'], 'reconciliado': 'versão não instalada'}
    return None, None


# ------------------------------------------------------------------ usuarios e grupos

def _info_usuario(nome):
    rc, out, err = remoto.executar('samba', ['usuario-info', nome], timeout=20)
    if rc != 0:
        return None
    return json.loads(out)


def _gravar_usuario(con, p):
    con.execute('INSERT INTO samba_usuario (nome, grupos, cota_soft_mb, cota_hard_mb, habilitado, criado_em) '
                'VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(nome) DO UPDATE SET grupos = excluded.grupos, '
                'cota_soft_mb = excluded.cota_soft_mb, cota_hard_mb = excluded.cota_hard_mb, '
                'habilitado = excluded.habilitado',
                (p['nome'], json.dumps(p['grupos']), p['cota_soft_mb'], p['cota_hard_mb'], int(p['habilitado']),
                 db.agora_iso()))


def usuario_criar(con, t, p, senha):
    rc, out, err = remoto.executar('samba', ['usuario-criar', p['nome'], ','.join(p['grupos']) or '-',
                                             p['cota_soft_mb'], p['cota_hard_mb']],
                                   entrada=senha + '\n', timeout=60)
    if rc != 0:
        _falha_script(rc, out, err, 'Falha ao criar o usuário.')
    _gravar_usuario(con, p)
    return {'usuario': p['nome'], 'grupos': p['grupos'], 'cota_mb': [p['cota_soft_mb'], p['cota_hard_mb']]}


def usuario_alterar(con, t, p, segredo):
    rc, out, err = remoto.executar('samba', ['usuario-alterar', p['nome'], ','.join(p['grupos']) or '-',
                                             p['cota_soft_mb'], p['cota_hard_mb'],
                                             'habilitar' if p['habilitado'] else 'desabilitar'], timeout=60)
    if rc != 0:
        _falha_script(rc, out, err, 'Falha ao alterar o usuário.')
    _gravar_usuario(con, p)
    return {'usuario': p['nome'], 'habilitado': p['habilitado'], 'grupos': p['grupos']}


def usuario_senha(con, t, p, senha):
    rc, out, err = remoto.executar('samba', ['usuario-senha', p['nome']], entrada=senha + '\n', timeout=30)
    if rc != 0:
        _falha_script(rc, out, err, 'Falha ao redefinir a senha.')
    return {'usuario': p['nome'], 'senha': 'redefinida'}


def usuario_remover(con, t, p, segredo):
    rc, out, err = remoto.executar('samba', ['usuario-remover', p['nome']], timeout=60)
    if rc != 0:
        _falha_script(rc, out, err, 'Falha ao remover o usuário.')
    con.execute('DELETE FROM samba_usuario WHERE nome = ?', (p['nome'],))
    return {'usuario': p['nome'], 'removido': True, 'arquivos': 'mantidos no disco (ver política de retenção)'}


def _confere(info, p):
    return (info and info.get('existe') and sorted(info.get('grupos', [])) == sorted(p['grupos'])
            and info.get('cota_soft_mb') == p['cota_soft_mb'] and info.get('cota_hard_mb') == p['cota_hard_mb']
            and bool(info.get('habilitado')) == bool(p['habilitado']))


def reconciliar_usuario(con, t, p):
    info = _info_usuario(p['nome'])
    if info is None:
        return None, None
    if t['tipo'] == 'samba.usuario_remover':
        if not info.get('existe'):
            con.execute('DELETE FROM samba_usuario WHERE nome = ?', (p['nome'],))
            return 'concluida', {'reconciliado': 'usuário não existe mais'}
        return 'falha', {'reconciliado': 'usuário ainda existe'}
    if t['tipo'] == 'samba.usuario_senha':
        return 'falha', {'reconciliado': 'não é possível confirmar a troca de senha; redefina novamente'}
    if _confere(info, p):
        _gravar_usuario(con, p)
        return 'concluida', {'reconciliado': 'estado do usuário confere'}
    return 'falha', {'reconciliado': 'estado do usuário diferente do solicitado', 'atual': info}


def grupo_criar(con, t, p, segredo):
    rc, out, err = remoto.executar('samba', ['grupo-criar', p['nome']], timeout=30)
    if rc != 0:
        _falha_script(rc, out, err, 'Falha ao criar o grupo.')
    con.execute('INSERT OR IGNORE INTO samba_grupo (nome, criado_em) VALUES (?, ?)', (p['nome'], db.agora_iso()))
    return {'grupo': p['nome']}


def grupo_remover(con, t, p, segredo):
    rc, out, err = remoto.executar('samba', ['grupo-remover', p['nome']], timeout=30)
    if rc != 0:
        _falha_script(rc, out, err, 'Falha ao remover o grupo.')
    con.execute('DELETE FROM samba_grupo WHERE nome = ?', (p['nome'],))
    return {'grupo': p['nome'], 'removido': True}


def reconciliar_grupo(con, t, p):
    r = subprocess.run(['getent', 'group', p['nome']], capture_output=True, text=True, timeout=10)
    existe = r.returncode == 0
    if t['tipo'] == 'samba.grupo_criar':
        if existe:
            con.execute('INSERT OR IGNORE INTO samba_grupo (nome, criado_em) VALUES (?, ?)', (p['nome'], db.agora_iso()))
            return 'concluida', {'reconciliado': 'grupo existe'}
        return 'falha', {'reconciliado': 'grupo não existe'}
    if not existe:
        con.execute('DELETE FROM samba_grupo WHERE nome = ?', (p['nome'],))
        return 'concluida', {'reconciliado': 'grupo removido'}
    return 'falha', {'reconciliado': 'grupo ainda existe'}


# ------------------------------------------------------------------ ciclo de vida do servico

ESPERADO = {'start': 'active', 'restart': 'active', 'stop': 'inactive'}


def _estado_smbd():
    return subprocess.run(['systemctl', 'is-active', 'smbd'], capture_output=True, text=True, timeout=10).stdout.strip()


def servico(con, t, p, segredo):
    antes = _estado_smbd()
    rc, out, err = remoto.executar('samba', ['servico', p['acao']], timeout=60)
    depois = _estado_smbd()
    res = {'acao': p['acao'], 'antes': antes, 'depois': depois}
    if rc != 0 or depois != ESPERADO[p['acao']]:
        raise ErroOperacao(f"Verificação posterior: smbd está '{depois}' (esperado '{ESPERADO[p['acao']]}'). "
                           + remoto.resumo(out + err, 200), res)
    return res


def reconciliar_servico(con, t, p):
    depois = _estado_smbd()
    return ('concluida' if depois == ESPERADO[p['acao']] else 'falha'), {'estado_atual': depois}


# ------------------------------------------------------------------ teste de acesso (sem privilegio)

def testar_acesso(con, t, p, senha):
    with tempfile.TemporaryDirectory(prefix='smbteste-') as pasta:
        auth = os.path.join(pasta, 'auth')
        fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(f"username = {p['usuario']}\npassword = {senha}\ndomain = WORKGROUP\n")
        if p['acao'] == 'ler':
            comandos = 'ls'
        else:
            local = os.path.join(pasta, 'teste.txt')
            with open(local, 'w') as f:
                f.write(f"teste de escrita do console-n2, tarefa {t['id']}\n")
            remoto_nome = f"teste-console-{t['id']}.txt"
            comandos = f'put {local} {remoto_nome}; ls {remoto_nome}; rm {remoto_nome}'
        r = subprocess.run(['smbclient', f"//127.0.0.1/{p['compartilhamento']}", '-A', auth, '-m', 'SMB3',
                            '-c', comandos], capture_output=True, text=True, timeout=30)
    saida = r.stdout + r.stderr
    status = sorted(set(RE_STATUS.findall(saida)))
    permitido = r.returncode == 0 and not status
    return {'usuario': p['usuario'], 'compartilhamento': p['compartilhamento'], 'acao': p['acao'],
            'resultado': 'permitido' if permitido else 'negado', 'status_smb': status, 'codigo': r.returncode,
            'observacao': 'executado no Debian via smbclient (127.0.0.1); a prova do cliente real é feita no Ubuntu'}


def reconciliar_teste(con, t, p):
    return 'falha', {'reconciliado': 'teste não confirmado (tempo esgotado); repita o teste'}


HANDLERS = {
    'samba.aplicar': aplicar,
    'samba.usuario_criar': usuario_criar,
    'samba.usuario_alterar': usuario_alterar,
    'samba.usuario_senha': usuario_senha,
    'samba.usuario_remover': usuario_remover,
    'samba.grupo_criar': grupo_criar,
    'samba.grupo_remover': grupo_remover,
    'samba.servico': servico,
    'samba.testar_acesso': testar_acesso,
}
RECONCILIAR = {
    'samba.aplicar': reconciliar_aplicar,
    'samba.usuario_criar': reconciliar_usuario,
    'samba.usuario_alterar': reconciliar_usuario,
    'samba.usuario_senha': reconciliar_usuario,
    'samba.usuario_remover': reconciliar_usuario,
    'samba.grupo_criar': reconciliar_grupo,
    'samba.grupo_remover': reconciliar_grupo,
    'samba.servico': reconciliar_servico,
    'samba.testar_acesso': reconciliar_teste,
}
