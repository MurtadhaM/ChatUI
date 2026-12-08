# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Everyone in the tenant, self-serve (confirmed by owner). Primary situation: an employee at their Windows desk wants an answer grounded in the organization's own material — SharePoint documents, Power BI data, and files in shared/watched folders — and asks ChatUI instead of hunting across systems. No admin intermediary is required for day-to-day use; connecting a knowledge folder or syncing a SharePoint folder is a self-serve action.

## Product Purpose

ChatUI is an enterprise knowledge assistant: a Copilot-style chat that answers questions from the organization's indexed files and live connectors, with citations back to source files. Success means a user asks a real question and gets a correct, sourced answer without leaving the app.

## Positioning

One window that unifies SharePoint, Power BI, and local file knowledge with cited, streamed answers. A generic chatbot cannot truthfully claim: service-principal connectors into the tenant's own Graph/Power BI data, a watched folder that re-indexes as files change, parsers for Excel/PowerPoint/Word/PDF/images/binaries, and a built-in retrieval engine that works with no LLM key.

## Operating Context

Runs as a locally-hosted or intranet FastAPI backend serving a React SPA. Authentication is Entra ID single sign-on (OIDC, required). Data stays in-tenant: SQLite index on the host, connectors talk to Microsoft Graph and Power BI with app-only credentials. Primary browsers: desktop Edge/Chrome on Windows. Markdown and DAX result tables appear in answers.

## Capabilities and Constraints

- Streaming chat (WebSocket) with conversation history and source citations.
- Watched knowledge folder: add/change/delete files re-index automatically.
- Parsers: Excel (.xlsx/.xls/.csv), PowerPoint, Word, PDF, images (metadata + OCR when Tesseract exists), email, zip, text/code, unknown binaries.
- SharePoint: site search, drive browsing, folder sync into the knowledge base.
- Power BI: workspaces, datasets, reports, DAX via ExecuteQueries.
- Answer engines, pluggable: built-in retrieval engine (default, no key), Azure OpenAI, OpenAI, Anthropic, Ollama.
- Constraint: the current tenant has no SharePoint Online license — SharePoint surfaces must explain this precisely until licensing changes. Power BI requires admin-side workspace access.
- Constraint: signed-in-only; all /api and /ws routes require a session.

## Brand Commitments

None recorded. The owner left visual direction undecided (2026-12-08); the incumbent implementation carries an indigo "aurora" identity which future work may preserve, evolve, or replace — that decision belongs to new-work, not this record.

## Evidence on Hand

Sample knowledge corpus lives at `backend/knowledge/` (xlsx, pptx, docx, pdf, csv, png, txt, md) used for end-to-end verification. No customer testimonials, benchmarks, or marketing claims exist; future work must not fabricate any.

## Product Principles

1. Answers show their sources — every substantive claim is traceable to a file.
2. The organization's data stays in the tenant.
3. Self-serve: drop files in a folder, get value in minutes, no admin ceremony.
4. Precision over flash — this is a tool people trust with real questions.
5. Degrade gracefully — every connector error explains itself and names the fix.

## Accessibility & Inclusion

Desktop-first but responsive to mobile widths; full keyboard operability and visible focus; respects `prefers-reduced-motion`; dark and light themes both maintained.
