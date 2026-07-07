-- Sanctions (#8) + trusted-device login verification (#7)
-- Additive and idempotent — safe to re-run.

-- ─── Account ban flags on users ────────────────────────────
ALTER TABLE users ADD COLUMN IF NOT EXISTS banned boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS ban_reason text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS banned_at timestamptz;

-- ─── IP blacklist (blocks new account creation) ────────────
CREATE TABLE IF NOT EXISTS banned_ips (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ip_address varchar(45) NOT NULL UNIQUE,
  reason text,
  created_by_id text REFERENCES users(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS banned_ips_ip_idx ON banned_ips (ip_address);

-- ─── Trusted devices (Discord-style new-device email approval) ──
CREATE TABLE IF NOT EXISTS trusted_devices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  device_id text NOT NULL,        -- opaque id stored in a long-lived cookie
  approval_token text UNIQUE,     -- emailed token; nulled once approved
  approved boolean NOT NULL DEFAULT false,
  label varchar(200),             -- coarse user-agent summary
  ip_address varchar(45),
  created_at timestamptz NOT NULL DEFAULT now(),
  approved_at timestamptz,
  expires_at timestamptz NOT NULL,
  CONSTRAINT trusted_devices_user_device_uq UNIQUE (user_id, device_id)
);
CREATE INDEX IF NOT EXISTS trusted_devices_user_idx ON trusted_devices (user_id);
CREATE INDEX IF NOT EXISTS trusted_devices_token_idx ON trusted_devices (approval_token);
