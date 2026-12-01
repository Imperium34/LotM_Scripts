"""Bakım zincirinde 1 bir bulgu, 2 denetimin çalışamadığı anlamına gelir."""

import runpy
import sys
import traceback


def main() -> int:
    sys.argv = sys.argv[1:]
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, int):
            return e.code
        if e.code is not None:
            print(e.code, file=sys.stderr)
            return 2
    except Exception:
        traceback.print_exc()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
