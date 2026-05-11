"""Extract Teams authtoken cookie via browser CDP and save to file."""

import asyncio
import os
import subprocess
import sys
import time

import requests
from playwright.async_api import async_playwright

CDP_PORT = 9222
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"
TEAMS_URL = "https://teams.microsoft.com/v2/"
OUTPUT_FILE = os.path.expanduser("~/.teams_authtoken")
SUBSTRATE_TOKEN_FILE = os.path.expanduser("~/.teams_substrate_token")


def _ensure_browser():
    """Return True if we launched the browser, False if it was already running."""
    try:
        requests.get(f"{CDP_URL}/json", timeout=2)
        return False
    except Exception:
        pass
    subprocess.run(["powershell.exe", "-Command", "Stop-Process -Name msedge -Force -ErrorAction SilentlyContinue"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    for p in [
        "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "/mnt/c/Program Files/Microsoft/Edge/Application/msedge.exe",
    ]:
        if os.path.exists(p):
            subprocess.Popen([p, TEAMS_URL, f"--remote-debugging-port={CDP_PORT}", "--remote-allow-origins=*"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(10):
                time.sleep(1)
                try:
                    requests.get(f"{CDP_URL}/json", timeout=2)
                    return True
                except Exception:
                    pass
            print("Browser launched but CDP not responding.")
            sys.exit(1)
    print("Edge not found.")
    sys.exit(1)


async def extract_authtoken():
    launched = _ensure_browser()
    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(CDP_URL)
    ctx = browser.contexts[0] if browser.contexts else await browser.new_context()

    # Ensure Teams is open
    teams_page = None
    for p in ctx.pages:
        if "teams.microsoft.com" in p.url:
            teams_page = p
            break
    if not teams_page:
        teams_page = await ctx.new_page()
        await teams_page.goto(TEAMS_URL, wait_until="domcontentloaded")
        await teams_page.wait_for_timeout(5000)

    cookies = await ctx.cookies()
    auth_cookie = next((c for c in cookies if c["name"] == "authtoken" and c["domain"] == "teams.microsoft.com"), None)

    if not auth_cookie:
        await pw.stop()
        print("authtoken cookie not found. Make sure you're logged into Teams.")
        sys.exit(1)

    out = os.path.abspath(OUTPUT_FILE)
    with open(out, "w") as f:
        f.write(auth_cookie["value"])
    print(f"authtoken saved to {out}")

    # Get substrate search token via refresh token exchange
    substrate_result = await teams_page.evaluate('''async () => {
        // Find any refresh token in localStorage
        let rt = null, clientId = null, tenant = null;
        const rtKeys = [];
        for (let i = 0; i < localStorage.length; i++) {
            const k = localStorage.key(i);
            if (k.includes("refreshtoken")) rtKeys.push(k);
        }
        if (rtKeys.length === 0) return {error: "no refreshtoken keys in localStorage"};

        for (const k of rtKeys) {
            try {
                const v = JSON.parse(localStorage.getItem(k));
                if (v.secret && v.clientId && v.homeAccountId) {
                    rt = v.secret;
                    clientId = v.clientId;
                    tenant = v.homeAccountId.split(".")[1];
                    break;
                }
            } catch(e) {}
        }
        if (!rt) return {error: `found ${rtKeys.length} refreshtoken keys but none had secret/clientId/homeAccountId`};

        const body = new URLSearchParams({
            grant_type: "refresh_token", client_id: clientId, refresh_token: rt,
            scope: "https://substrate.office.com/search/.default",
        });
        const resp = await fetch(
            "https://login.microsoftonline.com/" + tenant + "/oauth2/v2.0/token",
            {method: "POST", headers: {"Content-Type": "application/x-www-form-urlencoded"}, body: body}
        );
        const data = await resp.json();
        if (data.access_token) return {token: data.access_token};
        return {error: `token exchange failed: ${data.error} - ${data.error_description}`, clientId: clientId};
    }''')
    await pw.stop()

    if substrate_result and substrate_result.get("token"):
        sout = os.path.abspath(SUBSTRATE_TOKEN_FILE)
        with open(sout, "w") as f:
            f.write(substrate_result["token"])
        print(f"substrate search token saved to {sout}")
    else:
        err = substrate_result.get("error", "unknown") if substrate_result else "evaluate returned null"
        print(f"Warning: could not obtain substrate search token: {err}")

    if launched:
        subprocess.run(["powershell.exe", "-Command", "Stop-Process -Name msedge -Force -ErrorAction SilentlyContinue"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("Browser closed.")


if __name__ == "__main__":
    asyncio.run(extract_authtoken())
