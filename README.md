# Accord Connect Python quick start

A small, working example of calling the [Accord Connect](https://www.bcpsoftware.com) REST API from Python. It reads product groups from your Accord instance and shows each of the main query features in turn: choosing fields, sorting, counting, filtering and paging.

Everything it does is read-only. Nothing in Accord is changed.

## Before you start

- Python 3.9 or later
- Your Accord Connect API address and credentials, from BCP
- A licence for the Product Groups API (`GET v1/productGroups`). The script tells you if it's missing
- Optional: a licence for the Products API (`GET v1/products`), for the resource chaining example. Without it, that example is skipped

## Set up

```bash
git clone https://github.com/BCPSoftware/accord-connect-python-quickstart.git
cd accord-connect-python-quickstart

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # Windows: copy .env.example .env
```

Edit `.env` and fill in your details:

| Setting | Enter |
| --- | --- |
| `API_BASE_URL` | Your instance's API address, ending in `/connect/rest/api/v1/` |
| `API_USERNAME` | Your Accord Connect API username |
| `API_PASSWORD` | Your Accord Connect API password |
| `EXAMPLE_DEPARTMENT` | A product group department to filter on |
| `EXAMPLE_DESCRIPTION_FILTER` | The start of a product group description to filter on |
| `EXAMPLE_PRODUCT_GROUP` | Optional. A product group with products in it, for the chaining example. Leave it out to use the first group returned |

`.env` holds your password, so it's excluded from git. Never commit it.

## Run it

```bash
python quickstart.py
```

You'll see the result of each request, for example:

```
== Check the connection: the first 5 product groups ==
  A100   Fresh produce
  A200   Dairy
  ...
```

If something's wrong, it stops and prints the API's own error message, with a hint for the common ones: wrong credentials, a wrong API address, or an API your subscription doesn't include.

## What it shows

| Example | Request |
| --- | --- |
| Check the connection | `GET /productGroups?limit=5` |
| Choose the fields returned | `GET /productGroups?fields=productGroup,description` |
| Every field | `GET /productGroups?fields=all` |
| Sort | `GET /productGroups?sort=-description` |
| Count without returning records | `GET /productGroups?countOnly=true` |
| Filter on a value | `GET /productGroups?productGroupDepartment=A2` |
| Filter with an operator | `GET /productGroups?description[begins]Other` |
| Page with offset | `GET /productGroups?offset=5&limit=5` |
| Page through everything with nextID | `GET /productGroups?limit=50`, then `&nextID=…` until no `_nextID` comes back |
| Chain resources | `GET /productGroups/1/products?fields=productGroup,productCode,descriptionLine1` |

On a chained request, `limit`, `offset` and `nextID` page the first resource (the product groups), not the products nested inside them, and `countOnly` isn't allowed. A request that matches nothing returns `{"_count": 0}` with no array, so read results with `data.get("productGroups", [])`.

## Use the client in your own code

`accord_connect.py` is a small client you can copy into your own project:

```python
from accord_connect import AccordConnectClient, build_filter

with AccordConnectClient(base_url, username, password) as client:
    # Plain parameters go in params
    data = client.get("products", params={"fields": "productCode,descriptionLine1", "limit": 10})

    # Filters with an operator are built with build_filter
    data = client.get("products", filters=[build_filter("descriptionLine1", "[begins]", "Old")])

    # Every record, following _nextID
    for product in client.get_all("products", page_size=500):
        ...
```

Why `build_filter`: filters with an operator, such as `descriptionLine1[begins]Old` or `recommendedRRP>10`, must have no `=` after the operator. Python's `params=` always adds one, and the API reads it as part of the value, so the request succeeds but returns the wrong records. `build_filter` writes the filter correctly and encodes the value.

Errors raise `AccordConnectError`, which carries the HTTP status and the API's messages.

## Find out more

The Accord Connect API guide covers authentication, filtering, paging, creating and updating records, and webhooks.

## Getting help

Raise a request through the [BCP support portal](https://externalcrm.powerappsportals.com/), or email [customerservices@bcpsoftware.com](mailto:customerservices@bcpsoftware.com).

## Licence

MIT. See [LICENSE](LICENSE).
