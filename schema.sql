CREATE TABLE IF NOT EXISTS devices (
    device_sn VARCHAR(64) PRIMARY KEY,
    datalog_sn VARCHAR(64) NOT NULL,
    device_type VARCHAR(32) NOT NULL,
    api_create_date TIMESTAMP,
    synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
