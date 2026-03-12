from __future__ import annotations

import asyncio
import os
import queue
import re
import threading
import time

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="GitHub Repo Explainer",
    page_icon="🔍",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 2rem; }
    .stButton>button { width: 100%; }
    .tool-log { font-size: 0.85rem; color: #555; }
    </style>
    """,
    unsafe_allow_html=True,
)


def parse_github_url(url: str) -> tuple[str | None, str | None]:
    url = url.strip().rstrip("/")
    pattern = r"github\.com[/:]([^/\s]+)/([^/\s\.#?]+?)(?:\.git)?(?:[/#?].*)?$"
    match = re.search(pattern, url)
    if match:
        return match.group(1), match.group(2)
    return None, None


async def analyze_repo_async(
    github_url: str,
    anthropic_api_key: str,
    github_token: str,
    progress_queue: queue.Queue,
) -> None:
    import anthropic
    from anthropic.lib.tools.mcp import async_mcp_tool
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    owner, repo = parse_github_url(github_url)

    try:
        env = {**os.environ, "GITHUB_PERSONAL_ACCESS_TOKEN": github_token}
        server_params = StdioServerParameters(
            command="npx",
            args=["-y", "@modelcontextprotocol/server-github"],
            env=env,
        )

        progress_queue.put(("status", "Starting GitHub MCP server via npx..."))

        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_result = await session.list_tools()

                progress_queue.put(
                    (
                        "status",
                        f"Connected to GitHub MCP. {len(tools_result.tools)} tools available.",
                    )
                )

                NEEDED_TOOLS = {
                    "get_file_contents",
                    "list_directory_contents",
                    "get_repository",
                    "search_code",
                }
                mcp_tools = [
                    async_mcp_tool(t, session)
                    for t in tools_result.tools
                    if t.name in NEEDED_TOOLS
                ]

                client = anthropic.AsyncAnthropic(api_key=anthropic_api_key)

                runner = client.beta.messages.tool_runner(
                    model="claude-sonnet-4-6",
                    max_tokens=8192,
                    tools=mcp_tools,
                    messages=[
                        {
                            "role": "user",
                            "content": f"""Analyze the GitHub repository: {github_url}
Owner: {owner}, Repo: {repo}

Use the available GitHub tools to thoroughly explore this repository:
1. Get repository metadata and description
2. Read the README file
3. List the directory/file structure
4. Read key source files to understand the implementation

Then write a comprehensive, well-structured explanation with these sections:

## Overview
What the project does, its primary purpose, and target users.

## Technology Stack
Languages, frameworks, and key dependencies — with brief notes on why each is used.

## Architecture & Structure
Directory layout, how the code is organized, and key design patterns employed.

## Key Components
The most important files, classes, and functions. How they interact and data flows.

## Getting Started
Prerequisites, installation steps, and how to run the project.

## Design Decisions & Patterns
Notable implementation choices, interesting patterns, or clever approaches.

Use clear markdown formatting with headers, bullet points, and code snippets where helpful.""",
                        }
                    ],
                )

                result_text = ""

                async for message in runner:
                    for block in message.content:
                        if not hasattr(block, "type"):
                            continue
                        if block.type == "text" and block.text.strip():
                            result_text = block.text
                        elif block.type == "tool_use":
                            progress_queue.put(("tool", block.name))

                progress_queue.put(("result", result_text))

    except Exception:
        import traceback
        progress_queue.put(("error", traceback.format_exc()))

    finally:
        progress_queue.put(("done", None))


def run_in_thread(
    progress_queue: queue.Queue,
    github_url: str,
    api_key: str,
    github_token: str,
) -> None:
    asyncio.run(analyze_repo_async(github_url, api_key, github_token, progress_queue))


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

st.title("GitHub Repo Explainer")
st.caption("Paste a GitHub URL and let Claude read and explain the entire codebase using GitHub MCP.")

st.divider()

with st.sidebar:
    st.header("Configuration")
    anthropic_key = st.text_input(
        "Anthropic API Key",
        value=os.getenv("ANTHROPIC_API_KEY", ""),
        type="password",
        help="Your Anthropic API key (or set ANTHROPIC_API_KEY env var)",
    )
    github_token = st.text_input(
        "GitHub Personal Access Token",
        value=os.getenv("GITHUB_TOKEN", ""),
        type="password",
        help="Needs repo read access. Create one at github.com/settings/tokens",
    )
    st.divider()
    st.markdown(
        """
**Requirements**
- Python 3.10+
- Node.js & `npx` installed (for the GitHub MCP server)
- Anthropic API key
- GitHub Personal Access Token
"""
    )

col1, col2 = st.columns([4, 1])
with col1:
    github_url = st.text_input(
        "GitHub Repository URL",
        placeholder="https://github.com/owner/repository",
    )
with col2:
    st.markdown("<br>", unsafe_allow_html=True)
    analyze_btn = st.button("Analyze", type="primary", use_container_width=True)

if analyze_btn:
    if not github_url.strip():
        st.error("Please enter a GitHub repository URL.")
        st.stop()

    owner, repo = parse_github_url(github_url)
    if not owner or not repo:
        st.error("Could not parse a valid GitHub repository from that URL.")
        st.stop()

    if not anthropic_key:
        st.error("Anthropic API key is required. Add it in the sidebar.")
        st.stop()

    if not github_token:
        st.error("GitHub token is required. Add it in the sidebar.")
        st.stop()

    st.info(f"Analyzing **{owner}/{repo}** ...")

    progress_queue: queue.Queue = queue.Queue()
    thread = threading.Thread(
        target=run_in_thread,
        args=(progress_queue, github_url, anthropic_key, github_token),
        daemon=True,
    )
    thread.start()

    tools_used: list[str] = []
    result: str | None = None
    error: str | None = None

    with st.status("Analyzing repository with Claude...", expanded=True) as status:
        status_placeholder = st.empty()
        tools_placeholder = st.empty()

        while thread.is_alive() or not progress_queue.empty():
            try:
                item = progress_queue.get(timeout=0.2)
            except queue.Empty:
                time.sleep(0.05)
                continue

            kind = item[0]

            if kind == "status":
                status_placeholder.markdown(f"**{item[1]}**")

            elif kind == "tool":
                tools_used.append(item[1])
                tool_names = " · ".join(
                    f"`{t.replace('_', ' ')}`" for t in tools_used
                )
                tools_placeholder.markdown(f"**GitHub tools called:** {tool_names}")

            elif kind == "result":
                result = item[1]

            elif kind == "error":
                error = item[1]

            elif kind == "done":
                break

        thread.join(timeout=10)

        if error:
            status.update(label="Analysis failed", state="error")
        else:
            status.update(
                label=f"Done — {len(tools_used)} GitHub API call(s) made",
                state="complete",
            )

    if error:
        st.error("Something went wrong during analysis.")
        with st.expander("Error details"):
            st.code(error)

    elif result:
        st.divider()

        header_col, dl_col = st.columns([5, 1])
        with header_col:
            st.subheader(f"Analysis: {owner}/{repo}")
        with dl_col:
            st.download_button(
                label="Download .md",
                data=result,
                file_name=f"{owner}_{repo}_analysis.md",
                mime="text/markdown",
            )

        if tools_used:
            from collections import Counter
            counts = Counter(tools_used)
            with st.expander(f"GitHub API calls ({len(tools_used)} total)"):
                for tool_name, cnt in counts.most_common():
                    st.markdown(f"- **{tool_name.replace('_', ' ').title()}** × {cnt}")

        st.markdown(result)

    else:
        st.warning("Analysis completed but returned no content. Try again.")
