"""Teams package — shared constants and token utilities."""

import json
import os
import urllib.parse
import urllib.request

MSG_BASE = "https://emea.ng.msg.teams.microsoft.com"
AUTHTOKEN_FILE = os.path.expanduser("~/.teams_authtoken")
SUBSTRATE_TOKEN_FILE = os.path.expanduser("~/.teams_substrate_token")


def load_token(path=AUTHTOKEN_FILE):
    raw = open(path).read().strip()
    decoded = urllib.parse.unquote(raw)
    if "=" in decoded and not decoded.startswith("eyJ"):
        return decoded.split("=", 1)[1].split("&")[0]
    return decoded


def get_skype_token(aad_token):
    req = urllib.request.Request(
        "https://teams.microsoft.com/api/authsvc/v1.0/authz",
        data=b"{}",
        method="POST",
        headers={"Authorization": f"Bearer {aad_token}", "Content-Type": "application/json"},
    )
    resp = json.loads(urllib.request.urlopen(req).read())
    return resp["tokens"]["skypeToken"]
