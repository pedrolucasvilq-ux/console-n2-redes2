# Console Integrado N2 (IFCE Acopiara, Redes de Computadores II)

Console web para operar os serviços do servidor Debian do laboratório: Apache, FTP (vsftpd), e-mail
(Postfix/Dovecot), SSH, **DNS interno (BIND 9)** e o **serviço exclusivo: arquivos em rede com Samba (opção 9)**.
Os módulos de DHCP e laboratório virtual estão em desenvolvimento.

Responsável: Pedro Lucas. Versão: 3.1.0. Situação: em desenvolvimento (ver "Limitações").

## Arquitetura resumida

```
Navegador ──HTTPS:8443──> console-web (Gunicorn/Flask, conta `console`, sem sudo)
                               │  SQLite /var/lib/console-n2/console.db
                               │  (usuários, sessões, tarefas, auditoria, coletas, versões)
                               ▼
                         console-worker (conta `consolexec`)
                               │  sudo -n restrito a /usr/local/sbin/console-samba e console-sistema
                               ▼
                   Samba (smbd/nmbd), cotas em /srv/arquivos, systemd, journal
```

- O web só grava pedidos (tarefas). O worker executa, confirma e só então o banco reflete a mudança.
- As tarefas têm estes estados: solicitada, em execução, concluída, falha ou desconhecido. O estado "desconhecido" exige reconciliação antes de liberar o serviço.
- A auditoria aceita apenas inserção: gatilhos no banco impedem alterar ou apagar eventos pelo painel.

## Instalação (Debian, a partir de um clone limpo)

```bash
sudo bash deploy/setup.sh
```

O script é idempotente. Ele instala dependências, contas técnicas, segredos fora do Git, o certificado TLS,
o sudoers, o disco de arquivos com cotas, as migrações do banco e as unidades systemd. No final, roda o
teste de saúde (`/saude`).

Depois de instalado, o console fica em `https://192.168.100.10:8443` (rede interna) ou em
`https://192.168.56.10:8443` (rede host-only, a partir do Windows).

## Testes

```bash
python3 -m pytest -q tests
```

## Limitações conhecidas

- DHCP e laboratório virtual: ainda não implementados nesta versão.
- O certificado é autoassinado e o navegador exibe um aviso.
- Ao remover um usuário Samba, os arquivos dele continuam no disco (retenção) e ficam sem dono nomeado.
