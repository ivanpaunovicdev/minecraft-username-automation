# Minecraft Username Automation

Python portfolio project exploring authenticated API integration, request scheduling, response classification and safe state management for Minecraft Java profiles.

## Architecture

- `auth_cache.py`, `preauth.py`: Microsoft authentication and session preparation.
- `availability_check.py`, `profile_state.py`: availability and profile-state checks.
- `scheduler.py`, `schedule_builder.py`: scheduling.
- `claim_orchestrator.py`, `claim_latch.py`, `claim_transport.py`: guarded request workflow and persistent single-attempt protection.
- `*_test.py`, `*_simulator.py`: test fixtures, simulations and diagnostics.

## Setup

Use Python 3.14 (the original project environment) and install dependencies with `python -m pip install -r requirements.txt`. Configuration reads environment variables; `.env.example` is a reference only and is not automatically loaded. Set variables in your shell if needed. Use your own authorized Microsoft application configuration.

The public configuration defaults to `DRY_RUN=True` and `LIVE_CLAIM_ARMED=False`. Dry-run does not necessarily mean offline: authentication, diagnostics and availability checks can contact external services. Do not run live diagnostics or claim workflows without authorization. Respect service terms and rate limits; stop on throttling. Never commit authentication caches, logs or account information.

## Testing

The repository includes historical regression tests and offline simulations. Some tests and diagnostics contact external services, and historical fixtures contain example target names and dates. Review each script before executing it. The public export was syntax-checked only; the full regression suite and live authentication were not run after sanitization.

## Privacy

The public export excludes the original authentication cache, logs, compiled bytecode and historical operational checklists. The original local configuration was replaced with environment-based placeholders.
