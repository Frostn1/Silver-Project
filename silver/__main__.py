"""silver FILE.si ...                                writes the exports each file asks for
silver check FILE.si ...                          reports errors and writes nothing
silver check DATA.json --against FILE.si [--struct NAME]
                                                  checks JSON against a struct, or the file's data chunk"""
import json
import sys
from pathlib import Path

from silver.lang import VERSION, SilverError, check_json, parse, render, run


def check(args):
    if "--against" in args:
        i = args.index("--against")
        data, si, rest = args[:i], args[i + 1:i + 2], args[i + 2:]
        struct = rest[1] if rest[:1] == ["--struct"] and len(rest) == 2 else None
        if len(data) != 1 or not si or (rest and not struct):
            print(__doc__, file=sys.stderr)
            return 2
        try:
            program = parse(Path(si[0]).read_text(encoding="utf-8"), si[0])
            value = json.loads(Path(data[0]).read_text(encoding="utf-8"))
            problems = check_json(value, program, struct)
        except (SilverError, OSError, ValueError) as e:
            print(f"{data[0]}: {e}", file=sys.stderr)
            return 1
        for p in problems:
            print(f"{data[0]}: {p}", file=sys.stderr)
        if not problems:
            print(f"{data[0]} matches {struct or si[0]}")
        return 1 if problems else 0
    failed = 0
    for path in args:
        try:
            program = parse(Path(path).read_text(encoding="utf-8"), path)
            for kind in program.exports:
                render(program, kind)
        except (SilverError, OSError) as e:
            print(f"{path}: {e}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(f"Silver {VERSION}\n{__doc__}")
        return 0 if args else 2
    if args[0] == "check":
        return check(args[1:]) if args[1:] else 2
    failed = 0
    for path in args:
        try:
            for out in run(path):
                print(f"{path} -> {out}")
        except (SilverError, OSError) as e:
            print(f"{path}: {e}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
