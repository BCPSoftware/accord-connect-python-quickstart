"""
A small client for the Accord Connect REST API.

It handles the parts that catch people out:

- Basic authentication on every request.
- Filters with operators ([begins], [contains], <>, >, <, >=, <=) must be sent
  with no "=" after the operator, for example descriptionLine1[begins]Old.
  requests' params= always adds "=", which the API reads as part of the value,
  so filters are built as text here and plain parameters (limit, fields, sort,
  nextID...) go through params= as normal.
- The operator is percent-encoded too: the web server in front of the API
  rejects a raw [, ], < or > in the URL with a 400. requests encodes these for
  you, but other HTTP libraries don't. The API decodes the query string before
  reading it, so description%5Bbegins%5DOld works.
- Spaces must be sent as %20. The API doesn't read "+" as a space, so the usual
  urlencode() output ("Other+Tins") matches nothing. _encode() uses %20.
- Errors come back as {"errors": [{"errorType": ..., "errorMsg": ...}]}, or for
  POST and PUT inside each record, for example
  {"productGroups": [{"created": false, "errors": [...]}]}. AccordConnectError
  collects both into a readable message.
- POST and PUT bodies wrap the records in an array named after the resource,
  for example {"productGroups": [{"productGroup": "QS01", ...}]}, and a PUT
  needs the record's key in the body as well as in the URL.
"""

from __future__ import annotations

from http import HTTPStatus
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
    "[begins]", "[contains]" or "[matches]". The operator and value are
    percent-encoded, so the value can contain spaces. It can't contain "&": the API decodes the query string
    before it splits it.
    """
    return f"{field}{quote(operator, safe='')}{quote(str(value), safe='')}"


def _encode(params: dict[str, Any] | None) -> str:
    """Encode plain parameters, with spaces as %20 rather than +."""
    return urlencode(params or {}, quote_via=quote, safe=",")


class AccordConnectError(Exception):
    """
    An error response from the API, with the API's own messages.

    errors: every error object returned, top-level or inside a record, each with
            errorType (Error, Warning, Question or System) and errorMsg
    messages: the errorMsg of each, prefixed with the field when there is one
    """

    def __init__(self, response: requests.Response):
        self.status_code = response.status_code
        self.errors = _errors(response)
        self.messages = [_describe(e) for e in self.errors] or [_fallback_message(response)]
        message = f"HTTP {self.status_code}: " + "; ".join(self.messages)
        hint = _hint(self.status_code, self.messages)
        if hint:
            message += f"\n  Hint: {hint}"
        super().__init__(message)


    @property
    def only_warnings(self) -> bool:
        """True when every error is a Warning or Question, from a request sent with includeWarnings."""
        return bool(self.errors) and all(e.get("errorType") in ("Warning", "Question") for e in self.errors)


def _errors(response: requests.Response) -> list[dict[str, Any]]:
    """Collect the top-level errors and the errors inside each record."""
    try:
        body = response.json()
    except ValueError:
        return []
    if not isinstance(body, dict):
        return []
    errors = [e for e in body.get("errors", []) if isinstance(e, dict)]
    for key, records in body.items():
        if key != "errors" and isinstance(records, list):
            for record in records:
                if isinstance(record, dict):
                    errors += [e for e in record.get("errors", []) if isinstance(e, dict)]
    return errors


def _fallback_message(response: requests.Response) -> str:
    """Without Accord's errors, use a short body as it is, but not a web server's HTML or debug page."""
    body = response.text.strip()
    if body and len(body) <= 200 and not body.startswith(("<", "{")):
        return body
    try:
        standard = HTTPStatus(response.status_code).phrase
    except ValueError:
        standard = ""
    return response.reason or standard or body[:200] or "No details returned"


def _describe(error: dict[str, Any]) -> str:
    message = error.get("errorMsg", "") or "(no message)"
    if error.get("errorType") in ("Warning", "Question"):
        message = f"{error['errorType']}: {message}"
    return f"{error['errorField']}: {message}" if error.get("errorField") else message


def _hint(status_code: int, messages: list[str]) -> str:
    if status_code == 400:
        return "a parameter has a value of the wrong type, or the URL has a raw [, ], < or >. Build filters with build_filter()."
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
        query = "&".join([*(filters or []), _encode(params)]).strip("&")
        if query:
            url += f"?{query}"

        response = self.session.get(url, timeout=self.timeout)
        if not response.ok:
            raise AccordConnectError(response)
        return response.json()

    def post(self, resource: str, body: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        POST (create) records and return the parsed JSON, for example
        {"productGroups": [{"id": "QS01", "created": true, ...}]}.

        body: the records wrapped in an array named after the resource, for example
              {"productGroups": [{"productGroup": "QS01", "description": "Test"}]}
        """
        return self._send("POST", resource, body, params)

    def put(self, resource: str, body: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        PUT (update) records. A single-record PUT returns 204 with no body, so
        this returns {}, unless the body asks for "response": "get".

        resource: the record's path, such as "productGroups/QS01", or
                  "productGroups/bulk" to update several records
        body: as for post(). Include the record's key, such as productGroup.
        """
        return self._send("PUT", resource, body, params)

    def delete(self, resource: str, body: dict[str, Any] | None = None,
               params: dict[str, Any] | None = None) -> dict[str, Any]:
        """DELETE a record, such as "customers/C001". Not every resource allows it."""
        return self._send("DELETE", resource, body, params)

    def _send(self, method: str, resource: str, body: dict[str, Any] | None,
              params: dict[str, Any] | None) -> dict[str, Any]:
        url = f"{self.base_url}/{resource.lstrip('/')}"
        if params:
            url += f"?{_encode(params)}"
        response = self.session.request(method, url, json=body, timeout=self.timeout)
        if not response.ok:
            raise AccordConnectError(response)
        return response.json() if response.content else {}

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
