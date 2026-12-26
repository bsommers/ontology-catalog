"""Item 7 of the bar for a domain: what looks like a real address, person or credential.

These are patterns. They can miss a secret, and they cannot tell whether a name is a person's.
Every pattern is bounded or possessive, so that a very long line is read in linear time.
"""
from __future__ import annotations

import ipaddress
import re
from bisect import bisect_right

from rdflib import Graph, Literal

EXAMPLE_NAMES = ("example.com", "example.net", "example.org")
RESERVED_ENDS = (".example", ".test", ".invalid", ".localhost", *("." + n for n in EXAMPLE_NAMES))
ALLOWED_NETWORKS = tuple(ipaddress.ip_network(n) for n in
                         ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8", "2001:db8::/32"))

# scheme://rest. It stops where another address starts, so that two joined ones are both read.
ADDRESS = re.compile(r"(?<![A-Za-z0-9+.-])[0-9+.-]*+([A-Za-z][A-Za-z0-9+.-]*+)://"
                     r"((?:(?![A-Za-z][A-Za-z0-9+.-]{0,30}://)[^\s<>\"'`])*+)")
# \n, \r or \t written inside a Turtle string ends an address, unless an @ follows in the host part.
ESCAPE = re.compile(r"\\[nrt](?![^\s/?#@]{0,200}@)")
EMAIL_DOMAIN = re.compile(r"@((?:[A-Za-z0-9-]{1,63}+\.){1,16}[A-Za-z]{2,63}+)")
EMAIL_LOCAL = re.compile(r"[A-Za-z0-9._%+-]{1,64}\Z")
IPV4 = re.compile(r"(?<!\d)(?<!\d\.)(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
IPV6_RUN = re.compile(r"[0-9A-Fa-f:.]{2,}+")

KEY = r"(?:password|passwd|pwd|secret|token|api[_ -]?key|access[_ -]?key|credentials?)"
# the key word with what may follow it in one name: secrets, SECRET_ACCESS_KEY, secretKey
NAME = KEY + r"(?:s|[_-][A-Za-z0-9_-]{0,40}|(?-i:[A-Z])[A-Za-z0-9]{0,40})?"
VALUE = (r"(?:\\?\"[^\"\n]{1,200}?\\?\"|\\?'[^'\n]{1,200}?\\?'"
         r"|[^\s\"'`;,&\\<>]{1,500}+)")
# the value is the last thing on the line or in the quoted string
END = (r"(?=[ \t]{0,20}(?:$|[\"'`;&}\])]|\\[nr\"']|[.,][ \t]{0,20}$)"
       r"|[ \t]{1,20}(?:#|[.;][ \t]{0,20}(?:$|#)))")
CREDENTIALS = tuple(re.compile(p, re.I) for p in (
    NAME + r"\\?[\"'>]?[ \t]{0,20}[=:][ \t]{0,20}" + VALUE + END,
    r"authorization\\?[\"']?[ \t]{0,20}[:=][ \t]{0,20}\\?[\"']?"
    r"(?:(?:bearer|basic|token|apikey)[ \t]{1,20})?[A-Za-z0-9._~+/=-]{4,500}+" + END,
))
TOKEN_SHAPES = tuple(re.compile(p) for p in (
    r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY",
    r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9])",
    r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20}|github_pat_[A-Za-z0-9_]{20})",
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{4,2000}+\.[A-Za-z0-9_-]{4,2000}+\.[A-Za-z0-9_-]{4}",
))
# a long hexadecimal or base64 run, with a digit in it, shortly after a key word
LONG_RUN = re.compile(KEY + r"[^\n]{0,40}?(?<![A-Za-z0-9+/])(?=[A-Za-z+/]{0,200}+\d)[A-Za-z0-9+/]{32}", re.I)
SECRET_PROPERTIES = ("password", "passwd", "secret", "token", "credential")


def _allowed_ip(text: str) -> bool:
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    return ip.is_loopback or any(ip in n for n in ALLOWED_NETWORKS)


def _allowed_host(host: str, hosts: frozenset[str]) -> bool:
    return (host in hosts or host == "localhost" or host in EXAMPLE_NAMES or host.endswith(RESERVED_ENDS)
            or _allowed_ip(host))


