CREATE TABLE IF NOT EXISTS tokens_recuperacao_senha (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    usuario_id BIGINT UNSIGNED NOT NULL,
    token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    expira_em DATETIME NOT NULL,
    usado_em DATETIME NULL,
    criado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_tokens_recuperacao_hash (token_hash),
    KEY idx_tokens_recuperacao_usuario (usuario_id),
    KEY idx_tokens_recuperacao_expiracao (expira_em)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
