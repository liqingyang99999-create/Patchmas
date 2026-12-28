"""Small, inspectable policy over untrusted public release notes.

Each finding records its original line. The analyst never follows links or
executes source text. This catches explicit cues, not all breaking changes.
"""
from __future__ import annotations

from collections import Counter
import re
import unicodedata

from .constraints import BOUNDARY, NEGATED, PythonNotes, inline_text
from .github import DEFAULTS, SourceError, validate_repos

PYTHONS = tuple(f"3.{n}" for n in range(8, 16))
TOPICS = ("FunctionAuth", "certificates", "routing", "serialization", "cookies",
          "ImageCms", "typing", "CLI", "webhooks", "Python", "Sprites", "JSON")
DEFAULT_PREFS = {"runtime": "3.9", "topics": ["FunctionAuth"], "repos": list(DEFAULTS)}

SECURITY = re.compile(
    r"\b(?:security (?:fix(?:es)?|patch(?:es)?|issues?|update|release)|"
    r"vulnerabilit(?:y|ies)|cve-\d{4}-\d{4,}|ghsa-[\da-z-]+)\b", re.I)
BREAKING = re.compile(
    r"\b(?:breaking changes?|backwards? incompatible|"
    r"drops? support for|dropped support for|no longer supports?|"
    r"removes?|removed|deprecates?|deprecated|deprecating)\b", re.I)
COSMETIC = re.compile(
    r"\bdeprecated[)\x27\x22\x60*]* (?:help|warning|message|label|wording|description|text)\b|"
    r"\b(?:remove[ds]?|deprecate[ds]?) (?:a |the )?(?:typos?|spelling|examples?|comments?|docs? files?)\b", re.I)
NOISE = re.compile(
    r"^\s*(?:https?://|[<]|---|===|#+\s*v?\d+\.\d+|#*\s*(?:what['’]s changed|changelog|version|"
    r"full changelog|contributors|sponsors|documentation|new contributors|changes)\b)", re.I)


def validate_prefs(prefs):
    if not isinstance(prefs, dict) or set(prefs) != set(DEFAULT_PREFS):
        raise SourceError("Invalid stack settings.")
    if prefs["runtime"] not in PYTHONS:
        raise SourceError("Choose a supported Python version.")
    topics = prefs["topics"]
    if (not isinstance(topics, list) or len(topics) > len(TOPICS)
            or any(t not in TOPICS for t in topics) or len(set(topics)) != len(topics)):
        raise SourceError("Choose terms from the catalog.")
    validate_repos(prefs["repos"])


def clean(s, limit=190):
    value = " ".join("".join(c for c in s if not unicodedata.category(c).startswith("C")).split())
    return value[:limit - 1] + "…" if len(value) > limit else value


def focus(line, pos):
    # Preserve whitespace and use a contiguous slice of the quoted line.
    # Display controls are omitted. No ellipsis is inserted into source text.
    start = max(pos - 58, 0) if len(line) > 186 else 0
    return "".join(c for c in line[start:start + 186]
                   if c == "\t" or not unicodedata.category(c).startswith("C"))


def finding(kind, score, title, why, action, line, number, pos=0):
    return {"kind": kind, "score": score, "title": title, "why": why,
            "action": action, "line": number, "quote": focus(line, pos)}


# Brief, evidence-specific prompts. Scope remains a manual check even when
# the selected runtime meets the first lower bound mentioned in the release.
REVIEW = {
    "exception": (
        "A support exception or known issue could affect Python {runtime}.",
        "Check the stated exclusions, platform and affected patch releases."),
    "range": (
        "Python {runtime} may still be excluded by a version range or an exception.",
        "Compare the full version range and exclusions with your exact interpreter."),
    "multiple": (
        "The notes contain multiple Python requirements. Python {runtime} may not meet all of them.",
        "Check the requirements of each component you actually use."),
    "patch": (
        "Your profile specifies Python {runtime}. The note also specifies a patch level.",
        "Check the full interpreter version and the exact patch requirement."),
    "component": (
        "The constraint may apply to tools, tests or a component outside your Python {runtime} runtime.",
        "Check whether the named component is installed or used by your project."),
    "platform": (
        "Your platform or interpreter may affect whether this applies to Python {runtime}.",
        "Check the target operating system, architecture and Python implementation."),
    "future": (
        "The note describes a planned change. Its effective release is uncertain.",
        "Check when the requirement takes effect before changing your current pin."),
    "reference": (
        "This wording may be historical, quoted or corrected.",
        "Verify the current requirement in the published package metadata."),
    "deprecated": (
        "A deprecation can precede the end of support. Check the timeline for Python {runtime}.",
        "Check the migration timeline and the versions that still receive fixes."),
    "condition": (
        "Your Python {runtime} profile cannot resolve this condition on its own.",
        "Check the qualification against your actual installation and usage."),
}


