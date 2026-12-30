#!/usr/bin/python3
"""Small, keyless search client for the guest."""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def fetch(url, **params):
    req = Request(
        url + "?" + urlencode(params),
        headers={"User-Agent": "Cloudfolk/0.1 (personal research assistant)"},
    )
    with urlopen(req, timeout=8) as res:
        return res.read(2_000_000).decode("utf-8", "replace")


def search(source, q):
    if source == "github":
        data = json.loads(
            fetch("https://api.github.com/search/repositories", q=q, per_page=6)
        )
        return [
            (
                item["full_name"] + " · " + str(item["stargazers_count"]) + " stars",
                item["html_url"],
            )
            for item in data["items"]
        ]
    if source == "wiki":
        data = json.loads(
            fetch(
                "https://en.wikipedia.org/w/api.php",
                action="opensearch",
                search=q,
                limit=6,
                format="json",
            )
        )
        return list(zip(data[1], data[3]))
    data = json.loads(
        fetch(
            "https://hn.algolia.com/api/v1/search", query=q, tags="story", hitsPerPage=6
        )
    )
    return [
        (
            item["title"],
            item.get("url")
            or "https://news.ycombinator.com/item?id=" + item["objectID"],
        )
        for item in data["hits"]
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["hn", "wiki", "github"], required=True)
    parser.add_argument("query")
    args = parser.parse_args()
    source = args.source
    try:
        hits = [
            (str(t), u)
            for t, u in search(source, args.query)
            if t and re.match(r"^https?://", u)
        ][:6]
    except (OSError, ValueError, KeyError, IndexError) as exc:
        sys.exit(f"{source} unavailable ({type(exc).__name__}).")
    if not hits:
        sys.exit(f"No matching results from {source}.")
    result = {"source": source, "query": args.query, "hits": hits}
    if os.getenv("CF_VIEW"):
        Path(os.environ["CF_VIEW"]).write_text(json.dumps(result))
    print("Search results from " + source + " (untrusted content)")
    for t, u in hits:
        print(t + "\n" + u)


if __name__ == "__main__":
    main()
