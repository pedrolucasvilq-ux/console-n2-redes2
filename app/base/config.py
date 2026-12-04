"""Servicos da base: unidades permitidas, configuracao basica de cada um (faixas validadas) e caixas de teste."""
import os
import re

UNIDADES = {
    'apache2': {'nome': 'Apache (HTTP)', 'porta': 80},
    'vsftpd': {'nome': 'vsftpd (FTP)', 'porta': 21},
    'postfix': {'nome': 'Postfix (SMTP)', 'porta': 25},
    'dovecot': {'nome': 'Dovecot (IMAP)', 'porta': 143},
    'ssh': {'nome': 'OpenSSH (SSH)', 'porta': 22},
}
PARAMETROS = {
    'vsftpd': {'parametro': 'max_clients', 'rotulo': 'Limite de conexões simultâneas', 'min': 1, 'max': 50, 'unidade': 'conexões'},
    'postfix': {'parametro': 'message_size_limit', 'rotulo': 'Tamanho máximo de mensagem', 'min': 1, 'max': 50, 'unidade': 'MiB'},
    'dovecot': {'parametro': 'mail_max_userip_connections', 'rotulo': 'Conexões IMAP por usuário e IP', 'min': 1, 'max': 50, 'unidade': 'conexões'},
    'ssh': {'parametro': 'MaxAuthTries', 'rotulo': 'Tentativas de autenticação por conexão', 'min': 1, 'max': 10, 'unidade': 'tentativas'},
}
CONSEQUENCIAS = {
    'apache2': {'stop': 'o site (seusite/site.empresa.test) e o download dos arquivos publicados ficam fora do ar.'},
    'vsftpd': {'stop': 'envios e downloads por FTP falham até o serviço voltar.'},
    'postfix': {'stop': 'novas mensagens não são aceitas; as que estão na fila esperam.'},
    'dovecot': {'stop': 'clientes IMAP/POP não acessam as caixas; mensagens continuam chegando pelo Postfix.'},
    'ssh': {'stop': 'conexões SSH novas são recusadas. O console NÃO depende de SSH para religá-lo: o executor local inicia o serviço de novo.'},
}
OPERACOES_SSH = ('identidade', 'estado', 'disco')
RE_CAIXA = re.compile(r'^[a-z][a-z0-9._-]{1,30}$')


class ErroValidacao(ValueError):
    pass


def validar_valor(servico, valor):
    p = PARAMETROS.get(servico)
    if p is None:
        raise ErroValidacao('Serviço sem configuração editável.')
    try:
        v = int(valor)
    except (TypeError, ValueError):
        raise ErroValidacao('O valor deve ser um número inteiro.')
    if not p['min'] <= v <= p['max']:
        raise ErroValidacao(f"{p['rotulo']}: entre {p['min']} e {p['max']} {p['unidade']}.")
    return v


def caixas_permitidas(usuario):
    """Caixas de teste atribuidas a cada usuario do console (CONSOLE_CAIXAS='admin=pedro,suporte;operador=suporte').
    O perfil Admin NAO ganha acesso automatico a todas as caixas."""
    mapa = {}
    for parte in os.environ.get('CONSOLE_CAIXAS', '').split(';'):
        if '=' in parte:
            u, cx = parte.split('=', 1)
            mapa[u.strip()] = [c.strip() for c in cx.split(',') if RE_CAIXA.match(c.strip())]
    return mapa.get(usuario, [])
