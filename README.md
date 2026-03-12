# GitHub Repo Explainer

An AI-powered web app that reads any GitHub repository through the GitHub MCP server and produces a comprehensive explanation using Claude Opus 4.6.

## Features

- Connects to GitHub via the official [GitHub MCP server](https://github.com/modelcontextprotocol/servers/tree/main/src/github)
- Claude autonomously explores the repo: reads the README, lists files, reads source code
- Live progress: shows each GitHub API call as it happens
- Produces a structured Markdown analysis (Overview, Tech Stack, Architecture, Key Components, Getting Started, Design Decisions)
- Download the analysis as a `.md` file

## Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.10+ | Required by `anthropic[mcp]` |
| Node.js + `npx` | Used to run the GitHub MCP server |
| Anthropic API key | [console.anthropic.com](https://console.anthropic.com) |
| GitHub Personal Access Token | Needs `repo` read scope |

## Setup

```bash
cd repo-explainer

# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Copy and fill in credentials
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY and GITHUB_TOKEN

# 3. Run the app
streamlit run app.py
```

The app opens at `http://localhost:8501`.

## Usage

1. Enter your API keys in the sidebar (or pre-fill via `.env`)
2. Paste any GitHub repository URL (e.g. `https://github.com/anthropics/anthropic-sdk-python`)
3. Click **Analyze**
4. Watch Claude call GitHub tools in real time, then read the full analysis

## GitHub Token

Create one at <https://github.com/settings/tokens>:

- **Classic token**: enable the `repo` scope (read-only is fine)
- **Fine-grained token**: grant "Contents" and "Metadata" read permissions for the target repos
