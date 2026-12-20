USE ewallet;
-- Synced from All_Triggers.sql (the canonical file). Requires table currency_rules / currency_exchange_rates.
DROP TRIGGER IF EXISTS trg_transactions_after_update;
DELIMITER $$
CREATE TRIGGER trg_transactions_after_update
AFTER UPDATE ON transactions
FOR EACH ROW
BEGIN
    DECLARE v_lock_id BIGINT UNSIGNED DEFAULT NULL;
    DECLARE v_sender_status VARCHAR(10) DEFAULT NULL;
    DECLARE v_sender_balance DECIMAL(15,2) DEFAULT NULL;
    DECLARE v_sender_remaining DECIMAL(15,2) DEFAULT NULL;
    DECLARE v_receiver_status VARCHAR(10) DEFAULT NULL;
    DECLARE v_bank_id BIGINT UNSIGNED DEFAULT NULL;
    DECLARE v_target_amount DECIMAL(15,2) DEFAULT 0.00;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_bank_id = NULL;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        SET @allow_balance_update = 0;
        RESIGNAL;
    END;

    IF OLD.status = 'PENDING' AND NEW.status = 'SUCCESS' THEN
        -- Lock all participating wallets in ascending ID order.
        SET v_lock_id = LEAST(COALESCE(NEW.sender_id, NEW.receiver_id), COALESCE(NEW.receiver_id, NEW.sender_id));
        SELECT wallet_id INTO v_lock_id FROM wallets WHERE wallet_id = v_lock_id FOR UPDATE;
        SET v_lock_id = GREATEST(COALESCE(NEW.sender_id, NEW.receiver_id), COALESCE(NEW.receiver_id, NEW.sender_id));
        SELECT wallet_id INTO v_lock_id FROM wallets WHERE wallet_id = v_lock_id FOR UPDATE;

        IF NEW.sender_id IS NOT NULL THEN
            SELECT status, balance, remain_limit_week
              INTO v_sender_status, v_sender_balance, v_sender_remaining
              FROM wallets WHERE wallet_id = NEW.sender_id FOR UPDATE;
            IF v_sender_status <> 'ACTIVE' THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender wallet is locked';
            END IF;
            IF v_sender_balance < NEW.amount THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient balance';
            END IF;
            IF NEW.type = 'TRANSFER' AND v_sender_remaining < NEW.amount THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Weekly transfer limit exceeded';
            END IF;
            -- Lock and re-check a cooperating bank at settlement time.
            SET v_bank_id = NULL;
            SELECT b.bank_id INTO v_bank_id
              FROM bank_accounts ba INNER JOIN banks b ON b.bank_id = ba.bank_id
             WHERE ba.wallet_id = NEW.sender_id AND ba.status = 'SUCCESS' AND b.is_valid = TRUE
             ORDER BY ba.bank_account_id LIMIT 1 FOR UPDATE;
            IF v_bank_id IS NULL THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender wallet has no active partner bank link';
            END IF;
        END IF;

        IF NEW.receiver_id IS NOT NULL THEN
            SELECT status INTO v_receiver_status FROM wallets WHERE wallet_id = NEW.receiver_id FOR UPDATE;
            IF v_receiver_status <> 'ACTIVE' THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver wallet is locked';
            END IF;
            SET v_bank_id = NULL;
            SELECT b.bank_id INTO v_bank_id
              FROM bank_accounts ba INNER JOIN banks b ON b.bank_id = ba.bank_id
             WHERE ba.wallet_id = NEW.receiver_id AND ba.status = 'SUCCESS' AND b.is_valid = TRUE
             ORDER BY ba.bank_account_id LIMIT 1 FOR UPDATE;
            IF v_bank_id IS NULL THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver wallet has no active partner bank link';
            END IF;
        END IF;

        SET @allow_balance_update = 1;
        IF NEW.sender_id IS NOT NULL THEN
            UPDATE wallets
               SET balance = balance - NEW.amount,
                   remain_limit_week = IF(NEW.type = 'TRANSFER', remain_limit_week - NEW.amount, remain_limit_week)
             WHERE wallet_id = NEW.sender_id;
        END IF;
        IF NEW.receiver_id IS NOT NULL THEN
            SET v_target_amount = COALESCE(NEW.received_amount, NEW.amount);
            UPDATE wallets SET balance = balance + v_target_amount WHERE wallet_id = NEW.receiver_id;
        END IF;
        SET @allow_balance_update = 0;
    END IF;
END$$
DELIMITER ;
