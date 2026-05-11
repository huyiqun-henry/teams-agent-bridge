"""Teams CLI — send and read messages via Teams API."""

import argparse
import asyncio
import json
import os
import sys
import re
import time
import urllib.request

from teams import AUTHTOKEN_FILE, MSG_BASE, SUBSTRATE_TOKEN_FILE, get_skype_token, load_token
from teams.teams_login import extract_authtoken
from teams.teams_read import read_messages
from teams.teams_send import _jwt_payload, search_person, send_message


def _token_expired(path):
    """Check if a JWT token file exists and is still valid (with 60s margin)."""
    if not os.path.exists(path):
        return True
    try:
        token = open(path).read().strip()
        # authtoken is URL-encoded with Bearer= prefix — extract the JWT
        if "Bearer" in token or "&" in token:
            import urllib.parse
            token = urllib.parse.unquote(token).split("=", 1)[1].split("&")[0]
        payload = _jwt_payload(token)
        return payload["exp"] < time.time() + 60
    except Exception:
        return True


def _ensure_tokens():
    """Run login if token files are missing or expired."""
    if _token_expired(AUTHTOKEN_FILE) or _token_expired(SUBSTRATE_TOKEN_FILE):
        print("Tokens missing or expired, running login...")
        asyncio.run(extract_authtoken())


def _resolve_conv_id(aad_token, substrate_token, name):
    """Search person by name and return (person_info, conv_id)."""
    person = search_person(substrate_token, name)
    if not person:
        print(f"No results for '{name}'", file=sys.stderr)
        sys.exit(1)
    my_orgid = _jwt_payload(aad_token)["oid"]
    conv_id = f"19:{my_orgid}_{person['orgid']}@unq.gbl.spaces"
    return person, conv_id


def _html_to_text(html):
    """Convert Teams HTML message to readable plain text."""
    s = html
    # Block-level elements → newlines
    s = re.sub(r'<br\s*/?>', '\n', s)
    s = re.sub(r'</p>', '\n', s)
    s = re.sub(r'<p[^>]*>', '', s)
    # Code blocks: extract text, indent
    def _format_code(m):
        code = m.group(1)
        code = re.sub(r'<[^>]+>', '', code)
        code = code.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').replace('&quot;', '"')
        lines = code.split('\n')
        return '\n' + '\n'.join(f'  {l}' for l in lines) + '\n'
    s = re.sub(r'<pre[^>]*><code>(.*?)</code></pre>', _format_code, s, flags=re.DOTALL)
    # Inline code
    s = re.sub(r'<code>(.*?)</code>', r'`\1`', s)
    # Bold/strong
    s = re.sub(r'<(?:strong|b)>(.*?)</(?:strong|b)>', r'*\1*', s)
    # Italic/em
    s = re.sub(r'<(?:em|i)>(.*?)</(?:em|i)>', r'_\1_', s)
    # Emoticons: use alt text
    s = re.sub(r'<img[^>]*alt="([^"]*)"[^>]*/?\s*>', r'\1', s)
    # Strip remaining tags
    s = re.sub(r'<[^>]+>', '', s)
    # Decode entities
    s = s.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').replace('&quot;', '"')
    # Clean up whitespace
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()


def _format_time(ts):
    """Shorten ISO timestamp to local-friendly format."""
    return ts.replace('T', ' ')[:19] if ts else '?'



KIRO_CHANNEL = "19:aEn2DMLTndLOFZALKMPRFJQbyePN_OQl7DvnFRTaoXQ1@thread.tacv2"


def main():
    parser = argparse.ArgumentParser(description="Teams CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("login", help="Extract tokens from Teams browser session")

    p = sub.add_parser("send", help="Send a message to a person or channel")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--to", help="Recipient name as shown in Teams")
    g.add_argument("--conv-id", help="Conversation ID (for channels)")
    p.add_argument("--message", required=True, help="Message text to send")

    p = sub.add_parser("read", help="Read last N messages from a person or channel")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--from", dest="recipient", help="Person name as shown in Teams")
    g.add_argument("--conv-id", help="Conversation ID (for channels)")
    p.add_argument("--count", type=int, default=5, help="Number of messages to read (default: 5)")

    p = sub.add_parser("listen", help="Listen to a Teams channel and respond via kiro-cli")
    p.add_argument("--conv-id", default=KIRO_CHANNEL, help="Channel conversation ID")
    p.add_argument("--interval", type=int, default=5, help="Poll interval in seconds (default: 5)")
    p.add_argument("--agent", help="Kiro agent to use")

    args = parser.parse_args()

    if args.command == "login":
        asyncio.run(extract_authtoken())
        return

    _ensure_tokens()
    aad_token = load_token(AUTHTOKEN_FILE)
    skype_token = get_skype_token(aad_token)
    substrate_token = load_token(SUBSTRATE_TOKEN_FILE)

    if args.command == "send":
        if args.conv_id:
            conv_id = args.conv_id
        else:
            person, conv_id = _resolve_conv_id(aad_token, substrate_token, args.to)
            print(f"Found: {person['name']} ({person['email']})")
        result = send_message(skype_token, conv_id, args.message)
        print(f"Sent. ArrivalTime: {result.get('OriginalArrivalTime')}")

    elif args.command == "read":
        if args.conv_id:
            conv_id = args.conv_id
        else:
            person, conv_id = _resolve_conv_id(aad_token, substrate_token, args.recipient)
            print(f"Messages with {person['name']}:\n")
        messages = read_messages(skype_token, conv_id, args.count)
        for msg in reversed(messages):
            if msg.get("messagetype") not in ("Text", "RichText/Html", "RichText"):
                continue
            sender = msg.get("imdisplayname", msg.get("from", "?"))
            content = _html_to_text(msg.get("content", ""))
            ts = _format_time(msg.get("originalarrivaltime", ""))
            print(f"[{ts}] {sender}: {content}\n")

    elif args.command == "listen":
        from teams.teams_listen import listen

        def _refresh(current_skype_token):
            if _token_expired(AUTHTOKEN_FILE) or _token_expired(SUBSTRATE_TOKEN_FILE):
                _ensure_tokens()
                return get_skype_token(load_token(AUTHTOKEN_FILE))
            return current_skype_token

        listen(skype_token, args.conv_id, args.interval, args.agent, token_refresh_fn=_refresh)


if __name__ == "__main__":
    main()
