# teams-agent-bridge

Turn Microsoft Teams into a remote interface for your Kiro agent.																																											 

`kiro-teams-skill` lets you send, read, and monitor Teams messages directly from `kiro-cli` — without bot registration, Azure setup, or admin permissions. It bootstraps authentication from your existing Teams browser session and exposes a lightweight CLI for interacting with Teams over the same APIs used by the web client.

The standout capability is **remote agent interaction**: you can chat with your Kiro agent from anywhere using the Teams mobile app. Send a message from your phone, and the skill automatically forwards it to `kiro-cli`, executes the request with full agent/tool access, then posts the response back into Teams.
													   																								  													  

This effectively turns Teams into:

- a mobile front-end for your local AI agent
- a remote command interface for Kiro
- a persistent conversational workspace with session memory

---

## Features

- **Send** — Send messages to users or Teams channels
- **Read** — Read messages from chats or channels
- **Listen Mode** — Monitor a Teams conversation and respond automatically via Kiro
- **Zero Admin Setup** — No Azure app registration or Teams bot required
- **Browser Session Authentication** — Reuses your existing Teams login session
- **Persistent Agent Memory** — Kiro sessions accumulate context across conversations
- **Mobile AI Workflow** — Interact with your local AI agent from anywhere using Teams

---

## Why This Is Interesting

Most Teams integrations require:

- Azure bot registration
- OAuth app setup
- admin approval
- webhook infrastructure
- public endpoints

`kiro-teams-skill` bypasses all of that by leveraging the authenticated Teams browser session already running on your machine.

Combined with `teams-cli listen`, this creates a lightweight AI operations bridge between:

- Microsoft Teams
- your local workstation
- Kiro agents
- developer tools
- automation workflows

You can:

- trigger coding workflows remotely
- query internal systems
- automate operational tasks
- interact with long-running AI agents
- use Teams as a mobile interface for local AI automation

all directly from Teams chat.

## Installation

```bash
cd ~/workspace/teams-skill
./install.sh
```

Or manually:

```bash
uv tool install . --force --reinstall
uv run playwright install chromium
```

## Prerequisites

- WSL2 with mirrored networking (`networkingMode=mirrored` in `.wslconfig`)
- Microsoft Edge installed on Windows host
- Active Teams login in the browser
- Playwright installed (handled by `install.sh`)

## Usage

```bash
# Extract tokens (launches Edge if needed)
teams-cli login

# Send a message to a person
teams-cli send --to "John Smith" --message "Hello"

# Send to a channel by conversation ID
teams-cli send --conv-id "19:abc...@thread.tacv2" --message "Hello"

# Read last 5 messages from a person
teams-cli read --from "John Smith" --count 5

# Read from a channel
teams-cli read --conv-id "19:abc...@thread.tacv2" --count 10

# Listen to a channel and respond via kiro-cli
teams-cli listen
teams-cli listen --interval 10 --agent my-agent
```

## Architecture

```
src/teams/
  __init__.py        Shared constants (MSG_BASE, token paths) and token utilities
  cli.py             Main CLI entry point (login, send, read, listen)
  teams_login.py     Token extraction from Teams browser session via CDP
  teams_read.py      Read messages from conversations
  teams_send.py      People search + message sending
```

## Authentication Flow

1. `teams-cli login` connects to Edge via CDP (port 9222)
2. Extracts `authtoken` cookie from `teams.microsoft.com`
3. Obtains substrate search token via refresh token exchange from localStorage
4. Tokens saved to `~/.teams_authtoken` and `~/.teams_substrate_token`
5. Tokens expire in ~1 hour; auto-refreshed when needed

## Listen Mode

Monitors a Teams channel, pipes your messages to `kiro-cli`, posts responses back. Enables interacting with Kiro from your phone via the Teams app.

### Architecture

