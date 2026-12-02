-- Migracao 002: modulo DNS (BIND 9). Estado efetivo dos registros e versoes das zonas geradas pelo console.

CREATE TABLE dns_registro (
    chave       TEXT PRIMARY KEY,           -- identificador estavel (hash de nome/tipo/valor/prioridade)
    nome        TEXT NOT NULL,              -- relativo a zona ('@' = a propria zona)
    tipo        TEXT NOT NULL CHECK (tipo IN ('A', 'CNAME', 'MX', 'TXT')),
    valor       TEXT NOT NULL,
    prioridade  INTEGER,
    ttl         INTEGER NOT NULL DEFAULT 300,
    ptr         INTEGER NOT NULL DEFAULT 0  -- gera PTR na zona reversa (somente tipo A)
);

CREATE TABLE dns_versao (
    id         INTEGER PRIMARY KEY,
    numero     INTEGER UNIQUE NOT NULL,
    serial     INTEGER NOT NULL,            -- serial SOA usado nas duas zonas; sempre crescente, inclusive em restauracoes
    estado     TEXT NOT NULL,
    direta     TEXT NOT NULL,
    reversa    TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    situacao   TEXT NOT NULL CHECK (situacao IN ('pendente', 'aplicada', 'recusada', 'falha')),
    atual      INTEGER NOT NULL DEFAULT 0,
    motivo     TEXT,
    origem     TEXT NOT NULL,
    usuario    TEXT NOT NULL,
    tarefa_id  INTEGER REFERENCES tarefa(id),
    criada     TEXT NOT NULL
);
