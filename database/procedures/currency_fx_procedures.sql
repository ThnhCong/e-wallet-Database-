USE ewallet;

-- Multi-currency FX and REST read procedures. The API account remains EXECUTE-only.
DROP PROCEDURE IF EXISTS sp_fx_rate_upsert;
DROP PROCEDURE IF EXISTS sp_fx_rate_get;
DROP PROCEDURE IF EXISTS sp_fx_rates_last_fetch;
DROP PROCEDURE IF EXISTS sp_wallet_get_currency_pair;
DROP PROCEDURE IF EXISTS sp_wallet_get_balance_owned;
DROP PROCEDURE IF EXISTS sp_wallet_statement_owned;
DELIMITER $$
CREATE PROCEDURE sp_fx_rate_upsert(IN p_base VARCHAR(3), IN p_quote VARCHAR(3), IN p_rate DECIMAL(18,8), IN p_provider VARCHAR(80), IN p_fetched_at DATETIME)
BEGIN
  INSERT INTO currency_exchange_rates(base_currency,quote_currency,rate,provider,fetched_at)
  VALUES(UPPER(p_base),UPPER(p_quote),p_rate,p_provider,p_fetched_at)
  ON DUPLICATE KEY UPDATE rate=VALUES(rate),provider=VALUES(provider),fetched_at=VALUES(fetched_at);
END$$
CREATE PROCEDURE sp_fx_rate_get(IN p_base VARCHAR(3), IN p_quote VARCHAR(3))
BEGIN
  SELECT rate,provider,fetched_at FROM currency_exchange_rates
   WHERE base_currency=UPPER(p_base) AND quote_currency=UPPER(p_quote) LIMIT 1;
END$$
CREATE PROCEDURE sp_fx_rates_last_fetch()
BEGIN
  SELECT MAX(fetched_at) AS last_fetched_at FROM currency_exchange_rates;
END$$
CREATE PROCEDURE sp_wallet_get_currency_pair(IN p_wallet_1 BIGINT UNSIGNED, IN p_wallet_2 BIGINT UNSIGNED)
BEGIN
  SELECT wallet_id,user_id,currency,status FROM wallets
   WHERE wallet_id IN (p_wallet_1,p_wallet_2) ORDER BY wallet_id;
END$$
CREATE PROCEDURE sp_wallet_get_balance_owned(IN p_wallet_id BIGINT UNSIGNED, IN p_user_id BIGINT UNSIGNED)
BEGIN
  SELECT wallet_id,balance,currency,status FROM wallets
   WHERE wallet_id=p_wallet_id AND user_id=p_user_id LIMIT 1;
END$$
CREATE PROCEDURE sp_wallet_statement_owned(IN p_wallet_id BIGINT UNSIGNED, IN p_user_id BIGINT UNSIGNED, IN p_from DATE, IN p_to DATE)
BEGIN
  IF NOT EXISTS (SELECT 1 FROM wallets WHERE wallet_id=p_wallet_id AND user_id=p_user_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Wallet not found';
  END IF;
  CALL sp_SaoKe(p_wallet_id,p_from,p_to);
END$$
DELIMITER ;

DROP PROCEDURE IF EXISTS sp_fx_rate_admin_list;
DROP PROCEDURE IF EXISTS sp_fx_rate_admin_set;
DELIMITER $$
CREATE PROCEDURE sp_fx_rate_admin_list()
BEGIN
  SELECT base_currency, quote_currency, rate, provider, fetched_at
  FROM currency_exchange_rates ORDER BY base_currency, quote_currency;
END$$
CREATE PROCEDURE sp_fx_rate_admin_set(IN p_base VARCHAR(3), IN p_quote VARCHAR(3), IN p_rate DECIMAL(18,8))
BEGIN
  IF UPPER(p_base) NOT IN ('USD','EUR','VND') OR UPPER(p_quote) NOT IN ('USD','EUR','VND')
     OR UPPER(p_base)=UPPER(p_quote) OR p_rate IS NULL OR p_rate<=0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Invalid currency pair or exchange rate';
  END IF;
  INSERT INTO currency_exchange_rates(base_currency,quote_currency,rate,provider,fetched_at)
  VALUES(UPPER(p_base),UPPER(p_quote),p_rate,'admin',UTC_TIMESTAMP())
  ON DUPLICATE KEY UPDATE rate=VALUES(rate),provider='admin',fetched_at=UTC_TIMESTAMP();
END$$
DELIMITER ;