def _trimmed(text: str) -> str:
    """text without the punctuation and unmatched closing brackets that cannot end an address."""
    pairs = {")": "(", "]": "[", "}": "{"}
    spare = {c: text.count(c) - text.count(o) for c, o in pairs.items()}
    end = len(text)
    while end:
        c = text[end - 1]
        if spare.get(c, 0) > 0:
            spare[c] -= 1
        elif c not in ".,;:!?*|\\":
            break
        end -= 1
    return text[:end]


def _addresses(line: str, hosts: frozenset[str]) -> tuple[list[str], list[tuple[int, int]]]:
    """What is wrong with the addresses of a line, and where their host parts are."""
    found, spans = [], []
    for m in ADDRESS.finditer(line):
        scheme = m[1].lower()
        if scheme == "mailto":
            continue
        rest = _trimmed(ESCAPE.split(m[2], maxsplit=1)[0])
        authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
        spans.append((m.start(2), m.start(2) + len(authority)))
        userinfo, at, hostport = authority.rpartition("@")
        shown = f"{scheme}://{'***@' if at else ''}{rest[len(userinfo) + len(at):]}"
        if at and ":" in userinfo:
            found.append(f"address {shown} holds a user name and password")
        if "\\" in authority:
            found.append(f"address {shown} has a backslash in its host part")
            continue
        if hostport.startswith("["):
            host = hostport[1:].partition("]")[0]
        else:
            host = re.match(r"[^:,;(){}|]*", hostport)[0]
        host = host.lower().rstrip(".")
        if host and not _allowed_host(host, hosts):
            found.append(f"address {shown} is not an example or allowed address")
    return found, spans


def _ipv6(line: str) -> list[str]:
    found = []
    for m in IPV6_RUN.finditer(line):
        run, before, after = m[0], line[m.start() - 1:m.start()], line[m.end():m.end() + 1]
        if after.isalnum() or after == "_":
            continue
        if before.isalnum() or before == "_":
            # part of a word, such as std::add, or a label before a colon, such as addr:fd00::1
            if run.startswith("::") or ":" not in run:
                continue
            run = run[run.index(":") + 1:]
        if run.startswith(":") and not run.startswith("::"):
            run = run[1:]
        run = run.rstrip(".")
        if run.endswith(":") and not run.endswith("::"):
            run = run[:-1]
        if run.count(":") < 2 or len(run) > 45 or not run.strip(":."):
            continue
        try:
            ipaddress.IPv6Address(run)
        except ValueError:
            continue
        if not _allowed_ip(run):
            found.append(f"IPv6 address {run} is outside the documentation range")
    return found


def line_problems(line: str, hosts: frozenset[str]) -> list[str]:
    """What is wrong with one line of an example. hosts are the host names allowed beside the
    reserved example names."""
    found, spans = _addresses(line, hosts)
    starts = [a for a, _ in spans]
    for m in EMAIL_DOMAIN.finditer(line):
        at, domain = m.start(), m[1].lower()
        i = bisect_right(starts, at) - 1
        local = EMAIL_LOCAL.search(line[max(0, at - 64):at])
        # user@host inside a web address is judged with the address, by its host
        if not local or (i >= 0 and at < spans[i][1]):
            continue
        if domain != "example.org" and not domain.endswith(".example.org"):
            found.append(f"email address {local[0]}{m[0]}")
    for ip in IPV4.findall(line):
        if not _allowed_ip(ip):
            found.append(f"IPv4 address {ip} is outside the documentation ranges")
    found += _ipv6(line)
    if (any(c.search(line) for c in (*CREDENTIALS, *TOKEN_SHAPES))
            or LONG_RUN.search(ADDRESS.sub(" ", line))):
        found.append("looks like a credential")
    return found


def property_problems(data: Graph) -> list[str]:
    """Properties named for a secret that hold a value written out."""
    found = set()
    for _, p, o in data:
        name = re.split(r"[#/]", str(p))[-1]
        if isinstance(o, Literal) and str(o).strip() and any(w in name.lower() for w in SECRET_PROPERTIES):
            found.add(f"looks like a credential: {name} holds a value")
    return sorted(found)
