-- Automatic import for the portfolio tracker: a Coinbase read-only API key or a public wallet address,
-- synced into one portfolio. The Coinbase key is stored AES-GCM encrypted with the Pages secret
-- PORTFOLIO_SECRET (never in plain text, never sent back to the browser).
CREATE TABLE IF NOT EXISTS connections (
  id TEXT PRIMARY KEY,                 -- random 12-byte hex; prefix of ext_id of the transactions it imports
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('coinbase','wallet')),
  chain TEXT,                          -- wallet: btc, ltc, eth, base, arbitrum, optimism, polygon
  address TEXT,                        -- wallet address (public)
  label TEXT NOT NULL,
  secret TEXT,                         -- coinbase: encrypted {name, pem}
  state TEXT,                          -- JSON sync cursor
  status TEXT NOT NULL DEFAULT 'new',  -- new / ok / auth_failed / error
  last_sync_at INTEGER,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS connections_user ON connections(user_id);
