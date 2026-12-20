-- Currency-aware transfer procedure. Rates are refreshed by the REST API immediately before call.
USE ewallet;
DROP PROCEDURE IF EXISTS sp_ChuyenTien;
DROP PROCEDURE IF EXISTS sp_SaoKe;
DELIMITER $$
CREATE PROCEDURE sp_ChuyenTien(
    IN p_nguon BIGINT UNSIGNED,
    IN p_dich BIGINT UNSIGNED,
    IN p_soTien DECIMAL(15,2)
)
BEGIN
    DECLARE v_sender_balance DECIMAL(15,2);
    DECLARE v_sender_status VARCHAR(10);
    DECLARE v_receiver_status VARCHAR(10);
    DECLARE v_sender_currency VARCHAR(3);
    DECLARE v_receiver_currency VARCHAR(3);
    DECLARE v_remaining DECIMAL(15,2);
    DECLARE v_rate DECIMAL(18,8) DEFAULT 1.00000000;
    DECLARE v_gross DECIMAL(15,2);
    DECLARE v_fee DECIMAL(15,2) DEFAULT 0.00;
    DECLARE v_received DECIMAL(15,2);
    DECLARE v_tx_id BIGINT UNSIGNED;
    DECLARE v_minimum DECIMAL(15,2);
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    IF p_nguon IS NULL OR p_dich IS NULL OR p_nguon=p_dich THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='TRANSFER requires two different wallets';
    END IF;
    IF p_soTien IS NULL OR p_soTien<=0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Amount must be greater than zero';
    END IF;
    START TRANSACTION;
    IF p_nguon < p_dich THEN
        SELECT balance,status,currency,remain_limit_week INTO v_sender_balance,v_sender_status,v_sender_currency,v_remaining
          FROM wallets WHERE wallet_id=p_nguon FOR UPDATE;
        SELECT status,currency INTO v_receiver_status,v_receiver_currency FROM wallets WHERE wallet_id=p_dich FOR UPDATE;
    ELSE
        SELECT status,currency INTO v_receiver_status,v_receiver_currency FROM wallets WHERE wallet_id=p_dich FOR UPDATE;
        SELECT balance,status,currency,remain_limit_week INTO v_sender_balance,v_sender_status,v_sender_currency,v_remaining
          FROM wallets WHERE wallet_id=p_nguon FOR UPDATE;
    END IF;
    IF v_sender_status IS NULL OR v_receiver_status IS NULL THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Wallet does not exist'; END IF;
    IF v_sender_status<>'ACTIVE' OR v_receiver_status<>'ACTIVE' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Wallet is locked'; END IF;
    IF v_sender_balance<p_soTien THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Insufficient balance'; END IF;
    SET v_minimum=COALESCE((SELECT min_transfer FROM currency_rules WHERE currency=v_sender_currency),0.00);
    IF p_soTien<v_minimum THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Transfer amount is below the minimum for the source currency'; END IF;
    IF p_soTien>v_remaining THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Weekly transfer limit exceeded'; END IF;
    IF v_sender_currency=v_receiver_currency THEN
        SET v_rate=1.00000000; SET v_gross=p_soTien; SET v_fee=0.00; SET v_received=p_soTien;
    ELSE
        SET v_rate=NULL;
        SELECT rate INTO v_rate FROM currency_exchange_rates
         WHERE base_currency=v_sender_currency AND quote_currency=v_receiver_currency
         ORDER BY fetched_at DESC LIMIT 1 FOR SHARE;
        IF v_rate IS NULL OR v_rate<=0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A current exchange rate is unavailable'; END IF;
        SET v_gross=ROUND(p_soTien*v_rate,2);
        SET v_fee=ROUND(v_gross*0.01,2);
        SET v_received=v_gross-v_fee;
        IF v_received<=0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Converted amount is too small after fee'; END IF;
    END IF;
    INSERT INTO transactions(sender_id,receiver_id,type,amount,received_amount,exchange_rate,conversion_fee,source_currency,target_currency,status)
    VALUES(p_nguon,p_dich,'TRANSFER',p_soTien,v_received,v_rate,v_fee,v_sender_currency,v_receiver_currency,'PENDING');
    SET v_tx_id=LAST_INSERT_ID();
    UPDATE transactions SET status='SUCCESS' WHERE transaction_id=v_tx_id;
    COMMIT;
    SELECT v_tx_id AS transaction_id,'SUCCESS' AS status,p_soTien AS source_amount,v_received AS received_amount,
           v_rate AS exchange_rate,v_fee AS conversion_fee,v_sender_currency AS source_currency,v_receiver_currency AS target_currency;
END$$

CREATE PROCEDURE sp_SaoKe(
    IN p_taiKhoan_id BIGINT UNSIGNED,
    IN p_tuNgay DATE,
    IN p_denNgay DATE
)
BEGIN
    IF p_taiKhoan_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Wallet ID is required';
    END IF;
    IF p_tuNgay IS NOT NULL AND p_denNgay IS NOT NULL AND p_tuNgay > p_denNgay THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Start date must not be after end date';
    END IF;

    WITH wallet_movements AS (
        SELECT t.transaction_id, t.created_at, t.type, t.amount, t.received_amount,
               t.exchange_rate, t.conversion_fee, t.source_currency, t.target_currency, t.status,
               CASE
                 WHEN t.type='DEPOSIT' AND t.receiver_id=p_taiKhoan_id THEN t.amount
                 WHEN t.type='WITHDRAW' AND t.sender_id=p_taiKhoan_id THEN -t.amount
                 WHEN t.type='TRANSFER' AND t.receiver_id=p_taiKhoan_id THEN COALESCE(t.received_amount,t.amount)
                 WHEN t.type='TRANSFER' AND t.sender_id=p_taiKhoan_id THEN -t.amount
                 ELSE 0
               END AS change_amount
          FROM transactions t
         WHERE (t.sender_id=p_taiKhoan_id OR t.receiver_id=p_taiKhoan_id)
           AND t.status='SUCCESS'
    ),
    running_statement AS (
        SELECT transaction_id, created_at, type, amount, received_amount, exchange_rate,
               conversion_fee, source_currency, target_currency, status, change_amount,
               SUM(change_amount) OVER (ORDER BY created_at, transaction_id
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_balance
          FROM wallet_movements
    )
    SELECT transaction_id, created_at, type, amount, received_amount, exchange_rate,
           conversion_fee, source_currency, target_currency, change_amount, running_balance
      FROM running_statement
     WHERE (p_tuNgay IS NULL OR created_at >= p_tuNgay)
       AND (p_denNgay IS NULL OR created_at < DATE_ADD(p_denNgay, INTERVAL 1 DAY))
     ORDER BY created_at, transaction_id;
END$$
DELIMITER ;
