### Partition Key Structure

The partition key (PK) was designed based on access patterns.  
Each major query pattern maps to a specific PK prefix:

- `CATEGORY#{category}` → Browse recent papers in a category
- `AUTHOR#{author}` → Papers by author
- `KEYWORD#{keyword}` → Search by keyword
- `PAPER#{arxiv_id}` → Get full paper details

This ensures that all related items are colocated within the same partition and can be queried efficiently without scanning.

The sort key (SK) uses the format:YYYY-MM-DD#arxiv_id

### Global Secondary Indexes (GSIs)
 **3 GSIs**:

1. **AuthorIndex**
   - Supports queries by author.
2. **PaperIdIndex**
   - Enables direct lookup by arXiv ID.
3. **KeywordIndex**
   - Supports keyword-based search.

Each GSI represents an additional physical access pattern optimized for specific queries.

---

### Denormalization Strategy

Each paper is stored multiple times to support different query patterns:

- 1 metadata item
- N category items
- M author items
- K keyword items

This avoids joins and enables efficient partition-based queries.

**Trade-offs:**
- Increased storage cost
- Higher write amplification
- More complex updates
- Faster read performance

---

## Denormalization Analysis

From the sample run:

- 10 papers produced 185 items
- Average items per paper: **18.5**
- Storage multiplication factor: **~18.5x**

Breakdown:
- Category items: 18
- Author items: 57
- Keyword items: 100
- Paper metadata items: 10

The **keyword access pattern** caused the most duplication due to multiple extracted keywords per paper.

---

## Query Limitations

The following queries are not efficiently supported:

- Count total papers by author
- Most cited papers globally
- Complex multi-condition queries (author + category + date)

These are difficult because DynamoDB:
- Does not support joins
- Does not support group-by aggregations
- Is optimized for single-partition key lookups

---

## When to Use DynamoDB

DynamoDB is ideal when:
- Access patterns are well-defined
- High scalability is required
- Low-latency reads are critical
- No complex joins are needed

PostgreSQL is preferable when:
- Complex queries and joins are required
- Strong transactional consistency is needed
- Aggregation-heavy workloads are common

---

## Key Trade-offs

| DynamoDB | PostgreSQL |
|-----------|------------|
| High scalability | Strong query flexibility |
| Low latency | Complex joins supported |
| No joins | Full SQL support |
| Denormalized design | Normalized schema |

DynamoDB favors predictable access patterns and horizontal scalability, while PostgreSQL favors flexibility and relational integrity.