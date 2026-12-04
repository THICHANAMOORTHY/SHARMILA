-- ==============================================================================
-- BatteryChain AI — Development Reference Seed Data (PostgreSQL / Supabase)
-- Note: Do NOT use these example rows as production credentials.
-- Backend startup provides an automated dev-only seeding helper when DEV_AUTH_MODE=true.
-- ==============================================================================

-- Example battery specification reference for the protected 7.4V 2200mAh 2S Li-ion prototype
-- Limits marked as project prototype configuration (not OEM datasheet):
--   Nominal Voltage: 7.4V (2S)
--   Max Charge Voltage: 8.4V (4.2V/cell)
--   Min Operating Voltage: 6.0V (3.0V/cell cutoff)
--   Rated Capacity: 2.2 Ah
--   Operating Temp: 0 C to 45 C (charging), -10 C to 55 C (discharging)
SELECT NOW() AS seed_script_loaded_utc;
