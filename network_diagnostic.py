import socket
import ssl
import statistics
import time

import requests


HOST = "api.minecraftservices.com"
PORT = 443
BASE_URL = f"https://{HOST}/"

SAMPLES = 5
DELAY = 2.0
TIMEOUT = 10


def measure_ms(func):
    start = time.perf_counter_ns()
    result = func()
    elapsed = (
        time.perf_counter_ns() - start
    ) / 1_000_000

    return result, elapsed


def average(values):
    if not values:
        return None

    return statistics.mean(values)


def median(values):
    if not values:
        return None

    return statistics.median(values)


def print_stats(name, values):
    if not values:
        print(
            f"{name:<12} No successful samples"
        )
        return

    print(
        f"{name:<12} "
        f"min={min(values):7.2f} ms | "
        f"median={median(values):7.2f} ms | "
        f"avg={average(values):7.2f} ms | "
        f"max={max(values):7.2f} ms"
    )


def dns_lookup():
    return socket.getaddrinfo(
        HOST,
        PORT,
        type=socket.SOCK_STREAM,
    )


def tcp_connect(ip):
    sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM,
    )

    sock.settimeout(TIMEOUT)

    try:
        sock.connect(
            (ip, PORT)
        )

        return sock

    except Exception:
        sock.close()
        raise


def tls_connect(ip):
    context = ssl.create_default_context()

    raw_sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM,
    )

    raw_sock.settimeout(TIMEOUT)

    try:
        raw_sock.connect(
            (ip, PORT)
        )

        tls_sock = context.wrap_socket(
            raw_sock,
            server_hostname=HOST,
        )

        return tls_sock

    except Exception:
        raw_sock.close()
        raise


def https_get():
    return requests.get(
        BASE_URL,
        timeout=TIMEOUT,
    )


