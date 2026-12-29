"""Say what Claude is doing, from the events `claude -p` sends, so a long wait isn't a blank one."""

import urllib.parse

WIDEST = 70


def _short(words: str) -> str:
    words = " ".join(str(words).split())
    return words if len(words) <= WIDEST else words[:WIDEST - 3] + "..."


def _tool(name: str, given: dict) -> str:
    if name == "StructuredOutput":
        return ""  # announced as it starts, as "Writing it up"
    if name == "WebSearch":
        return f"Searching the web: {given.get('query', '')}"
    if name == "WebFetch":
        url = str(given.get("url", ""))
        return f"Reading {urllib.parse.urlparse(url).netloc or url}"
    if name == "ToolSearch":
        return "Finding the right tool"
    if name.startswith("mcp__"):
        app, _, action = name[len("mcp__"):].partition("__")
        app = app.removeprefix("claude_ai_").replace("_", " ")
        action = action.removeprefix(f"{app.lower()}-")  # "Notion: search", not twice
        about = given.get("query") or given.get("title") or ""
        return f"{app}: {action.replace('-', ' ').replace('_', ' ')} {about}"
    return f"Using {name}"


def read(event: dict) -> list[str]:
    """The steps an event starts, oldest first. Most events start none."""
    if event.get("parent_tool_use_id"):
        return []
    if event.get("type") == "assistant":
        blocks = event.get("message", {}).get("content", [])
        found = [_tool(b.get("name", ""), b.get("input", {}))
                 for b in blocks if b.get("type") == "tool_use"]
        return [_short(words) for words in found if words]
    inner = event.get("event", {})
    if event.get("type") != "stream_event" or inner.get("type") != "content_block_start":
        return []
    block = inner.get("content_block", {})
    if block.get("type") == "thinking":
        return ["Thinking it through"]
    if block.get("type") == "text":
        return ["Writing the reply"]
    if block.get("type") == "tool_use" and block.get("name") == "StructuredOutput":
        return ["Writing it up"]
    return []
