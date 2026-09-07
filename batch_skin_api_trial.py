"""Compatibility entry point for the full skin catalogue refresh."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "skin_gallery"))
from refresh import main


if __name__ == "__main__":
    main()
