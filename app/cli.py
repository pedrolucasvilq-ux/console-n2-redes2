"""Comandos administrativos locais (executar no Debian como usuario `console`).

  python -m app.cli migrar
  python -m app.cli usuario <login> <Admin|Operador|Leitor>     # cria ou redefine a senha (pergunta no terminal)
  python -m app.cli listar
"""
import getpass
import os
import sys

from werkzeug.security import generate_password_hash

from . import db
from .seguranca import PAPEIS, validar_senha_nova

DB_PATH = os.environ.get('CONSOLE_DB', '/var/lib/console-n2/console.db')


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == 'migrar':
        aplicadas = db.migrar(DB_PATH)
        print('Migrações aplicadas:', ', '.join(aplicadas) if aplicadas else 'nenhuma (banco já atualizado)')
        return 0
    con = db.abrir(DB_PATH)
    if argv[0] == 'listar':
        for r in con.execute('SELECT username, papel, escopo, ativo FROM usuario ORDER BY username'):
            print(f"{r['username']:<15} {r['papel']:<9} escopo={r['escopo'] or '-':<8} {'ativo' if r['ativo'] else 'inativo'}")
        return 0
    if argv[0] == 'usuario' and len(argv) == 3:
        login, papel = argv[1].strip().lower(), argv[2]
        if papel not in PAPEIS:
            print('Perfil inválido. Use Admin, Operador ou Leitor.')
            return 2
        while True:
            s1 = getpass.getpass(f'Nova senha para {login} ({papel}): ')
            erro = validar_senha_nova(s1)
            if erro:
                print(erro)
                continue
            if getpass.getpass('Repita a senha: ') != s1:
                print('As senhas não conferem.')
                continue
            break
        existe = con.execute('SELECT id FROM usuario WHERE username = ?', (login,)).fetchone()
        if existe:
            con.execute('UPDATE usuario SET senha_hash = ?, papel = ?, ativo = 1 WHERE id = ?',
                        (generate_password_hash(s1), papel, existe['id']))
            con.execute('UPDATE sessao SET revogada = 1 WHERE usuario_id = ?', (existe['id'],))
            acao = 'senha_redefinida_cli'
        else:
            con.execute('INSERT INTO usuario (username, senha_hash, papel, escopo, criado_em) VALUES (?, ?, ?, ?, ?)',
                        (login, generate_password_hash(s1), papel, 'debian', db.agora_iso()))
            acao = 'criado_cli'
        con.execute('INSERT INTO auditoria (instante, usuario, papel, recurso, acao, resultado, detalhes) '
                    "VALUES (?, 'cli-local', '-', 'usuarios', ?, 'ok', ?)", (db.agora_iso(), acao, f'{{"login": "{login}"}}'))
        print(f'Usuário {login} ({papel}) pronto.')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
