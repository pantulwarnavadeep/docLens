# fablecut D4 answers: corrected results

The original run is `fablecut-20261219-0100-answers.md`, kept exactly as generated. This
file regrades the same saved answers; no answer was changed or asked again for the table.

| Stage | Fact accuracy |
|---|---|
| Original run, as graded | 91.7% (55/60) |
| + matcher fix: short words, non-breaking hyphens (DECISIONS #95) | 96.7% (58/60) |
| + audio-hold: "single frame" accepted as "one frame" (DECISIONS #96) | 98.3% (59/60) |

All other D4 metrics are unchanged from the original report. The case still wrong in
this run is snapping.

## Why each case changed

- **lift-vs-extract, send-to-device, remove-track**: grader bug. The answers say "a gap",
  "`.zip`" and "Right‑click" (non-breaking hyphen). Facts of three characters had to be
  bold terms, and that hyphen was not folded to "-".
- **audio-hold**: wording, not an error. The answer says it "loops a single frame of
  audio"; the README says "one frame" and FableCut's own changelog "a single frame".
- These corrections were made after seeing the answers, so they are reported apart from
  the original score, not in place of it.

## snapping: a retrieval miss, not a model error

The source graded as "gold rank 2" (*README > Features > Editing*) only says snap targets
"are picked from the ▾ beside Snap"; it never says how to turn snapping off. The chunk that
does (*Keyboard shortcuts > Timeline view and tracks*: N, snapping on / off) was hybrid
rank 30, outside the 30-candidate pool, so the model never saw it. Declining was right for
the excerpts it had. The gold label was too loose: recall@6 counted this as a hit.

With a 60-candidate pool (DECISIONS #94) the chunk ranks 1st, and a separate rerun of this
one case was answered correctly and cited. That rerun is not counted in the table.

| Pool | MRR@6 | Retrieval median | p90 |
|---|---|---|---|
| 30 | 0.856 | 1.19 s | 1.71 s |
| 60 | 0.864 | 1.93 s | 5.24 s |

The gain comes from one question that also motivated the change, so it is not evidence
that the larger pool generalises. A held-out question set is planned for that.

## Other notes

- play-reverse: the gold source is not retrieved; the answer is right, from the 1.9.0 changelog.
- The "models" line in the original header is the configured fallback chain. Models that
  answered: groq-gpt-oss-120b 53, groq-gpt-oss-20b 12, none 3.
