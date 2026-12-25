"""Run the archive suite and reject missing or skipped coverage in CI."""
from pathlib import Path
import unittest


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.expectedFailures:
        raise SystemExit("Recovery tests must pass without omissions")
    if result.testsRun < 28:
        raise SystemExit("Expected at least 28 archive, custody and monitoring tests")
