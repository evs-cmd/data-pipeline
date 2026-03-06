-- Warehouse schema initialisation

CREATE TABLE IF NOT EXISTS company (
    company_id   SERIAL PRIMARY KEY,
    entity_name  VARCHAR(255) NOT NULL UNIQUE,
    created_at   TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sector (
    sector_id   SERIAL PRIMARY KEY,
    sector_name VARCHAR(255) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS country (
    country_id   SERIAL PRIMARY KEY,
    country_name VARCHAR(255) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS currency (
    currency_id   SERIAL PRIMARY KEY,
    currency_code VARCHAR(10) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS upload (
    upload_id         SERIAL PRIMARY KEY,
    source_filename   VARCHAR(255) NOT NULL,
    file_hash         VARCHAR(64),
    upload_timestamp  TIMESTAMP DEFAULT NOW(),
    processed_at      TIMESTAMP,
    status            VARCHAR(50) DEFAULT 'pending',
    records_extracted INTEGER DEFAULT 0,
    validation_errors INTEGER DEFAULT 0,
    file_size_bytes   BIGINT
);

CREATE TABLE IF NOT EXISTS company_snapshot (
    snapshot_id                    SERIAL PRIMARY KEY,
    company_id                    INTEGER NOT NULL REFERENCES company(company_id),
    upload_id                     INTEGER NOT NULL REFERENCES upload(upload_id),
    sector_id                     INTEGER REFERENCES sector(sector_id),
    country_id                    INTEGER REFERENCES country(country_id),
    currency_id                   INTEGER REFERENCES currency(currency_id),
    version_number                INTEGER NOT NULL,
    is_latest                     BOOLEAN DEFAULT TRUE,
    effective_from                TIMESTAMP NOT NULL,
    effective_to                  TIMESTAMP,
    rating_methodologies          TEXT[],
    industry_risks                JSONB,
    segmentation_criteria         VARCHAR(255),
    accounting_principles         VARCHAR(50),
    business_year_end             VARCHAR(20),
    business_risk_profile         VARCHAR(10),
    blended_industry_risk_profile VARCHAR(10),
    competitive_positioning       VARCHAR(10),
    market_share                  VARCHAR(10),
    diversification               VARCHAR(10),
    operating_profitability       VARCHAR(10),
    sector_specific_factor_1      VARCHAR(10),
    sector_specific_factor_2      VARCHAR(10),
    financial_risk_profile        VARCHAR(10),
    leverage                      VARCHAR(10),
    interest_cover                VARCHAR(10),
    cash_flow_cover               VARCHAR(10),
    liquidity_adjustment          VARCHAR(20),
    created_at                    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS credit_metrics (
    metric_id    SERIAL PRIMARY KEY,
    snapshot_id  INTEGER NOT NULL REFERENCES company_snapshot(snapshot_id),
    metric_name  VARCHAR(255) NOT NULL,
    year         INTEGER NOT NULL,
    is_estimated BOOLEAN DEFAULT FALSE,
    value        DECIMAL(20, 10),
    value_text   VARCHAR(50),
    created_at   TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pipeline_state (
    state_id      SERIAL PRIMARY KEY,
    run_id        VARCHAR(255) NOT NULL,
    filename      VARCHAR(255) NOT NULL,
    file_hash     VARCHAR(64),
    status        VARCHAR(50) NOT NULL,
    started_at    TIMESTAMP DEFAULT NOW(),
    completed_at  TIMESTAMP,
    error_message TEXT,
    metrics       JSONB
);

CREATE TABLE IF NOT EXISTS data_quality_report (
    report_id   SERIAL PRIMARY KEY,
    upload_id   INTEGER REFERENCES upload(upload_id),
    run_id      VARCHAR(255),
    check_name  VARCHAR(255) NOT NULL,
    severity    VARCHAR(20) NOT NULL,
    field_name  VARCHAR(255),
    message     TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_snapshot_company    ON company_snapshot(company_id);
CREATE INDEX IF NOT EXISTS idx_snapshot_upload     ON company_snapshot(upload_id);
CREATE INDEX IF NOT EXISTS idx_snapshot_latest     ON company_snapshot(company_id, is_latest) WHERE is_latest;
CREATE INDEX IF NOT EXISTS idx_snapshot_effective  ON company_snapshot(company_id, effective_from);
CREATE INDEX IF NOT EXISTS idx_metrics_snapshot    ON credit_metrics(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_metrics_name_year   ON credit_metrics(metric_name, year);
CREATE INDEX IF NOT EXISTS idx_pipeline_state_file ON pipeline_state(filename, file_hash);
CREATE INDEX IF NOT EXISTS idx_quality_upload      ON data_quality_report(upload_id);
