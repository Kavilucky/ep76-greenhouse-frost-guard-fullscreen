CREATE TABLE IF NOT EXISTS sensors (
  id   text PRIMARY KEY,
  crop text NOT NULL DEFAULT 'tomato'
);
CREATE TABLE IF NOT EXISTS readings (
  sensor_id text NOT NULL REFERENCES sensors(id),
  ts        timestamptz NOT NULL DEFAULT now(),
  temp      numeric(5,2) NOT NULL,
  humidity  numeric(5,2) NOT NULL
);
CREATE INDEX IF NOT EXISTS readings_sensor_ts ON readings (sensor_id, ts);
CREATE TABLE IF NOT EXISTS alerts (
  id           bigserial PRIMARY KEY,
  sensor_id    text NOT NULL,
  ts           timestamptz NOT NULL DEFAULT now(),
  status       text NOT NULL,
  message      text NOT NULL,
  confirmed_by text,
  action       text
);
-- Замените на свои датчики и культуры (tomato, cucumber, seedling).
INSERT INTO sensors (id, crop) VALUES ('gh1', 'tomato'), ('gh2', 'cucumber'), ('gh3', 'seedling')
ON CONFLICT (id) DO NOTHING;
