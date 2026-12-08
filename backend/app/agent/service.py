"""Agent service: runs the chat loop, streams events, persists messages."""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator

from ..config import settings
from ..knowledge.retriever import index as retriever_index
from ..knowledge.store import add_message, get_messages
from . import tools as agent_tools
from .llm import LLMError, ToolCall, stream_chat

log = logging.getLogger("chatui.agent")

MAX_STEPS = 6

SYSTEM_PROMPT = """You are ChatUI, a helpful enterprise AI assistant embedded in the user's workspace.

You have tools to work with the user's environment:
- search_knowledge: full-text search over indexed files (the watched local folder plus synced
  SharePoint documents). Prefer this for questions about the user's documents and data.
- list_knowledge_files: see what is currently indexed.
- SharePoint tools: find sites and sync folders of documents into the knowledge base.
- Power BI tools: list workspaces / datasets / reports and run DAX queries (ExecuteQueries API).

Guidelines:
- Ground workspace claims in retrieved content. Cite each supported claim using the exact
  Markdown citation link supplied with the current tool result, such as [1](#source-1).
  Do not invent references or reuse citation numbers from earlier turns.
- When the request lacks a material detail (file, metric, period, or scope), ask one specific
  follow-up question and use the user's next response with the conversation history.
- Use **bold** for the key conclusion or value and *italics* for important named entities.
  Apply emphasis sparingly. For critical caveats, use an IMPORTANT callout.
- If information is missing, say so and suggest which connector could provide it (add files to
  the knowledge folder, sync a SharePoint folder, or query a Power BI dataset).
- For DAX, list datasets first when unsure; use EVALUATE queries like: EVALUATE TOPN(20, 'TableName')
- Use GitHub-flavored markdown. Be concise and concrete.
- The UI renders rich blocks natively — use them when they help:
  - ```chart blocks with JSON: {"type": "bar"|"hbar"|"line"|"area"|"pie"|"donut"|"scatter",
    "title": str, "labels": [...], "series": [{"name": str, "data": [...]}], "stacked": bool}
    (pie/donut need one series; scatter uses "points": [{"x", "y", "series"}]).
    Prefer a chart when the user asks for one or when numeric results (counts, budgets,
    Power BI data) are easier to read visually.
  - ```mermaid blocks for flowcharts, sequence or architecture diagrams when explaining
    a process or system.
  - GitHub-style callouts: > [!NOTE] / [!TIP] / [!IMPORTANT] / [!WARNING] / [!CAUTION]
"""


def title_from(text: str) -> str:
    t = " ".join((text or "").split())
    return (t[:57] + "...") if len(t) > 60 else (t or "New chat")


