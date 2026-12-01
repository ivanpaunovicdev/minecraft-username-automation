from datetime import datetime
from pathlib import Path


LOG_FOLDER = Path("logs")
LOG_FOLDER.mkdir(exist_ok=True)

LOG_FILE = LOG_FOLDER / "energy.log"


def log(message):
    now = datetime.now()

    timestamp = now.strftime(
        "%Y-%m-%d %H:%M:%S.%f"
    )[:-3]

    line = f"[{timestamp}] {message}"

    # Console logging remains the primary visible
    # diagnostic path.
    print(line)

    # File logging is best-effort only.
    #
    # A filesystem problem must never interrupt
    # claim orchestration, especially after:
    #
    # - the persistent claim marker was created
    # - the one-shot POST was invoked
    # - an ambiguous result requires verification
    #
    # Do not call log() from this exception handler,
    # because that would recurse into the same failing
    # file operation.
    try:
        with LOG_FILE.open(
            "a",
            encoding="utf-8",
        ) as file:
            file.write(
                line + "\n"
            )

    except OSError as exc:
        print(
            "[LOGGER WARNING] "
            "Could not write to log file: "
            f"{exc}"
        )