def main():
    print("=" * 78)
    print(
        "PROFILEDROP - NETWORK DIAGNOSTIC"
    )
    print("=" * 78)

    print(
        f"Target: {HOST}:{PORT}"
    )

    print(
        "READ-ONLY / NO AUTH / NO AVAILABILITY / NO POST"
    )

    print("=" * 78)
    print()

    # --------------------------------------------------
    # DNS
    # --------------------------------------------------

    print("[DNS] Resolving host...")

    try:
        addresses, dns_first = measure_ms(
            dns_lookup
        )

        ipv4_addresses = sorted(
            {
                item[4][0]
                for item in addresses
                if item[0] == socket.AF_INET
            }
        )

        print(
            f"[PASS] First DNS lookup: "
            f"{dns_first:.2f} ms"
        )

        print(
            "[INFO] IPv4 addresses:"
        )

        for address in ipv4_addresses:
            print(
                f"       {address}"
            )

        if not ipv4_addresses:
            print(
                "[FAIL] No IPv4 address found."
            )
            return

        ip = ipv4_addresses[0]

    except Exception as exc:
        print(
            f"[FAIL] DNS lookup failed: "
            f"{type(exc).__name__}"
        )
        return

    print()
    print(
        f"[INFO] Testing IPv4: {ip}"
    )
    print()

    # --------------------------------------------------
    # DNS cached measurements
    # --------------------------------------------------

    dns_times = []

    print("[TEST] DNS")

    for i in range(
        1,
        SAMPLES + 1,
    ):
        try:
            _, elapsed = measure_ms(
                dns_lookup
            )

            dns_times.append(
                elapsed
            )

            print(
                f"  [{i}/{SAMPLES}] "
                f"{elapsed:.2f} ms"
            )

        except Exception as exc:
            print(
                f"  [{i}/{SAMPLES}] "
                f"FAIL "
                f"({type(exc).__name__})"
            )

        if i < SAMPLES:
            time.sleep(DELAY)

    print()

    # --------------------------------------------------
    # TCP
    # --------------------------------------------------

    tcp_times = []

    print("[TEST] TCP connect :443")

    for i in range(
        1,
        SAMPLES + 1,
    ):
        sock = None

        try:
            sock, elapsed = measure_ms(
                lambda: tcp_connect(ip)
            )

            tcp_times.append(
                elapsed
            )

            print(
                f"  [{i}/{SAMPLES}] "
                f"{elapsed:.2f} ms"
            )

        except Exception as exc:
            print(
                f"  [{i}/{SAMPLES}] "
                f"FAIL "
                f"({type(exc).__name__})"
            )

        finally:
            if sock is not None:
                sock.close()

        if i < SAMPLES:
            time.sleep(DELAY)

    print()

    # --------------------------------------------------
    # TCP + TLS
    # --------------------------------------------------

    tls_times = []

    print(
        "[TEST] TCP + TLS handshake"
    )

    for i in range(
        1,
        SAMPLES + 1,
    ):
        sock = None

        try:
            sock, elapsed = measure_ms(
                lambda: tls_connect(ip)
            )

            tls_times.append(
                elapsed
            )

            print(
                f"  [{i}/{SAMPLES}] "
                f"{elapsed:.2f} ms"
            )

        except Exception as exc:
            print(
                f"  [{i}/{SAMPLES}] "
                f"FAIL "
                f"({type(exc).__name__})"
            )

        finally:
            if sock is not None:
                sock.close()

        if i < SAMPLES:
            time.sleep(DELAY)

    print()

    # --------------------------------------------------
    # HTTPS
    # --------------------------------------------------

    https_times = []

    print(
        "[TEST] Full HTTPS GET"
    )

    for i in range(
        1,
        SAMPLES + 1,
    ):
        try:
            response, elapsed = measure_ms(
                https_get
            )

            https_times.append(
                elapsed
            )

            print(
                f"  [{i}/{SAMPLES}] "
                f"HTTP {response.status_code} | "
                f"{elapsed:.2f} ms"
            )

        except requests.exceptions.Timeout:
            print(
                f"  [{i}/{SAMPLES}] TIMEOUT"
            )

        except requests.RequestException as exc:
            print(
                f"  [{i}/{SAMPLES}] "
                f"FAIL "
                f"({type(exc).__name__})"
            )

        if i < SAMPLES:
            time.sleep(DELAY)

    # --------------------------------------------------
    # Results
    # --------------------------------------------------

    print()
    print("=" * 78)
    print("RESULTS")
    print("=" * 78)

    print_stats(
        "DNS",
        dns_times,
    )

    print_stats(
        "TCP",
        tcp_times,
    )

    print_stats(
        "TCP+TLS",
        tls_times,
    )

    print_stats(
        "HTTPS",
        https_times,
    )

    print()
    print("-" * 78)

    if tcp_times:
        tcp_avg = average(
            tcp_times
        )

        print(
            f"Approx TCP connection latency: "
            f"{tcp_avg:.2f} ms"
        )

    if tcp_times and tls_times:
        extra_tls = (
            average(tls_times)
            - average(tcp_times)
        )

        print(
            f"Approx additional TLS cost: "
            f"{extra_tls:.2f} ms"
        )

    if tls_times and https_times:
        extra_http = (
            average(https_times)
            - average(tls_times)
        )

        print(
            "Approx additional HTTP/server "
            f"cost: {extra_http:.2f} ms"
        )

    print()
    print(
        "IMPORTANT:"
    )

    print(
        "- This is only a diagnostic approximation."
    )

    print(
        "- TCP+TLS includes the TCP connection."
    )

    print(
        "- HTTPS includes DNS/TCP/TLS/server work "
        "performed by requests."
    )

    print(
        "- The measurements are separate connections, "
        "so the differences are not exact protocol timings."
    )

    print(
        "- This test does NOT call the username "
        "availability endpoint."
    )

    print(
        "- This test does NOT authenticate."
    )

    print(
        "- This test contains NO POST request."
    )

    print(
        "- This test cannot create a Minecraft profile."
    )

    print("=" * 78)


if __name__ == "__main__":
    main()