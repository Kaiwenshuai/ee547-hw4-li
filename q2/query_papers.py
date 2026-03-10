#!/usr/bin/env python3
"""
query_papers.py
Outputs JSON to stdout with fields:
  - query_type
  - parameters
  - results (list of papers)
  - count
  - execution_time_ms
"""

import argparse
import json
import os
import re
import time
from datetime import datetime
import boto3
from boto3.dynamodb.conditions import Key, Attr

def normalize_token(tok):
    return tok.lower().strip()

def format_result_item(item):
    return {
        "arxiv_id": item.get("arxiv_id"),
        "title": item.get("title"),
        "authors": item.get("authors", []),
        "published": item.get("published"),
        "categories": item.get("categories", []),
    }

def query_recent_in_category(table, category, limit=20):
    start = time.time()
    pk = f"CATEGORY#{category}"
    resp = table.query(
        KeyConditionExpression=Key("PK").eq(pk),
        ScanIndexForward=False,  # descending by SK
        Limit=limit
    )
    items = resp.get("Items", [])
    results = [format_result_item(it) for it in items]
    end = time.time()
    return {
        "query_type": "recent_in_category",
        "parameters": {"category": category, "limit": limit},
        "results": results,
        "count": len(results),
        "execution_time_ms": int((end - start) * 1000)
    }

def query_papers_by_author(table, author_name):
    start = time.time()
    gsi_pk = f"AUTHOR#{normalize_token(author_name)}"
    resp = table.query(
        IndexName="AuthorIndex",
        KeyConditionExpression=Key("GSI1PK").eq(gsi_pk),
        ScanIndexForward=False
    )
    items = resp.get("Items", [])
    results = [format_result_item(it) for it in items]
    end = time.time()
    return {
        "query_type": "papers_by_author",
        "parameters": {"author": author_name},
        "results": results,
        "count": len(results),
        "execution_time_ms": int((end - start) * 1000)
    }

def get_paper_by_id(table, arxiv_id):
    start = time.time()
    gsi_pk = f"PAPER#{arxiv_id}"
    resp = table.query(
        IndexName="PaperIdIndex",
        KeyConditionExpression=Key("GSI2PK").eq(gsi_pk),
        Limit=1
    )
    items = resp.get("Items", [])
    results = [format_result_item(it) for it in items]
    end = time.time()
    return {
        "query_type": "get_paper_by_id",
        "parameters": {"arxiv_id": arxiv_id},
        "results": results,
        "count": len(results),
        "execution_time_ms": int((end - start) * 1000)
    }

def query_daterange_category(table, category, start_date, end_date):
    """
    start_date and end_date are strings YYYY-MM-DD
    SK format is "YYYY-MM-DD#arxiv_id" so we can make between expressions.
    """
    start = time.time()
    pk = f"CATEGORY#{category}"
    # Lower bound: start_date#0000
    low = f"{start_date}#"
    high = f"{end_date}#\uFFFF"  # make high bound inclusive for all arxiv_id values
    resp = table.query(
        KeyConditionExpression=Key("PK").eq(pk) & Key("SK").between(low, high),
        ScanIndexForward=True  # ascending by date
    )
    items = resp.get("Items", [])
    results = [format_result_item(it) for it in items]
    end = time.time()
    return {
        "query_type": "papers_in_date_range",
        "parameters": {"category": category, "start_date": start_date, "end_date": end_date},
        "results": results,
        "count": len(results),
        "execution_time_ms": int((end - start) * 1000)
    }

def query_by_keyword(table, keyword, limit=20):
    start = time.time()
    gsi_pk = f"KEYWORD#{normalize_token(keyword)}"
    resp = table.query(
        IndexName="KeywordIndex",
        KeyConditionExpression=Key("GSI3PK").eq(gsi_pk),
        ScanIndexForward=False,
        Limit=limit
    )
    items = resp.get("Items", [])
    results = [format_result_item(it) for it in items]
    end = time.time()
    return {
        "query_type": "papers_by_keyword",
        "parameters": {"keyword": keyword, "limit": limit},
        "results": results,
        "count": len(results),
        "execution_time_ms": int((end - start) * 1000)
    }

def main():
    parser = argparse.ArgumentParser(description="Query papers in DynamoDB")
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    p_recent = subparsers.add_parser("recent")
    p_recent.add_argument("category")
    p_recent.add_argument("--limit", type=int, default=20)
    p_recent.add_argument("--table", default=os.environ.get("DDB_TABLE", "arxiv-papers"))
    p_recent.add_argument("--region", default=os.environ.get("AWS_REGION", "us-west-2"))

    p_author = subparsers.add_parser("author")
    p_author.add_argument("author_name")
    p_author.add_argument("--table", default=os.environ.get("DDB_TABLE", "arxiv-papers"))
    p_author.add_argument("--region", default=os.environ.get("AWS_REGION", "us-west-2"))

    p_get = subparsers.add_parser("get")
    p_get.add_argument("arxiv_id")
    p_get.add_argument("--table", default=os.environ.get("DDB_TABLE", "arxiv-papers"))
    p_get.add_argument("--region", default=os.environ.get("AWS_REGION", "us-west-2"))

    p_drange = subparsers.add_parser("daterange")
    p_drange.add_argument("category")
    p_drange.add_argument("start_date")  # YYYY-MM-DD
    p_drange.add_argument("end_date")
    p_drange.add_argument("--table", default=os.environ.get("DDB_TABLE", "arxiv-papers"))
    p_drange.add_argument("--region", default=os.environ.get("AWS_REGION", "us-west-2"))

    p_kw = subparsers.add_parser("keyword")
    p_kw.add_argument("keyword")
    p_kw.add_argument("--limit", type=int, default=20)
    p_kw.add_argument("--table", default=os.environ.get("DDB_TABLE", "arxiv-papers"))
    p_kw.add_argument("--region", default=os.environ.get("AWS_REGION", "us-west-2"))

    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    dynamodb = session.resource("dynamodb")
    table = dynamodb.Table(args.table)

    if args.cmd == "recent":
        out = query_recent_in_category(table, args.category, limit=args.limit)
    elif args.cmd == "author":
        out = query_papers_by_author(table, args.author_name)
    elif args.cmd == "get":
        out = get_paper_by_id(table, args.arxiv_id)
    elif args.cmd == "daterange":
        out = query_daterange_category(table, args.category, args.start_date, args.end_date)
    elif args.cmd == "keyword":
        out = query_by_keyword(table, args.keyword, limit=args.limit)
    else:
        raise SystemExit("Unknown command")

    print(json.dumps(out, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()