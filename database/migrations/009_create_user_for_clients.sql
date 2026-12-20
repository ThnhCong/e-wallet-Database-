-- Run as a MySQL administrator AFTER All_Procedures.sql.
-- The API account can execute approved routines only; it has no direct table access.
-- Create host-specific accounts because MySQL may prefer an exact host match over '%'.
CREATE USER IF NOT EXISTS 'ewallet_app'@'127.0.0.1' IDENTIFIED BY '514160';
ALTER USER 'ewallet_app'@'127.0.0.1' IDENTIFIED BY '514160';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'ewallet_app'@'127.0.0.1';
GRANT EXECUTE ON ewallet.* TO 'ewallet_app'@'127.0.0.1';

CREATE USER IF NOT EXISTS 'ewallet_app'@'localhost' IDENTIFIED BY '514160';
ALTER USER 'ewallet_app'@'localhost' IDENTIFIED BY '514160';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'ewallet_app'@'localhost';
GRANT EXECUTE ON ewallet.* TO 'ewallet_app'@'localhost';

CREATE USER IF NOT EXISTS 'ewallet_app'@'%' IDENTIFIED BY '514160';
ALTER USER 'ewallet_app'@'%' IDENTIFIED BY '514160';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'ewallet_app'@'%';
GRANT EXECUTE ON ewallet.* TO 'ewallet_app'@'%';

SHOW GRANTS FOR 'ewallet_app'@'127.0.0.1';
