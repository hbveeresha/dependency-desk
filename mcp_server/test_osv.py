"""Run: python test_osv.py (no network needed)"""
import asyncio
import httpx
import osv


def run(osv_reply, pypi_status=200):
    def handler(request):
        if request.url.host == "pypi.org":
            return httpx.Response(pypi_status)
        if isinstance(osv_reply, Exception):
            raise osv_reply
        return osv_reply

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await osv.check("jinja2", "2.4.1", client)

    return asyncio.run(go())["outcome"]


ok = httpx.Response
assert run(ok(200, json={"vulns": [{"id": "X-1"}]})) == "vulnerabilities_found"
assert run(ok(200, json={})) == "no_vulnerabilities_found"
for bad in (ok(500), ok(200, text="oops"), ok(200, json=[]), ok(200, json={"error": "x"}),
            ok(200, json={"vulns": None}), ok(200, json={"next_page_token": "t"}),
            httpx.ReadTimeout("slow")):
    assert run(bad) == "could_not_check", bad
assert run(ok(200, json={}), pypi_status=404) == "could_not_check"
print("all outcome tests passed")
