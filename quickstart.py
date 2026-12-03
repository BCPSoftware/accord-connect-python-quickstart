#!/usr/bin/env python3
"""
Accord Connect API quick start.

Runs a series of read-only requests against /productGroups, one for each of the
main query features: fields, sorting, counting, filtering and paging. Nothing in
Accord is changed.

Set up your .env file first (copy .env.example), then run:

    python quickstart.py
"""

from __future__ import annotations

import os
import sys

import requests
from dotenv import load_dotenv

from accord_connect import AccordConnectClient, AccordConnectError, build_filter

RESOURCE = "productGroups"


def heading(title: str) -> None:
    print(f"\n== {title} ==")


def show(records: list[dict], limit: int = 5) -> None:
    """Print the code and description of the first few records."""
    if not records:
        print("  (no records)")
        return
    for record in records[:limit]:
        print(f"  {record.get('productGroup', record.get('id', '?')):<6} {record.get('description', '')}")
    if len(records) > limit:
        print(f"  ...and {len(records) - limit} more")


def run(client: AccordConnectClient, department: str, description_start: str) -> None:
    heading("Check the connection: the first 5 product groups")
    data = client.get(RESOURCE, params={"limit": 5})
    show(data[RESOURCE])

    heading("Choose the fields returned")
    data = client.get(RESOURCE, params={"fields": "productGroup,description", "limit": 3})
    for record in data[RESOURCE]:
        print(f"  {record}")

    heading("Every field, for one record")
    data = client.get(RESOURCE, params={"fields": "all", "limit": 1})
    if data[RESOURCE]:
        print(f"  {len(data[RESOURCE][0])} fields: {', '.join(sorted(data[RESOURCE][0]))}")

    heading("Sort by description, Z to A")
    data = client.get(RESOURCE, params={"sort": "-description", "limit": 5})
    show(data[RESOURCE])

    heading("Count the records without returning them")
    data = client.get(RESOURCE, params={"countOnly": "true"})
    print(f"  {data.get('_count')} product groups")

    heading(f"Filter: department is {department}")
    data = client.get(RESOURCE, params={"productGroupDepartment": department, "limit": 5})
    show(data[RESOURCE])

    heading(f"Filter with an operator: description begins with {description_start!r}")
    # Operator filters are built as text: see build_filter in accord_connect.py
    data = client.get(RESOURCE, params={"limit": 5},
                      filters=[build_filter("description", "[begins]", description_start)])
    show(data[RESOURCE])

    heading("Page with offset: records 6 to 10")
    data = client.get(RESOURCE, params={"offset": 5, "limit": 5})
    show(data[RESOURCE])

    heading("Page through everything with nextID (faster than offset)")
    records = list(client.get_all(RESOURCE, page_size=50, params={"fields": "productGroup,description"}))
    print(f"  Read {len(records)} product groups, 50 at a time")
    show(records, limit=3)


def main() -> int:
    load_dotenv()
    base_url = os.getenv("API_BASE_URL")
    username = os.getenv("API_USERNAME")
    password = os.getenv("API_PASSWORD")
    if not all([base_url, username, password]):
        print("Missing API_BASE_URL, API_USERNAME or API_PASSWORD.")
        print("Copy .env.example to .env and fill in your Accord Connect details.")
        return 1

    department = os.getenv("EXAMPLE_DEPARTMENT", "A2")
    description_start = os.getenv("EXAMPLE_DESCRIPTION_FILTER", "Other")

    print(f"Accord Connect API at {base_url}")
    with AccordConnectClient(base_url, username, password) as client:
        try:
            run(client, department, description_start)
        except AccordConnectError as error:
            print(f"\nThe API returned an error. {error}")
            return 1
        except requests.ReadTimeout:
            print(f"\nNo response within {client.timeout} seconds. Try again, or narrow the request.")
            return 1
        except requests.ConnectionError as error:  # includes failing to connect in time
            print(f"\nCouldn't connect to {base_url}. Check API_BASE_URL and your network.\n  {error}")
            return 1

    print("\nDone. Next, see the Accord Connect API guide for filtering, paging, creating and updating records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