def run_agent_stream(conversation_id: int, user_message: str) -> Iterator[dict]:
    """Yield events: {'type': delta|tool|tool_result|sources|done|error, ...}"""
    add_message(conversation_id, "user", user_message)
    history = _build_history(conversation_id)
    sources: list[dict] = []
    reply_acc = ""

    if (settings.llm_provider or "offline").strip().lower() == "offline":
        try:
            lookup = user_message
            if len(history) >= 4 and history[-2]["role"] == "assistant" and history[-3]["role"] == "user":
                if history[-2]["content"].endswith(_CLARIFICATION) and not user_message.rstrip().endswith("?"):
                    lookup = f"{history[-3]['content'].rstrip(' ?')} {user_message}"
            for ev in _offline_answer(lookup, sources):
                reply_acc += ev.get("text", "")
                yield ev
        except Exception as exc:  # noqa: BLE001
            log.exception("retrieval engine failed")
            msg = f"\n\n**Retrieval engine error:** {exc}"
            reply_acc += msg
            yield {"type": "delta", "text": msg}
    else:
        try:
            for _step in range(MAX_STEPS):
                text_acc = ""
                tool_calls: list[ToolCall] = []
                for chunk in stream_chat(history, agent_tools.TOOL_SCHEMAS):
                    if "text" in chunk:
                        text_acc += chunk["text"]
                        reply_acc += chunk["text"]
                        yield {"type": "delta", "text": chunk["text"]}
                    if "tool_calls" in chunk:
                        tool_calls = chunk["tool_calls"]
                if not tool_calls:
                    break
                history.append({
                    "role": "assistant",
                    "content": text_acc,
                    "tool_calls": [
                        {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                        for tc in tool_calls
                    ],
                })
                for tc in tool_calls:
                    yield {"type": "tool", "name": tc.name, "arguments": tc.parsed()}
                    result_text, tool_sources = agent_tools.run_tool(tc.name, tc.parsed())
                    citations = []
                    for local_id, source in enumerate(tool_sources, 1):
                        if source not in sources:
                            sources.append(source)
                        index = sources.index(source) + 1
                        citations.append(f"Result [{local_id}] {source['name']} — cite [{index}](#source-{index})")
                    if citations:
                        result_text = "\n".join(citations) + "\n\n" + result_text
                    yield {"type": "tool_result", "name": tc.name, "summary": result_text[:200]}
                    history.append({
                        "role": "tool",
                        "call_id": tc.id,
                        "name": tc.name,
                        "content": result_text[:6000],
                    })
        except LLMError as exc:
            msg = f"\n\n**LLM error:** {exc}"
            reply_acc += msg
            yield {"type": "delta", "text": msg}
        except Exception as exc:  # noqa: BLE001
            log.exception("agent loop failed")
            msg = f"\n\n**Unexpected error:** {exc}"
            reply_acc += msg
            yield {"type": "delta", "text": msg}

    if sources:
        yield {"type": "sources", "sources": sources}

    add_message(conversation_id, "assistant", reply_acc, sources or None)
    yield {"type": "done"}


def _build_history(conversation_id: int) -> list[dict]:
    msgs = get_messages(conversation_id)[-16:]
    history: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in msgs:
        history.append({"role": m["role"], "content": m["content"]})
    return history


# ------------------------------------------------- built-in retrieval mode ---
# Without an LLM key the agent still answers from the knowledge base: it
# scores sentences against the query and composes a cited response.

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "do", "does",
    "did", "what", "which", "when", "who", "how", "why", "where", "tell",
    "about", "for", "from", "in", "on", "of", "to", "and", "or", "my", "me",
    "i", "you", "your", "it", "this", "that", "with", "as", "at", "by", "can",
    "could", "should", "would", "please", "give", "show", "know", "many",
    "much", "there", "their", "have", "has", "had", "any", "into",
}
_NUM_HINTS = {"when", "how", "many", "much", "count", "revenue", "target",
              "budget", "cost", "price", "total", "deadline", "days"}
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_DATE_RE = re.compile(
    r"\b(19|20)\d{2}\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", re.I
)


_CLARIFICATION = "Which metric, project, or document should I look up?"


def _keywords(q: str) -> list[str]:
    return [
        t for t in re.findall(r"[a-z0-9]+", q.lower())
        if t not in _STOPWORDS and (len(t) > 2 or re.fullmatch(r"q[1-4]", t))
    ]


_META_PREFIXES = ("[excel]", "[pdf]", "[powerpoint]", "[image]", "[binary]",
                  "[email]", "[archive]", "[csv]")


def _score_sentence(sent: str, kw: list[str]) -> float:
    low = sent.lower()
    if low.startswith(_META_PREFIXES):
        return -1.0  # parser headers are metadata, not content
    tokens = re.findall(r"[a-z0-9]+", sent.lower())
    normed = {t.rstrip("s") if len(t) > 3 else t for t in tokens}
    hits = sum(1 for k in kw if (k.rstrip("s") if len(k) > 3 else k) in normed)
    if hits == 0:
        return -1.0
    score = float(hits)
    if any(k in _NUM_HINTS for k in kw) and re.search(r"\d", sent):
        score += 1.0  # numeric questions favour numbers
    if "|" in sent:
        score += 0.6  # tabular rows are dense, quotable facts
    if _DATE_RE.search(sent):
        score += 0.5  # dates are usually informative
    if len(sent) > 400:
        score -= 0.5  # very long sentences are less quotable
    return score


