import smtplib
import imaplib
from email.mime.text import MIMEText

def send_and_store_email(sender, password, recipient, subject, body):
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient

    smtp_sent = False
    try:
        with smtplib.SMTP("192.168.100.10", 25, timeout=5) as smtp:
            smtp.sendmail(sender, [recipient], msg.as_string())
        smtp_sent = True
    except Exception as e:
        print(f"Erro SMTP: {e}")
        smtp_sent = False

    stored_imap = False
    try:
        imap = imaplib.IMAP4("192.168.100.10", 143, timeout=5)
        
        try:
            imap.login(sender, password)
        except Exception:
            user_short = sender.split("@")[0]
            imap.login(user_short, password)

        status, _ = imap.select("Sent")
        if status != "OK":
            status, _ = imap.select("INBOX.Sent")
            if status != "OK":
                imap.create("Sent")
                imap.select("Sent")

        target_folder = "Sent" if status == "OK" else "INBOX.Sent"
        imap.append(target_folder, None, None, msg.as_bytes())
        stored_imap = True
        imap.logout()
    except Exception as e:
        print(f"Erro IMAP final: {e}")
        stored_imap = False

    return {
        "smtp_sent": smtp_sent,
        "imap_stored": stored_imap
    }
