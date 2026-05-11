"""Read messages from a Teams conversation."""

import json
import urllib.request

from teams import MSG_BASE


def read_messages(skype_token, conv_id, count=5):
    """Read last N messages from a conversation."""
    req = urllib.request.Request(
        f"{MSG_BASE}/v1/users/ME/conversations/{conv_id}/messages?pageSize={count}&view=msnp24Equivalent",
        headers={"Authentication": f"skypetoken={skype_token}"},
    )
    resp = json.loads(urllib.request.urlopen(req).read())
    return resp.get("messages", [])
