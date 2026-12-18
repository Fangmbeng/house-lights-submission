import sys


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: settle.py INPUT_DIR OUTPUT_DIR", file=sys.stderr)
        return 2
    print("settle.py: not ported yet", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
