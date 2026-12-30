# Dependency Desk

Dependency Desk is a local-first, multi-agent dependency vulnerability lookup for a specific PyPI package release. It coordinates an Evidence agent, an MCP-backed OSV lookup, and a required Reporter stage that formats the returned evidence.

> **Development status:** This repository documents the local-development configuration. It is not a production-ready public service. Do not expose its local servers to the internet or an untrusted network; see [Security notes](#security-notes).

## What it does

Given a PyPI package name and version, Dependency Desk:

1. Routes the request from the Desk (Site A) to the Evidence network (Site B).
2. Uses the MCP tool `check_package` to confirm that the PyPI release exists and query OSV.
3. Preserves the lookup outcome and advisory IDs as evidence.
4. Runs the Reporter stage to produce a structured report.

The lookup has three outcomes:

- `vulnerabilities_found`
- `no_vulnerabilities_found`
- `could_not_check`

**Important:** `could_not_check` is not the same as `no_vulnerabilities_found`. A successful lookup is not a safety guarantee and does not replace a full security review.

## Architecture

```mermaid
flowchart TD
    U[User] --> A[Site A: Desk<br/>localhost:5500]
    A --> B[Site B: Evidence<br/>localhost:5600]
    B --> M[MCP server<br/>localhost:8000]
    M --> P[PyPI release check]
    M --> O[OSV vulnerability query]
    P --> M
    O --> M
    M --> B
    B --> A
    A --> R[Reporter]
    R --> U
    L[Ollama: qwen3:4b<br/>localhost:11434] -. model requests .-> A
```

| Component | Local address | Entry point | Responsibility |
|---|---|---|---|
| Site A / Desk | `http://localhost:5500` | `serve:a` | User interface, Desk workflow, model proxy and Reporter |
| Site B / Evidence | `http://localhost:5600` | `serve:b` | Evidence agent and OSV specialist network |
| MCP server | `http://localhost:8000` | `mcp_server/server.py` | Exposes the `check_package(package, version)` MCP tool |
| Ollama | `http://localhost:11434/v1` | Ollama service | Local model endpoint; this setup uses `qwen3:4b` |

The MCP lookup implementation is in `mcp_server/osv.py`. It checks the release against PyPI before querying OSV. Live lookups therefore require internet access to PyPI and OSV.

## Requirements

- Windows with PowerShell (commands below use PowerShell syntax).
- Python 3.11 recommended.
- Node.js 18 or newer for the JavaScript integration test.
- [Ollama](https://ollama.com/) with the `qwen3:4b` model for local model-backed runs.
- Internet access for live PyPI and OSV lookups.

## Setup

Clone the repository:

```powershell
git clone https://github.com/hbveeresha/dependency-desk.git
cd dependency-desk
```

Create a virtual environment and install the Python dependencies:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r .\mcp_server\requirements.txt
```

The dependency file includes the packages used by the FastAPI/Uvicorn services and the MCP server.

Pull the local model once:

```powershell
ollama pull qwen3:4b
```

Ensure the Ollama service is running on port `11434`. The Ollama desktop application may already start it; run `ollama serve` only when it is not already running.

## Run locally

Start the services in **four separate PowerShell terminals**. Run the Site A and Site B commands from the repository root.

### Terminal 1 — Ollama

Start Ollama using the desktop application, or run:

```powershell
ollama serve
```

### Terminal 2 — MCP server (port 8000)

```powershell
cd .\mcp_server
..\.venv\Scripts\python.exe -m uvicorn server:app --port 8000
```

### Terminal 3 — Site B / Evidence (port 5600)

```powershell
cd "$HOME\Downloads\dependency-desk"
.\.venv\Scripts\python.exe -m uvicorn serve:b --port 5600
```

Replace the `cd` path with the directory where you cloned the repository.

### Terminal 4 — Site A / Desk (port 5500)

```powershell
cd "$HOME\Downloads\dependency-desk"

$env:MODEL = "qwen3:4b"
$env:UPSTREAM = "http://localhost:11434/v1"
$env:MODEL_API_KEY = "ollama"

.\.venv\Scripts\python.exe -m uvicorn serve:a --port 5500
```

The `MODEL_API_KEY` value `ollama` is a local placeholder for this Ollama configuration. Keep provider credentials in environment variables; never commit real keys.

Open **[http://localhost:5500](http://localhost:5500)** in your browser. Use `localhost` rather than `127.0.0.1`: the local proxy checks the exact Site A origin.

Example request:

```text
Check jinja2 version 2.4.1
```

Use Ctrl+C in each terminal to stop its service.

## Tests

Run these from the repository root unless otherwise noted.

### Python model-proxy unit tests

```powershell
.\.venv\Scripts\python.exe -m unittest test_model_proxy.py
```

### MCP/OSV outcome tests (mocked; no external network required)

```powershell
.\.venv\Scripts\python.exe .\mcp_server\test_osv.py
```

### JavaScript runtime integration tests (stubbed model, peer and MCP traffic)

```powershell
node .\integration.mjs
```

These tests use stubbed traffic; they do not make live OSV requests.

### Live model-route smoke test

With Ollama and Site A running:

```powershell
.\.venv\Scripts\python.exe .\test_model.py
```

This checks that the model route returns visible text or a valid tool call. It is not, by itself, a complete end-to-end OSV test.

For a full live workflow check, start all four services, open Site A, and submit a package/version request. Confirm that the final report distinguishes a failed or incomplete lookup from a clean result.

## Configuration

Site A's model proxy reads these environment variables:

| Variable | Purpose | Local example |
|---|---|---|
| `MODEL` | Default model name | `qwen3:4b` |
| `UPSTREAM` | OpenAI-compatible model API base URL | `http://localhost:11434/v1` |
| `MODEL_API_KEY` | Credential sent by the server to the model provider | `ollama` |
| `MODEL_REASONING_EFFORT` | Optional reasoning setting for non-Reporter agents | Leave unset for the local default |
| `MAX_MODEL_CALLS` | Process-wide model-call cap | Defaults to `50` |

The MCP server's `OSV_URL` environment variable can override the default OSV query URL, primarily for controlled testing.

## Security notes

- **Local use only in the current configuration.** The model proxy in `serve.py` explicitly notes that an HTTP `Origin` header is forgeable and is not authentication.
- Do not port-forward these services, bind them to a public interface, or deploy them for untrusted users as-is.
- Before any hosted deployment, add real authentication and authorization, server-side secret management, per-user rate limiting, abuse controls, and a reviewed network/CORS policy.
- Do not put real API keys in source files, agent manifests, test fixtures, screenshots, or commit history.
- A browser-origin check is not a substitute for authentication.
- An OSV result is bounded by the data available to OSV and the package/version query. It is not a complete software composition analysis, exploitability assessment, or guarantee that a package is safe.

## Repository layout

```text
.
├── mcp_server/       # MCP server, OSV lookup and outcome tests
├── site_a/           # Desk UI, runtime and Reporter configuration
├── site_b/           # Evidence agent networks and manifest
├── build.py          # Generates the agent network configuration files
├── serve.py          # Site A and Site B FastAPI applications and model proxy
├── integration.mjs   # Stubbed JavaScript runtime integration coverage
├── test_model.py     # Live model-route smoke test
└── test_model_proxy.py
```

## License and third-party notices

The repository currently includes `RUNTIME_LICENSE`. Review that file and the notices for bundled/generated components before redistributing the project. A project-wide license and third-party attribution review should be completed before treating the entire repository as licensed under a single license.
