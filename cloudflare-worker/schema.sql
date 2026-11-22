CREATE TABLE IF NOT EXISTS users (
  telegram_id INTEGER PRIMARY KEY,
  language TEXT NOT NULL DEFAULT 'ru',
  reminder_minutes INTEGER NOT NULL DEFAULT 30,
  sunrise_enabled INTEGER NOT NULL DEFAULT 1,
  sunset_enabled INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS locations (
  telegram_id INTEGER PRIMARY KEY REFERENCES users(telegram_id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  latitude REAL NOT NULL,
  longitude REAL NOT NULL,
  timezone TEXT NOT NULL,
  country_code TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS city_searches (
  telegram_id INTEGER NOT NULL,
  city_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  country_code TEXT NOT NULL DEFAULT '',
  latitude REAL NOT NULL,
  longitude REAL NOT NULL,
  timezone TEXT NOT NULL,
  PRIMARY KEY (telegram_id, city_id)
);
CREATE TABLE IF NOT EXISTS daily_sun (
  telegram_id INTEGER NOT NULL,
  local_date TEXT NOT NULL,
  sunrise TEXT NOT NULL,
  sunset TEXT NOT NULL,
  PRIMARY KEY (telegram_id, local_date)
);
CREATE TABLE IF NOT EXISTS sent_reminders (
  reminder_key TEXT PRIMARY KEY,
  sent_at TEXT NOT NULL
);
