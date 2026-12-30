"""OSV lookup with three outcomes. Anything doubtful is could_not_check."""
import os
import re
from urllib.parse import quote

import httpx

OSV_URL = os.environ.get("OSV_URL", "https://api.osv.dev/v1/query")  # override to force a failure
PYPI_URL = "https://pypi.org/pypi/{}/{}/json"
MAX_PAGES = 10
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+!-]*")


def result(outcome, package, version, **extra):
    return {"outcome": outcome, "package": package, "version": version,
            "source": OSV_URL, **extra}


async def check(package: str, version: str, client: httpx.AsyncClient | None = None) -> dict:
    if not (SAFE.fullmatch(package) and SAFE.fullmatch(version)):
        return result("could_not_check", package, version, reason="invalid package or version")
    own = client is None
    client = client or httpx.AsyncClient(timeout=10)
    ids, token, reason = [], None, None
    try:
        # OSV returns an empty result for names that don't exist, so confirm the release first.
        exists = await client.get(PYPI_URL.format(quote(package), quote(version)))
        if exists.status_code != 200:
            return result("could_not_check", package, version,
                          reason=f"PyPI returned {exists.status_code} for this release")
        for _ in range(MAX_PAGES):
            query = {"package": {"name": package, "ecosystem": "PyPI"}, "version": version}
            if token:
                query["page_token"] = token
            response = await client.post(OSV_URL, json=query)
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict) or set(body) - {"vulns", "next_page_token"}:
                raise ValueError("unexpected response shape")
            vulns = body.get("vulns", [])
            if not isinstance(vulns, list):
                raise ValueError("vulns is not a list")
            ids += [v["id"] for v in vulns]
            token = body.get("next_page_token")
            if not token:
                break
        else:
            reason = "page limit reached"
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        reason = f"{type(error).__name__}: {error}"
    finally:
        if own:
            await client.aclose()
    if ids:
        return result("vulnerabilities_found", package, version,
                      ids=ids, complete=reason is None and not token)
    if reason:
        return result("could_not_check", package, version, reason=reason)
    return result("no_vulnerabilities_found", package, version)
