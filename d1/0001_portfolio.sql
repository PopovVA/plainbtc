-- PlainBTC portfolio tracker (Cloudflare D1 "plainbtc-portfolio", bound to the Pages project as DB).
-- Accounts: e-mail + one-time code (no passwords). Only hashes of codes and session tokens are stored.
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,                 -- random 16-byte hex
  email TEXT NOT NULL UNIQUE,          -- lower-case
  lang TEXT NOT NULL DEFAULT 'en',
  created_at INTEGER NOT NULL,         -- unix seconds
  last_login_at INTEGER
);
CREATE TABLE IF NOT EXISTS login_codes (
  email TEXT PRIMARY KEY,
  code_hash TEXT NOT NULL,             -- sha256(code + email)
  expires_at INTEGER NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  sent_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,         -- sha256 of the cookie value
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS portfolios (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  sort INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS portfolios_user ON portfolios(user_id);
CREATE TABLE IF NOT EXISTS transactions (
  id TEXT PRIMARY KEY,
  portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  sym TEXT NOT NULL,                   -- BTC, ETH ... (Coinbase asset code)
  type TEXT NOT NULL CHECK (type IN ('buy','sell','transfer_in','transfer_out')),
  qty REAL NOT NULL CHECK (qty > 0),
  price REAL NOT NULL DEFAULT 0,       -- USD per coin
  fee REAL NOT NULL DEFAULT 0,         -- USD
  ts INTEGER NOT NULL,                 -- unix seconds
  note TEXT,
  source TEXT,                         -- manual / coinbase / coinmarketcap / csv
  ext_id TEXT,                         -- id from the imported file, to skip duplicates
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS tx_portfolio ON transactions(portfolio_id, ts);
CREATE INDEX IF NOT EXISTS tx_user ON transactions(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS tx_ext ON transactions(portfolio_id, source, ext_id) WHERE ext_id IS NOT NULL;
-- rate limits for sign-in codes (hashes only)
CREATE TABLE IF NOT EXISTS code_log (ip_hash TEXT NOT NULL, email_hash TEXT NOT NULL, ts INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS code_log_ts ON code_log(ts);
