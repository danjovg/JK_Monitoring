CREATE TABLE IF NOT EXISTS devices (
    device_sn VARCHAR(64) PRIMARY KEY,
    datalog_sn VARCHAR(64) NOT NULL,
    device_type VARCHAR(32) NOT NULL,
    client_name VARCHAR(120) DEFAULT '',
    house_name VARCHAR(120) DEFAULT '',
    location VARCHAR(150) DEFAULT '',
    notes TEXT DEFAULT '',
    api_create_date TIMESTAMP,
    synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
