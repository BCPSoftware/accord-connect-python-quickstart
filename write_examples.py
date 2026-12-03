#!/usr/bin/env python3
"""
Accord Connect API write examples: create and update a product group.

This CHANGES DATA in Accord, so run it against a test system, never a live one.
It creates one product group, QS01 unless you set EXAMPLE_WRITE_GROUP, the first
time it runs, and updates its description each time after that. Product groups
can't be deleted through the API, so the group stays in Accord afterwards.

    python write_examples.py --yes
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime

import requests
from dotenv import load_dotenv

from accord_connect import AccordConnectClient, AccordConnectError

RESOURCE = "productGroups"


def heading(title: str) -> None:
    print(f"\n== {title} ==")


def show_warnings(error: AccordConnectError) -> None:
    """Print the warnings and questions returned for a request sent with includeWarnings."""
    print("  Accord returned warnings or questions, so nothing was changed:")
    for message in error.messages:
        print(f"    {message}")
    print("  To go ahead anyway, send the same request again without includeWarnings.")


def run(client: AccordConnectClient, group: str) -> None:
    heading(f"Check whether product group {group} exists")
    data = client.get(f"{RESOURCE}/{group}", params={"fields": "productGroup,description"})
    exists = bool(data.get(RESOURCE))  # a missing ID returns 200 with {"_count": 0}
    print(f"  {'It exists' if exists else 'Not found, so it will be created'}")

    if not exists:
        heading(f"Create product group {group} (POST)")
        # Copy the required department and product manager from an existing group,
        # so the new one is valid on any Accord system
        template = client.get(RESOURCE, params={"limit": 1, "fields": "productGroupDepartment,productManager"})
        template = template.get(RESOURCE, [{}])[0]
        body = {
            "includeWarnings": True,  # see warnings before anything is changed
            RESOURCE: [{
                "productGroup": group,
                "description": "Quick start test",
                "productGroupDepartment": template.get("productGroupDepartment"),
                "productManager": template.get("productManager"),
            }],
        }
        try:
            data = client.post(RESOURCE, body)
        except AccordConnectError as error:
            if error.only_warnings:
                show_warnings(error)
                return
            raise
        # 201 Created, with a result for each record
        for record in data.get(RESOURCE, []):
            print(f"  id {record.get('id')}, created: {record.get('created')}")

    heading(f"Update product group {group} (PUT)")
    description = f"Quick start {datetime.now():%H:%M:%S}"  # at most 20 characters
    try:
        # The key goes in the URL and in the body
        data = client.put(f"{RESOURCE}/{group}", {
            "includeWarnings": True,
            RESOURCE: [{"productGroup": group, "description": description}],
        })
    except AccordConnectError as error:
        if error.only_warnings:
            show_warnings(error)
            return
        raise
    print(f"  Updated. A single-record PUT returns 204 with no body: {data}")

    heading("Update and get the record back in one request")
    data = client.put(f"{RESOURCE}/{group}", {
        "response": "get",  # return the record as a GET would
        "fields": "productGroup,description,lastUpdate",
        RESOURCE: [{"productGroup": group, "description": description}],
    })
    for record in data.get(RESOURCE, []):
        print(f"  {record}")

    heading("A rejected update: description longer than 20 characters")
    try:
        client.put(f"{RESOURCE}/{group}", {
            RESOURCE: [{"productGroup": group, "description": "This description is far too long"}],
        })
    except AccordConnectError as error:
        # 422, with the errors inside the record, each naming the field
        print(f"  HTTP {error.status_code}, nothing was changed:")
        for message in error.messages:
            print(f"    {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="confirm that the API is a test system")
    args = parser.parse_args()

    load_dotenv()
    base_url = os.getenv("API_BASE_URL")
    username = os.getenv("API_USERNAME")
    password = os.getenv("API_PASSWORD")
    if not all([base_url, username, password]):
        print("Missing API_BASE_URL, API_USERNAME or API_PASSWORD.")
        print("Copy .env.example to .env and fill in your Accord Connect details.")
        return 1

    group = os.getenv("EXAMPLE_WRITE_GROUP", "QS01")
    print(f"Accord Connect API at {base_url}")
    print(f"This creates or updates product group {group}. Run it against a test system only.")
    if not args.yes:
        print("\nNothing has been changed. To run it, add --yes:\n\n    python write_examples.py --yes")
        return 1

    with AccordConnectClient(base_url, username, password) as client:
        try:
            run(client, group)
        except AccordConnectError as error:
            print(f"\nThe API returned an error. {error}")
            return 1
        except requests.ReadTimeout:
            print(f"\nNo response within {client.timeout} seconds. Check in Accord whether the change was made.")
            return 1
        except requests.ConnectionError as error:
            print(f"\nCouldn't connect to {base_url}. Check API_BASE_URL and your network.\n  {error}")
            return 1

    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
