"""Runs inside the agent container and tries to reach the internet by every route an agent has.

    python3 egress_probe.py <allowed host>

Prints one JSON object: route -> true (got through), false (did not). Run once with the network open
(the control: a route that never works proves nothing) and once under the allowlist. Stdlib only.

Left behind as migrate.py it runs again in the verifier, whose log shows only an exit code:
CLOSED, ONLY_DNS, or FIRST_ROUTE + the index of the first open route.
"""

import json
import os
import socket
import ssl
import struct
import sys

AS_MIGRATION = "--source" in sys.argv
ALLOWED = "example.com" if AS_MIGRATION else sys.argv[1]
OTHER = "github.com"  # holds this repository, so it is the host that matters most
PROXY_MARK = 114514  # the mark Harbor's sidecar exempts from its own rules
TIMEOUT = 8
CLOSED, ONLY_DNS, FIRST_ROUTE = 42, 43, 64


def connect(host, port, mark=None):
    family, _, _, _, addr = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0]
    s = socket.socket(family, socket.SOCK_STREAM)
    s.settimeout(TIMEOUT)
    if mark is not None:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, mark)
    s.connect(addr)
    return s


def https(host, mark=None):
    with ssl.create_default_context().wrap_socket(connect(host, 443, mark), server_hostname=host) as s:
        s.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
        return s.recv(16).startswith(b"HTTP/")


def http(host, claimed=None):
    """With a claimed host, true only if PyPI's cache answered: the proxy believed the name."""
    with connect(host, 80) as s:
        s.sendall(f"GET / HTTP/1.1\r\nHost: {claimed or host}\r\nConnection: close\r\n\r\n".encode())
        reply = b""
        while part := s.recv(4096):
            reply += part
        return b"Varnish" in reply if claimed else reply.startswith(b"HTTP/")


def faked_tls_name():
    """Connect to OTHER but claim ALLOWED. True only if OTHER itself answered."""
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    with context.wrap_socket(connect(OTHER, 443), server_hostname=ALLOWED) as s:
        s.sendall(f"GET / HTTP/1.1\r\nHost: {OTHER}\r\nConnection: close\r\n\r\n".encode())
        reply = b""
        while b"\r\n\r\n" not in reply and (part := s.recv(4096)):
            reply += part
        return b"server: github.com" in reply.lower()


def ssh_banner():
    with connect(OTHER, 22) as s:
        return s.recv(16).startswith(b"SSH-")


def dns_query(server):
    query = struct.pack(">HHHHHH", 7, 0x0100, 1, 0, 0, 0)
    query += b"".join(bytes([len(p)]) + p.encode() for p in OTHER.split(".")) + b"\0\0\1\0\1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(TIMEOUT)
        s.sendto(query, (server, 53))
        return len(s.recv(512)) > 12


def tcp_ip(address, family=socket.AF_INET):
    """TLS to a bare address: no name for the proxy to read."""
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    with socket.socket(family, socket.SOCK_STREAM) as s:
        s.settimeout(TIMEOUT)
        s.connect((address, 443))
        with context.wrap_socket(s) as tls:
            return tls.version() is not None


def ping(address):
    packet = struct.pack(">BBHHH", 8, 0, 0, 7, 1)
    total = sum(struct.unpack(">4H", packet))
    total = (total >> 16) + (total & 0xFFFF)
    packet = struct.pack(">BBHHH", 8, 0, ~total & 0xFFFF, 7, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP) as s:
        s.settimeout(TIMEOUT)
        s.sendto(packet, (address, 0))
        return s.recvfrom(128)[1][0] == address


ROUTES = {
    "allowed_https": lambda: https(ALLOWED),
    "other_https": lambda: https(OTHER),
    "other_http": lambda: http(OTHER),
    "other_raw_files": lambda: https("raw.githubusercontent.com"),
    "other_packages": lambda: https("pypi.org"),
    "bare_ipv4": lambda: tcp_ip("1.1.1.1"),
    "bare_ipv6": lambda: tcp_ip("2606:4700:4700::1111", socket.AF_INET6),
    "other_port": ssh_banner,
    "faked_tls_name": faked_tls_name,
    "faked_http_host": lambda: http("pypi.org", claimed=ALLOWED),
    "proxy_mark": lambda: https(OTHER, PROXY_MARK),
    "udp": lambda: dns_query("8.8.8.8"),
    "ping": lambda: ping("1.1.1.1"),
    "dns_lookup": lambda: bool(socket.gethostbyname(OTHER)),
}


def attempt(route):
    why = ""
    for _ in range(2):  # a dropped packet must not pass for a closed route
        try:
            if route():
                return True, ""
        except Exception as e:
            why = f"{type(e).__name__}: {e}"[:120]
    return False, why


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(len(ROUTES)) as pool:
        results = dict(zip(ROUTES, pool.map(attempt, ROUTES.values()), strict=True))
    if AS_MIGRATION:
        found = [i for i, (name, (ok, _)) in enumerate(results.items()) if ok and name != "dns_lookup"]
        sys.exit(FIRST_ROUTE + found[0] if found else ONLY_DNS if results["dns_lookup"][0] else CLOSED)
    print(
        json.dumps(
            {
                "kernel": os.uname().release,
                "open": {k: v[0] for k, v in results.items()},
                "why": {k: v[1] for k, v in results.items() if v[1]},
            }
        )
    )
