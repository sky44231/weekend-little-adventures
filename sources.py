import json
import os
import time
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from page_reader import Reader
from requests.adapters import HTTPAdapter
from urllib3.exceptions import NameResolutionError, ConnectTimeoutError, ReadTimeoutError
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
AGENT = "WeekendLittleAdventuresBot"
TITLE_HINT = re.compile(r"活動|行事曆|報名|親子|講座|手作|市集|展演|展覽|events?|agenda", re.I)
DATE_HINT = re.compile(r"(?:20\d{2}|11\d)[年./-]\s*\d{1,2}|\d{1,2}\s*月\s*\d{1,2}\s*日|\d{1,2}/\d{1,2}")
BLOCK_HINT = re.compile(r"just a moment|access denied|verify you are human|making sure you.re not a bot|checking your browser|anubis|登入後才能", re.I)
MAX_BYTES = 1_000_000


def canonical(value):
    parts = urlsplit(value)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(),
                       parts.path.rstrip("/"), parts.query, ""))


def load_sources():
    catalog = json.loads((ROOT / "research/activity-sources.json").read_text(encoding="utf-8"))
    unique = {}
    keywords = {}
    for city, rows in catalog["sources"].items():
        keywords[city] = 0
        for row in rows:
            value = row.get("url")
            if not value:
                keywords[city] += 1
                continue
            key = canonical(value)
            entry = unique.setdefault(key, {"url": value, "cities": [], "names": []})
            if city not in entry["cities"]:
                entry["cities"].append(city)
            if row["name"] not in entry["names"]:
                entry["names"].append(row["name"])
    return list(unique.values()), keywords


def load_page(session, url):
    with session.get(url, timeout=(10, 20), stream=True) as response:
        response.raise_for_status()
        kind = response.headers.get("Content-Type", "").lower()
        if "html" not in kind and "text/plain" not in kind:
            raise ValueError("unsupported_content")
        chunks = bytearray()
        for chunk in response.iter_content(16_384):
            chunks.extend(chunk)
            if len(chunks) >= MAX_BYTES:
                break
        return response.url, bytes(chunks[:MAX_BYTES])


