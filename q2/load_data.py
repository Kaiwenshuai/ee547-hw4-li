#!/usr/bin/env python3
"""
load_data.py
"""

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
import boto3
from botocore.exceptions import ClientError

# Import STOPWORDS from provided file
try:
    from stopwords import STOPWORDS
except Exception as e:
    print("ERROR: stopwords.py with STOPWORDS must be present.", file=sys.stderr)
    raise

# Utilities
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
WORD_RE = re.compile(r"[a-zA-Z]{3,}")  # words >=3 letters

def normalize_token(tok):
    return tok.lower().strip()

def extract_keywords(text, top_n=10):
    if not text:
        return []
    tokens = WORD_RE.findall(text.lower())
    filtered = [t for t in tokens if t not in STOPWORDS]
    counts = Counter(filtered)
    keywords = [w for w, _ in counts.most_common(top_n)]
    return keywords

def iso_date_only(iso_ts):
    """
    Return YYYY-MM-DD from an ISO datetime or date string.
    """
    if not iso_ts:
        return None
    m = ISO_DATE_RE.match(iso_ts)
    if m:
        return m.group(0)
    # try parsing
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return dt.date().isoformat()
    except Exception:
        return None

def build_category_item(paper, category):
    published_date = iso_date_only(paper.get("published"))
    sk = f"{published_date}#{paper['arxiv_id']}"
    return {
        "PK": f"CATEGORY#{category}",
        "SK": sk,
        "arxiv_id": paper["arxiv_id"],
        "title": paper.get("title"),
        "authors": paper.get("authors", []),
        "abstract": paper.get("abstract"),
        "categories": paper.get("categories", []),
        "keywords": paper.get("keywords", []),
        "published": paper.get("published"),
        "item_type": "CATEGORY_ITEM"
    }

def build_author_item(paper, author):
    published_date = iso_date_only(paper.get("published"))
    sk = f"{published_date}#{paper['arxiv_id']}"
    return {
        "PK": f"AUTHOR#{normalize_token(author)}",
        "SK": sk,
        # attributes used by AuthorIndex GSI: GSI1PK and GSI1SK are just the same as PK/SK names GSI attributes
        "arxiv_id": paper["arxiv_id"],
        "title": paper.get("title"),
        "authors": paper.get("authors", []),
        "abstract": paper.get("abstract"),
        "categories": paper.get("categories", []),
        "keywords": paper.get("keywords", []),
        "published": paper.get("published"),
        "item_type": "AUTHOR_ITEM",
    }

def build_keyword_item(paper, keyword):
    published_date = iso_date_only(paper.get("published"))
    sk = f"{published_date}#{paper['arxiv_id']}"
    return {
        "PK": f"KEYWORD#{normalize_token(keyword)}",
        "SK": sk,
        "arxiv_id": paper["arxiv_id"],
        "title": paper.get("title"),
        "authors": paper.get("authors", []),
        "abstract": paper.get("abstract"),
        "categories": paper.get("categories", []),
        "keywords": paper.get("keywords", []),
        "published": paper.get("published"),
        "item_type": "KEYWORD_ITEM",
    }

def build_paper_meta_item(paper):
    return {
        "PK": f"PAPER#{paper['arxiv_id']}",
        "SK": "METADATA",
        "arxiv_id": paper["arxiv_id"],
        "title": paper.get("title"),
        "authors": paper.get("authors", []),
        "abstract": paper.get("abstract"),
        "categories": paper.get("categories", []),
        "keywords": paper.get("keywords", []),
        "published": paper.get("published"),
        "item_type": "PAPER_METADATA",
    }

