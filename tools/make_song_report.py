"""Create an aggregate report without redistributing recordings or song note sequences."""

import json
from pathlib import Path

import numpy as np

directory = Path("runtime/song-benchmark")
rows = json.loads((directory / "results.json").read_text())
tested = [r for r in rows if r["status"] == "tested"]
summary = {
    "tested_clips": len(tested),
    "songs_requested": len(rows),
    "seconds_per_clip": 15,
    "total_audio_seconds": sum(r["clip_seconds"] for r in tested),
    "raw_notes": sum(r["raw_notes"] for r in tested),
    "tab_notes": sum(r["tab_notes"] for r in tested),
    "discarded_fraction": 1
    - sum(r["tab_notes"] for r in tested) / sum(r["raw_notes"] for r in tested),
    "median_model_seconds": float(np.median([r["model_seconds"] for r in tested])),
    "observed_p95_model_seconds": float(
        np.percentile([r["model_seconds"] for r in tested], 95)
    ),
    "median_end_to_end_seconds": float(
        np.median([r["end_to_end_seconds"] for r in tested])
    ),
    "observed_p95_end_to_end_seconds": float(
        np.percentile([r["end_to_end_seconds"] for r in tested], 95)
    ),
    "invalid_tab_positions": sum(r["invalid_tab_positions"] for r in tested),
    "accuracy_f1": None,
    "scope": "Full-mix stress test; first 15 seconds of public Apple previews, not full songs or isolated guitar.",
    "date": "2026-10-13",
    "accuracy_limitation": "No timestamped, guitar-only ground truth. Completion, note retention and valid fingerings are not accuracy measures.",
}
public_rows = [
    {k: v for k, v in r.items() if k not in ("preview_url", "lesson")} for r in rows
]
report = {"summary": summary, "songs": public_rows}
(directory / "report.json").write_text(json.dumps(report, indent=2))
(directory / "report.md").write_text(
    f"""# RiffForge: real-recording stress test

Test date: 13 October 2026. Dataset: {len(rows)} requested songs; one 15-second public Apple recording preview per song. Preview position within the full track is unknown. This is not a full-song, intro-riff or isolated-guitar benchmark.

## Observed results

- {len(tested)}/{len(rows)} jobs completed via real upload API and background worker.
- {summary["raw_notes"]} raw model events; {summary["tab_notes"]} events retained by the monophonic tab selector.
- {summary["discarded_fraction"]:.1%} of raw model events excluded from the playable line, weighted across all detected notes.
- Median model time: {summary["median_model_seconds"]:.3f}s; observed batch p95: {summary["observed_p95_model_seconds"]:.3f}s.
- Median upload-to-completion time: {summary["median_end_to_end_seconds"]:.3f}s; observed batch p95: {summary["observed_p95_end_to_end_seconds"]:.3f}s. Sequential local run; these are not production latency guarantees.
- {summary["invalid_tab_positions"]} invalid string/fret/pitch combinations. This measures guitar mapping consistency, not whether the predicted music is correct.

## What this establishes

The pipeline can process these recordings and produce structurally playable tabs. Reducing polyphonic full mixes to one line discards substantial detected material. The selector has no instrument identity model: retained notes may come from vocals, keyboards, bass or guitar.

No note-accuracy percentage or onset/offset F1 is available: the folder's practice notes and lesson links do not provide annotated references for the exact preview segments. A high retention rate is not a better transcription score. Original tuning, effect processing and the unknown preview section also limit comparisons with lesson arrangements.

## Recording links and per-song measurements

"""
    + "\n".join(
        f"- [{r['artist']} — {r['song']}]({r.get('source_url', '')}) · {r.get('recording_title', 'Unavailable')} / {r.get('album', '')} · {r.get('raw_notes', '—')} raw → {r.get('tab_notes', '—')} tab notes · {r.get('discarded_fraction', 0):.1%} excluded · {r.get('model_seconds', '—')}s model time"
        for r in rows
    )
    + """

## Next evaluation

Use licensed or self-recorded isolated guitar for exact song sections, verified tuning, and manually reviewed timestamped note labels. Then evaluate guitar-note onset/offset F1, source contamination, edit rate and fingering quality. Add source separation before claiming full-band guitar transcription. Separate predicted raw polyphony from monophonic-tab loss so improvements can be measured honestly.

Audio previews and song note sequences are retained only under the ignored local runtime directory; this report contains aggregate measurements and source links.
""",
    encoding="utf-8",
)
print(json.dumps(summary, indent=2))
