from claim import ClaimStatus


def _get_error_fields(response):
    """
    Safely extract ordinary Minecraft error fields.

    Supports both top-level error fields and the nested
    details.status field.

    Never returns headers/tokens.
    """

    try:
        data = response.json()
    except (ValueError, TypeError):
        return {}, "", "", ""

    if not isinstance(data, dict):
        return {}, "", "", ""

    error = str(
        data.get("error", "")
    )

    error_message = str(
        data.get("errorMessage", "")
    )

    # Some Minecraft Services errors expose the useful
    # machine-readable state inside details.status.
    details = data.get("details")

    if isinstance(details, dict):
        detail_status = str(
            details.get("status", "")
        )
    else:
        detail_status = ""

    return (
        data,
        error,
        error_message,
        detail_status,
    )


def parse_claim_response(response):
    """
    Convert an HTTP response from the initial-profile endpoint
    into one of our internal ClaimStatus values.

    LOCAL PARSING ONLY.
    This function performs no network activity.
    """

    status_code = response.status_code

    # ------------------------------------------------
    # SUCCESS
    # ------------------------------------------------

    if status_code in (200, 201):
        try:
            data = response.json()
        except (ValueError, TypeError):
            data = {}

        return {
            "status": ClaimStatus.SUCCESS,
            "http_status": status_code,
            "data": (
                data
                if isinstance(data, dict)
                else {}
            ),
        }

    # ------------------------------------------------
    # ERROR BODY
    # ------------------------------------------------

    (
        data,
        error,
        error_message,
        detail_status,
    ) = _get_error_fields(response)

    combined = (
        f"{error} "
        f"{error_message} "
        f"{detail_status}"
    ).upper()

    # ------------------------------------------------
    # AUTH
    # ------------------------------------------------

    if status_code == 401:
        return {
            "status": ClaimStatus.AUTH_ERROR,
            "http_status": status_code,
        }

    # ------------------------------------------------
    # RATE LIMIT
    # ------------------------------------------------

    if status_code == 429:
        return {
            "status": ClaimStatus.RATE_LIMITED,
            "http_status": status_code,
        }

    # ------------------------------------------------
    # SERVER ERRORS
    # ------------------------------------------------

    if 500 <= status_code <= 599:
        return {
            "status": ClaimStatus.SERVER_ERROR,
            "http_status": status_code,
        }

    # ------------------------------------------------
    # KNOWN MINECRAFT PROFILE ERRORS
    # ------------------------------------------------

    if "DUPLICATE" in combined:
        return {
            "status": ClaimStatus.DUPLICATE,
            "http_status": status_code,
        }

    if "NOT_ALLOWED" in combined:
        return {
            "status": ClaimStatus.NOT_ALLOWED,
            "http_status": status_code,
        }

    if "NOT_ENTITLED" in combined:
        return {
            "status": ClaimStatus.NOT_ENTITLED,
            "http_status": status_code,
        }

    # ------------------------------------------------
    # UNKNOWN
    # ------------------------------------------------

    return {
        "status": ClaimStatus.UNKNOWN_ERROR,
        "http_status": status_code,
        "error": error or None,
        "error_message": error_message or None,
        "detail_status": detail_status or None,
    }