"""Offer reproducible starting colors for a brief without storing project history."""
import argparse
from hashlib import sha256
from unicodedata import normalize


# Background family -> light and dark variants, each with canvas, text, accent.
# Canvas also serves as the text color on a solid accent fill.
PALETTES = {
    "graphite": (("FAFAFA", "171717", "373737"), ("1C1C1C", "F5F5F5", "C4C4C4")),
    "paper":    (("FFFDF6", "282219", "A32B1B"), ("24211F", "FBF5EA", "FF956F")),
    "clay":     (("F7DBCD", "36170F", "723129"), ("541F17", "FFF4E9", "FFD98E")),
    "citrus":   (("FFDF54", "232019", "422F8E"), ("302412", "FFFAE5", "FFD941")),
    "rose":     (("FFE5EC", "381522", "9D1247"), ("46152C", "FFF1F4", "FFACC8")),
    "lilac":    (("E9E1FF", "271449", "6229AF"), ("291D44", "F3EDFF", "D9BCFF")),
    "sky":      (("DAEEFE", "102C43", "923504"), ("112F49", "E5F3FF", "FFAF75")),
    "cobalt":   (("F1F4FF", "141B40", "193CCC"), ("192F9D", "FFFFFF", "FFF294")),
    "moss":     (("E6ECD9", "20291A", "385421"), ("213524", "F5F8EC", "CDE68B")),
}


def suggest(brief, mode=None, avoid=()):
    key = normalize("NFC", " ".join(brief.split()).casefold())
    if not key:
        raise ValueError("Provide a project name or brief.")
    def rank(family):
        return sha256(f"{key}/{family}".encode()).digest()

    candidates = sorted(PALETTES.keys() - set(avoid), key=rank)[:3]
    if len(candidates) < 3:
        raise ValueError("Leave at least three background families available.")

    # Include both light and dark when the brief leaves brightness open.
    modes = ["light", "dark"]
    seed = sha256(key.encode()).digest()
    if seed[0] % 2:
        modes.reverse()
    modes.append(modes[seed[1] % 2])
    result = []
    for family, default_mode in zip(candidates, modes):
        variant = mode or default_mode
        light, dark = PALETTES[family]
        colors = dark if variant == "dark" else light
        result.append((family, variant, *("#" + color for color in colors)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", help="Project and purpose used as a stable seed")
    parser.add_argument("--mode", choices=("light", "dark"))
    parser.add_argument("--avoid", nargs="+", choices=sorted(PALETTES), default=(),
                        help="Skip these background families")
    args = parser.parse_args()
    try:
        rows = suggest(args.brief, args.mode, args.avoid)
    except ValueError as exc:
        parser.error(str(exc))
    print("family    mode   canvas   text     accent   on-accent")
    for family, mode, canvas, text, accent in rows:
        print(f"{family:9} {mode:6} {canvas}  {text}  {accent}  {canvas}")


if __name__ == "__main__":
    main()
