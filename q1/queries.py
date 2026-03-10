import psycopg2
import argparse
import json

QUERIES = {

    "Q1": {
        "description": "Route 20 stops in order",
        "sql": """
            SELECT s.stop_name, ls.sequence, ls.time_offset
            FROM line_stops ls
            JOIN lines l ON ls.line_id = l.line_id
            JOIN stops s ON ls.stop_id = s.stop_id
            WHERE l.line_name = 'Route 20'
            ORDER BY ls.sequence
        """
    },

    "Q2": {
        "description": "Trips during morning rush (7-9 AM)",
        "sql": """
            SELECT t.trip_id, l.line_name, t.scheduled_departure
            FROM trips t
            JOIN lines l ON t.line_id = l.line_id
            WHERE EXTRACT(HOUR FROM t.scheduled_departure) BETWEEN 7 AND 8
            ORDER BY t.scheduled_departure
        """
    },

    "Q3": {
        "description": "Transfer stops",
        "sql": """
            SELECT s.stop_name, COUNT(DISTINCT ls.line_id) AS line_count
            FROM line_stops ls
            JOIN stops s ON ls.stop_id = s.stop_id
            GROUP BY s.stop_name
            HAVING COUNT(DISTINCT ls.line_id) >= 2
            ORDER BY line_count DESC
        """
    },

    "Q4": {
        "description": "Complete route for trip T0001",
        "sql": """
            SELECT s.stop_name, se.scheduled, se.actual
            FROM stop_events se
            JOIN stops s ON se.stop_id = s.stop_id
            WHERE se.trip_id = 'T0001'
            ORDER BY se.scheduled
        """
    },

    "Q5": {
        "description": "Routes serving both specific stops",
        "sql": """
            SELECT l.line_name
            FROM lines l
            WHERE l.line_id IN (
                SELECT ls1.line_id
                FROM line_stops ls1
                JOIN stops s1 ON ls1.stop_id = s1.stop_id
                WHERE s1.stop_name = 'Wilshire / Veteran'
            )
            AND l.line_id IN (
                SELECT ls2.line_id
                FROM line_stops ls2
                JOIN stops s2 ON ls2.stop_id = s2.stop_id
                WHERE s2.stop_name = 'Le Conte / Broxton'
            )
        """
    },

    "Q6": {
        "description": "Average ridership by line",
        "sql": """
            SELECT l.line_name,
                   AVG(se.passengers_on + se.passengers_off) AS avg_passengers
            FROM stop_events se
            JOIN trips t ON se.trip_id = t.trip_id
            JOIN lines l ON t.line_id = l.line_id
            GROUP BY l.line_name
            ORDER BY avg_passengers DESC
        """
    },

    "Q7": {
        "description": "Top 10 busiest stops",
        "sql": """
            SELECT s.stop_name,
                   SUM(se.passengers_on + se.passengers_off) AS total_activity
            FROM stop_events se
            JOIN stops s ON se.stop_id = s.stop_id
            GROUP BY s.stop_name
            ORDER BY total_activity DESC
            LIMIT 10
        """
    },

    "Q8": {
        "description": "Count delays by line",
        "sql": """
            SELECT l.line_name,
                   COUNT(*) AS delay_count
            FROM stop_events se
            JOIN trips t ON se.trip_id = t.trip_id
            JOIN lines l ON t.line_id = l.line_id
            WHERE se.actual > se.scheduled + INTERVAL '2 minutes'
            GROUP BY l.line_name
            ORDER BY delay_count DESC
        """
    },

    "Q9": {
        "description": "Trips with 3+ delayed stops",
        "sql": """
            SELECT t.trip_id,
                   COUNT(*) AS delayed_stop_count
            FROM stop_events se
            JOIN trips t ON se.trip_id = t.trip_id
            WHERE se.actual > se.scheduled + INTERVAL '2 minutes'
            GROUP BY t.trip_id
            HAVING COUNT(*) >= 3
            ORDER BY delayed_stop_count DESC
        """
    },

    "Q10": {
        "description": "Stops with above-average ridership",
        "sql": """
            SELECT stop_name, total_boardings
            FROM (
                SELECT s.stop_name,
                       SUM(se.passengers_on) AS total_boardings
                FROM stop_events se
                JOIN stops s ON se.stop_id = s.stop_id
                GROUP BY s.stop_name
            ) sub
            WHERE total_boardings >
                (SELECT AVG(total)
                 FROM (
                    SELECT SUM(passengers_on) AS total
                    FROM stop_events
                    GROUP BY stop_id
                 ) t)
            ORDER BY total_boardings DESC
        """
    }
}


def connect(args):
    return psycopg2.connect(
        host=args.host,
        dbname=args.dbname,
        user=args.user,
        password=args.password
    )


def run_query(conn, key, fmt):
    query = QUERIES[key]
    with conn.cursor() as cur:
        cur.execute(query["sql"])
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()

    results = [dict(zip(cols, row)) for row in rows]

    if fmt == "json":
        print(json.dumps({
            "query": key,
            "description": query["description"],
            "count": len(results),
            "results": results
        }, default=str, indent=2))
    else:
        print(f"{key} - {query['description']}")
        for r in results:
            print(r)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--format", default="text")
    parser.add_argument("--host", default="db")
    parser.add_argument("--dbname", default="transit")
    parser.add_argument("--user", default="transit")
    parser.add_argument("--password", default="transit123")

    args = parser.parse_args()
    conn = connect(args)

    if args.query == "all":
        for key in QUERIES:
            run_query(conn, key, args.format)
    else:
        run_query(conn, args.query, args.format)

    conn.close()


if __name__ == "__main__":
    main()