def python_finding(claim, current):
    """Turn one note-level decision into a bounded, source-backed finding."""
    ref = claim.source
    source = (ref.text, ref.line, ref.pos)
    if claim.reason:
        why, action = REVIEW[claim.reason]
        prospective = claim.reason in ("future", "reference")
        why = why.format(runtime=current)
        hit = finding("scope", 55 if prospective else 74, "Check Python requirements",
                      why, action, *source)
        hit["constraint"] = claim.reason
        other = claim.context
        if other:
            quote = focus(other.text, other.pos)
            if (other.line, quote) != (ref.line, hit["quote"]):
                hit["related"] = {"line": other.line, "quote": quote}
        return hit

    version = ".".join(claim.version.split(".")[:2])
    if claim.kind == "withdrawal":
        if current == version:
            return finding("support", 95, f"Python {version} support dropped",
                           f"The notes explicitly end support for your Python {current}.",
                           "Check the supported versions before changing your pin. No new minimum is implied.",
                           *source)
        return finding("other_runtime", 0, f"Python {version} support dropped",
                       f"The quoted change names Python {version}. It does not establish support for your Python {current}.",
                       "Check the full support matrix before upgrading.", *source)

    if int(current[2:]) < int(version[2:]):
        hit = finding("runtime", 100, f"Python {version} required",
                      f"Your Python {current} is below the stated {version} minimum.",
                      f"Test this release on Python {version} or later before changing your pin.", *source)
    else:
        hit = finding("compatible", 0, f"Python {version} minimum met",
                      f"Your Python {current} meets this stated requirement.",
                      "Check the remaining dependencies before upgrading.", *source)
    hit["minimum"] = version
    return hit


def analyze(body, prefs):
    requirements = PythonNotes()
    hits = {}
    sample = None
    fenced = False
    uncertain = False
    current = prefs["runtime"]
    terms = [(term, re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I))
             for term in prefs["topics"]]
    lines = body.splitlines()
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced or not line:
            continue
        parsed, offsets = inline_text(line)
        following = lines[number].strip() if number < len(lines) else ""
        support = requirements.observe(parsed, offsets, line, number, following)
        if NOISE.search(line):
            continue
        if sample is None:
            sample = (line, number)
        span = 0
        for pattern, name in ((SECURITY, "security"), (BREAKING, "breaking")):
            for match in pattern.finditer(parsed):
                if name == "breaking":
                    # Both sequences are in source order. Consume each span once.
                    while span < len(support) and support[span][1] <= match.start():
                        span += 1
                    if (span < len(support) and support[span][0] <= match.start()
                            or COSMETIC.match(parsed, match.start())):
                        continue
                left = parsed[max(0, match.start()-115):match.start()]
                if NEGATED.search(BOUNDARY.split(left)[-1]):
                    uncertain = True
                    continue
                if name == "security":
                    headline = ("Security fix mentioned" if re.search(r"\bsecurity (?:fix|patch)", parsed, re.I)
                                else "Security issue mentioned")
                    hit = finding(name, 85, headline,
                        "The publisher flags a security issue. Your installed version is unknown.",
                        "Compare the upstream advisory with your installed version and tests.",
                        line, number, offsets[match.start()])
                else:
                    hit = finding(name, 72, "Compatibility cue",
                        "The notes mention a removal, deprecation or change in support.",
                        "Check the quoted API against the calls your project makes.",
                        line, number, offsets[match.start()])
                hits.setdefault(hit["kind"], hit)
                break
        for term, pattern in terms:
            if term not in hits and (match := pattern.search(line)):
                hits[term] = finding("interest", 55, term + " mentioned",
                    f"“{term}” is on your watchlist.",
                    f"Check whether your project uses {term} in the way described.",
                    line, number, match.start())

    claim = requirements.decision()
    if claim:
        hits["runtime"] = python_finding(claim, current)
    uncertain = uncertain or requirements.uncertain
    if not hits:
        if not sample:
            hits["empty"] = finding("empty", 30, "No usable notes",
                "There is too little text to assess this release.",
                "Open the original release and check its changelog.", "", 0)
        else:
            line, number = sample
            title = "General caveat" if uncertain else "No matching cue"
            why = ("The note hedges or negates a change. No definite alert matched."
                   if uncertain else "No tracked term or explicit change matched the configured rules.")
            hits["quiet"] = finding("quiet", 0, title, why,
                "Read the source before upgrading. A quiet note provides no safety guarantee.",
                line, number)
    return sorted(hits.values(), key=lambda h: -h["score"])


def delta(before, after):
    """Bounded line-multiset diff, linear in input length. Reordering is separate."""
    left, right = before.splitlines(), after.splitlines()
    def changes(a, b):
        diff = Counter(a) - Counter(b)
        return {"count": sum(diff.values()), "lines": [clean(x) for x in list(diff)[:4]]}
    return {"added": changes(right, left), "removed": changes(left, right)}


def counterfactual(body, prefs, hits):
    """A preview requires positive proof of the same single floor after replay."""
    runtime_hits = [h for h in hits if h["kind"] in
                    {"runtime", "compatible", "scope", "support", "other_runtime"}]
    if len(runtime_hits) != 1 or runtime_hits[0]["kind"] != "runtime":
        return None
    before = runtime_hits[0]
    candidate = before.get("minimum")
    if candidate not in PYTHONS or int(candidate[2:]) <= int(prefs["runtime"][2:]):
        return None
    projected = analyze(body, {**prefs, "runtime": candidate})
    met = next((h for h in projected if h["kind"] == "compatible"), None)
    if not met or any(met[k] != before[k] for k in ("minimum", "line", "quote")):
        return None
    if any(h["kind"] in ("runtime", "scope", "support") for h in projected):
        return None
    remaining = [h["title"] for h in projected if h["score"]]
    return {"runtime": candidate, "remaining": remaining, "clears": True}
