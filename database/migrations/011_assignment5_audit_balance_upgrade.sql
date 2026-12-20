-- Upgrade an existing database created before Assignment 5 balance-audit fields.
-- Run once against an existing ewallet database. Fresh installs already include these fields
-- in All_Migrations.sql and should NOT run this upgrade script.
USE ewallet;
ALTER TABLE audit_logs
    ADD COLUMN balance_before DECIMAL(15,2) NULL,
    ADD COLUMN balance_after DECIMAL(15,2) NULL;
ALTER TABLE audit_logs DROP CHECK chk_audit_logs_action;
ALTER TABLE audit_logs ADD CONSTRAINT chk_audit_logs_action CHECK (action IN (
    'REGISTER', 'LOGIN', 'LOGOUT', 'CHANGE_PASSWORD', 'UPDATE_PROFILE',
    'CREATE_WALLET', 'LOCK_WALLET', 'UNLOCK_WALLET',
    'DEPOSIT', 'WITHDRAW', 'TRANSFER', 'TRANSFER_RECEIVED',
    'LINK_BANK', 'UNLINK_BANK', 'BALANCE_CHANGE'
));
