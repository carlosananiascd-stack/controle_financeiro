
-- =====================================================
-- MIGRACAO MULTIUSUARIO - MEU FINANCEIRO
-- Data: 26/11/2026
--
-- Registro das alteracoes estruturais realizadas
-- no banco meu_financeiro.
--
-- ATENCAO:
-- Este arquivo documenta uma migracao ja executada
-- no ambiente de desenvolvimento.
-- NAO executar novamente nesse banco.
-- =====================================================

USE meu_financeiro;


-- =====================================================
-- 1. TABELA DE USUARIOS
-- =====================================================

CREATE TABLE IF NOT EXISTS usuarios (

    id INT NOT NULL AUTO_INCREMENT,

    nome VARCHAR(100) NOT NULL,

    email VARCHAR(254) NOT NULL,

    senha_hash VARCHAR(255) NOT NULL,

    ativo TINYINT(1) NOT NULL DEFAULT 1,

    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_usuarios_email (email)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- =====================================================
-- 2. TABELAS FINANCEIRAS - VINCULO COM USUARIOS
-- =====================================================

ALTER TABLE receitas
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_receitas_usuario (usuario_id),
ADD CONSTRAINT fk_receitas_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE despesas
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_despesas_usuario (usuario_id),
ADD CONSTRAINT fk_despesas_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE cartoes
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_cartoes_usuario (usuario_id),
ADD CONSTRAINT fk_cartoes_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE orcamentos_categoria
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_orcamentos_usuario (usuario_id),
ADD CONSTRAINT fk_orcamentos_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE metas_financeiras
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_metas_usuario (usuario_id),
ADD CONSTRAINT fk_metas_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE compras_cartao
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_compras_cartao_usuario (usuario_id),
ADD CONSTRAINT fk_compras_cartao_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE faturas
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_faturas_usuario (usuario_id),
ADD CONSTRAINT fk_faturas_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE pagamentos_fatura
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_pagamentos_fatura_usuario (usuario_id),
ADD CONSTRAINT fk_pagamentos_fatura_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE parcelas_cartao
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_parcelas_cartao_usuario (usuario_id),
ADD CONSTRAINT fk_parcelas_cartao_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


ALTER TABLE aportes_metas
ADD COLUMN usuario_id INT NULL AFTER id,
ADD INDEX idx_aportes_metas_usuario (usuario_id),
ADD CONSTRAINT fk_aportes_metas_usuario
FOREIGN KEY (usuario_id)
REFERENCES usuarios(id)
ON UPDATE CASCADE
ON DELETE RESTRICT;


-- =====================================================
-- 3. AJUSTE DOS INDICES DE ORCAMENTOS
-- =====================================================

-- Indice de apoio para preservar a chave estrangeira
ALTER TABLE orcamentos_categoria
ADD INDEX idx_orcamento_categoria_fk (categoria_id);


-- Nova regra de unicidade por usuario, categoria e mes
ALTER TABLE orcamentos_categoria
ADD UNIQUE KEY uk_orcamento_usuario_categoria_mes (
    usuario_id,
    categoria_id,
    mes_referencia
);


-- Remocao da regra antiga, que nao separava usuarios
ALTER TABLE orcamentos_categoria
DROP INDEX uk_orcamento_categoria_mes;


-- =====================================================
-- FIM DO REGISTRO DA MIGRACAO
-- =====================================================
