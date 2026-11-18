CREATE TABLE IF NOT EXISTS orcamentos_categoria (
    id INT NOT NULL AUTO_INCREMENT,
    categoria_id INT NOT NULL,
    mes_referencia DATE NOT NULL,
    valor_orcado DECIMAL(10,2) NOT NULL,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uk_orcamento_categoria_mes (
        categoria_id,
        mes_referencia
    ),

    KEY idx_orcamento_mes (mes_referencia),

    CONSTRAINT fk_orcamento_categoria
        FOREIGN KEY (categoria_id)
        REFERENCES categorias(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT

) ENGINE=InnoDB;