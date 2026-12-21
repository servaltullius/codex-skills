"""Check specified prerequisites before the first action in static HTML source order."""
import argparse
import re
from html.parser import HTMLParser
from pathlib import Path


def compact(value):
    return "".join(value.split())


class Article(HTMLParser):
    # The input is a well-formed article or fragment, not the live DOM.
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())
    EXCLUDE = set("head title script style template noscript".split())
    BLOCK = set(("address article aside blockquote br dd div dl dt fieldset figcaption figure footer form "
                 "h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section table td th tr ul").split())

    def __init__(self):
        super().__init__()
        self.stack = []
        self.parts = []
        self.visible = []
        self.headings = []
        self.levels = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK:
            self.visible.append("\n")
        if tag in self.VOID:
            return
        attrs = dict(attrs)
        hidden = tag in self.EXCLUDE or "hidden" in attrs
        if self.stack:
            parent = self.stack[-1]
            hidden |= parent["hidden"]
            if parent["closed"]:
                if tag == "summary" and not parent["summary"]:
                    parent["summary"] = True
                else:
                    hidden = True
        start = len(self.parts) if not hidden and tag in ("h1", "h2", "h3", "h4", "h5", "h6") else None
        self.stack.append({"tag": tag, "heading": start, "hidden": hidden, "summary": False,
                           "closed": tag == "details" and "open" not in attrs})

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self.visible.append("\n")
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                start = self.stack[index]["heading"]
                if start is not None:
                    self.headings.append(("".join(self.parts[start:]), start))
                    self.levels.append(int(tag[1]))
                del self.stack[index:]
                break

    def handle_data(self, data):
        if not self.stack or not (self.stack[-1]["hidden"] or self.stack[-1]["closed"]):
            self.visible.append(data)
            self.parts.append(compact(data))


def scan(visible):
    """Find precautions the caller may not have supplied to --before."""
    blocks = [" ".join(p.split()) for p in visible.splitlines() if p.strip()]
    action = re.compile(r"실행|적용|제출|전송|확정|주문|결제|누르|클릭|저장|신청|설치|"
                        r"\b(?:apply|submit|send|order|pay|confirm|install|click|save)\b", re.I)
    caution = re.compile(r"하지\s*마|지\s*마세|말아\s*주|체크.{0,6}풀|선택.{0,4}해제|제외|금지|불가|"
                         r"\b(?:do not|don't|uncheck|deselect|exclude|never|non.refundable)\b", re.I)
    found = 0
    for i, line in enumerate(blocks):
        match = caution.search(line)
        if match:
            # Include previous list items even when the list itself has closed.
            context = " / ".join(blocks[max(0, i-2):i])
            prior = context + " / " + line[:match.start()]
            marker = "REVIEW" if action.search(prior) else "NOTE"
            print(f"{marker} block {i+1}  {prior[-160:]}>>{line[match.start():match.end()+75]}")
            found += 1
    print(f"Scan: {found} candidates. Check meaning and use --before for each related action.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--scan", action="store_true", help="List possible late warnings for review (not a verdict).")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--entry", action="append", help="Also check from every matching visible heading (substring).")
    scope.add_argument("--section", help="Only check each matching heading and its subsections, up to the next peer.")
    parser.add_argument("--avoid", action="append", default=[], help="Reject a specified phrase in the checked range.")
    parser.add_argument("--alias", action="append", default=[], help="Alternative phrase for the same action.")
    scope.add_argument("--from-text", help="Start at the first occurrence of this heading.")
    parser.add_argument("--literal", action="append", default=[],
                        help="Require an exact case-sensitive string in the visible article text.")
    parser.add_argument("--before", nargs=2, action="append", default=[],
                        metavar=("CONDITION", "ACTION"))
    args = parser.parse_args()
    if not args.before and (args.alias or (not args.avoid and
            (not (args.literal or args.scan) or args.entry or args.from_text is not None or args.section is not None))):
        parser.error("Use --before or --avoid for local checks, --literal for the whole article.")
    if any(not compact(s) for s in args.avoid):
        parser.error("Use a non-empty phrase to avoid.")
    if any(not compact(s) for s in args.literal):
        parser.error("Use a non-empty literal.")
    article = Article()
    article.feed(args.file.read_text(encoding="utf-8-sig"))
    article.close()
    text = "".join(article.parts)
    starts = [("top", 0, len(text))]
    if args.from_text is not None:
        heading = compact(args.from_text)
        if not heading or heading not in text:
            parser.error("Start phrase not found.")
        starts = [(heading, text.index(heading), len(text))]
    if args.section is not None:
        title = compact(args.section)
        starts = []
        offsets = [0]
        for part in article.parts:
            offsets.append(offsets[-1] + len(part))
        for index, (label, pos) in enumerate(article.headings):
            if title and title in label:
                end = next((offsets[article.headings[j][1]]
                            for j in range(index+1, len(article.headings))
                            if article.levels[j] <= article.levels[index]), len(text))
                starts.append((label, offsets[pos], end))
        if not starts:
            parser.error("Section heading not found: " + args.section)
    for entry in args.entry or []:
        matches = [(title, sum(map(len, article.parts[:i])), len(text)) for title, i in article.headings
                   if compact(entry) and compact(entry) in title]
        if not matches:
            parser.error("Heading not found: " + entry)
        starts.extend(matches)
    if args.alias and len({compact(b) for _, b in args.before}) != 1:
        parser.error("Use aliases with only one action.")
    failed = False
    visible = "".join(article.visible)
    if args.scan:
        scan(visible)
    for literal in args.literal:
        present = literal in visible
        print(f"{'OK' if present else 'MISSING'}  literal {literal!r}")
        failed |= not present
    for title, start, end in dict.fromkeys(starts):
        section = text[start:end]
        if args.entry or args.section is not None:
            print(f"[{title} @ {start}]")
        for phrase in args.avoid:
            pos = section.find(compact(phrase))
            if pos >= 0:
                print(f"FORBIDDEN  {phrase} [{pos}]")
                failed = True
        for condition, action in args.before:
            a = compact(condition)
            terms = [compact(s) for s in (action, *args.alias)]
            if not a or not all(terms) or a in terms:
                parser.error("Use distinct non-empty condition and action phrases.")
            first = section.find(a)
            second, term = min(((section.find(b), b) for b in terms if b in section),
                               default=(-1, terms[0]))
            if first < 0 or second < 0:
                status = "MISSING"
            elif first + len(a) > second:
                status = "ORDER"
            else:
                status = "OK"
            print(f"{status}  {condition} [{first}] -> {term if args.alias else action} [{second}]")
            failed |= status != "OK"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
