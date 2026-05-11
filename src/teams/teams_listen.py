"""Listen to a Teams channel and respond via kiro-cli."""

import os
import re
import subprocess
import time

from teams import AUTHTOKEN_FILE, get_skype_token, load_token
from teams.teams_read import read_messages
from teams.teams_send import send_message


def _html_to_text(html):
    """Convert Teams HTML message to readable plain text."""
    s = html
    s = re.sub(r'<br\s*/?>', '\n', s)
    s = re.sub(r'</p>', '\n', s)
    s = re.sub(r'<p[^>]*>', '', s)

    def _format_code(m):
        code = re.sub(r'<[^>]+>', '', m.group(1))
        code = code.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').replace('&quot;', '"')
        return '\n' + '\n'.join(f'  {l}' for l in code.split('\n')) + '\n'

    s = re.sub(r'<pre[^>]*><code>(.*?)</code></pre>', _format_code, s, flags=re.DOTALL)
    s = re.sub(r'<code>(.*?)</code>', r'`\1`', s)
    s = re.sub(r'<(?:strong|b)>(.*?)</(?:strong|b)>', r'*\1*', s)
    s = re.sub(r'<(?:em|i)>(.*?)</(?:em|i)>', r'_\1_', s)
    s = re.sub(r'<img[^>]*alt="([^"]*)"[^>]*/?\s*>', r'\1', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = s.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').replace('&quot;', '"')
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()


def _format_time(ts):
    return ts.replace('T', ' ')[:19] if ts else '?'


def _invoke_kiro(content, agent=None):
    """Run kiro-cli and return the response text."""
    cmd = ["kiro-cli", "chat", "--no-interactive", "--trust-all-tools", "--resume"]
    if agent:
        cmd += ["--agent", agent]
    cmd.append(content)
    env = os.environ.copy()
    env["KIRO_LOG_NO_COLOR"] = "1"
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
        raw = re.sub(r'\x1b\[[0-9;]*m', '', result.stdout)
        lines = [l for l in raw.strip().splitlines()
                 if l.strip() and not l.startswith("WARNING")
                 and not l.startswith("All tools are now trusted")
                 and not l.startswith("Agents can sometimes")
                 and not l.startswith("Learn more at")]
        response = "\n".join(lines).strip()
        if response.startswith("> "):
            response = response[2:]
        return response or "(no response)"
    except subprocess.TimeoutExpired:
        return "(timed out)"
    except Exception as e:
        return f"(error: {e})"


def listen(skype_token, conv_id, interval=5, agent=None, token_refresh_fn=None):
    """Poll a Teams channel and respond to new messages via kiro-cli."""
    print(f"Monitoring channel: {conv_id}", flush=True)
    print(f"Poll interval: {interval}s — Ctrl+C to stop\n", flush=True)

    msgs = read_messages(skype_token, conv_id, 1)
    last_seen = msgs[0].get("id") if msgs else None

    try:
        while True:
            time.sleep(interval)

            if token_refresh_fn:
                skype_token = token_refresh_fn(skype_token)

            msgs = read_messages(skype_token, conv_id, 5)
            new_msgs = []
            for msg in msgs:
                if msg.get("id") == last_seen:
                    break
                new_msgs.append(msg)

            for msg in reversed(new_msgs):
                if msg.get("messagetype") not in ("Text", "RichText/Html", "RichText"):
                    continue
                content = _html_to_text(msg.get("content", ""))
                if not content or content.startswith("Kiro:"):
                    continue

                sender = msg.get("imdisplayname", "?")
                print(f"[{_format_time(msg.get('originalarrivaltime',''))}] {sender}: {content}", flush=True)

                response = _invoke_kiro(content, agent)

                reply = f"Kiro: {response}"
                send_message(skype_token, conv_id, reply)
                print(f"  → Kiro: {response[:100]}{'...' if len(response) > 100 else ''}\n", flush=True)

            if new_msgs:
                last_seen = new_msgs[0].get("id")
    except KeyboardInterrupt:
        print("\nMonitor stopped.")
