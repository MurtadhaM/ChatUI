# ChatUI — enterprise knowledge chat

A Copilot-style chat assistant for your workplace data, built with a **Python (FastAPI)** backend and a **React + TypeScript** (Fluent UI v9) frontend.

## What it does

- **Chat** — streaming conversations (WebSocket) with markdown answers, source citations and conversation history.
- **Rich rendering in chat** — syntax-highlighted code blocks (highlight.js, 40+ languages, language icon + copy button), **diagrams** via ```mermaid (flowcharts, sequence, gantt, pie…), **data charts** via ```chart JSON blocks (bar / hbar / line / area / pie / donut / scatter, theme-adaptive palette), GitHub-style callouts (`> [!NOTE]` … `[!CAUTION]`), task lists, tables and images. With an LLM configured, the assistant emits charts and diagrams on its own.
- **Local knowledge folder** — drop files into a watched folder; they are parsed, chunked and indexed automatically, and **re-indexed as they change** (add/edit/delete are all detected).
- **Reads nearly anything** — Excel (.xlsx/.xls/.csv), PowerPoint (.pptx), Word (.docx), PDF, images (metadata + OCR if Tesseract is installed), email (.eml), zip archives, text/code, and unknown binaries (type signature, SHA-256, embedded strings).
- **SharePoint connector** — search sites via Microsoft Graph, browse document libraries and sync folders into the knowledge base (app-only auth with your service principal).
- **Power BI connector** — list workspaces, datasets and reports; run DAX queries via the ExecuteQueries REST API.
- **Pluggable answer engine** — `LLM_PROVIDER` in `backend/.env`: `offline` (built-in retrieval router, no key needed), `azure_openai`, `openai`, `anthropic`, `yuxor` or `ollama`. When a real LLM is configured, the assistant uses tool calling to search knowledge, sync SharePoint folders and query Power BI on its own.

## Quick start

```bash
# 1. Backend
cd backend
python -m pip install -r requirements.txt
python scripts/seed_samples.py        # optional: sample files in backend/knowledge/
python -m uvicorn app.main:app --port 8000

# 2. Frontend (dev mode, hot reload)
cd ../frontend
npm install
npm run dev            # http://localhost:5173  (proxies API + WS to :8000)
```

**Production mode (single server):** build the frontend once and let FastAPI serve it:

```bash
cd frontend && npm install && npm run build
cd ../backend && python -m uvicorn app.main:app --port 8000
# open http://localhost:8000
```

Windows users can double-click `start.bat` (installs deps on first run, builds the frontend if needed, starts the server and opens the browser).

## Configuration (`backend/.env`)

Azure service principal for Microsoft Graph + Power BI:

```
AZURE_TENANT_ID=<tenant id>
AZURE_CLIENT_ID=<app client id>
AZURE_CLIENT_SECRET=<secret>
```

Single sign-on (OIDC via Microsoft Entra ID):

```
AUTH_REQUIRED=true              # require sign-in for /api and /ws (false = open access)
SESSION_MAX_HOURS=12            # session cookie lifetime
```

When `AUTH_REQUIRED=true`, the app shows a single sign-on page and every API/WebSocket call needs
a session. The flow is OIDC authorization-code + PKCE against the tenant's Entra ID: users sign in
with their work account, the backend verifies the ID token and issues a signed HttpOnly cookie.
The app registration must have redirect URI `http://localhost:8000/auth/callback`, ID-token
issuance enabled and the delegated scopes `openid`, `profile`, `email`, `User.Read` — all of which
`az ad app update` can set (see `azure-admin-setup.ps1` or configure manually). Sessions are signed
with a server secret auto-generated at `backend/data/session_secret.key`; delete it to invalidate
all sessions.

Answer engine — pick one and fill its keys:

```
LLM_PROVIDER=offline            # offline | azure_openai | openai | anthropic | yuxor | ollama
AZURE_OPENAI_ENDPOINT=...       # if azure_openai
AZURE_OPENAI_DEPLOYMENT=...
AZURE_OPENAI_API_KEY=...
OPENAI_API_KEY=...              # if openai
ANTHROPIC_API_KEY=...           # if anthropic
CHATUI_YUXOR_TOKEN=...          # if yuxor
YUXOR_MODEL=claude-opus-5-5
OLLAMA_BASE_URL=http://localhost:11434   # if ollama
```

Other useful keys: `KNOWLEDGE_DIR` (watched folder; can also be set live in the UI), `SHAREPOINT_SITE` (default site search term), `POWERBI_WORKSPACE_ID` (default workspace), `MAX_FILE_MB`.

## Microsoft 365 admin prerequisites

The service principal must be granted (in the Azure portal → App registrations → API permissions, then admin consent):

- `Sites.Read.All` (Microsoft Graph) — for SharePoint browsing/sync.
- For Power BI, a tenant admin must enable **“Service principals can use Power BI APIs”** (Power BI admin portal → Tenant settings → Developer settings), and the app must be **added to the workspace** as Admin/Member/Contributor.

Connector errors include the status and message from Microsoft Graph. An empty SharePoint search lists sites. If Graph site search returns HTTP 500, ChatUI filters the site inventory by name or URL.

Run `.\azure-admin-setup.ps1` from an admin account to configure the OIDC callback and grant the enterprise application `Sites.Read.All`. The script checks access to the SharePoint root. If the optional site at `/sites/ChatUITestSite` exists, it seeds its `ChatUI-Test` folder. Use `-TestSitePath` to specify another test site's server-relative path.

## Architecture

```
backend/
  app/
    main.py            FastAPI app + SPA serving
    config.py          .env settings
    auth_sso.py        Entra ID OIDC sign-in (login/callback/me/logout), session cookies
    azauth.py          client-credential auth, token cache + refresher thread
    connectors/
      graph.py         shared REST client, friendly error mapping
      sharepoint.py    sites / drives / folders / download
      powerbi.py       workspaces / datasets / reports / DAX executeQueries
    knowledge/
      watcher.py       folder watching (watchdog + polling), auto re-index
      parsers.py       Excel, PPTX, DOCX, PDF, CSV, images/OCR, eml, zip, binaries
      chunker.py       overlapping text chunks
      store.py         SQLite (files, chunks, conversations, messages)
      retriever.py     BM25 keyword search (no external deps)
      indexer.py       parse → chunk → store pipeline
      sync.py          SharePoint folder sync into the knowledge base
    agent/
      llm.py           streaming chat for Azure OpenAI / OpenAI / Anthropic / Ollama
      tools.py         agent tool schemas + handlers
      service.py       agent loop, streaming events, offline intent router
    api/routes.py      REST + WebSocket endpoints
frontend/
  src/                 React + Fluent UI v9 (Copilot-inspired dark/light themes)
```

The UI is built with Microsoft's open-source **Fluent UI v9** design system, styled after the Microsoft Copilot experience: gradient spark identity, left conversation rail, centered chat canvas, pill composer, streaming responses and source chips. Interface icons use **Bootstrap Icons** (bundled locally - no CDN needed); file-type chips in source citations and the knowledge panel get per-type icons and colors.

## Security notes

- `backend/.env` holds the client secret and is **gitignored**; keep it that way. Prefer a certificate credential or Key Vault for production.
- The knowledge index lives in `backend/data/chatui.db` (gitignored).
- Default CORS is open for local development; lock `allow_origins` down before exposing beyond localhost.
