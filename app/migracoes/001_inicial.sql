-- Migracao 001: esquema inicial do console-n2 v3.
-- Dados da aplicacao (usuarios, sessoes, tarefas, auditoria, coletas) e estado desejado do Samba.
-- A configuracao efetiva do servidor fica em /etc/samba; aqui ficam as versoes geradas pelo console.

CREATE TABLE usuario (
    id          INTEGER PRIMARY KEY,
    username    TEXT UNIQUE NOT NULL,
    senha_hash  TEXT NOT NULL,
    papel       TEXT NOT NULL CHECK (papel IN ('Admin', 'Operador', 'Leitor')),
    escopo      TEXT NOT NULL DEFAULT 'debian',      -- servidores em que o usuario pode operar (separados por virgula)
    ativo       INTEGER NOT NULL DEFAULT 1,
    criado_em   TEXT NOT NULL
);

CREATE TABLE sessao (
    id          TEXT PRIMARY KEY,                     -- identificador aleatorio guardado no cookie assinado
    usuario_id  INTEGER NOT NULL REFERENCES usuario(id),
    criada      REAL NOT NULL,
    ultimo      REAL NOT NULL,
    ip          TEXT,
    revogada    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_sessao_usuario ON sessao(usuario_id);

CREATE TABLE login_tentativa (
    id        INTEGER PRIMARY KEY,
    username  TEXT,
    ip        TEXT,
    instante  REAL NOT NULL,
    sucesso   INTEGER NOT NULL
);
CREATE INDEX ix_login_usuario ON login_tentativa(username, instante);
CREATE INDEX ix_login_ip ON login_tentativa(ip, instante);

CREATE TABLE tarefa (
    id          INTEGER PRIMARY KEY,
    chave       TEXT UNIQUE NOT NULL,                 -- gerada pelo navegador; repetir a solicitacao devolve a mesma tarefa
    tipo        TEXT NOT NULL,
    recurso     TEXT NOT NULL,
    servidor    TEXT NOT NULL,
    parametros  TEXT NOT NULL DEFAULT '{}',          -- nunca contem senhas
    segredo     BLOB,                                 -- senha cifrada (Fernet), apagada ao terminar
    situacao    TEXT NOT NULL CHECK (situacao IN ('solicitada', 'em_execucao', 'concluida', 'falha', 'desconhecido')),
    resultado   TEXT,
    erro        TEXT,
    usuario     TEXT NOT NULL,
    papel       TEXT NOT NULL,
    correlacao  TEXT NOT NULL,
    criada      TEXT NOT NULL,
    iniciada    TEXT,
    terminada   TEXT,
    duracao_ms  INTEGER
);
-- No maximo uma tarefa aberta por recurso: impede operacoes concorrentes no mesmo servico (garantido pelo banco).
CREATE UNIQUE INDEX ux_tarefa_aberta ON tarefa(recurso) WHERE situacao IN ('solicitada', 'em_execucao', 'desconhecido');

CREATE TABLE auditoria (
    id          INTEGER PRIMARY KEY,
    instante    TEXT NOT NULL,
    usuario     TEXT,
    papel       TEXT,
    recurso     TEXT NOT NULL,
    acao        TEXT NOT NULL,
    resultado   TEXT NOT NULL,
    correlacao  TEXT,
    ip          TEXT,
    detalhes    TEXT
);
CREATE INDEX ix_auditoria_instante ON auditoria(instante);
-- Somente insercao: o painel nao consegue alterar nem apagar eventos.
-- Isso NAO impede um administrador do banco/sistema de remover os gatilhos (ver docs).
CREATE TRIGGER auditoria_sem_update BEFORE UPDATE ON auditoria
BEGIN SELECT RAISE(ABORT, 'auditoria e somente insercao'); END;
CREATE TRIGGER auditoria_sem_delete BEFORE DELETE ON auditoria
BEGIN SELECT RAISE(ABORT, 'auditoria e somente insercao'); END;

CREATE TABLE coleta (
    recurso      TEXT PRIMARY KEY,
    dados        TEXT NOT NULL,
    coletado_em  REAL NOT NULL,
    fonte        TEXT NOT NULL,
    erro         TEXT
);

CREATE TABLE samba_grupo (
    nome       TEXT PRIMARY KEY,
    criado_em  TEXT NOT NULL
);

CREATE TABLE samba_usuario (
    nome          TEXT PRIMARY KEY,
    grupos        TEXT NOT NULL DEFAULT '[]',
    cota_soft_mb  INTEGER NOT NULL,
    cota_hard_mb  INTEGER NOT NULL,
    habilitado    INTEGER NOT NULL DEFAULT 1,
    criado_em     TEXT NOT NULL
);

CREATE TABLE samba_compartilhamento (
    nome          TEXT PRIMARY KEY,
    comentario    TEXT NOT NULL DEFAULT '',
    leitura       TEXT NOT NULL DEFAULT '[]',
    escrita       TEXT NOT NULL DEFAULT '[]',
    navegavel     INTEGER NOT NULL DEFAULT 1,
    criptografia  TEXT NOT NULL DEFAULT 'desired'
);

CREATE TABLE samba_versao (
    id         INTEGER PRIMARY KEY,
    numero     INTEGER UNIQUE NOT NULL,
    estado     TEXT NOT NULL,
    conteudo   TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    situacao   TEXT NOT NULL CHECK (situacao IN ('pendente', 'aplicada', 'recusada', 'falha')),
    atual      INTEGER NOT NULL DEFAULT 0,
    motivo     TEXT,
    origem     TEXT NOT NULL,
    usuario    TEXT NOT NULL,
    tarefa_id  INTEGER REFERENCES tarefa(id),
    criada     TEXT NOT NULL
);
