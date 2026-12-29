"""Bounded read-only data sources. Runs outside Pi and its home directory."""

import hashlib
import html
import http.client
import ipaddress
import re
import socket
import ssl
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from urllib.parse import urlsplit, quote
from zoneinfo import ZoneInfo

import httpx


class SourceError(Exception):
    pass


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def plain(text, limit):
    return " ".join(html.unescape(text).split())[:limit]


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = None
        self.lines = []

    def handle_starttag(self, tag, attrs):
        if not self.skip and tag in ("script", "style", "noscript", "template", "svg"):
            self.skip = tag

    def handle_endtag(self, tag):
        if tag == self.skip:
            self.skip = None

    def handle_data(self, text):
        if not self.skip and text.strip():
            self.lines.append(" ".join(text.split()))


def page_item(url, query, body):
    parser = PageText()
    parser.feed(body)
    lines = parser.lines
    if not lines:
        raise SourceError("No readable text. Choose a static page.")
    if query:
        lines = [line for line in lines if query.casefold() in line.casefold()]
    text = "\n".join(lines)
    return [
        dict(
            id="page",
            title=url,
            version=digest(text),
            detail=text[:380] or "No matching text.",
        )
    ]


def page_url(url):
    try:
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.hostname
            and parts.port in (None, 443)
            and parts.username is None
            and not parts.fragment
            and not parts.query
            and re.fullmatch(r"[a-z0-9.-]+", parts.hostname)
            and "." in parts.hostname
            and not re.search(r"[\s\\\x00-\x1f]", url)
        ):
            return parts
    except ValueError:
        pass
    raise SourceError(
        "Use a public https:// page without credentials, query or fragment."
    )


def fetch_page(url, query):
    parts = page_url(url)
    host = parts.hostname
    # Validate the actual destination and pin it for this TLS connection.
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in addresses]
    if not ips or any(
        not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips
    ):
        raise SourceError("Only public web pages are supported.")
    conn = http.client.HTTPSConnection(host, timeout=10)
    try:
        with socket.create_connection((str(ips[0]), 443), timeout=10) as sock:
            conn.sock = ssl.create_default_context().wrap_socket(
                sock, server_hostname=host
            )
            conn.request(
                "GET",
                quote(parts.path or "/", safe="/%:@-._~"),
                headers={"User-Agent": "Cloudfolk/0.1"},
            )
            response = conn.getresponse()
            if response.status != 200 or response.headers.get_content_type() not in (
                "text/html",
                "text/plain",
            ):
                raise SourceError(
                    "Use a direct, public HTML or text page. Redirects are disabled."
                )
            data = response.read(2000001)
            if len(data) > 2000000:
                raise SourceError("Choose a page smaller than 2 MB.")
            return page_item(
                url,
                query,
                data.decode(
                    response.headers.get_content_charset() or "utf-8", "replace"
                ),
            )
    finally:
        conn.close()


def google_items(source, query, client, now, grant):
    auth = client.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": grant["client_id"],
            "client_secret": grant["client_secret"],
            "refresh_token": grant["refresh_token"],
            "grant_type": "refresh_token",
        },
    )
    if auth.status_code == 400 and auth.json().get("error") == "invalid_grant":
        raise SourceError("Google authorization expired. Reconnect Google.")
    auth.raise_for_status()
    headers = {"Authorization": "Bearer " + auth.json()["access_token"]}

    def get(url, **params):
        response = client.get(url, params=params, headers=headers)
        response.raise_for_status()
        return response.json()

    result = []

    def summary(row):
        fields = {
            h["name"].lower(): h["value"]
            for h in row.get("payload", {}).get("headers", [])
        }
        return dict(
            id=row["id"],
            version=row["id"],
            title=plain(fields.get("subject") or "(No subject)", 180),
            detail=plain(fields.get("from", "") + " · " + fields.get("date", ""), 240),
        )

    threads = "https://gmail.googleapis.com/gmail/v1/users/me/threads"
    if source == "find_thread":
        matches = get(threads, q=query, maxResults=4, fields="threads/id,nextPageToken")
        for thread in matches.get("threads", []):
            row = get(
                threads + "/" + quote(thread["id"], safe=""),
                format="metadata",
                metadataHeaders=["Subject", "From", "Date"],
                fields="messages(id,payload/headers)",
            )
            if row.get("messages"):
                result.append(dict(summary(row["messages"][-1]), thread=thread["id"]))
        if len(result) == 1 and (
            matches.get("nextPageToken") or len(matches["threads"]) != 1
        ):
            raise SourceError("Multiple conversations match. Narrow the search first.")
    elif source == "replies":
        if not re.fullmatch("[a-fA-F0-9]{1,64}", query):
            raise SourceError("Invalid Gmail conversation.")
        row = get(
            threads + "/" + query,
            format="metadata",
            metadataHeaders=["Subject", "From", "Date"],
            fields="messages(id,labelIds,payload/headers)",
        )
        for message in row.get("messages", []):
            if not set(message.get("labelIds", [])).intersection(
                {"DRAFT", "SENT", "SPAM", "TRASH"}
            ):
                result.append(summary(message))
    elif source == "gmail":
        base = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
        matches = get(base, q=query or "in:inbox", maxResults=10, fields="messages/id")
        for message in matches.get("messages", []):
            key = message["id"]
            row = get(
                base + "/" + quote(key, safe=""),
                format="metadata",
                metadataHeaders=["Subject", "From", "Date"],
                fields="payload/headers",
            )
            result.append(summary(dict(row, id=key)))
    elif source == "calendar":
        events = get(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            **({"q": query} if query else {}),
            timeMin=now.isoformat(),
            timeMax=(now + timedelta(days=7)).isoformat(),
            singleEvents="true",
            orderBy="startTime",
            maxResults=20,
            fields="timeZone,items(id,summary,start,end,location,status)",
        )
        for event in events.get("items", []):
            if event.get("status") == "cancelled":
                continue

            def at(value):
                return value.get("dateTime") or value["date"]

            end = datetime.fromisoformat(at(event["end"]))
            if not end.tzinfo:
                end = end.replace(tzinfo=ZoneInfo(events.get("timeZone", "UTC")))
            title = plain(event.get("summary") or "(Busy)", 180)
            detail = at(event["start"]) + " → " + at(event["end"])
            if event.get("location"):
                detail += " · " + plain(event["location"], 120)
            result.append(
                dict(
                    id=event["id"],
                    version={
                        "end": int(end.timestamp()),
                        "hash": digest(title + detail),
                    },
                    title=title,
                    detail=detail,
                )
            )
    else:
        raise SourceError("Unsupported Google source.")
    return result


def fetch(source, query, url, grant=None):
    try:
        if source == "web":
            return fetch_page(url, query)
        if not grant:
            raise SourceError("Connect Google to continue.")
        with httpx.Client(timeout=6, trust_env=False) as client:
            return google_items(
                source, query, client, datetime.now(timezone.utc), grant
            )
    except SourceError:
        raise
    except httpx.HTTPStatusError as exc:
        raise SourceError(
            f"Google returned HTTP {exc.response.status_code}. Check access and API quotas."
        ) from None
    except Exception:
        raise SourceError(
            "Unable to read this source. Check the connection and retry."
        ) from None
