"""Envio por SMTP (Postfix) e copia em Enviados por IMAP (Dovecot). Aceitacao SMTP e copia IMAP sao evidencias distintas.

Mantido da versao anterior, com validacao, mensagem identificavel e correcao da escolha da pasta Enviados.
A senha IMAP e usada so nesta requisicao: nao e gravada nem registrada.
"""
import imaplib
import re
import smtplib
import uuid
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid

RE_EMAIL = re.compile(r'^[A-Za-z0-9._-]{1,64}@[A-Za-z0-9.-]{1,120}$')


class ErroEmail(Exception):
    pass


def enviar(remetente, senha, destinatario, assunto, corpo, host='192.168.100.10'):
    for e in (remetente, destinatario):
        if not RE_EMAIL.match(e or ''):
            raise ErroEmail('Endereço de e-mail inválido.')
    assunto = (assunto or '').replace('\r', ' ').replace('\n', ' ')[:150]
    corpo = (corpo or '')[:5000]
    ident = uuid.uuid4().hex[:8]
    msg = MIMEText(corpo, _charset='utf-8')
    msg['Subject'] = f'{assunto} [console {ident}]'
    msg['From'], msg['To'] = remetente, destinatario
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain='console.local')
    res = {'identificador': ident, 'message_id': msg['Message-ID'], 'smtp_aceito': False, 'imap_enviados': False}
    try:
        with smtplib.SMTP(host, 25, timeout=10) as smtp:
            recusados = smtp.sendmail(remetente, [destinatario], msg.as_string())
            res['smtp_aceito'] = not recusados
    except (smtplib.SMTPException, OSError) as e:
        res['erro_smtp'] = f'{type(e).__name__}: {str(e)[:120]}'
    try:
        imap = imaplib.IMAP4(host, 143, timeout=10)
        try:
            usuario = remetente.split('@')[0]
            imap.login(usuario, senha or '')
            pasta = None
            for candidata in ('Sent', 'INBOX.Sent'):
                if imap.select(candidata)[0] == 'OK':
                    pasta = candidata
                    break
            if pasta is None:
                imap.create('Sent')
                pasta = 'Sent'
            res['imap_enviados'] = imap.append(pasta, '\\Seen', None, msg.as_bytes())[0] == 'OK'
            res['pasta_enviados'] = pasta
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except (imaplib.IMAP4.error, OSError) as e:
        res['erro_imap'] = f'{type(e).__name__}: {str(e)[:120]}'
    return res
