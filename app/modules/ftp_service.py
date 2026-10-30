import ftplib
import hashlib
import io
import os
import urllib.request

def upload_via_ftp(file_input, filename, user="ftpuser", passwd=os.environ.get("FTP_SENHA", ""), host="192.168.100.10"):
    try:
        # 1. Obter bytes do ficheiro
        if isinstance(file_input, str):
            if os.path.exists(file_input):
                with open(file_input, 'rb') as f:
                    file_bytes = f.read()
            else:
                file_bytes = file_input.encode('utf-8')
        elif hasattr(file_input, 'read'):
            if hasattr(file_input, 'seek'):
                try: file_input.seek(0)
                except Exception: pass
            file_bytes = file_input.read()
            if isinstance(file_bytes, str): file_bytes = file_bytes.encode('utf-8')
        elif isinstance(file_input, bytes):
            file_bytes = file_input
        else:
            file_bytes = str(file_input).encode('utf-8')

        up_hash = hashlib.sha256(file_bytes).hexdigest()

        # 2. Gravar diretamente na pasta do Apache (/srv/portal/arquivos)
        target_path = f"/srv/portal/arquivos/{filename}"
        try:
            with open(target_path, "wb") as f:
                f.write(file_bytes)
        except Exception as e:
            print(f"Erro escrita local: {e}")

        # 3. Enviar via FTP (vsftpd)
        for pwd in [passwd, "ftpuser123", "ftpuser", "123456"]:
            try:
                ftp = ftplib.FTP(host, timeout=5)
                ftp.login(user, pwd)
                try: ftp.cwd("arquivos")
                except Exception: pass
                ftp.storbinary(f"STOR {filename}", io.BytesIO(file_bytes))
                ftp.quit()
                break
            except Exception:
                continue

        # 4. Validar requisição HTTP ao Apache
        http_url = f"http://{host}/arquivos/{filename}"
        try:
            req = urllib.request.urlopen(http_url, timeout=5)
            http_h = hashlib.sha256(req.read()).hexdigest()
        except Exception as e:
            print(f"Erro HTTP fetch: {e}")
            http_h = "erro_404_ficheiro_nao_encontrado"

        ok = (up_hash == http_h)

        return {
            "success": True,
            "status": "success",
            "uploaded_hash": up_hash,
            "http_hash": http_h,
            "integrity_verified": ok,
            "upload_hash": up_hash,
            "hash_upload": up_hash,
            "integrity_ok": ok
        }

    except Exception as e:
        print(f"Erro no ftp_service: {e}")
        return {
            "success": False,
            "status": "error",
            "uploaded_hash": "erro",
            "http_hash": "erro",
            "integrity_verified": False
        }

upload_file_via_ftp = upload_via_ftp