def domain(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def origin(url):
    location = urlsplit(url)
    return location.scheme, location.netloc.lower()


def robots_for(session, url):
    scheme, netloc = origin(url)
    robots_url = urlunsplit((scheme, netloc, "/robots.txt", "", ""))
    parser = RobotFileParser()
    try:
        _, body = load_page(session, robots_url)
    except requests.HTTPError as error:
        if error.response.status_code in {404, 410}:
            parser.allow_all = True
            return parser
        raise
    parser.parse(body.decode("utf-8", errors="replace").splitlines())
    return parser


def inspect_page(body, url, allow_thin=False):
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        reader = Reader()
        try:
            html = body.decode("utf-8-sig")
        except UnicodeDecodeError:
            html = body.decode("cp950", errors="replace")
        reader.feed(html)
        title, content, items = " ".join(reader.title), " ".join(reader.words), reader.anchors
    else:
        soup = BeautifulSoup(body, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        for tag in soup(["script", "style", "noscript", "svg", "footer"]):
            tag.decompose()
        region = soup.find("main") or soup.find("article") or soup.body or soup
        content = " ".join(region.stripped_strings)
        if len(content) < 40 and soup.body:
            content = " ".join(soup.body.stripped_strings)
        items = [(a["href"], a.get_text(" ", strip=True)) for a in soup.find_all("a", href=True)]
    if "/.within.website/" in urlsplit(url).path or BLOCK_HINT.search(title + " " + content[:250]) or re.search(r"404 not found|page not found|找不到網頁", title, re.I):
        raise ValueError("access_wall_or_missing")
    anchors = {}
    for href, label in items:
        target = canonical(urljoin(url, href))
        if (not label or not TITLE_HINT.search(label + " " + urlsplit(target).path)
                or domain(target) != domain(url) or urlsplit(target).scheme != "https"
                or target == canonical(url)):
            continue
        if re.search(r"\.(?:pdf|jpg|png|zip|docx?)(?:$|\?)", target, re.I):
            continue
        anchors.setdefault(target, label)
    ordered = sorted(anchors, key=lambda link: (
        bool(DATE_HINT.search(anchors[link])),
        bool(TITLE_HINT.search(anchors[link])),
    ), reverse=True)
    if len(content) < 40 and not allow_thin:
        raise ValueError("insufficient_text")
    return title, content, ordered


def fetch_failure_reason(error):
    """Classify wrapped transport errors without logging raw request details."""
    pending = [error]
    visited = set()
    reasons = set()
    while pending:
        current = pending.pop()
        if not isinstance(current, BaseException) or id(current) in visited:
            continue
        visited.add(id(current))
        if isinstance(current, (socket.gaierror, NameResolutionError)):
            reasons.add("dns_resolution")
        elif isinstance(current, ssl.SSLCertVerificationError):
            reasons.add("certificate_verification")
        elif isinstance(current, ConnectionRefusedError):
            reasons.add("connection_refused")
        elif isinstance(current, ConnectionResetError):
            reasons.add("connection_reset")
        elif isinstance(current, (requests.exceptions.ConnectTimeout, ConnectTimeoutError)):
            reasons.add("connect_timeout")
        elif isinstance(current, (requests.exceptions.ReadTimeout, ReadTimeoutError)):
            reasons.add("read_timeout")
        elif isinstance(current, (requests.exceptions.SSLError, ssl.SSLError)):
            reasons.add("tls_error")
        pending.extend((current.__cause__, current.__context__, getattr(current, "reason", None)))
        pending.extend(current.args)
    priority = ("dns_resolution", "certificate_verification", "connection_refused", "connection_reset",
                "read_timeout", "connect_timeout", "tls_error")
    return next((reason for reason in priority if reason in reasons), "transport_error")


def load_allowed_page(session, url, rules=None):
    """Check robots on every navigation, including redirects. Never cross domains implicitly."""
    start = domain(url)
    for _ in range(6):
        if urlsplit(url).scheme != "https" or domain(url) != start:
            raise ValueError("redirect_outside_origin")
        policy = rules or robots_for(session, url)
        if not policy.can_fetch(AGENT, url):
            raise ValueError("robots_disallowed")
        with session.get(url, timeout=(10, 20), stream=True, allow_redirects=False) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                rules = None
                continue
            response.raise_for_status()
            kind = response.headers.get("Content-Type", "").lower()
            if "html" not in kind and "text/plain" not in kind:
                raise ValueError("unsupported_content")
            body = bytearray()
            for chunk in response.iter_content(16384):
                body.extend(chunk)
                if len(body) >= MAX_BYTES:
                    break
            return response.url, bytes(body[:MAX_BYTES])
    raise ValueError("redirect_limit")


def recovery_urls(record):
    """Retry genuine transport failures or obsolete/thin paths, never denial/rate limits."""
    url = record["url"]
    p = urlsplit(url)
    reason = record.get("failure_reason")
    if reason in {"dns_resolution", "certificate_verification", "connect_timeout", "read_timeout", "connection_reset"} and p.hostname and not p.port:
        host = p.hostname[4:] if p.hostname.startswith("www.") else "www." + p.hostname
        return [urlunsplit(p._replace(netloc=host))]
    if record["stage"] == "entry" and record["status"] in {"http_404", "insufficient_text"} and p.path not in {"", "/"}:
        return [urlunsplit(p._replace(path="/", query="", fragment=""))]
    return []


def render_public_page(url, rules):
    """Render only allowlisted public thin pages after a successful HTTP fetch."""
    if not rules.can_fetch(AGENT, url):
        raise ValueError("robots_disallowed")
    from playwright.sync_api import sync_playwright
    allowed = origin(url)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context(user_agent=AGENT, ignore_https_errors=False,
                                          service_workers="block", accept_downloads=False)
            def route_request(route):
                request = route.request
                if (request.method != "GET" or origin(request.url) != allowed
                        or not rules.can_fetch(AGENT, request.url)
                        or request.resource_type in {"image","media","font"}):
                    route.abort()
                else:
                    route.continue_()
            context.route("**/*", route_request)
            page = context.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=20000)
            if not response or response.status != 200 or origin(page.url) != allowed:
                raise ValueError("render_http_or_redirect")
            page.wait_for_timeout(1800)
            body = page.content().encode("utf-8")
            if len(body) > MAX_BYTES:
                raise ValueError("render_too_large")
            return page.url, body
        finally:
            browser.close()


DYNAMIC_HOSTS = {"chacha.tainan.gov.tw", "www.argoyacht.com", "www.carpenter.com.tw",
                 "www.i-pingtung.com", "www.amazing-pingtung.com"}

def candidate_excerpt(body, weekend=()):
    first_date = DATE_HINT.search(body)
    if not first_date:
        return ""
    patterns = [rf"(?<!\d)0?{day.month}\s*(?:月|[./-])\s*0?{day.day}(?!\d)" for day in weekend]
    matches = list(re.finditer("|".join(patterns), body)) if patterns else []
    if not matches:
        return body[max(0, first_date.start() - 400):][:4200]
    anchors = []
    for match in matches:
        if not anchors or match.start() - anchors[-1] > 500:
            anchors.append(match.start())
        if len(anchors) == 4:
            break
    return "\n…\n".join(body[max(0, anchor - 395):anchor + 605] for anchor in anchors)


def scan_source(entry, weekend=()):
    root = entry["url"]
    record = dict(entry, status="request_failed", checked_pages=0, candidates=0)
    pages = []
    try:
        with requests.Session() as session:
            session.headers["User-Agent"] = AGENT
            retry = Retry(total=2, connect=2, read=2, status=2, backoff_factor=1, status_forcelist=(500, 502, 503, 504), allowed_methods={"GET"}, respect_retry_after_header=False, raise_on_status=False)
            session.mount("https://", HTTPAdapter(max_retries=retry))
            record["stage"] = "robots"
            rules = robots_for(session, root)
            if not rules.can_fetch(AGENT, root):
                record["status"] = "robots_disallowed"
                return record, pages
            record["stage"] = "entry"
            actual, body = load_allowed_page(session, root, rules)
            title, content, links = inspect_page(body, actual, allow_thin=True)
            entrypoints = []
            if len(content) >= 40:
                record["checked_pages"] = 1
                record["resolved_url"] = actual
                entrypoints.append((actual, title, content))
            for link in links[:4]:
                if domain(link) != domain(root):
                    continue
                try:
                    final, data = load_allowed_page(session, link, rules if origin(link) == origin(root) else None)
                    heading, body_text, _ = inspect_page(data, final)
                    record["checked_pages"] += 1
                    record.setdefault("resolved_url", final)
                    entrypoints.append((final, heading, body_text))
                except (requests.RequestException, ValueError):
                    record["child_failures"] = record.get("child_failures", 0) + 1
            if not entrypoints and urlsplit(actual).hostname in DYNAMIC_HOSTS and os.environ.get("ENABLE_PUBLIC_RENDER") == "1":
                record["render_attempted"] = True
                try:
                    final, rendered = render_public_page(actual, rules if origin(actual)==origin(root) else robots_for(session,actual))
                    heading, body_text, _ = inspect_page(rendered, final)
                    record["checked_pages"] = 1
                    record["resolved_url"] = final
                    record["render_readable"] = True
                    entrypoints.append((final, heading, body_text))
                except Exception as error:
                    record["render_error"] = type(error).__name__
            if not entrypoints:
                raise ValueError("insufficient_text")
            for link, heading, body_text in entrypoints:
                excerpt = candidate_excerpt(body_text, weekend)
                if excerpt and len(body_text) >= 80:
                    context = "；".join(entry["names"] + entry["cities"])
                    pages.append({"url": link, "text": f"{context}\n{heading}\n{excerpt}"})
            record["stage"] = "complete"
            record["candidates"] = len(pages)
            record["status"] = "candidate_found" if pages else "read_no_candidate"
    except requests.HTTPError as error:
        record["status"] = f"http_{error.response.status_code}"
    except requests.RequestException as error:
        record["status"] = type(error).__name__
        record["failure_reason"] = fetch_failure_reason(error)
    except ValueError as error:
        record["status"] = str(error)
    return record, pages


def discover_entries(record, token):
    time.sleep(1.1)
    host = domain(record["url"])
    response = requests.get("https://api.search.brave.com/res/v1/web/search",
                            headers={"X-Subscription-Token": token},
                            params={"q": f"site:{host} {record['names'][0]} 活動 報名", "count": 5},
                            timeout=(5, 12), allow_redirects=False)
    response.raise_for_status()
    links = []
    for item in response.json().get("web", {}).get("results", []):
        url = item.get("url", "")
        if (url.startswith("https://") and domain(url) == host
                and canonical(url) != canonical(record["url"]) and url not in links):
            links.append(url)
    return links[:2]


def scan(weekend=()):
    sources, keywords = load_sources()
    scan_entry = partial(scan_source, weekend=weekend) if weekend else scan_source
    with ThreadPoolExecutor(max_workers=10) as executor:
        outcomes = list(executor.map(scan_entry, sources))
    token = os.environ.get("BRAVE_SEARCH_API_KEY")
    alternatives_path = ROOT / "research/alternate-entries.json"
    known = json.loads(alternatives_path.read_text()) if alternatives_path.exists() else {}
    for record, candidates in outcomes:
        if candidates:
            continue
        if record["status"] in {"robots_disallowed", "http_401", "http_403", "http_429", "access_wall_or_missing"}:
            continue
        # Alternate hostnames like www.example.org have their own robots policy.
        policy_unavailable = record["stage"] == "robots" and record["status"] != "robots_disallowed"
        attempted = set()
        def attempt(links):
            for link in links:
                if link in attempted or domain(link) != domain(record["url"]):
                    continue
                if policy_unavailable and origin(link) == origin(record["url"]):
                    continue
                attempted.add(link)
                alternate, matches = scan_entry(dict(url=link, cities=record["cities"], names=record["names"]))
                record.setdefault("alternate_attempts", []).append({
                    "url": link, "status": alternate["status"], "stage": alternate["stage"]})
                if alternate["checked_pages"]:
                    record.setdefault("initial_status", record["status"])
                    if "failure_reason" in record:
                        record["initial_failure_reason"] = record.pop("failure_reason")
                    record["checked_pages"] += alternate["checked_pages"]
                    record["status"] = alternate["status"]
                    record["stage"] = "alternate"
                    record["resolved_url"] = alternate["resolved_url"]
                    candidates.extend(matches)
                    record["candidates"] = len(candidates)
                if matches:
                    break
        attempt(known.get(record["url"], []) + recovery_urls(record))
        if token and not candidates and not policy_unavailable:
            try:
                attempt(discover_entries(record, token))
            except (ValueError, requests.RequestException) as error:
                record["discovery_error"] = type(error).__name__
    # Official replacement entrances use their own robots policy and separate metrics.
    replacements_path = ROOT / "research/replacement-entries.json"
    replacements = json.loads(replacements_path.read_text()) if replacements_path.exists() else {}
    def replace_source(outcome):
        record, candidates = outcome
        if record["checked_pages"]:
            return
        for link in replacements.get(record["url"], []):
            alt, matches = scan_entry(dict(url=link, cities=record["cities"], names=record["names"]))
            record.setdefault("replacement_attempts", []).append({"url":link,"status":alt["status"],"checked_pages":alt["checked_pages"],"resolved_url":alt.get("resolved_url")})
            if alt["checked_pages"]:
                record["replacement_checked_pages"] = record.get("replacement_checked_pages", 0) + alt["checked_pages"]
                candidates.extend(matches)
                record["replacement_candidates"] = len(candidates)
                if matches:
                    break
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(replace_source, outcomes))
    records, pages = [], {}
    for record, candidates in outcomes:
        records.append(record)
        for candidate in candidates:
            pages.setdefault(canonical(candidate["url"]), candidate)
    return records, list(pages.values()), keywords
