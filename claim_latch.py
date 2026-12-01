import os
import threading

from logger import log


class ClaimLatch:
    """
    Thread-safe single-attempt latch with optional
    persistent cross-process protection.

    When marker_path is supplied, the first successful
    acquisition atomically creates a marker file before
    authorizing the claim attempt.

    The marker survives process crashes and restarts.

    IMPORTANT:
    - Production code must never automatically remove
      the persistent marker.
    - A persistent marker means the claim attempt must
      be treated as already consumed or potentially
      consumed.
    - This class performs NO network activity.
    """

    def __init__(self, marker_path=None):
        self._lock = threading.Lock()
        self._acquired = False
        self._reason = None
        self._marker_path = marker_path

    def _create_persistent_marker(self, reason):
        """
        Atomically create the persistent attempt marker.

        Returns:
            True  -> this process created the marker
            False -> marker already existed

        Any unexpected filesystem error is allowed to
        propagate. Failing closed is safer than
        authorizing a claim without persistent
        protection.
        """

        if self._marker_path is None:
            return True

        marker_path = os.path.abspath(
            self._marker_path
        )

        marker_directory = os.path.dirname(
            marker_path
        )

        if marker_directory:
            os.makedirs(
                marker_directory,
                exist_ok=True,
            )

        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
        )

        try:
            fd = os.open(
                marker_path,
                flags,
                0o600,
            )

        except FileExistsError:
            log(
                "[LOCK] Persistent claim marker "
                "already exists."
            )
            return False

        try:
            payload = (
                "PROFILEDROP CLAIM ATTEMPT MARKER\n"
                f"reason={reason}\n"
            ).encode(
                "utf-8"
            )

            os.write(
                fd,
                payload,
            )

            os.fsync(fd)

        except Exception:
            # The marker was successfully created.
            # Do NOT delete it automatically.
            #
            # Even if writing/fsync fails, another
            # process must not be allowed to assume
            # that no attempt was authorized.
            raise

        finally:
            os.close(fd)

        return True

    def acquire(self, reason="claim_attempt"):
        """
        Atomically acquire permission for the first
        attempt.

        With marker_path configured, authorization
        requires successful atomic creation of the
        persistent marker first.

        Returns:
            True  -> caller owns the attempt
            False -> an attempt was already authorized
                     in memory or by another process
        """

        with self._lock:
            if self._acquired:
                log(
                    "[LOCK] Duplicate claim attempt "
                    "blocked. "
                    f"Original reason: {self._reason}"
                )
                return False

            marker_created = (
                self._create_persistent_marker(
                    reason
                )
            )

            if not marker_created:
                return False

            # Both protections are established before
            # any future network request can be made.
            self._acquired = True
            self._reason = reason

            if self._marker_path is None:
                log(
                    "[LATCH] First claim attempt "
                    "authorized."
                )

            else:
                log(
                    "[LATCH] First claim attempt "
                    "authorized with persistent marker."
                )

            return True

    def is_acquired(self):
        with self._lock:
            return self._acquired

    def get_reason(self):
        with self._lock:
            return self._reason

    def get_marker_path(self):
        return self._marker_path

    def reset_for_test(self):
        """
        TESTING ONLY.

        Resets only the in-memory state.

        This deliberately does NOT remove a persistent
        marker. Tests that create marker files must use
        their own temporary directory and explicitly
        remove that temporary data themselves.

        Production/live orchestration must never
        automatically reset the latch or remove its
        marker after a timeout, crash, or uncertain
        network result.
        """

        with self._lock:
            self._acquired = False
            self._reason = None

            log(
                "[TEST] Claim latch reset."
            )