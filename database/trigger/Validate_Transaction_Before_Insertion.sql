USE ewallet;
-- Synced from All_Triggers.sql (the canonical file). Requires table currency_rules / currency_exchange_rates.
DROP TRIGGER IF EXISTS trg_transactions_before_insert;
DELIMITER $$
CREATE TRIGGER trg_transactions_before_insert
BEFORE INSERT ON transactions
FOR EACH ROW
BEGIN
    DECLARE v_sender_status VARCHAR(10) DEFAULT NULL;
    DECLARE v_receiver_status VARCHAR(10) DEFAULT NULL;
    DECLARE v_sender_balance DECIMAL(15,2) DEFAULT NULL;
    DECLARE v_sender_currency VARCHAR(3) DEFAULT NULL;
    DECLARE v_receiver_currency VARCHAR(3) DEFAULT NULL;
    DECLARE v_remaining DECIMAL(15,2) DEFAULT NULL;
    DECLARE v_minimum DECIMAL(15,2) DEFAULT 0.00;
    DECLARE v_stored_rate DECIMAL(18,8) DEFAULT NULL;
    DECLARE v_rate_time DATETIME DEFAULT NULL;
    DECLARE CONTINUE HANDLER FOR NOT FOUND BEGIN END;

    IF NEW.amount IS NULL OR NEW.amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be greater than zero';
    END IF;
    IF NEW.status <> 'PENDING' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A new transaction must start as PENDING';
    END IF;

    IF NEW.type = 'DEPOSIT' AND (NEW.sender_id IS NOT NULL OR NEW.receiver_id IS NULL) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'DEPOSIT requires a receiver and no sender';
    ELSEIF NEW.type = 'WITHDRAW' AND (NEW.sender_id IS NULL OR NEW.receiver_id IS NOT NULL) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'WITHDRAW requires a sender and no receiver';
    ELSEIF NEW.type = 'TRANSFER' AND (NEW.sender_id IS NULL OR NEW.receiver_id IS NULL OR NEW.sender_id = NEW.receiver_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'TRANSFER requires two different wallets';
    END IF;

    IF NEW.sender_id IS NOT NULL THEN
        SELECT status, balance, currency, remain_limit_week
          INTO v_sender_status, v_sender_balance, v_sender_currency, v_remaining
          FROM wallets WHERE wallet_id = NEW.sender_id;
        IF v_sender_status IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender wallet does not exist';
        END IF;
        IF v_sender_status <> 'ACTIVE' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender wallet is locked';
        END IF;
        IF v_sender_balance < NEW.amount THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient balance';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM bank_accounts ba
            INNER JOIN banks b ON b.bank_id = ba.bank_id
            WHERE ba.wallet_id = NEW.sender_id AND ba.status = 'SUCCESS' AND b.is_valid = TRUE
        ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender wallet must be linked to an active partner bank';
        END IF;
    END IF;

    IF NEW.receiver_id IS NOT NULL THEN
        SELECT status, currency
          INTO v_receiver_status, v_receiver_currency
          FROM wallets WHERE wallet_id = NEW.receiver_id;
        IF v_receiver_status IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver wallet does not exist';
        END IF;
        IF v_receiver_status <> 'ACTIVE' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver wallet is locked';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM bank_accounts ba
            INNER JOIN banks b ON b.bank_id = ba.bank_id
            WHERE ba.wallet_id = NEW.receiver_id AND ba.status = 'SUCCESS' AND b.is_valid = TRUE
        ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver wallet must be linked to an active partner bank';
        END IF;
    END IF;

    -- DEPOSIT / WITHDRAW touch one wallet in its own currency: they can never carry FX data.
    -- (Otherwise received_amount would let a row credit a different sum than 'amount'.)
    IF NEW.type IN ('DEPOSIT', 'WITHDRAW')
       AND (NEW.exchange_rate <> 1 OR NEW.conversion_fee <> 0
            OR COALESCE(NEW.received_amount, NEW.amount) <> NEW.amount) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Deposit and withdrawal cannot carry FX conversion data or fees';
    END IF;

    -- Minimum deposit / withdrawal per wallet currency (table currency_rules).
    -- Withdrawing the whole remaining balance is always allowed so small amounts are never stuck.
    IF NEW.type = 'DEPOSIT' THEN
        SET v_minimum = COALESCE((SELECT min_deposit FROM currency_rules WHERE currency = v_receiver_currency), 0.00);
        IF NEW.amount < v_minimum THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Deposit amount is below the minimum for the wallet currency';
        END IF;
    ELSEIF NEW.type = 'WITHDRAW' THEN
        SET v_minimum = COALESCE((SELECT min_withdraw FROM currency_rules WHERE currency = v_sender_currency), 0.00);
        IF NEW.amount < v_minimum AND NEW.amount <> v_sender_balance THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Withdrawal amount is below the minimum for the wallet currency';
        END IF;
    END IF;

    IF NEW.type = 'TRANSFER' THEN
        SET v_minimum = COALESCE((SELECT min_transfer FROM currency_rules WHERE currency = v_sender_currency), 0.00);
        IF NEW.amount < v_minimum THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Transfer amount is below the minimum for the source currency';
        END IF;
        IF v_sender_currency <> v_receiver_currency THEN
            -- Different currencies with NO conversion data: refuse and tell the caller to convert to one currency first.
            IF NEW.exchange_rate = 1 AND NEW.conversion_fee = 0
               AND COALESCE(NEW.received_amount, NEW.amount) = NEW.amount THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'Wallets have different currencies: convert the money to the same currency (use the exchange quote) before transferring';
            END IF;
            -- Different currencies: the rate must be the stored provider rate (not older than 24h; fetched_at is UTC)
            -- and the amounts must follow it exactly: received = round(amount*rate,2) - 1% fee on the converted amount.
            SELECT rate, fetched_at INTO v_stored_rate, v_rate_time
              FROM currency_exchange_rates
             WHERE base_currency = v_sender_currency AND quote_currency = v_receiver_currency;
            IF v_stored_rate IS NULL OR v_rate_time < UTC_TIMESTAMP() - INTERVAL 24 HOUR THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A current exchange rate is unavailable';
            END IF;
            IF NEW.exchange_rate <> v_stored_rate OR NEW.received_amount IS NULL OR NEW.conversion_fee < 0
               OR NOT (NEW.source_currency <=> v_sender_currency) OR NOT (NEW.target_currency <=> v_receiver_currency)
               OR NEW.conversion_fee <> ROUND(ROUND(NEW.amount * NEW.exchange_rate, 2) * 0.01, 2)
               OR NEW.received_amount <> ROUND(NEW.amount * NEW.exchange_rate, 2) - NEW.conversion_fee THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cross-currency transfer requires valid FX quote metadata';
            END IF;
        ELSEIF NEW.exchange_rate <> 1 OR COALESCE(NEW.received_amount, NEW.amount) <> NEW.amount OR NEW.conversion_fee <> 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Same-currency transfer must not apply FX conversion or fee';
        END IF;
        IF NEW.amount > v_remaining THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Weekly transfer limit exceeded';
        END IF;
    END IF;
END$$
DELIMITER ;
