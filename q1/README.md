## 1. Schema Decisions — Natural vs Surrogate Keys

### Key Strategy Overview

* **Surrogate keys (integer SERIAL)** are used for most core entities.
* **Natural keys** are used only when a stable, meaningful identifier is guaranteed.
* **Composite keys** are used where business logic requires ordered relationships.

### Table-by-Table Design

**lines**

* `line_id SERIAL PRIMARY KEY` (surrogate)
* `line_name UNIQUE`

Reason: Line names may change over time. Using a surrogate key prevents cascading updates across related tables.

**stops**

* `stop_id SERIAL PRIMARY KEY` (surrogate)

Reason: Stop names are not guaranteed to be unique in real-world data. A surrogate key ensures stable identification.

**line_stops**

* `PRIMARY KEY (line_id, sequence)`

Reason: The uniqueness of a stop within a line is determined by its sequence order, not by `(line_id, stop_id)`. Routes may revisit the same stop (e.g., loop routes).

**trips**

* `trip_id VARCHAR PRIMARY KEY` (natural)

Reason: The dataset provides a stable and unique trip identifier.

**stop_events**

* `event_id SERIAL PRIMARY KEY` (surrogate)

Reason: Events are numerous and operational; a compact integer key improves performance and simplifies referencing.

### Design Principle

If a natural attribute might change, is long, or is not guaranteed unique, use a surrogate key.

---

## 2. Constraints — CHECK and UNIQUE Rules

### NOT NULL

Applied to required business fields such as:

* `line_name`
* `vehicle_type`
* `scheduled_departure`
* `passengers_on`, `passengers_off`

Ensures essential data is always present.

### UNIQUE

* `lines.line_name UNIQUE`

Prevents duplicate line names.

### CHECK Constraints

* `vehicle_type IN ('rail','bus')`
* `latitude BETWEEN -90 AND 90`
* `longitude BETWEEN -180 AND 180`
* `sequence > 0`
* `time_offset >= 0`
* `passengers_on >= 0`
* `passengers_off >= 0`

These constraints enforce domain rules directly at the database level.

---

## 3. Most Complex Query

The most complex query is **Q10: Stops with above-average ridership**.

### Why?

* Requires two levels of aggregation.
* First computes total ridership per stop.
* Then compares each stop’s total to the global average.
* Requires a subquery (or window function) to compute the comparison value.

This query is conceptually harder because it compares grouped results against another aggregate derived from those same grouped results.

---

## 4. Foreign Keys — What Invalid Data They Prevent

Foreign keys enforce referential integrity between related tables.

### Example 1: Trip referencing non-existent line

```
INSERT INTO trips (trip_id, line_id) VALUES ('T9999', 999);
```

If `line_id = 999` does not exist, the insert fails.

### Example 2: Stop event referencing non-existent trip

```
INSERT INTO stop_events (trip_id, stop_id, ...) VALUES ('UNKNOWN', 10, ...);
```

The database rejects this because the trip does not exist.

### Example 3: Line stop referencing missing stop

```
INSERT INTO line_stops (line_id, stop_id, sequence, time_offset)
VALUES (1, 9999, 1, 0);
```

The foreign key prevents creation of invalid route definitions.

Foreign keys prevent orphan records and ensure consistent joins.

---

## 5. Why a Relational Database is Appropriate

Transit systems are inherently relational:

* Lines have many stops.
* Trips belong to lines.
* Stop events belong to trips.
* Stops can serve multiple lines.

SQL is well suited for:

* Multi-table joins
* Aggregations (ridership, delays)
* Grouping and filtering
* Time arithmetic
* Enforcing data integrity via constraints

Relational databases provide:

* Strong consistency
* Transaction support
* Indexing for performance
* Declarative query language for analytics

For structured transportation data with clear relationships, SQL is a natural and efficient solution.

---
