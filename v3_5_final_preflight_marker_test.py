import contextlib
import importlib
import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


passed = 0
failed = 0


def report(name, ok, detail=None):
    global passed, failed

    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}")

        if detail is not None:
            print(f"       {detail}")


def run_main_with_marker_path(
    final_preflight,
    marker_path,
):
    output = io.StringIO()

    with (
        patch.object(
            final_preflight,
            "get_claim_marker_path",
            return_value=marker_path,
        ),
        contextlib.redirect_stdout(output),
    ):
        final_preflight.main()

    return output.getvalue()


def main():
    print("=" * 72)
    print("V3.5 FINAL PREFLIGHT MARKER TEST")
    print("NO NETWORK")
    print("NO PRODUCTION MARKER")
    print("NO PROFILE-CREATION REQUEST")
    print("=" * 72)
    print()

    final_preflight = importlib.import_module(
        "final_preflight"
    )

    # ------------------------------------------------
    # TEST 1
    # Marker path is target-only.
    # ------------------------------------------------

    # Target-agnostic: derived from the configured target.
    expected_name = (
        f"{final_preflight.TARGET_NAME.lower()}.claim"
    )

    actual_path = (
        final_preflight.get_claim_marker_path()
    )

    report(
        "Marker filename is target-only",
        actual_path.name == expected_name,
        (
            f"expected={expected_name!r}, "
            f"actual={actual_path.name!r}"
        ),
    )

    # ------------------------------------------------
    # TEST 2
    # Marker path points into state/.
    # ------------------------------------------------

    report(
        "Marker lives inside state directory",
        actual_path.parent.name == "state",
        str(actual_path),
    )

    # ------------------------------------------------
    # TEST 3
    # Existing marker causes preflight to stop before
    # authentication/network.
    # ------------------------------------------------

    with tempfile.TemporaryDirectory() as temp_dir:
        fake_marker = (
            Path(temp_dir)
            / "state"
            / f"{final_preflight.TARGET_NAME.lower()}.claim"
        )

        fake_marker.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        fake_marker.write_text(
            "TEST ONLY",
            encoding="utf-8",
        )

        auth_calls = []

        def fake_build_session():
            auth_calls.append(True)

            raise AssertionError(
                "build_session() must not be called "
                "when marker exists"
            )

        with patch.object(
            final_preflight,
            "build_session",
            side_effect=fake_build_session,
        ):
            output = run_main_with_marker_path(
                final_preflight,
                fake_marker,
            )

        report(
            "Existing marker blocks before authentication",
            len(auth_calls) == 0,
            f"auth_calls={len(auth_calls)}",
        )

        report(
            "Existing marker produces PREFLIGHT FAILED",
            (
                "RESULT: PREFLIGHT FAILED"
                in output
            ),
        )

        report(
            "Existing marker warning forbids automatic deletion",
            (
                "Do NOT delete or reset it automatically."
                in output
            ),
        )

    # ------------------------------------------------
    # TEST 4
    # Test must not create the real production marker.
    # ------------------------------------------------

    production_marker = (
        final_preflight.get_claim_marker_path()
    )

    report(
        "Production marker was not created",
        not production_marker.exists(),
        str(production_marker),
    )

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print()
    print("=" * 72)
    print("TEST SUMMARY")
    print("=" * 72)
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print(
            "RESULT: PREFLIGHT MARKER TEST PASSED"
        )
    else:
        print(
            "RESULT: PREFLIGHT MARKER TEST FAILED"
        )

    print("=" * 72)

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()