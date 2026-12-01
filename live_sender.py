import requests

from config import (
    DRY_RUN,
    LIVE_CLAIM_ARMED,
    REQUEST_TIMEOUT,
)


ALLOWED_CLAIM_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile"
)


class LiveSenderError(Exception):
    pass


def create_live_sender(
    *,
    http_request=None,
):
    if DRY_RUN:
        raise LiveSenderError(
            "Live sender blocked: DRY_RUN is enabled."
        )

    if not LIVE_CLAIM_ARMED:
        raise LiveSenderError(
            "Live sender blocked: "
            "LIVE_CLAIM_ARMED is disabled."
        )

    if http_request is None:
        http_request = requests.request

    def sender(
        *,
        method,
        url,
        headers,
        json,
    ):
        if method != "POST":
            raise LiveSenderError(
                "Live claim transport only permits POST."
            )

        if url != ALLOWED_CLAIM_URL:
            raise LiveSenderError(
                "Live claim transport blocked: "
                "unexpected endpoint."
            )

        try:
            return http_request(
                method=method,
                url=url,
                headers=headers,
                json=json,
                timeout=REQUEST_TIMEOUT,

                # SAFETY:
                # Never allow requests to automatically
                # follow an HTTP redirect for the one-shot
                # profile-creation POST.
                #
                # This is especially important for
                # 307/308, which may preserve the POST
                # method and request body.
                allow_redirects=False,
            )

        except requests.exceptions.Timeout as exc:
            raise TimeoutError(
                "Minecraft claim request timed out."
            ) from exc

        except requests.exceptions.ConnectionError as exc:
            raise ConnectionError(
                "Minecraft claim connection failed."
            ) from exc

    return sender