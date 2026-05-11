---
name: teams-messaging
description: Send and read messages via Microsoft Teams API, and listen to a channel for kiro-cli interaction
---

### Send message
**Purpose:** Send a chat message to a person or channel in Microsoft Teams

**Command:**
```bash
teams-cli send --to "<recipient_name>" --message "<message_text>"
teams-cli send --conv-id "<conversation_id>" --message "<message_text>"
```

**Parameters:**
- `--to`: Recipient's display name (mutually exclusive with --conv-id)
- `--conv-id`: Conversation/channel ID (mutually exclusive with --to)
- `--message`: Message text to send (required)

### Read messages
**Purpose:** Read the last N messages from a chat or channel

**Command:**
```bash
teams-cli read --from "<person_name>" --count <number>
teams-cli read --conv-id "<conversation_id>" --count <number>
```

**Parameters:**
- `--from`: Person's display name (mutually exclusive with --conv-id)
- `--conv-id`: Conversation/channel ID (mutually exclusive with --from)
- `--count`: Number of messages to read (default: 5)

### Listen to channel
**Purpose:** Continuously poll a Teams channel for new messages, pipe them to kiro-cli, and post responses back prefixed with "Kiro:"

**Command:**
```bash
teams-cli listen
teams-cli listen --conv-id "<channel_id>" --interval 5 --agent my-agent
```

**Parameters:**
- `--conv-id`: Channel conversation ID (default: Kiro channel)
- `--interval`: Poll interval in seconds (default: 5)
- `--agent`: Kiro agent to use (optional)

**Behavior:**
- Polls the channel every N seconds for new messages
- Skips messages starting with "Kiro:" (its own responses)
- Passes each new message to `kiro-cli chat --no-interactive --trust-all-tools --resume`
- Posts the response back prefixed with "Kiro:"
- Handles token refresh automatically
- Stop with Ctrl+C
