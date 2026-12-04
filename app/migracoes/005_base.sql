-- Migracao 005: configuracoes basicas versionadas dos servicos da base (vsftpd, Postfix, Dovecot, OpenSSH).

CREATE TABLE base_config_versao (
    id         INTEGER PRIMARY KEY,
    servico    TEXT NOT NULL CHECK (servico IN ('vsftpd', 'postfix', 'dovecot', 'ssh')),
    parametro  TEXT NOT NULL,
    valor      INTEGER NOT NULL,
    anterior   INTEGER,                    -- valor em vigor antes desta versao
    situacao   TEXT NOT NULL CHECK (situacao IN ('pendente', 'aplicada', 'recusada', 'falha')),
    atual      INTEGER NOT NULL DEFAULT 0,
    motivo     TEXT,
    origem     TEXT NOT NULL,
    usuario    TEXT NOT NULL,
    tarefa_id  INTEGER REFERENCES tarefa(id),
    criada     TEXT NOT NULL
);
CREATE INDEX ix_base_config ON base_config_versao(servico, id);
