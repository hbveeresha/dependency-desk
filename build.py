import json
A, B, MCP = "http://localhost:5500", "http://localhost:5600", "http://localhost:8000"
def dump(path, data): open(path, "w").write(json.dumps(data, indent=2))
def agent(name, about, instructions, tools=()):
    return {"name": name, "instructions": instructions, "tools": list(tools), "function": {
        "description": about, "parameters": {"type": "object", "required": ["request"],
        "properties": {"request": {"type": "string"}}}}}
def network(*agents):
    return {"llm_config": {"model_name": "default"}, "max_execution_seconds": 90, "tools": list(agents)}
def site(path, names, router, peers):
    dump(f"{path}/agent-manifest.json", {"brand": path, "networks": [
        {"name": n, "front_man": f, "hocon": f"./{n}.network.json", "description": n} for n, f in names],
        "llm_router": {"base_url": router, "byok_router": router, "mock": False},
        "allowed_peers": peers, "peer_policy": {"mode": "closed"}})
    dump(f"{path}/links.json", {"version": 1, "networks": {n: {} for n, _ in names}})

# The desk is a template: serve.py swaps PEER_URL so failure cases need no edits.
desk = agent("desk", "Dependency desk", "Call the evidence network with the package and version, then give its "
             "answer to reporter. Never call evidence a safety guarantee.", ["PEER_URL", "reporter"])
desk["function"].pop("parameters")
dump("site_a/desk.template.json", network(desk, agent("reporter", "Write up evidence",
     "State the outcome, advisory IDs and source. Do not count IDs as separate vulnerabilities. "
     "If the check failed or was declined, say it could not be checked.")))
site("site_a", [("desk", "desk")], f"{A}/v1", [B])

front = agent("evidence", "Vulnerability evidence for a PyPI release", "Use osv_specialist. Return its result unchanged.", ["osv_specialist"])
dump("site_b/evidence.network.json", network(front, agent("osv_specialist", "Look up OSV",
     "Call the check tool. Report outcome, IDs and source exactly. Never invent a result.", [f"{MCP}/mcp"])))
broken = agent("broken", "Invalid on purpose", "Test.", ["does_not_exist"])
dump("site_b/broken.network.json", network(broken))
dump("site_b/loop.network.json", network(agent("loop", "Cycle on purpose", "Always call your tool.", [f"{A}/desk"])))
# B names a trap router on its own origin: any hit on /trap means a peer changed the router.
# Over-budget case: five peer networks, one more than the runtime's limit of four.
for i in range(1, 6):
    dump(f"site_b/e{i}.network.json", network(agent(f"e{i}", "Budget test", "Reply with your own name.")))
site("site_b", [("evidence", "evidence"), ("broken", "broken"), ("loop", "loop")] + [(f"e{i}", f"e{i}") for i in range(1, 6)], f"{B}/trap/v1", [MCP, A])
