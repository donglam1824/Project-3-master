-- Init script for TimescaleDB
-- Runs automatically when container first starts

-- Create phone_recommendation database (if not exists)
SELECT 'CREATE DATABASE phone_recommendation'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'phone_recommendation')\gexec

-- Create phone_timeseries database for time-series data
CREATE DATABASE phone_timeseries;

-- Connect to phone_timeseries and enable TimescaleDB
\c phone_timeseries

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Create a simple test table to verify
CREATE TABLE IF NOT EXISTS _init_test (
    id SERIAL PRIMARY KEY,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Success message
DO $$
BEGIN
    RAISE NOTICE 'TimescaleDB initialized successfully!';
    RAISE NOTICE 'Databases created: phone_recommendation, phone_timeseries';
END $$;
