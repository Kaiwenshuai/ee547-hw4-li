DROP TABLE IF EXISTS stop_events CASCADE;
DROP TABLE IF EXISTS trips CASCADE;
DROP TABLE IF EXISTS line_stops CASCADE;
DROP TABLE IF EXISTS stops CASCADE;
DROP TABLE IF EXISTS lines CASCADE;

--  Lines
CREATE TABLE lines (
    line_id SERIAL PRIMARY KEY,
    line_name VARCHAR(50) NOT NULL UNIQUE,
    vehicle_type VARCHAR(10) NOT NULL
        CHECK (vehicle_type IN ('rail', 'bus'))
);

--  Stops
CREATE TABLE stops (
    stop_id SERIAL PRIMARY KEY,
    stop_name VARCHAR(100) NOT NULL,
    latitude NUMERIC(9,6) NOT NULL
        CHECK (latitude BETWEEN -90 AND 90),
    longitude NUMERIC(9,6) NOT NULL
        CHECK (longitude BETWEEN -180 AND 180)
);

--  Line Stops (ordered stops per line)
CREATE TABLE line_stops (
    line_id INTEGER NOT NULL,
    stop_id INTEGER NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    time_offset INTEGER NOT NULL CHECK (time_offset >= 0),

    PRIMARY KEY (line_id, sequence),

    FOREIGN KEY (line_id)
        REFERENCES lines(line_id)
        ON DELETE CASCADE,

    FOREIGN KEY (stop_id)
        REFERENCES stops(stop_id)
        ON DELETE CASCADE
);

--  Trips
CREATE TABLE trips (
    trip_id VARCHAR(20) PRIMARY KEY,
    line_id INTEGER NOT NULL,
    scheduled_departure TIMESTAMP NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,

    FOREIGN KEY (line_id)
        REFERENCES lines(line_id)
        ON DELETE CASCADE
);

-- ⃣ Stop Events
CREATE TABLE stop_events (
    event_id SERIAL PRIMARY KEY,
    trip_id VARCHAR(20) NOT NULL,
    stop_id INTEGER NOT NULL,
    scheduled TIMESTAMP NOT NULL,
    actual TIMESTAMP NOT NULL,
    passengers_on INTEGER NOT NULL CHECK (passengers_on >= 0),
    passengers_off INTEGER NOT NULL CHECK (passengers_off >= 0),

    FOREIGN KEY (trip_id)
        REFERENCES trips(trip_id)
        ON DELETE CASCADE,

    FOREIGN KEY (stop_id)
        REFERENCES stops(stop_id)
        ON DELETE CASCADE
);