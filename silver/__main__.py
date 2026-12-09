"""python -m silver FILE.si ...  writes the exports each file asks for."""
import sys

from silver.lang import VERSION, SilverError, run


def main():
    paths = sys.argv[1:]
    if not paths or paths[0] in ("-h", "--help"):
        print(f"Silver {VERSION}\nusage: silver FILE.si [FILE.si ...]")
        return 0 if paths else 2
    failed = 0
    for path in paths:
        try:
            for out in run(path):
                print(f"{path} -> {out}")
        except (SilverError, OSError) as e:
            print(f"{path}: {e}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
