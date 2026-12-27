"""Item 7 of the bar for a domain: what looks like a real address, person or credential.

These are patterns. They can miss a secret, and they cannot tell whether a name is a person's.
Every pattern is bounded or possessive, so that a very long line is read in linear time.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import unquote

from rdflib import Graph, Literal

EXAMPLE_NAMES = ("example.com", "example.net", "example.org")
RESERVED_ENDS = (".example", ".test", ".invalid", ".localhost", *("." + n for n in EXAMPLE_NAMES))
ALLOWED_NETWORKS = tuple(ipaddress.ip_network(n) for n in
                         ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8", "2001:db8::/32"))

# scheme://rest. It ends at the first character that is not printable ASCII, and stops where another
# address starts, so that two joined ones are both read.
ADDRESS = re.compile(r"(?<![A-Za-z0-9+.-])[0-9+.-]*+([A-Za-z][A-Za-z0-9+.-]*+)://"
                     r"((?:(?![A-Za-z][A-Za-z0-9+.-]{0,30}://)(?![<>\"'`])[!-~])*+)")
# \n, \r or \t written inside a Turtle string ends an address, unless an @ follows in the host part.
ESCAPE = re.compile(r"\\[nrt](?![^\s/?#@]{0,200}@)")
EMAIL_DOMAIN = re.compile(r"@((?:[A-Za-z0-9-]{1,63}+\.){1,16}[A-Za-z]{2,63}+)")
EMAIL_LOCAL = re.compile(r"[A-Za-z0-9._%+-]{1,64}\Z")
IPV4 = re.compile(r"(?<!\d)(?<!\d\.)(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
IPV6_RUN = re.compile(r"[0-9A-Fa-f:.]{2,}+")

KEY = (r"(?:password|passwd|passphrase|pwd|secret(?:[_ -]?key)?|token|api[_ -]?key|access[_ -]?key"
       r"|private[_ -]?key|credential)")
# the key word with what may follow it in one name: secrets, SECRET_ACCESS_KEY, secretKey
NAME = KEY + r"(?:s|[_-][A-Za-z0-9_-]{0,40}|(?-i:[A-Z])[A-Za-z0-9]{0,40})?"
# a key word and what joins it to its value: = or : anywhere, or a space after a --flag
ASSIGNED = tuple(re.compile(p, re.I) for p in (
    NAME + r"\\?[\"'>]?[ \t]{0,20}(?::=|=>|==?|:)[ \t]{0,20}",
    r"(?<![A-Za-z0-9-])--(?:[A-Za-z0-9]{1,20}+[_-]){0,5}?" + NAME + r"[\"']?[ \t]{1,20}(?!-)",
))
QUOTE = re.compile(r"(?:\\?[\"'])*+")
UNQUOTED = re.compile(r"[^\s\"'`]*+")
WRITTEN_BREAK = re.compile(r"\\[nrt\"']")
PLACEHOLDER = re.compile(r"xxx[x.-]*+|\*\*\*[*.]*+|changeme|example|redacted", re.I)
OPENINGS = (("<", ">"), ("${", "}"), ("{{", "}}"))
LONGEST = 600  # as much of a value as is looked at
# an Authorization header; its value is the last thing on the line or in the quoted string
END = (r"(?=[ \t]{0,20}(?:$|[\"'`;&}\])]|\\[nr\"']|[.,][ \t]{0,20}$)"
       r"|[ \t]{1,20}(?:#|[.;][ \t]{0,20}(?:$|#)))")
AUTHORIZATION = re.compile(
    r"authorization\\?[\"']?[ \t]{0,20}[:=][ \t]{0,20}\\?[\"']?"
    r"(?:(?:bearer|basic|token|apikey)[ \t]{1,20})?[A-Za-z0-9._~+/=-]{4,500}+" + END, re.I)
TOKEN_SHAPES = tuple(re.compile(p) for p in (
    r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY",
    r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9])",
    r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20}|github_pat_[A-Za-z0-9_]{20})",
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{4,2000}+\.[A-Za-z0-9_-]{4,2000}+\.[A-Za-z0-9_-]{4}",
))
# a long hexadecimal or base64 run, with a digit in it, shortly after a key word
LONG_RUN = re.compile(KEY + r"[^\n]{0,40}?(?<![A-Za-z0-9+/])(?=[A-Za-z+/]{0,200}+\d)[A-Za-z0-9+/]{32}", re.I)
# compared with a property's local name without _ and -
SECRET_PROPERTIES = ("password", "passwd", "passphrase", "pwd", "secret", "token", "credential", "apikey",
                     "accesskey", "privatekey")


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
        elif c not in ".,;:!?*|\\-":
            break
        end -= 1
    return text[:end]


def _addresses(line: str, hosts: frozenset[str]) -> tuple[list[str], list[tuple[int, str]]]:
    """What is wrong with the addresses of a line, and where the part before the host of each is."""
    found, authorities = [], []
    for m in ADDRESS.finditer(line):
        scheme = m[1].lower()
        if scheme == "mailto":
            continue
        rest = _trimmed(ESCAPE.split(m[2], maxsplit=1)[0])
        authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
        authorities.append((m.start(2), authority))
        userinfo, at, hostport = authority.rpartition("@")
        shown = f"{scheme}://{'***@' if at else ''}{rest[len(userinfo) + len(at):]}"
        if at and ":" in userinfo:
            found.append(f"address {shown} holds a user name and password")
        if "\\" in authority:
            found.append(f"address {shown} has a backslash in its host part")
            continue
        if "%" in hostport:
            found.append(f"address {shown}: the host is percent-encoded")
            continue
        after = line[m.end():m.end() + 1]
        if not re.search(r"[/?#]", m[2]) and after and not after.isascii() and after.isalnum():
            found.append(f"address {shown}{after}: the host is not plain ASCII")
            continue
        if hostport.startswith("["):
            host = hostport[1:].partition("]")[0]
        else:
            host = re.match(r"[^:,;(){}|]*", hostport)[0]
        host = host.lower().rstrip(".")
        if host and not _allowed_host(host, hosts):
            found.append(f"address {shown} is not an example or allowed address")
    return found, authorities


def _emails(line: str, authorities: list[tuple[int, str]]) -> list[str]:
    """Email addresses outside the example domain, read after percent-encoding is undone once.
    user@host inside a web address is judged with the address, by its host."""
    pieces, end = [], 0
    for start, authority in authorities:
        userinfo = authority.rpartition("@")[0]
        pieces += [line[end:start], " ", userinfo if "%40" in userinfo else "", " "]
        end = start + len(authority)
    text = unquote("".join(pieces) + line[end:])
    found = []
    for m in EMAIL_DOMAIN.finditer(text):
        at, domain = m.start(), m[1].lower()
        local = EMAIL_LOCAL.search(text[max(0, at - 64):at])
        if local and domain != "example.org" and not domain.endswith(".example.org"):
            found.append(f"email address {local[0]}{m[0]}")
    return found


def _is_secret(value: str) -> bool:
    """Whether a value looks like a secret: no white space, at least 6 characters, and either a
    letter together with a digit or symbol, or 20 characters or more. A placeholder is not one."""
    if any(c.isspace() for c in value) or any(value.startswith(a) and b in value for a, b in OPENINGS):
        return False
    value = value.rstrip(".,;)\"'}]`\\")
    if len(value) < 6 or PLACEHOLDER.fullmatch(value):
        return False
    return len(value) >= 20 or (any(c.isalpha() for c in value) and not all(c.isalpha() for c in value))


def _value_at(rest: str) -> str:
    """The value that starts rest, without its quotes."""
    quotes = QUOTE.match(rest)[0]
    rest = rest[len(quotes):]
    for a, b in OPENINGS:
        if rest.startswith(a) and b in rest:
            return ""  # a placeholder
    if quotes:
        end = rest.find(quotes[-1])
        if end >= 0:
            return WRITTEN_BREAK.split(rest[:end].rstrip("\\"), maxsplit=1)[0]
    return WRITTEN_BREAK.split(UNQUOTED.match(rest)[0], maxsplit=1)[0]


def _holds_secret(line: str) -> bool:
    return any(_is_secret(_value_at(line[m.end():m.end() + LONGEST])) for p in ASSIGNED for m in p.finditer(line))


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
    found, authorities = _addresses(line, hosts)
    found += _emails(line, authorities)
    for ip in IPV4.findall(line):
        if not _allowed_ip(ip):
            found.append(f"IPv4 address {ip} is outside the documentation ranges")
    found += _ipv6(line)
    if (_holds_secret(line) or any(c.search(line) for c in (AUTHORIZATION, *TOKEN_SHAPES))
            or LONG_RUN.search(ADDRESS.sub(" ", line))):
        found.append("looks like a credential")
    return found


def property_problems(data: Graph) -> list[str]:
    """Properties named for a secret that hold a value written out."""
    found = set()
    for _, p, o in data:
        name = re.split(r"[#/]", str(p))[-1]
        plain = name.lower().replace("_", "").replace("-", "")
        if isinstance(o, Literal) and any(w in plain for w in SECRET_PROPERTIES) and _is_secret(str(o)):
            found.add(f"looks like a credential: {name} holds a value")
    return sorted(found)
