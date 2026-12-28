CREATE TABLE IF NOT EXISTS buildings (
 building_id TEXT PRIMARY KEY, name TEXT NOT NULL, floor_area_m2 INTEGER NOT NULL CHECK(floor_area_m2>0)
);
CREATE TABLE IF NOT EXISTS readings (
 building_id TEXT NOT NULL REFERENCES buildings(building_id), ts TEXT NOT NULL, day TEXT NOT NULL,
 hour INTEGER NOT NULL CHECK(hour BETWEEN 0 AND 23), weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
 temperature_c REAL NOT NULL, kwh REAL NOT NULL CHECK(kwh>=0),
 tariff_inr REAL NOT NULL CHECK(tariff_inr>0), illustrative_cost_inr REAL NOT NULL CHECK(illustrative_cost_inr>=0),
 expected_kwh REAL NOT NULL, robust_z REAL NOT NULL,
 flag INTEGER NOT NULL CHECK(flag IN (0,1)), phase TEXT NOT NULL CHECK(phase IN ('train','test')),
 label TEXT NOT NULL, PRIMARY KEY(building_id,ts)
);
CREATE INDEX IF NOT EXISTS readings_day ON readings(day,building_id);
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE VIEW IF NOT EXISTS daily_energy AS
 SELECT day,building_id,round(sum(kwh),3) AS energy_kwh, round(sum(illustrative_cost_inr),2) AS illustrative_cost_inr,
 round(max(kwh),3) AS peak_hour_kw,sum(flag) AS flags FROM readings GROUP BY day,building_id;
CREATE VIEW IF NOT EXISTS hourly_profile AS
 SELECT building_id,weekday,hour,round(avg(kwh),3) AS mean_hourly_kwh,count(*) AS observed_hours
 FROM readings GROUP BY building_id,weekday,hour;
