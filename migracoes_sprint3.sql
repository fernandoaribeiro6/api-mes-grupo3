-- ============================================================
-- MIGRAÇÕES SPRINT 3 - GRUPO 3 (MES, TELEMETRIA, OEE, ESTOQUE)
-- Compatível com Supabase / PostgreSQL
-- ============================================================

-- 1. Tabela de Telemetria Histórica (Ingestão 2 Hz / Grupo 1)
CREATE TABLE IF NOT EXISTS telemetry_logs (
    id BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    estacao TEXT,
    status TEXT,
    motor_ligado BOOLEAN DEFAULT FALSE,
    peca_atual TEXT,
    pos_estoque INTEGER,
    garra_fechada BOOLEAN DEFAULT FALSE,
    emergencia BOOLEAN DEFAULT FALSE,
    raw_payload JSONB
);

-- Índice obrigatório para consultas de histórico abaixo de 500 ms
CREATE INDEX IF NOT EXISTS idx_telemetry_timestamp
    ON telemetry_logs (timestamp DESC);

-- 2. Tabela de Rastreabilidade de Peças (Eventos do Cobot / Grupo 2)
CREATE TABLE IF NOT EXISTS pieces_traceability (
    id BIGSERIAL PRIMARY KEY,
    correlation_id TEXT NOT NULL UNIQUE,
    qr_code TEXT NOT NULL,
    estacao TEXT,
    resultado TEXT NOT NULL, -- 'INSPECTED_OK' ou 'INSPECTED_NOK'
    pontuacao_qualidade NUMERIC(5,2),
    entrada_em TIMESTAMPTZ DEFAULT NOW(),
    saida_em TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pieces_traceability_qr
    ON pieces_traceability (qr_code);

-- 3. Tabela de Métricas Agregadas de OEE
CREATE TABLE IF NOT EXISTS oee_metrics_hourly (
    id BIGSERIAL PRIMARY KEY,
    janela_inicio TIMESTAMPTZ NOT NULL,
    janela_fim TIMESTAMPTZ NOT NULL,
    disponibilidade NUMERIC(5,2) NOT NULL,
    desempenho NUMERIC(5,2) NOT NULL,
    qualidade NUMERIC(5,2) NOT NULL,
    oee NUMERIC(5,2) NOT NULL,
    pecas_produzidas INTEGER DEFAULT 0,
    pecas_ok INTEGER DEFAULT 0,
    pecas_totais INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_oee_metrics_created
    ON oee_metrics_hourly (created_at DESC);

-- 4. Tabela de Controle de Estoque de Insumos
CREATE TABLE IF NOT EXISTS inventory_stock (
    id BIGSERIAL PRIMARY KEY,
    item_code TEXT NOT NULL UNIQUE,
    descricao TEXT,
    quantity INTEGER NOT NULL DEFAULT 0,
    storage_id INTEGER DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Insere matéria-prima inicial para testes de baixa automática
INSERT INTO inventory_stock (item_code, descricao, quantity, storage_id)
VALUES ('RAW_MAT_A', 'Matéria-Prima Padrão A', 100, 1)
ON CONFLICT (item_code) DO NOTHING;