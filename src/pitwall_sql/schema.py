"""The Pit Wall database as the model sees it: tables, columns and what they mean.

This is the schema prompt for text-to-SQL, for the fine-tuned model and the prompted
baseline alike, so both learn and are judged on the same description. It covers the
tables a question can be answered from; ingestion bookkeeping is left out. Comments say
what a column holds and how values look ("SOFT", "VSC", seconds), which is what a model
needs to write correct filters.
"""

TABLES = (
    "meetings",
    "sessions",
    "session_drivers",
    "session_results",
    "starting_grid",
    "laps",
    "stints",
    "pit_stops",
    "safety_car_periods",
    "race_control",
    "weather",
)
"""Tables a query may read (the safety check allows no others)."""

SCHEMA = """\
-- One row per race weekend.
CREATE TABLE meetings (
  meeting_key integer PRIMARY KEY,
  year integer,                 -- season, e.g. 2026
  meeting_name text,            -- e.g. 'Singapore Grand Prix', 'São Paulo Grand Prix'
  country_name text,            -- e.g. 'Singapore', 'United States' (several races per country possible)
  location text,                -- e.g. 'Marina Bay', 'Monza', 'Las Vegas'
  circuit_short_name text,      -- e.g. 'Singapore', 'Monza', 'Interlagos'
  date_start timestamptz
);

-- One row per session of a weekend.
CREATE TABLE sessions (
  session_key integer PRIMARY KEY,
  meeting_key integer REFERENCES meetings,
  session_name text,            -- 'Race', 'Qualifying', 'Sprint', 'Practice 1', ...
  date_start timestamptz
);

-- Who took part in a session, with their team in that session.
CREATE TABLE session_drivers (
  session_key integer REFERENCES sessions,
  driver_number integer,
  name_acronym text,            -- three-letter code, e.g. 'VER', 'LEC'
  full_name text,               -- e.g. 'Max VERSTAPPEN' (surname in capitals)
  team_name text,               -- e.g. 'Red Bull Racing', 'Ferrari'
  PRIMARY KEY (session_key, driver_number)
);

-- Final classification.
CREATE TABLE session_results (
  session_key integer REFERENCES sessions,
  driver_number integer,
  position integer,             -- finishing position; NULL if not classified
  points numeric,
  number_of_laps integer,       -- laps completed
  dnf boolean, dns boolean, dsq boolean,
  duration_s numeric,           -- race time in seconds (winner and lead-lap finishers)
  gap_to_leader_s numeric,      -- seconds behind the winner
  laps_down integer,
  PRIMARY KEY (session_key, driver_number)
);

-- Starting grid of a race.
CREATE TABLE starting_grid (
  session_key integer REFERENCES sessions,
  driver_number integer,
  position integer,             -- grid slot, 1 = pole
  quali_lap_duration numeric,   -- qualifying lap in seconds
  PRIMARY KEY (session_key, driver_number)
);

-- One row per driver per lap.
CREATE TABLE laps (
  session_key integer REFERENCES sessions,
  driver_number integer,
  lap_number integer,
  lap_duration numeric,         -- seconds; NULL when not timed
  sector_1 numeric, sector_2 numeric, sector_3 numeric,  -- seconds
  i1_speed integer, i2_speed integer, st_speed integer,  -- km/h at intermediate 1, 2 and the speed trap
  is_pit_out_lap boolean, is_pit_in_lap boolean,
  stint_number integer,
  tyre_age integer,             -- laps on this set at the start of the lap
  position integer,             -- running position at the end of the lap
  gap_to_leader_s numeric,      -- seconds behind the leader at the end of the lap
  interval_s numeric,           -- seconds behind the car ahead
  PRIMARY KEY (session_key, driver_number, lap_number)
);

-- Tyre stints.
CREATE TABLE stints (
  session_key integer REFERENCES sessions,
  driver_number integer,
  stint_number integer,         -- 1 = first stint
  compound text,                -- 'SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET'
  lap_start integer,
  lap_end integer,
  tyre_age_at_start integer,
  PRIMARY KEY (session_key, driver_number, stint_number)
);

-- Pit stops.
CREATE TABLE pit_stops (
  session_key integer REFERENCES sessions,
  driver_number integer,
  lap_number integer,
  stop_duration numeric,        -- stationary time in seconds
  lane_duration numeric         -- time in the pit lane in seconds
);

-- Safety car and virtual safety car periods.
CREATE TABLE safety_car_periods (
  session_key integer REFERENCES sessions,
  kind text,                    -- 'SC' or 'VSC'
  start_lap integer,
  end_lap integer
);

-- Race control messages: flags, penalties, safety car.
CREATE TABLE race_control (
  session_key integer REFERENCES sessions,
  lap_number integer,
  category text,                -- 'Flag', 'SafetyCar', 'Other', ...
  flag text,                    -- 'GREEN', 'YELLOW', 'DOUBLE YELLOW', 'RED', 'BLUE', 'CHEQUERED', ...
  driver_number integer,        -- the driver a message is about, if any
  message text
);

-- Weather samples during a session.
CREATE TABLE weather (
  session_key integer REFERENCES sessions,
  date timestamptz,
  air_temperature numeric,      -- degrees Celsius
  track_temperature numeric,    -- degrees Celsius
  humidity numeric,             -- percent
  rainfall boolean,
  wind_speed numeric            -- metres per second
);
"""
