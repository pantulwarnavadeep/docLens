"""Which part of FableCut a chunk is about, by keyword rules (no model).

Each area has patterns. If the chunk's own heading (the last breadcrumb item)
matches any area, the area with the most matches there wins. Otherwise a chunk
scores 3 per match in its heading path and 1 per match in its text, and a best
score under 2 is "general". Ties go to the area listed first.
"""

import re

AREA_RULES_VERSION = "1"
"""Bump when the rules change, so chunks are re-indexed with the new areas."""

GENERAL = "general"
_RULES: dict[str, str] = {
    "timeline": r"timeline|tracks?\b|clips?\b|trim|split|ripple|snap|markers?\b|playhead|gaps?\b"
    r"|sequences?\b|\blift\b|\bextract\b|\binsert\b",
    "monitor": r"monitor|preview|playback|\bplay\b|program|safe area|guides|scrub|shuttle",
    "media": r"import|\bmedia\b|\bbin\b|library|prox(y|ies)|relink|upload|assets?\b|stickers?",
    "inspector": r"inspector|transform|keyframe|opacity|\bcrop|position|\bscale|rotat",
    "text": r"\btitles?\b|fonts?\b|kinetic|typograph|lower third",
    "motion": r"motion|tracking|\bmasks?\b|shapes?\b|parent|paths?\b|\bnulls?\b",
    "audio": r"audio|mixer|volume|crossfade|\bfades?\b|\bduck|loudness|\bgain\b|\bpan\b"
    r"|\bbus(es)?\b|reverb|\beq\b|music|\bvoice|denoise|silence|\bbeats?\b",
    "color": r"colou?r|grad(e|ing)\b|\bluts?\b|scopes?\b|exposure|saturation|white balance",
    "captions": r"captions?|subtitles?|\bsrt\b",
    "transcript": r"transcri(pt|b)",
    "export": r"export|render|deliver|encod|ffmpeg|\bqueue\b|bitrate|codec",
    "projects": r"\bprojects?\b|versions?\b|backup|workflows?\b",
    "settings": r"settings?\b|preferences?|layout|workspace",
    "search": r"\bsearch|ctrl/cmd\+k|command palette",
    "automation": r"\bmcp\b|rest api|/api/|\bagents?\b|project\.json|patch op",
}
_PATTERNS = {area: re.compile(pattern) for area, pattern in _RULES.items()}
AREAS = (*_RULES, GENERAL)


def classify_area(breadcrumb: tuple[str, ...], text: str) -> str:
    if breadcrumb:
        title = breadcrumb[-1].lower()
        counts = {area: len(p.findall(title)) for area, p in _PATTERNS.items()}
        top = max(counts.values())
        if top:
            return next(area for area, count in counts.items() if count == top)
    heading = " ".join(breadcrumb).lower()
    body = text.lower()
    best, best_score = GENERAL, 1
    for area, pattern in _PATTERNS.items():
        score = 3 * len(pattern.findall(heading)) + len(pattern.findall(body))
        if score > best_score:
            best, best_score = area, score
    return best
