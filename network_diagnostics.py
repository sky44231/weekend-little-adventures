"""Read-only DNS diagnostics from this runner, not proof of other regions' access."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
import socket

def diagnose(records):
    hosts = sorted({urlsplit(r["url"]).hostname for r in records
                    if not r.get("checked_pages") and r.get("failure_reason") in
                    {"dns_resolution","connect_timeout","connection_refused","certificate_verification","read_timeout"}} - {None})
    def check(host):
        try:
            result = socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
            return {"host":host,"dns":"resolved","ipv4":any(x[0]==socket.AF_INET for x in result),"ipv6":any(x[0]==socket.AF_INET6 for x in result)}
        except OSError as exc:
            return {"host":host,"dns":"failed","errno":exc.errno}
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(check,hosts))