def _synthesized_answer(query: str, results: list[dict], sources: list[dict]) -> str:
    kw = _keywords(query)
    topic = " ".join(kw[:6]) if kw else query.strip()[:60]
    blocks: list[tuple[str, list[str], int]] = []
    citation = 1

    for r in results:
        if len(blocks) == 3:
            break
        sentences = [s.strip() for s in _SENT_SPLIT.split(r["text"]) if 12 < len(s.strip()) < 600]
        scored = sorted(
            ((s, _score_sentence(s, kw)) for s in sentences),
            key=lambda t: -t[1],
        )
        picked = [re.sub(r"^[-*•]\s+", "", s) for s, sc in scored if sc > 0][:3]
        if not picked:
            continue
        if r["name"].lower().endswith((".xlsx", ".xls", ".csv", ".tsv")):
            rows = [line for line in r["text"].splitlines() if " | " in line]
            if len(rows) > 1 and rows[0] in picked and not any(row in picked for row in rows[1:]):
                # A matching column label needs a data row to be useful.
                columns = len(rows[0].split(" | "))
                picked.extend(row for row in rows[1:3] if len(row.split(" | ")) == columns)
            if rows and rows[0] in picked:
                picked = [rows[0], *(line for line in picked if line != rows[0])]
        label = f"`{r['name']}`" + (f" ({r['section']})" if r.get("section") else "")
        sources.append({
            "name": r["name"], "section": r.get("section"), "path": r["path"],
            "source_type": r.get("source_type"), "snippet": "\n".join(picked),
        })
        blocks.append((label, picked, citation))
        citation += 1

    if not blocks:
        return ""

    parts = [f"Here's what your indexed files say about **{topic}**:\n"]
    for label, picked, idx in blocks:
        bullets = "\n".join(f"- {s} `[{idx}]`" for s in picked)
        parts.append(f"From {label}:\n{bullets}")
    if len(blocks) > 1:
        parts.append(f"_Based on {len(blocks)} cited excerpts._")
    return "\n\n".join(parts)


_RICH_RENDER_DEMO = '''Here is what the chat canvas can now render natively:

```chart
{
  "type": "bar",
  "title": "Acme project spend - plan vs actual (EUR thousands)",
  "labels": ["Q1", "Q2", "Q3", "Q4"],
  "series": [
    {"name": "Plan", "data": [120, 135, 150, 165]},
    {"name": "Actual", "data": [112, 148, 141, 178]}
  ]
}
```

And a diagram - the knowledge pipeline that powers this app:

```mermaid
flowchart LR
    A[Files & folders] --> B[Parser]
    B --> C[Chunker]
    C --> D[(SQLite + BM25 index)]
    D --> E[Retriever]
    E --> F[Agent]
    F --> G[Answer + sources]
```

> [!TIP]
> With an LLM key configured, the assistant can emit charts and diagrams on its own when a
> question is better answered visually - for example Power BI results or budget breakdowns.

```python
def profit_margin(revenue: float, cost: float) -> float:
    """Return the margin as a percentage."""
    return (revenue - cost) / revenue * 100.0
```

> [!NOTE]
> Supported chart types: `bar`, `hbar`, `line`, `area`, `pie`, `donut` and `scatter`.
> Ask things like *"show a pie chart of X"* or *"draw a diagram of the sync flow"*.
'''

def _offline_answer(user_message: str, sources: list[dict]) -> Iterator[dict]:
    text = _compose_offline(user_message, sources)
    # small typewriter effect
    for piece in re.findall(r"\S+\s*", text):
        yield {"type": "delta", "text": piece}


