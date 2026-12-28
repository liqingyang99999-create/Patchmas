"""Conservative reading of Python constraints in English release notes.

This module looks for evidence that a one-variable preview would be misleading.
It is deliberately not a package resolver. Only a single, unqualified minor
version floor is eligible. Independent cues are still handled by policy.py.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


# A destination after "from X to Y" is the new floor. Don't read X as the floor.
VERSION = r"3\.(?:0|[1-9][0-9]?)(?:\.[0-9]{1,6})?(?!\w|\.[0-9])"
NUMBER = re.compile(rf"(?<![\w.]){VERSION}")
BUMP = rf"(?:(?:(?:raised|bumped|increased|updated|changed) )?(?:from {VERSION} )?to )?"
MINIMUM = re.compile(
    r"\b(?:(?:"
    r"(?:minimum(?: supported| required)? (?:python(?: version)?|version of python)|"
    r"python(?:['’]s)? minimum(?: version)?)"
    rf"(?: is| was| has been)?(?: now)?(?: of)?\s*(?:[:=]\s*)?{BUMP}|"
    r"(?:requires?|needs?) (?:at least )?python\s*(?::\s*)?(?:(?:>=|≥|at least)\s*)?|"
    r"(?:requires-python|python_requires)\s*[:=]\s*['\x22]?(?:>=|≥)\s*|"
    r"python\s*(?:>=|≥)\s*)"
    rf"(?P<floor>{VERSION})|python (?P<postfix>{VERSION})"
    r"(?: ?\+| or (?:newer|later|higher|above))? (?:is )?(?:now )?required\b)", re.I)
SUPPORT_END = re.compile(
    r"\b(?:(?:drop(?:s|ped|ping)?|remov(?:e[ds]?|ing)|end(?:s|ed|ing)?) "
    rf"(?:support for python (?P<active>{VERSION})|python (?P<before>{VERSION}) support\b)|"
    rf"python (?P<after>{VERSION}) (?:is )?no longer supported\b|"
    rf"no longer supports? python (?P<verb>{VERSION})|"
    rf"(?:end[ -]of[ -]support|eol) (?:for )?python (?P<end>{VERSION})|"
    rf"(?:support for python (?P<passive>{VERSION})|python (?P<subject>{VERSION}) support) "
    r"(?:(?:is|was|has been) )?(?:now )?(?:dropped|removed|ended|discontinued)\b)", re.I)

BOUNDARY = re.compile(r"(?<=[.!?;])(?=\s)|\b(?:but|however|instead)\b", re.I)
NEGATED = re.compile(
    r"\b(?:no|without|not|never|doesn['’]t|won['’]t|may|might|"
    r"potentially|could|non|possible)\b[^.!?;:]{0,95}$", re.I)
# Cues that qualify a statement or the heading above it. All are looked up in
# the full clause, not just the words immediately preceding the version.
QUALIFIERS = tuple((name, re.compile(r"\b(?:" + pattern + r")\b", re.I)) for name, pattern in (
    ("reference", r"incorrect(?:ly)?|inaccurate|erroneous(?:ly)?|misleading|mistakenly|"
                  r"false warning|wrong(?:ly)?|typo|example[s]?|sample[s]?|"
                  r"(?:error|warning) (?:message|text)|used to|previously|formerly|"
                  r"(?:fixed|corrected|removed) (?:the |an? )?(?:warning|wording|message|text)|"
                  r"historical(?:ly)?|in older releases|previous releases?|lifted|reverted"),
    ("future", r"plans?|planning|planned|intend(?:s|ed)?|proposal|propos(?:e[ds]?|ing)|"
               r"will|would|shall|soon|future|eventually|upcoming|roadmap|postponed|delayed|deferred|"
               r"(?:expect|aim|going) to|next (?:major|minor|patch|release|version|cycle)|unreleased"),
    ("platform", r"windows|win32|win64|macos|os x|linux|unix|bsd|freebsd|android|ios|"
                 r"ubuntu|debian|alpine|arm(?:64)?|aarch64|x86(?:_64)?|amd64|"
                 r"ppc64|32[ -]bit|64[ -]bit|pypy|cpython|platform[ -]specific"),
    ("component", r"optional(?:ly)?|extras?|plugins?|extensions?|tests?|testing|"
                  r"dev(?:elopment|elopers?)?|docs?|documentation|ci|building|builds?|"
                  r"workers?|cli|command[ -]line|tools?|tooling|toolchains?|benchmarks?|linters?|"
                  r"contributing|contributors|debugging|integration tests?|"
                  r"devtools|add[ -]?ons?|experimental|speedups?|sdk|"
                  r"continuous integration|compiling|compilation"),
    ("condition", r"only|when|if|unless|provided that|depending on|"
                  r"for (?!all (?:users|platforms)|installation\b)(?:the |a )?\w+"),
))
LIMIT = re.compile(
    r"(?:[<>≤≥≠~=^]|!=)\s*=?\s*(?:v?\d|\*)|\.\*|"
    r"\b(?:except(?:ions?)?|exclude[ds]?|excluding|exclusions?|outside|between|"
    r"exactly|at most|maximum|lower|earlier|older|prior to|below|before|through|until|"
    r"higher than|later than|less than|newer than|upper bounds?|pinned)\b", re.I)
PROBLEM = re.compile(
    r"\b(?:unsupported|incompatible|incompatibilit(?:y|ies)|"
    r"(?:not|never|no longer) (?:(?:yet|currently|officially) )?(?:supported|available|compatible|usable|working)|"
    r"(?:do(?:es)? not|doesn['’]t|cannot|can['’]t|won['’]t) (?:run|support|work|install)|"
    r"no support|known (?:issues?|limitations?|bugs?)|crash(?:es|ed|ing)?|"
    r"fail(?:s|ed|ing|ures?)?|broken|regressions?|breaks?|"
    r"blacklisted|blocked|avoid|rejected|not allowed|ineligible|not python 3)\b", re.I)
# Suffixes, wildcard pins and version lists are outside minor-only precision.
NON_FINAL = re.compile(
    r"(?<![\w.])3\.\d+(?:\.\d+)?(?:[.-]?(?:rc|dev|post|preview|alpha|beta|a|b)\.?\d+|"
    r"\.[x*]|[+-][a-z]\w*)", re.I)
AFFIRMED = re.compile(
    rf"\b(?:still supports? python (?P<active>{VERSION})|"
    rf"python (?P<passive>{VERSION}) (?:is still supported|remains supported|still works))\b", re.I)
RETRACTION = re.compile(
    r"\b(?:restriction|requirement|version|warning|statement|limit|minimum|message|constraint)"
    r".{0,60}\b(?:obsolete|wrong|incorrect|reverted|withdrawn|lifted|no longer applies)\b", re.I)
NEED = re.compile(r"\b(?:require[ds]?|need(?:s|ed)?|necessary|mandatory|minimum|must|supports? only)\b", re.I)
INFORMATIONAL = re.compile(
    r"\b(?:added|adds?|restored|introduced|now available|works?|tested|validated|improved)\b", re.I)
# A dangling exception may be separated from its floor by an intervening
# paragraph. Keep this link limited to an exclusion plus a version number.
EXCEPTION_LEAD = re.compile(
    r"^(?:[-+•]\s*)?(?:!=|≠|<|≤|(?:except|excluding|unsupported|avoid|not supported|"
    r"other than|but not)\b)", re.I)
RESOLVED = re.compile(r"\b(?:fixe[ds]|fix|resolved|corrected|addressed|mitigated)\b", re.I)
VERSION_SECTION = re.compile(r"\b(?:compatibility|exceptions?|exclusions?|limitations?|known issues?|requirements?)\b", re.I)
DEPRECATION = re.compile(r"\bdeprecat(?:e[ds]?|ing|ion)\b", re.I)
PYTHON = re.compile(r"\bpython(?:_(?:requires|(?:full_)?version))?\b", re.I)
METADATA = re.compile(r"\b(?:requires-python|python_requires|python_(?:full_)?version)\b", re.I)
HEADING = re.compile(r"^(#{1,6})\s+(.+)")
SUBTITLE = re.compile(r"^(?:={3,}|-{3,})$")
LABEL = re.compile(r"^(?:[-+•]\s+)?([^:]{1,100}):$")
STARTS_CONTINUATION = re.compile(
    r"^(?:[-+•]\s*)?(?:[<>=!~≠≤≥,]|3\.\d|(?:and|or|except|excluding|but|unless|"
    r"only|for|when|if|on|under|with|without|provided|due to|which|that|"
    r"before|through|until|not|other than|outside|known issue[s]?|note|warning|caution|important)\b)", re.I)
END_CONTINUATION = re.compile(
    r"(?:[,:(]|(?:\b(?:and|or|only|except|excluding|with|without|to|on|for|"
    r"under|unless|when|if|will|must|not|require[sd]?|python))\b)$", re.I)
NOISE = re.compile(r"^(?:https?://|</?[A-Za-z]|<!--|---|===)", re.I)


@dataclass(frozen=True, slots=True)
class Evidence:
    text: str
    line: int
    pos: int = 0


@dataclass(frozen=True, slots=True)
class Claim:
    kind: str         # floor, withdrawal or caveat
    source: Evidence
    version: str = ""
    reason: str = ""
    context: Evidence | None = None


def inline_text(source):
    """Keep original text offsets when stripping emphasis and inline backticks."""
    if not any(mark in source for mark in ("*", chr(96), "  ", "\t")):
        return source, range(len(source))
    words, offsets = [], []
    for token in re.finditer(r"(?:[^*\x60\s]|(?<=\.)\*(?!\*))+", source):
        if words:
            offsets.append(token.start() - 1)
        words.append(token.group())
        offsets.extend(range(token.start(), token.end()))
    return " ".join(words), offsets


def qualifier(text):
    return next((name for name, pattern in QUALIFIERS if pattern.search(text)), "")


def clauses(text):
    """Yield actual start offsets, even if the exact clause occurs twice."""
    start = 0
    for boundary in BOUNDARY.finditer(text):
        if start < boundary.start():
            yield start, text[start:boundary.start()]
        start = boundary.end()
    if start < len(text):
        yield start, text[start:]


def claim_reason(clause, match, version, dropped):
    """A version we can read need not be a requirement we can settle."""
    left, right = clause[:match.start()], clause[match.end():]
    outside = left + " " + right
    # Apply scope only outside the parsed grammar: "support for Python" is
    # different from a requirement "for the worker".
    reason = qualifier(outside)
    if left.rstrip().endswith((">", '"', "'", "“", "‘")):
        return "reference"
    if NON_FINAL.search(clause):
        return "range"
    if reason in ("reference", "future"):
        return reason
    if PROBLEM.search(outside):
        return "exception"
    if DEPRECATION.search(outside):
        return "deprecated"
    if NUMBER.search(right) or (PYTHON.search(left) and NUMBER.search(left)) or LIMIT.search(outside):
        return "range"
    if version.count(".") == 2 and (dropped or not version.endswith(".0")):
        return "patch"
    if re.search(r"\bwas\s+(?:now\s+)?3\.", match.group(), re.I):
        return "reference"
    return reason


class PythonNotes:
    """Read one note, tracking section context and cross-line restrictions."""

    def __init__(self):
        self.claims: list[Claim] = []
        self.affirmed: list[Claim] = []
        self.uncertain = False
        self.sections: list[tuple[int, str, Evidence]] = []
        self.pending: tuple[str, Evidence] | None = None
        self.previous_python = False
        self.previous_open = False

    def _section(self, text, source, following):
        match = HEADING.match(text)
        label = LABEL.match(text)
        if match:
            level, title = len(match[1]), match[2]
        elif SUBTITLE.fullmatch(following):
            level, title = (1 if following.startswith("=") else 2), text
        elif label:
            # Treat a short, standalone "Build requirements:" style label as
            # a local subheading. It cannot erase an enclosing Markdown scope.
            level, title = 7, label[1]
        else:
            return
        while self.sections and self.sections[-1][0] >= level:
            self.sections.pop()
        reason = qualifier(title)
        if not reason and (PROBLEM.search(title) or LIMIT.search(title)):
            reason = "exception"
        self.sections.append((level, reason, source))
        self.previous_python = bool(PYTHON.search(title) or (self.claims and VERSION_SECTION.search(title)))
        self.previous_open = bool(label)
        self.pending = None
        return True

    def _restriction(self, text, explicit, connected):
        """Find a disqualifier even when the publisher didn't repeat 'requires'."""
        numbered = NUMBER.search(text)
        continuation = connected and (self.previous_open or STARTS_CONTINUATION.search(text))
        context = qualifier(text) if numbered or continuation else ""
        if not explicit:
            if not connected:
                return ""
            if RETRACTION.search(text):
                return "reference"
            if PROBLEM.search(text) and qualifier(text) == "platform":
                return "exception"
            if re.search(r"\bonly\b", text, re.I) and qualifier(text) in ("platform", "component"):
                return qualifier(text)
            # A separate dependency (e.g. Django >=3.2) isn't a Python constraint.
            if not continuation and not (numbered and context and NEED.search(text)):
                return ""
        if re.search(r"\b(?:not|no longer|never) (?:a )?(?:minimum|require[ds]?|need(?:s|ed)?)\b", text, re.I):
            self.uncertain = True
            return ""
        if NON_FINAL.search(text):
            return "range"
        if PROBLEM.search(text) and (numbered or continuation):
            return "" if RESOLVED.search(text) and not LIMIT.search(text) else "exception"
        if LIMIT.search(text) and (numbered or continuation or METADATA.search(text)):
            return "range"
        if numbered:
            if DEPRECATION.search(text) and explicit:
                return "deprecated"
            if METADATA.search(text) or re.search(r"\b(?:versions?|support)\b", text, re.I) and (
                len(NUMBER.findall(text)) > 1 or re.search(r"\b(?:ends? at|up to)\b", text, re.I)
            ):
                return "range"
            if NEED.search(text):
                return context or "condition"
            # Elliptical constraints often omit the verb on the second line,
            # such as a version followed only by a platform or component.
            if explicit and context and not (RESOLVED.search(text) or INFORMATIONAL.search(text)):
                return context
        if continuation:
            return qualifier(text) or ("range" if numbered else "")
        return ""

    def observe(self, syntax, offsets, line, number, following=""):
        """Return support verb spans consumed by the more specific Python rule."""
        source = Evidence(line, number)
        heading = self._section(syntax, source, following)
        if not syntax or NOISE.match(syntax) or (heading and not NUMBER.search(syntax)):
            return []
        section = next(((why, ref) for _, why, ref in reversed(self.sections) if why), None)
        inherited = self.pending or section
        self.pending = None
        ended = []
        connected = self.previous_python
        mentions_python = bool(PYTHON.search(syntax))
        for start, clause in clauses(syntax):
            explicit = bool(PYTHON.search(clause))
            if not explicit and not connected:
                if self.claims and EXCEPTION_LEAD.match(clause.strip()) and NUMBER.search(clause):
                    connected = True
                else:
                    continue
            if explicit and (positive := AFFIRMED.search(clause)):
                version = positive[1] or positive[2]
                ref = Evidence(line, number, offsets[start + positive.start()])
                self.affirmed.append(Claim("caveat", ref, version, "exception"))
            found = False
            # Bound per-clause context checks. Two matches already preclude a
            # single floor. We still inspect later clauses and their evidence.
            for pattern, kind in ((MINIMUM, "floor"), (SUPPORT_END, "withdrawal")):
                if not explicit:
                    break
                kept = 0
                for match in pattern.finditer(clause):
                    where = start + match.start()
                    if kind == "withdrawal":
                        ended.append((where, start + match.end()))
                    found = True
                    if NEGATED.search(clause[max(0, match.start()-115):match.start()]):
                        self.uncertain = True
                        continue
                    version = next(value for value in match.groups() if value is not None)
                    reason = claim_reason(clause, match, version, kind == "withdrawal")
                    context = None
                    if inherited:
                        context = inherited[1]
                        reason = reason or inherited[0]
                    ref = Evidence(line, number, offsets[where])
                    self.claims.append(Claim(kind, ref, version, reason, context))
                    kept += 1
                    if kept == 2:
                        break
            if not found:
                reason = self._restriction(clause.strip(), explicit, connected)
                if reason:
                    pos = NUMBER.search(clause)
                    ref = Evidence(line, number, offsets[start + (pos.start() if pos else 0)])
                    self.claims.append(Claim("caveat", ref, reason=reason))
            connected = explicit or (connected and STARTS_CONTINUATION.search(clause.strip()) is not None)
        self.previous_python = mentions_python or connected
        self.previous_open = bool(END_CONTINUATION.search(syntax))
        if self.previous_open:
            reason = qualifier(syntax)
            if reason:
                self.pending = (reason, source)
        return ended

    def decision(self):
        """Select at most two excerpts, preferring an exception over boilerplate."""
        if not self.claims:
            return None
        primary = next((c for c in self.claims if c.kind == "floor"), self.claims[0])
        # A document saying an older minor still works conflicts with the
        # proposed floor. Don't treat all mentions of newly added support as limits.
        older = (c for c in self.affirmed if primary.kind == "floor"
                 and int(c.version.split(".")[1]) < int(primary.version.split(".")[1]))
        others = (c for c in (*self.claims, *older) if c is not primary)

        def rank(claim):
            if claim.kind == "withdrawal" or claim.reason == "exception":
                return 3
            if claim.reason in ("range", "patch"):
                return 2
            return 1
        other = max(others, key=rank, default=None)
        if other:
            reason = ("exception" if rank(other) == 3 else
                      other.reason if other.kind == "caveat" else
                      "multiple")
            return Claim("caveat", primary.source, reason=reason, context=other.source)
        return primary
