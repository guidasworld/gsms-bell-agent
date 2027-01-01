"""PyInstaller entrypoint wrapper so relative imports inside bell_agent work cleanly."""

from bell_agent.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
