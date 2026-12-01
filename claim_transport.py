import time

from claim import ClaimStatus
from claim_response import parse_claim_response
from logger import log


class ClaimTransportError(Exception):
    pass


def submit_claim_request(
    request_data,
    *,
    sender=None,
):
    """
    Execute a previously constructed claim request through
    an explicitly supplied transport function.

    IMPORTANT:
    This module contains no HTTP client and cannot perform
    network activity by itself.

    sender must be explicitly injected by the caller.
    """

    if sender is None:
        raise ClaimTransportError(
            "No claim transport configured. "
            "Network submission remains disabled."
        )

    if not isinstance(request_data, dict):
        raise ClaimTransportError(
            "Invalid request data."
        )

    method = request_data.get("method")
    url = request_data.get("url")
    headers = request_data.get("headers")
    payload = request_data.get("json")

    if method != "POST":
        raise ClaimTransportError(
            "Claim request method must be POST."
        )

    if not url:
        raise ClaimTransportError(
            "Claim request URL missing."
        )

    if not isinstance(headers, dict):
        raise ClaimTransportError(
            "Claim request headers missing."
        )

    if not isinstance(payload, dict):
        raise ClaimTransportError(
            "Claim request payload missing."
        )

    start_ns = time.perf_counter_ns()

    try:
        response = sender(
            method=method,
            url=url,
            headers=headers,
            json=payload,
        )

    except TimeoutError:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        log(
            "[WARN] Claim transport reported timeout."
        )

        return {
            "status": ClaimStatus.TIMEOUT,
            "elapsed_ms": elapsed_ms,
        }

    except ConnectionError:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        log(
            "[WARN] Claim transport reported "
            "connection error."
        )

        return {
            "status": ClaimStatus.CONNECTION_ERROR,
            "elapsed_ms": elapsed_ms,
        }

    except Exception:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        # Once sender() has been entered, an unexpected
        # exception cannot prove that the POST was never
        # transmitted or processed.
        #
        # Therefore the outcome is ambiguous.
        #
        # IMPORTANT:
        # - Never retry the POST here.
        # - The caller must verify profile state using
        #   a read-only profile GET.
        log(
            "[WARN] Claim transport encountered an "
            "ambiguous post-send failure."
        )

        return {
            "status": (
                ClaimStatus
                .AMBIGUOUS_TRANSPORT_ERROR
            ),
            "elapsed_ms": elapsed_ms,
        }

    try:
        result = parse_claim_response(response)

    except Exception:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        # sender() has already returned from the claim
        # attempt. If processing the returned response
        # now fails unexpectedly, we cannot safely infer
        # whether the server accepted the POST.
        #
        # Treat the outcome as ambiguous and let the
        # caller perform read-only profile verification.
        #
        # IMPORTANT:
        # - Never call sender() again.
        # - Never retry the POST here.
        log(
            "[WARN] Claim response processing failed "
            "after sender invocation; outcome is "
            "ambiguous."
        )

        return {
            "status": (
                ClaimStatus
                .AMBIGUOUS_TRANSPORT_ERROR
            ),
            "elapsed_ms": elapsed_ms,
        }

    elapsed_ms = (
        time.perf_counter_ns() - start_ns
    ) / 1_000_000

    result["elapsed_ms"] = elapsed_ms

    return result