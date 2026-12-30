"""Sends the runtime's real first request (actual_request.json) straight to Ollama, four ways."""
import json, sys, time, urllib.request

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:11434/v1/chat/completions"
base = json.load(open("actual_request.json"))
base.update(model="qwen3:4b", max_completion_tokens=1000, n=1)

for choice in ("auto", "omitted"):
    for effort in ("unset", "none"):
        body = dict(base)
        if choice == "omitted":
            body.pop("tool_choice", None)
        if effort == "none":
            body["reasoning_effort"] = "none"
        request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
        start, text, thought, names, finish = time.time(), "", "", [], None
        try:
            with urllib.request.urlopen(request, timeout=300) as reply:
                for line in reply:
                    line = line.decode().strip()
                    if not line.startswith("data:") or line.endswith("[DONE]"):
                        continue
                    for item in json.loads(line[5:]).get("choices", []):
                        delta = item.get("delta", {})
                        finish = item.get("finish_reason") or finish
                        text += delta.get("content") or ""
                        thought += delta.get("reasoning") or ""
                        names += [c["function"]["name"] for c in delta.get("tool_calls") or []
                                  if c.get("function", {}).get("name")]
        except OSError as error:
            finish = f"error: {error}"
        print(f"tool_choice={choice} effort={effort} seconds={time.time() - start:.0f} finish={finish} "
              f"content={len(text)} reasoning={len(thought)} calls={names}")