def create_table_if_not_exists(dynamodb_client, table_name):
    """
    Creates table with PK (HASH) and SK (RANGE) attributes and three GSIs:
      - AuthorIndex (GSI1PK hash, GSI1SK range)
      - PaperIdIndex (GSI2PK hash)
      - KeywordIndex (GSI3PK hash, GSI3SK range)
    """
    existing = None
    try:
        existing = dynamodb_client.describe_table(TableName=table_name)
        print(f"Table {table_name} already exists.")
        return
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    print(f"Creating DynamoDB table: {table_name}")
    # AttributeDefinitions must include all attributes used as keys in table/GSI key schemas
    attribute_definitions = [
        {"AttributeName": "PK", "AttributeType": "S"},
        {"AttributeName": "SK", "AttributeType": "S"},
        {"AttributeName": "GSI1PK", "AttributeType": "S"},
        {"AttributeName": "GSI1SK", "AttributeType": "S"},
        {"AttributeName": "GSI2PK", "AttributeType": "S"},
        {"AttributeName": "GSI3PK", "AttributeType": "S"},
        {"AttributeName": "GSI3SK", "AttributeType": "S"},
    ]

    # KeySchema for table
    key_schema = [
        {"AttributeName": "PK", "KeyType": "HASH"},
        {"AttributeName": "SK", "KeyType": "RANGE"},
    ]

    # Define GSIs
    gsi_definitions = [
        # AuthorIndex: query by author, sorted by date
        {
            "IndexName": "AuthorIndex",
            "KeySchema": [
                {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
        # PaperIdIndex: get by arxiv id
        {
            "IndexName": "PaperIdIndex",
            "KeySchema": [
                {"AttributeName": "GSI2PK", "KeyType": "HASH"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
        # KeywordIndex: query by keyword, sorted by date
        {
            "IndexName": "KeywordIndex",
            "KeySchema": [
                {"AttributeName": "GSI3PK", "KeyType": "HASH"},
                {"AttributeName": "GSI3SK", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
    ]

    # Create table (using on-demand billingMode PAY_PER_REQUEST to avoid capacity planning)
    try:
        dynamodb_client.create_table(
            TableName=table_name,
            KeySchema=key_schema,
            AttributeDefinitions=attribute_definitions,
            BillingMode="PAY_PER_REQUEST",
            GlobalSecondaryIndexes=gsi_definitions,
        )
    except ClientError as e:
        print("Error creating table:", e, file=sys.stderr)
        raise

    print("Waiting for table to become ACTIVE...")
    waiter = dynamodb_client.get_waiter("table_exists")
    waiter.wait(TableName=table_name)
    print("Table is ACTIVE.")

def transform_paper_original_format(p):
    """
    Accept typical HW#2 format. We'll normalize into a dict with fields:
    - arxiv_id (string)
    - title
    - authors (list of strings)
    - abstract (string)
    - categories (list of strings)
    - published (ISO string)
    Accepts variety of possible field names and tries to be robust.
    """
    out = {}
    # ID keys
    for key in ("arxiv_id", "id", "paper_id"):
        if key in p:
            out["arxiv_id"] = p[key]
            break
    if "arxiv_id" not in out and "id" in p:
        out["arxiv_id"] = p["id"]
    # fallback: derive from link if present
    if "arxiv_id" not in out:
        # attempt to extract from 'id' or 'link'
        if "link" in p and isinstance(p["link"], str):
            m = re.search(r"(\d{4}\.\d{4,5})", p["link"])
            if m:
                out["arxiv_id"] = m.group(1)
    if "arxiv_id" not in out:
        raise ValueError("paper missing arxiv_id")

    out["title"] = p.get("title") or p.get("paper_title") or p.get("name") or ""
    # authors: may be string or list
    authors = p.get("authors") or p.get("author") or p.get("creator") or []
    if isinstance(authors, str):
        # split on comma or 'and'
        authors = re.split(r",| and ", authors)
        authors = [a.strip() for a in authors if a.strip()]
    out["authors"] = authors
    out["abstract"] = p.get("abstract") or p.get("summary") or ""
    # categories may be string or list
    cats = p.get("categories") or p.get("category") or p.get("arxiv_categories") or []
    if isinstance(cats, str):
        cats = [c.strip() for c in re.split(r"[ ,;]+", cats) if c.strip()]
    out["categories"] = cats
    # published date
    out["published"] = p.get("published") or p.get("date") or p.get("created") or ""
    return out

def main():
    parser = argparse.ArgumentParser(description="Load papers JSON into DynamoDB with denormalization")
    parser.add_argument("papers_json_path", help="Path to papers.json (HW#2 format)")
    parser.add_argument("table_name", help="DynamoDB table name")
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "us-west-2"))
    args = parser.parse_args()

    session = boto3.Session(region_name=args.region)
    dynamodb = session.resource("dynamodb")
    dynamodb_client = session.client("dynamodb")

    # Create table if not exists
    create_table_if_not_exists(dynamodb_client, args.table_name)
    table = dynamodb.Table(args.table_name)

    # Load papers.json
    print("Loading papers from", args.papers_json_path)
    with open(args.papers_json_path, "r", encoding="utf-8") as f:
        papers_raw = json.load(f)

    papers = []
    for p in papers_raw:
        try:
            papers.append(transform_paper_original_format(p))
        except Exception as e:
            print(f"Skipping paper due to transform error: {e}", file=sys.stderr)

    print("Extracting keywords from abstracts...")
    for p in papers:
        p["keywords"] = extract_keywords(p.get("abstract", ""), top_n=10)

    print("Building denormalized items...")
    items = []
    stats = defaultdict(int)
    for p in papers:
        # paper meta item
        meta_item = build_paper_meta_item(p)
        # set GSI2PK attribute for PaperIdIndex
        meta_item["GSI2PK"] = f"PAPER#{p['arxiv_id']}"
        items.append(meta_item)
        stats["paper_meta_items"] += 1

        # category items: one per category
        cats = p.get("categories", []) or ["uncategorized"]
        for c in cats:
            ci = build_category_item(p, c)
            # also set attributes for potential GSI queries (no GSI for category)
            # we set GSI1/GSI2/GSI3 fields when appropriate (Author/Keyword items will have their own PK structure)
            items.append(ci)
            stats["category_items"] += 1

        # author items: one per author
        authors = p.get("authors", []) or []
        for a in authors:
            ai = build_author_item(p, a)
            # set GSI1PK & GSI1SK attributes to be used by AuthorIndex
            ai["GSI1PK"] = ai["PK"]  # same as PK for author
            ai["GSI1SK"] = ai["SK"]  # same as SK
            # Also set GSI2PK on author items to facilitate some lookups (optional)
            ai["GSI2PK"] = f"PAPER#{p['arxiv_id']}"
            items.append(ai)
            stats["author_items"] += 1

        # keyword items: one per keyword
        keywords = p.get("keywords", []) or []
        for kw in keywords:
            ki = build_keyword_item(p, kw)
            ki["GSI3PK"] = ki["PK"]
            ki["GSI3SK"] = ki["SK"]
            ki["GSI2PK"] = f"PAPER#{p['arxiv_id']}"
            items.append(ki)
            stats["keyword_items"] += 1

    # Add GSI attributes also to category & paper meta items so they can be queried by corresponding GSIs where appropriate.
    for it in items:
        # for category items, include GSI1/GSI3 attributes empty/unset - not necessary
        # ensure paper metadata has GSI2PK
        if it.get("item_type") == "PAPER_METADATA":
            it["GSI2PK"] = f"PAPER#{it['arxiv_id']}"

    total_items = len(items)
    print(f"Prepared {len(papers)} papers -> {total_items} items (denormalized).")
    print("Batch writing items to DynamoDB (this may take a while)...")

    # Use batch_writer for efficient writing
    written = 0
    with table.batch_writer(overwrite_by_pkeys=["PK", "SK"]) as batch:
        for it in items:
            batch.put_item(Item=it)
            written += 1

    print(f"Finished writing {written} items.")

    # Report stats
    num_papers = len(papers)
    denorm_factor = (total_items / num_papers) if num_papers else 0.0
    print(f"Loaded {num_papers} papers")
    print(f"Created {total_items} DynamoDB items (denormalized)")
    print(f"Denormalization factor: {denorm_factor:.1f}x\n")
    print("Storage breakdown:")
    print(f"  - Category items: {stats.get('category_items',0)}")
    print(f"  - Author items: {stats.get('author_items',0)}")
    print(f"  - Keyword items: {stats.get('keyword_items',0)}")
    print(f"  - Paper ID items: {stats.get('paper_meta_items',0)}")

if __name__ == "__main__":
    main()