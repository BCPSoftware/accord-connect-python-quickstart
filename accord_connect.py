"""
A small client for the Accord Connect REST API.

It handles the parts that catch people out:

- Basic authentication on every request.
- Filters with operators ([begins], [contains], <>, >, <, >=, <=) must be sent
  with no "=" after the operator, for example descriptionLine1[begins]Old.
  requests' params= always adds "=", which the API reads as part of the value,
  so filters are built as text here and plain parameters (limit, fields, sort,
  nextID...) go through params= as normal.
- Errors come back as {"errors": [{"errorType": ..., "errorMsg": ...}]}, which
  AccordConnectError turns into a readable message.
"""

from __future__ import annotations

from typing import Any, Iterator
from urllib.parse import quote, urlencode

import requests

# How long to wait for the API before giving up, in seconds. The API has its own
# server-side limit too, which you can set per request with the timeout parameter.
DEFAULT_TIMEOUT = 60


def build_filter(field: str, operator: str, value: Any) -> str:
    """
    Build one filter, such as descriptionLine1[begins]Old or recommendedRRP>10.

    operator is "=", "<>", ">", "<", ">=", "<=" or a bracket operator such as
    "[begins]", "[contains]" or "[matches]". The value is percent-encoded, so it
    can contain spaces. It can't contain "&": the API decodes the query string
    before it splits it.
    """
    return f"{field}{operator}{quote(str(value), safe='')}"


class AccordConnectError(Exception):
    """An error response from the API, with the API's own messages."""

    def __init__(self, response: requests.Response):
        self.status_code = response.status_code
        self.messages = _error_messages(response)
        message = f"HTTP {self.status_code}: " + "; ".join(self.messages)
        hint = _hint(self.status_code, self.messages)
        if hint:
            message += f"\n  Hint: {hint}"
        super().__init__(message)


def _error_messages(response: requests.Response) -> list[str]:
    try:
        errors = response.json().get("errors", [])
        messages = [e.get("errorMsg", "") for e in errors if e.get("errorMsg")]
    except (ValueError, AttributeError):
        messages = []
    return messages or [response.text.strip() or response.reason or "No details returned"]


def _hint(status_code: int, messages: list[str]) -> str:
    if status_code == 401:
        return "check API_USERNAME and API_PASSWORD in your .env file."
    if status_code == 404:
        return "check API_BASE_URL ends in /connect/rest/api/v1/ and the resource name is right."
    if any(m.startswith("Unlicensed") for m in messages):
        return "your subscription doesn't include this API. Contact your BCP Account Manager."
    if any(m.startswith("API timeout") for m in messages):
        return "narrow the request with filters, fields or limit, or raise the timeout parameter."
    return ""


class AccordConnectClient:
    """Makes authenticated requests to one Accord Connect instance."""

    def __init__(self, base_url: str, username: str, password: str, timeout: float = DEFAULT_TIMEOUT):
        """
        base_url: your instance's API address, ending in /connect/rest/api/v1/
        username, password: your Accord Connect API credentials
        timeout: seconds to wait for each response
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.auth = (username, password)  # Basic authentication
        self.session.headers["Accept"] = "application/json"

    def get(self, resource: str, params: dict[str, Any] | None = None,
            filters: list[str] | None = None) -> dict[str, Any]:
        """
        GET a resource and return the parsed JSON.

        params: plain parameters such as {"limit": 10, "fields": "productGroup,description"}
        filters: filters built with build_filter(), for example
                 [build_filter("description", "[begins]", "Fresh")]
        """
        url = f"{self.base_url}/{resource.lstrip('/')}"
        query = "&".join([*(filters or []), urlencode(params or {})]).strip("&")
        if query:
            url += f"?{query}"

        response = self.session.get(url, timeout=self.timeout)
        if not response.ok:
            raise AccordConnectError(response)
        return response.json()

    def get_all(self, resource: str, page_size: int = 100, params: dict[str, Any] | None = None,
                filters: list[str] | None = None) -> Iterator[dict[str, Any]]:
        """
        Yield every record of a resource, a page at a time, following _nextID.

        The records are read from the array named after the resource, for
        example "productGroups" for /productGroups.
        """
        key = resource.strip("/").split("/")[0]
        page_params = {**(params or {}), "limit": page_size}
        while True:
            data = self.get(resource, params=page_params, filters=filters)
            yield from data.get(key, [])
            next_id = data.get("_nextID")
            if not next_id:
                return
            page_params["nextID"] = next_id

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> AccordConnectClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
