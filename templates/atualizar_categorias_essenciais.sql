-- ============================================
-- ATUALIZAÇÃO DAS CATEGORIAS DE GASTOS ESSENCIAIS
-- Data: 19/11/2026
-- ============================================

START TRANSACTION;

-- Renomeia Água mãe para Água
UPDATE categorias
SET nome = 'Água'
WHERE id = 3
AND tipo = 'ESSENCIAL';

-- Renomeia Condomínio mãe para Condomínio
UPDATE categorias
SET nome = 'Condomínio'
WHERE id = 2
AND tipo = 'ESSENCIAL';

-- Unifica Gasolina carro na categoria Combustível
UPDATE categorias
SET nome = 'Combustível'
WHERE id = 5
AND tipo = 'ESSENCIAL';

-- Renomeia Hapvida para Plano de saúde
UPDATE categorias
SET nome = 'Plano de saúde'
WHERE id = 9
AND tipo = 'ESSENCIAL';

-- Renomeia Internet e telefone para Internet
UPDATE categorias
SET nome = 'Internet'
WHERE id = 6
AND tipo = 'ESSENCIAL';

-- Desativa Gasolina moto, preservando seu histórico
UPDATE categorias
SET ativa = FALSE
WHERE id = 8
AND tipo = 'ESSENCIAL';

-- Confirma as alterações
COMMIT;

-- ============================================
-- CONSULTA PARA CONFERIR AS CATEGORIAS
-- ============================================

SELECT id, nome, tipo, ativa
FROM categorias
WHERE tipo = 'ESSENCIAL'
ORDER BY ativa DESC, nome;