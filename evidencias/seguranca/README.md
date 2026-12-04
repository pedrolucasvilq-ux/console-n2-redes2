# Evidências — autorização e auditoria (04/12/2026, v3.4.4)

| Arquivo | Teste | Ação | Resultado |
|---|---|---|---|
| T-SEG-01-leitor-post-direto-403 | T-SEG | Leitor envia `POST /api/base/servico` (parar apache2) pelo console do navegador, com a própria sessão | 403 "Ação não autorizada para o seu perfil."; Apache continua ativo |
| T-AUD-01-trilha-apos-logout-login | T-AUD | admin sai (18:53:36) e entra (18:53:45) | a recusa do Leitor (18:52:17) continua na trilha, com o motivo |
| T-AUD-02-samba-solicitada-concluida-correlacao | T-AUD | filtro recurso = samba | pares *solicitada* → *concluída* com a mesma correlação. O intervalo de 32–37 s entre eles mostra o efeito do D-09 antes da v3.4.4 |
