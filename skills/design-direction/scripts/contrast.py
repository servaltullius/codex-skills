"""Compare opaque sRGB text colors. No claims about rendered accessibility."""
import argparse
import re


def luminance(value):
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
        raise ValueError(f"Expected an opaque RRGGBB or #RRGGBB color, got {value!r}")

    def linear(channel):
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, bytes.fromhex(value.lstrip("#")))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    dark, light = sorted((luminance(a), luminance(b)))
    return (light + 0.05) / (dark + 0.05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("background")
    parser.add_argument("text")
    parser.add_argument("accent", nargs="?")
    args = parser.parse_args()
    try:
        pairs = [("text/background", ratio(args.text, args.background))]
        if args.accent is not None:
            pairs.append(("accent/background", ratio(args.accent, args.background)))
            adjacent = ratio(args.text, args.accent)
    except ValueError as error:
        parser.error(str(error))
    for label, value in pairs:
        print(f"{label} {value:.3f}:1  normal text >= 4.5: {value >= 4.5}"
              f"  large text/non-text >= 3: {value >= 3}")
    if args.accent is not None:
        print(f"accent/text {adjacent:.3f}:1  inline links: keep a visible non-color cue")


if __name__ == "__main__":
    main()
