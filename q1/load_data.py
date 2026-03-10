import psycopg2
import csv
import os
import argparse


def connect(args):
    return psycopg2.connect(
        host=args.host,
        dbname=args.dbname,
        user=args.user,
        password=args.password
    )


def run_schema(conn):
    print("Creating schema...")
    with conn.cursor() as cur:
        with open("schema.sql", "r") as f:
            cur.execute(f.read())
    conn.commit()


def get_line_id(cur, line_name):
    cur.execute("SELECT line_id FROM lines WHERE line_name = %s", (line_name,))
    return cur.fetchone()[0]


def get_stop_id(cur, stop_name):
    cur.execute("SELECT stop_id FROM stops WHERE stop_name = %s", (stop_name,))
    return cur.fetchone()[0]


def load_lines(conn, path):
    count = 0
    print(f"Loading {path}...")
    with conn.cursor() as cur, open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            cur.execute("""
                INSERT INTO lines (line_name, vehicle_type)
                VALUES (%s, %s)
            """, (row["line_name"], row["vehicle_type"]))
            count += 1
    conn.commit()
    return count


def load_stops(conn, path):
    count = 0
    print(f"Loading {path}...")
    with conn.cursor() as cur, open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            cur.execute("""
                INSERT INTO stops (stop_name, latitude, longitude)
                VALUES (%s, %s, %s)
            """, (row["stop_name"], row["latitude"], row["longitude"]))
            count += 1
    conn.commit()
    return count


def load_line_stops(conn, path):
    count = 0
    print(f"Loading {path}...")
    with conn.cursor() as cur, open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            line_id = get_line_id(cur, row["line_name"])
            stop_id = get_stop_id(cur, row["stop_name"])

            cur.execute("""
                INSERT INTO line_stops (line_id, stop_id, sequence, time_offset)
                VALUES (%s, %s, %s, %s)
            """, (line_id, stop_id, row["sequence"], row["time_offset"]))
            count += 1
    conn.commit()
    return count


def load_trips(conn, path):
    count = 0
    print(f"Loading {path}...")
    with conn.cursor() as cur, open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            line_id = get_line_id(cur, row["line_name"])

            cur.execute("""
                INSERT INTO trips (trip_id, line_id, scheduled_departure, vehicle_id)
                VALUES (%s, %s, %s, %s)
            """, (row["trip_id"], line_id,
                  row["scheduled_departure"], row["vehicle_id"]))
            count += 1
    conn.commit()
    return count


def load_stop_events(conn, path):
    count = 0
    print(f"Loading {path}...")
    with conn.cursor() as cur, open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            stop_id = get_stop_id(cur, row["stop_name"])

            cur.execute("""
                INSERT INTO stop_events
                (trip_id, stop_id, scheduled, actual, passengers_on, passengers_off)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                row["trip_id"],
                stop_id,
                row["scheduled"],
                row["actual"],
                row["passengers_on"],
                row["passengers_off"]
            ))
            count += 1
    conn.commit()
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--datadir", required=True)
    parser.add_argument("--host", default="db")
    parser.add_argument("--dbname", default="transit")
    parser.add_argument("--user", default="transit")
    parser.add_argument("--password", default="transit123")

    args = parser.parse_args()

    conn = connect(args)
    print(f"Connected to {args.dbname}@{args.host}")

    run_schema(conn)

    total = 0
    total += load_lines(conn, os.path.join(args.datadir, "lines.csv"))
    total += load_stops(conn, os.path.join(args.datadir, "stops.csv"))
    total += load_line_stops(conn, os.path.join(args.datadir, "line_stops.csv"))
    total += load_trips(conn, os.path.join(args.datadir, "trips.csv"))
    total += load_stop_events(conn, os.path.join(args.datadir, "stop_events.csv"))

    print(f"Total rows loaded: {total}")

    conn.close()


if __name__ == "__main__":
    main()