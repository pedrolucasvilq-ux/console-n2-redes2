-- Migracao 004: laboratorio virtual sob demanda (instancias, reservas e transicoes de estado).

CREATE TABLE lab_instancia (
    id            INTEGER PRIMARY KEY,
    nome          TEXT UNIQUE NOT NULL,          -- nome da VM e hostname (lab-<dono>-<id>)
    dono          TEXT NOT NULL,
    perfil        TEXT NOT NULL,
    cpus          INTEGER NOT NULL,
    memoria_mb    INTEGER NOT NULL,
    imagem        TEXT NOT NULL,                 -- id e versao da imagem-base usada
    operacao      TEXT UNIQUE NOT NULL,          -- identificador da operacao de criacao (idempotencia no agente)
    uuid          TEXT,                          -- UUID no VirtualBox (preenchido apos o clone)
    mac           TEXT,
    ip            TEXT,
    senha         BLOB,                          -- senha do desktop cifrada (Fernet); nunca em claro
    estado        TEXT NOT NULL CHECK (estado IN ('solicitada', 'em_criacao', 'iniciando', 'disponivel', 'desligada',
                                                  'falha', 'em_exclusao', 'excluida')),
    pronta_em_s   REAL,                          -- tempo ate o desktop responder (medido)
    erro          TEXT,
    criada        TEXT NOT NULL,
    atualizada    TEXT NOT NULL
);
CREATE INDEX ix_lab_dono ON lab_instancia(dono, estado);

CREATE TABLE lab_evento (
    id           INTEGER PRIMARY KEY,
    instancia_id INTEGER NOT NULL REFERENCES lab_instancia(id),
    instante     TEXT NOT NULL,
    de           TEXT,
    para         TEXT NOT NULL,
    detalhe      TEXT
);
CREATE INDEX ix_lab_evento ON lab_evento(instancia_id);
