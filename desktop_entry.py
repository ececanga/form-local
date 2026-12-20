"""PyInstaller entry script (absolute package import also supports frozen workers)."""

from applylocal.desktop import main

if __name__ == "__main__":
    raise SystemExit(main())
