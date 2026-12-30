"""With serve:a running: python test_model.py. Passes only on visible text or a valid tool call."""
import json, sys, time, urllib.request

body = {"model": "default", "stream": True, "tool_choice": "auto",
        "messages": [{"role": "user", "content": "Call check_package for jinja2 version 2.4.1."}],
        "tools": [{"type": "function", "function": {"name": "check_package", "description": "Check a release",
            "parameters": {"type": "object", "required": ["package", "version"],
                "properties": {"package": {"type": "string"}, "version": {"type": "string"}}}}}]}
url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5500/v1/chat/completions"
request = urllib.request.Request(url, json.dumps(body).encode(),
    {"Content-Type": "application/json", "Origin": "http://localhost:5500"})
start, text, thought, args, finish = time.time(), "", "", {}, None
with urllib.request.urlopen(request, timeout=180) as reply:
    for line in reply:
        line = line.decode().strip()
        if not line.startswith("data:") or line.endswith("[DONE]"):
            continue
        for choice in json.loads(line[5:]).get("choices", []):
            delta = choice.get("delta", {})
            finish = choice.get("finish_reason") or finish
            text += delta.get("content") or ""
            thought += delta.get("reasoning") or delta.get("reasoning_content") or ""
            for call in delta.get("tool_calls") or []:
                args[call.get("index", 0)] = args.get(call.get("index", 0), "") + (call["function"].get("arguments") or "")

def valid(raw):
    try:
        return {"package", "version"} <= set(json.loads(raw))
    except (ValueError, TypeError):
        return False

ok = bool(text.strip()) or any(valid(a) for a in args.values())
print(f"seconds={time.time() - start:.1f} finish={finish} content_chars={len(text)} "
      f"reasoning_chars={len(thought)} tool_calls={list(args.values())}")
print("PASS" if ok else "FAIL: no visible text and no valid tool call")
sys.exit(0 if ok else 1)
