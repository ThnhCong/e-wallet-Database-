-- Adds per-currency limits / minimum amounts to an EXISTING ewallet database (MySQL 8.0+).
-- Run once AFTER 012_multi_currency_fx_upgrade.sql, then re-run All_Triggers.sql and All_Procedures.sql.
-- Fresh installs already get this table from All_Migrations.sql and must NOT run this file.
USE ewallet;
CREATE TABLE IF NOT EXISTS currency_rules (
    currency VARCHAR(3) NOT NULL,
    weekly_transfer_limit DECIMAL(15,2) NOT NULL,
    min_deposit DECIMAL(15,2) NOT NULL,
    min_withdraw DECIMAL(15,2) NOT NULL,
    min_transfer DECIMAL(15,2) NOT NULL,
    PRIMARY KEY (currency),
    CONSTRAINT chk_currency_rules_code CHECK (currency IN ('VND','USD','EUR')),
    CONSTRAINT chk_currency_rules_amounts CHECK (
        weekly_transfer_limit > 0 AND min_deposit > 0 AND min_withdraw > 0 AND min_transfer > 0
        AND min_transfer <= weekly_transfer_limit)
) ENGINE=InnoDB DEFAULT CHARACTER SET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT IGNORE INTO currency_rules(currency, weekly_transfer_limit, min_deposit, min_withdraw, min_transfer) VALUES
    ('VND', 10000000.00, 50000.00, 50000.00, 50000.00),
    ('USD',      500.00,     5.00,     5.00,     5.00),
    ('EUR',      500.00,     5.00,     5.00,     5.00);

