"""Send a Teams message to a person by name or conversation ID."""

import argparse
import base64
import json
import sys
import time
import urllib.request
import uuid

from teams import AUTHTOKEN_FILE, MSG_BASE, SUBSTRATE_TOKEN_FILE, get_skype_token, load_token


def _jwt_payload(token):
    p = token.split(".")[1]
    p += "=" * (-len(p) % 4)
    return json.loads(base64.b64decode(p))


def search_person(substrate_token, name):
    body = json.dumps({
        "EntityRequests": [{
            "Query": {"QueryString": name, "DisplayQueryString": name},
            "EntityType": "People", "Size": 5,
            "Fields": ["DisplayName", "MRI", "EmailAddresses", "ExternalDirectoryObjectId"],
            "Filter": {"And": [
                {"Or": [{"Term": {"PeopleType": "Person"}}]},
                {"Or": [{"Term": {"PeopleSubtype": "OrganizationUser"}}]},
            ]},
        }],
        "Scenario": {"Name": "peoplepicker.newChat"},
        "Cvid": str(uuid.uuid4()),
    }).encode()
    req = urllib.request.Request(
        "https://substrate.office.com/search/api/v1/suggestions?scenario=peoplepicker.newChat",
        data=body, method="POST",
        headers={"Authorization": f"Bearer {substrate_token}", "Content-Type": "application/json"},
    )
    suggestions = json.loads(urllib.request.urlopen(req).read()).get("Groups", [{}])[0].get("Suggestions", [])
    if not suggestions:
        return None
    s = suggestions[0]
    return {"name": s["DisplayName"], "mri": s["MRI"], "orgid": s["ExternalDirectoryObjectId"],
            "email": (s.get("EmailAddresses") or [None])[0]}


def create_chat(skype_token, my_orgid, their_orgid, topic=None):
    props = {"threadType": "chat"}
    if topic:
        props["topic"] = topic
    body = json.dumps({
        "members": [
            {"id": f"8:orgid:{my_orgid}", "role": "User"},
            {"id": f"8:orgid:{their_orgid}", "role": "User"},
        ],
        "properties": props,
    }).encode()
    req = urllib.request.Request(
        f"{MSG_BASE}/v1/threads", data=body, method="POST",
        headers={"Authentication": f"skypetoken={skype_token}", "Content-Type": "application/json"},
    )
    resp = urllib.request.urlopen(req)
    loc = resp.headers.get("Location", "")
    return loc.rsplit("/", 1)[-1] if loc else json.loads(resp.read()).get("id")


def send_message(skype_token, conv_id, text):
    msg = {"content": text, "messagetype": "Text", "contenttype": "text",
           "clientmessageid": str(int(time.time() * 1000))}
    req = urllib.request.Request(
        f"{MSG_BASE}/v1/users/ME/conversations/{conv_id}/messages",
        data=json.dumps(msg).encode(), method="POST",
        headers={"Authentication": f"skypetoken={skype_token}", "Content-Type": "application/json"},
    )
    return json.loads(urllib.request.urlopen(req, timeout=15).read())


def main():
    parser = argparse.ArgumentParser(description="Send a Teams message")
    parser.add_argument("message", help="Message text")
    parser.add_argument("--name", help="Recipient full name (searches via substrate)")
    parser.add_argument("--conv-id", help="Conversation ID (direct)")
    parser.add_argument("--topic", help="Chat name/topic (only for new chats)")
    args = parser.parse_args()

    aad_token = load_token(AUTHTOKEN_FILE)
    skype_token = get_skype_token(aad_token)

    if args.name:
        substrate_token = open(SUBSTRATE_TOKEN_FILE).read().strip()
        person = search_person(substrate_token, args.name)
        if not person:
            print(f"No results for '{args.name}'", file=sys.stderr)
            sys.exit(1)
        print(f"Found: {person['name']} ({person['email']})")
        my_orgid = _jwt_payload(aad_token)["oid"]
        conv_id = f"19:{my_orgid}_{person['orgid']}@unq.gbl.spaces"
    elif args.conv_id:
        conv_id = args.conv_id
    else:
        parser.error("provide --name or --conv-id")

    result = send_message(skype_token, conv_id, args.message)
    print(f"Sent. ArrivalTime: {result.get('OriginalArrivalTime')}")


if __name__ == "__main__":
    main()