```
┌──────────────┐         ┌─────────────────────────────────────────────────┐
│ 📱 Phone     │         │            Your Laptop (WSL2)                   │
│ Teams App    │         │                                                 │
│              │         │  ┌───────────────────────────────────────────┐  │
│ Type message │────────▶│  │           teams-cli listen                │  │
│              │         │  │                                           │  │
│              │         │  │  1. Poll channel (GET /messages)          │  │
│              │         │  │  2. Detect new message                    │  │
│              │         │  │  3. Skip if starts with "Kiro:"          │  │
│              │         │  │  4. Invoke kiro-cli (subprocess)          │  │
│ See reply ◀──│─────────│  │  5. Post "Kiro: <response>" back         │  │
│              │         │  │                                           │  │
│              │         │  └──────────────┬────────────────────────────┘  │
│              │         │                 │                                │
│              │         │                 ▼                                │
│              │         │  ┌───────────────────────────────────────────┐  │
│              │         │  │  kiro-cli chat --no-interactive           │  │
│              │         │  │    --trust-all-tools --resume "msg"       │  │
│              │         │  │                                           │  │
│              │         │  │  Has access to all skills & tools:        │  │
│              │         │  │  • CSP, GitLab, Outlook, SharePoint...    │  │
│              │         │  │  • File system, shell, code search        │  │
│              │         │  │  • Web search, browser automation         │  │
│              │         │  └───────────────────────────────────────────┘  │
│              │         │                                                 │
│              │         │  Tokens: ~/.teams_authtoken                     │
│              │         │          ~/.teams_substrate_token               │
└──────────────┘         └─────────────────────────────────────────────────┘
                                          │
                                          │ REST API (Skype token)
                                          ▼
                         ┌─────────────────────────────────────────────────┐
                         │  Microsoft Teams Cloud                          │
                         │  emea.ng.msg.teams.microsoft.com                │
                         │                                                 │
                         │  GET  /conversations/{id}/messages  ← poll      │
                         │  POST /conversations/{id}/messages  ← respond   │
                         └─────────────────────────────────────────────────┘
```

### How It Works

1. On start, captures the latest message ID as `last_seen`
2. Every N seconds (default 5), polls the channel for the 5 most recent messages
3. Compares message IDs to find messages newer than `last_seen`
4. For each new message:
   - Converts HTML to plain text (strips tags, decodes entities)
   - Skips if content starts with "Kiro:" (its own responses)
   - Invokes `kiro-cli chat --no-interactive --trust-all-tools --resume "<message>"`
   - Strips ANSI escape codes and banner text from kiro-cli output
   - Posts response back to channel as "Kiro: \<response\>"
5. Updates `last_seen` to the newest message ID
6. Auto-refreshes tokens when they expire (~1 hour)
7. Stops gracefully on Ctrl+C

### Session Persistence

- `--resume` loads the most recent kiro-cli session from the working directory
- Each response auto-saves to the session, so context accumulates across messages
- When context window fills (~200K tokens), kiro-cli auto-compacts older messages
- To start fresh, delete the session or run from a different directory

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--conv-id` | Kiro channel | Teams channel conversation ID |
| `--interval` | 5 | Poll interval in seconds |
| `--agent` | default | Kiro agent to use |

### Setup

The default `--conv-id` is hardcoded to the author's channel. **You must replace it with your own channel ID:**

1. Open your Teams channel in the browser
2. Copy the channel URL — it contains something like `19%3Aabc...%40thread.tacv2`
3. URL-decode it to get: `19:abc...@thread.tacv2`
4. Edit `KIRO_CHANNEL` in `src/teams/cli.py`, or always pass `--conv-id` explicitly:

```bash
teams-cli listen --conv-id "19:YOUR_CHANNEL_ID@thread.tacv2"
```

### Latency

Typical end-to-end response time: **8-15 seconds**
- Poll interval: 5s (worst case wait)
- kiro-cli processing: 3-10s (depends on task complexity)

### Requirements

- `kiro-cli` must be in PATH
- Tokens must be valid (auto-refreshed, but needs Edge with Teams open)
- Run from a directory where kiro-cli has the desired agent/context

## Known Limitations

- Tokens expire in ~1 hour; re-login requires active Teams browser session
- Only plain text messages (no HTML/attachments)
- Listen mode requires `kiro-cli` in PATH

## Security Notes

This project reuses the authenticated browser session already present on your local machine.

It does **not**:

- register a Teams bot
- expose public webhooks
- require Azure credentials
- require admin approval

Authentication tokens are stored locally and should be protected appropriately.

---

## Vision

`kiro-teams-skill` demonstrates a lightweight pattern for turning existing collaboration platforms into remote interfaces for local AI agents.

Instead of building:
- web dashboards
- custom mobile apps
- bot infrastructure

you can leverage tools users already have installed — like Teams — as the interaction layer for autonomous developer workflows and AI operations.