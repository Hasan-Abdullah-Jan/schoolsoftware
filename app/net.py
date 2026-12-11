"""Outgoing HTTPS calls, working both under normal Python and inside Cloudflare Workers."""
import asyncio
import json
import urllib.error
import urllib.parse
import urllib.request

from app.config import ON_CLOUDFLARE


async def post_form(url: str, data: dict, timeout: int = 15) -> tuple[int, dict]:
    body = urllib.parse.urlencode(data)
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    if ON_CLOUDFLARE:
        from workers import fetch   # the Workers runtime's own fetch()
        r = await fetch(url, method="POST", body=body, headers=headers)
        text = await r.text()
        status = r.status
    else:
        def call():
            req = urllib.request.Request(url, data=body.encode(), headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return resp.status, resp.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()
        status, text = await asyncio.to_thread(call)
    try:
        return status, json.loads(text or "{}")
    except ValueError:
        return status, {}