def _compose_offline(user_message: str, sources: list[dict]) -> str:
    q = user_message.lower().strip()
    footer = ("\n\n_Answered from your indexed files by the built-in retrieval engine - add an "
              "LLM key in **Settings** for full conversational replies._")

    if re.fullmatch(r"search (?:my |the )?knowledge base for[ .?!]*", q):
        listing, _ = agent_tools.run_tool("list_knowledge_files", {})
        return f"{listing}\n\n{_CLARIFICATION}"

    if re.match(r"^(hi|hello|hey|yo|good (morning|afternoon|evening)|howdy)\b", q):
        return (
            "Hello! I'm the **built-in retrieval engine** (no LLM key configured yet), and I can "
            "search your knowledge base and drive your connectors right now. Try:\n\n"
            "- *what are the Q4 revenue targets?* - answered from your indexed files\n"
            "- *what files do you know about?*\n"
            "- *list power bi workspaces*\n"
            "- *find sharepoint sites for <name>*\n"
            "- *sync sharepoint folder <site> <folder>*\n\n"
            "Add an LLM key in **Settings** for full conversational answers."
        )

    if "power bi" in q or "powerbi" in q or "dax" in q:
        try:
            if "report" in q:
                text, _ = agent_tools.run_tool("powerbi_list_reports", {})
            elif "workspace" in q:
                text, _ = agent_tools.run_tool("powerbi_list_workspaces", {})
            else:
                text, _ = agent_tools.run_tool("powerbi_list_datasets", {})
            return text + footer
        except Exception as exc:  # noqa: BLE001
            return f"Power BI call failed: {exc}"

    if re.search(r"\b(chart|diagram|mermaid|graph)\b", q) and re.search(
        r"\b(demo|example|sample|test|show)\b", q
    ):
        return _RICH_RENDER_DEMO + footer

    if "sharepoint" in q:
        match = re.search(r"sync(?: sharepoint)?(?: folder)?\s+(\S+)(?:\s+(.+))?", q)
        if match and "sync" in q:
            site = match.group(1).strip("\"'")
            folder = (match.group(2) or "").strip("\"'")
            text, _ = agent_tools.run_tool(
                "sharepoint_sync_folder", {"site_query": site, "folder_path": folder}
            )
            return text + footer
        site_q = re.search(r"(?:sites?|for|in)\s+(?:named\s+|matching\s+)?[\"']?([\w \-]{2,})[\"']?", q)
        if site_q:
            text, _ = agent_tools.run_tool(
                "sharepoint_search_sites", {"query": site_q.group(1).strip()}
            )
            return text + footer
        return (
            "I can search SharePoint for you. Try: *find sharepoint sites for <name>* or "
            "*sync sharepoint folder <site> <folder>*."
        )

    if "what files" in q or "list files" in q or "knowledge base" in q and "list" in q:
        text, _ = agent_tools.run_tool("list_knowledge_files", {})
        return text + footer

    # Default: knowledge-base search + answer synthesis
    query = re.sub(
        r"^(search(?: (?:the|my))?(?: knowledge(?: base)?)? for|find|look up|tell me about|"
        r"what do you know about|what is|what are|show me|summarize|summary of)\s+",
        "",
        user_message.strip(),
        flags=re.IGNORECASE,
    ).strip(" ?.")
    if not query:
        query = user_message.strip()

    terms = set(_keywords(query))
    if not terms - {"target", "targets", "our", "that", "this", "those", "them", "more", "detail", "details", "numbers", "look", "find", "results"}:
        return _CLARIFICATION
    results = retriever_index.search(" ".join(_keywords(query)), top_k=6)
    synthesized = _synthesized_answer(query, results, sources)
    if synthesized:
        return synthesized + footer

    return (
        "I couldn't find anything about **" + (query or user_message.strip()[:60]) + "** in the "
        "knowledge base.\n\nWays to add knowledge:\n"
        "- drop files into the watched folder (they are indexed automatically)\n"
        "- open **Knowledge sources -> SharePoint** and sync a document folder\n\n"
        + _CLARIFICATION
    )
