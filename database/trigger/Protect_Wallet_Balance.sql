USE ewallet;
-- Synced from All_Triggers.sql (the canonical file). Requires table currency_rules / currency_exchange_rates.
DROP TRIGGER IF EXISTS trg_wallets_before_update;
DELIMITER $$
CREATE TRIGGER trg_wallets_before_update
BEFORE UPDATE ON wallets
FOR EACH ROW
BEGIN
    IF NEW.balance < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Wallet balance cannot be negative';
    END IF;
    IF (NEW.balance <> OLD.balance OR NEW.remain_limit_week <> OLD.remain_limit_week)
       AND COALESCE(@allow_balance_update, 0) <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Wallet balance and weekly limit can only change through a successful transaction';
    END IF;
    IF NEW.user_id <> OLD.user_id OR NEW.currency <> OLD.currency
       OR NEW.limit_week <> OLD.limit_week OR NEW.created_at <> OLD.created_at THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Wallet ownership, currency, limit and creation time are immutable';
    END IF;
END$$
DELIMITER ;
