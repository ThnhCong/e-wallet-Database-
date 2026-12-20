USE ewallet;
-- Synced from All_Triggers.sql. The event lifts the wallet guard flag, otherwise the reset is rejected.
SET GLOBAL event_scheduler = ON;
DROP EVENT IF EXISTS ev_reset_weekly_limit;
DELIMITER $$
CREATE EVENT ev_reset_weekly_limit
ON SCHEDULE EVERY 1 WEEK
STARTS TIMESTAMP(CURRENT_DATE + INTERVAL (7 - WEEKDAY(CURRENT_DATE)) DAY)
ON COMPLETION PRESERVE
ENABLE
DO
BEGIN
    -- trg_wallets_before_update blocks any change of remain_limit_week unless this flag is on.
    -- Without it the weekly reset would be rejected and limits would never renew.
    SET @allow_balance_update = 1;
    UPDATE wallets
       SET remain_limit_week = limit_week
     WHERE remain_limit_week <> limit_week;
    SET @allow_balance_update = 0;
END$$
DELIMITER ;
