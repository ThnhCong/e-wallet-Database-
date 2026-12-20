USE ewallet;
-- Synced from All_Triggers.sql (the canonical file). Requires table currency_rules.
-- ============================================================
-- CURRENCY RULES: the supported currencies are fixed (VND, USD, EUR).
-- Nobody can add a currency (CHECK + PK), delete one, or rename one.
-- ============================================================
DROP TRIGGER IF EXISTS trg_currency_rules_before_insert;
DROP TRIGGER IF EXISTS trg_currency_rules_before_update;
DROP TRIGGER IF EXISTS trg_currency_rules_before_delete;
DELIMITER $$
CREATE TRIGGER trg_currency_rules_before_insert
BEFORE INSERT ON currency_rules
FOR EACH ROW
BEGIN
    IF NEW.currency NOT IN ('VND','USD','EUR') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unsupported currency: new currencies cannot be added';
    END IF;
END$$
CREATE TRIGGER trg_currency_rules_before_update
BEFORE UPDATE ON currency_rules
FOR EACH ROW
BEGIN
    IF NEW.currency <> OLD.currency THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unsupported currency: a currency code cannot be changed';
    END IF;
END$$
CREATE TRIGGER trg_currency_rules_before_delete
BEFORE DELETE ON currency_rules
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Unsupported currency: currencies cannot be removed';
END$$
DELIMITER ;
