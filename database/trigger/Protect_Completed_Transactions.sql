USE ewallet;
-- Synced from All_Triggers.sql (the canonical file). Requires table currency_rules / currency_exchange_rates.
DROP TRIGGER IF EXISTS trg_transactions_before_update;
DELIMITER $$
CREATE TRIGGER trg_transactions_before_update
BEFORE UPDATE ON transactions
FOR EACH ROW
BEGIN
    IF OLD.status <> 'PENDING' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Completed transactions cannot be modified';
    END IF;
    IF NEW.status NOT IN ('SUCCESS', 'FAIL') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A PENDING transaction can only become SUCCESS or FAIL';
    END IF;
    IF NEW.type <> OLD.type OR NEW.amount <> OLD.amount
       OR NOT (NEW.sender_id <=> OLD.sender_id)
       OR NOT (NEW.receiver_id <=> OLD.receiver_id)
       OR NOT (NEW.received_amount <=> OLD.received_amount)
       OR NOT (NEW.exchange_rate <=> OLD.exchange_rate)
       OR NOT (NEW.conversion_fee <=> OLD.conversion_fee)
       OR NOT (NEW.source_currency <=> OLD.source_currency)
       OR NOT (NEW.target_currency <=> OLD.target_currency)
       OR NEW.created_at <> OLD.created_at THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only transaction status can be changed';
    END IF;
END$$
DELIMITER ;
