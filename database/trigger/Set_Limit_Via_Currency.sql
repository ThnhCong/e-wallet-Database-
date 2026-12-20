USE ewallet;
-- Synced from All_Triggers.sql (the canonical file). Requires table currency_rules / currency_exchange_rates.
DROP TRIGGER IF EXISTS trg_wallets_before_insert;
DELIMITER $$
CREATE TRIGGER trg_wallets_before_insert
BEFORE INSERT ON wallets
FOR EACH ROW
BEGIN
    DECLARE v_limit DECIMAL(15,2) DEFAULT NULL;
    DECLARE CONTINUE HANDLER FOR NOT FOUND BEGIN END;

    SET NEW.currency = UPPER(TRIM(NEW.currency));
    -- weekly limit is decided by the currency (table currency_rules), whatever the caller supplied
    SELECT weekly_transfer_limit INTO v_limit FROM currency_rules WHERE currency = NEW.currency;
    IF v_limit IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unsupported currency: only VND, USD and EUR are supported';
    END IF;
    SET NEW.limit_week = v_limit;
    SET NEW.balance = 0.00;
    SET NEW.remain_limit_week = NEW.limit_week;
    SET NEW.status = 'ACTIVE';
END$$
DELIMITER ;
