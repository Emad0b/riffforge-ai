"""Private full-mix stress test. Audio and song transcriptions stay under runtime/."""

import argparse
import hashlib
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

import httpx
import imageio_ffmpeg

ROOT = Path("runtime/song-benchmark")
ROOT.mkdir(parents=True, exist_ok=True)


def normalize(text):
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("&", "and")).replace("and", "")


def fetch_json(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


def discover():
    inventory = json.loads(Path("runtime/song-inventory.json").read_text())
    catalog = []
    cache = {}
    for item in inventory:
        artist = item["artist"]
        if artist not in cache:
            url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
                {"term": artist, "entity": "song", "country": "GB", "limit": 200}
            )
            try:
                cache[artist] = fetch_json(url)["results"]
            except (
                OSError,
                ValueError,
                RuntimeError,
                KeyError,
                subprocess.SubprocessError,
                httpx.HTTPError,
            ) as error:
                cache[artist] = []
                print("SEARCH FAILED", artist, str(error), flush=True)
            time.sleep(3.2)
        expected = normalize(item["song"])
        candidates = [
            r
            for r in cache[artist]
            if normalize(r.get("artistName", "")) == normalize(artist)
            and normalize(re.split(r"\s*[\(\[]", r.get("trackName", ""))[0]) == expected
            and r.get("previewUrl")
        ]
        candidates.sort(
            key=lambda r: (
                "live" in r["trackName"].lower(),
                "karaoke" in r["trackName"].lower(),
                r.get("trackId", 0),
            )
        )
        found = candidates[0] if candidates else None
        record = {**item, "status": "found" if found else "not_found"}
        if found:
            record.update(
                {
                    "recording_title": found["trackName"],
                    "recording_artist": found["artistName"],
                    "album": found.get("collectionName"),
                    "track_id": found["trackId"],
                    "source_url": found["trackViewUrl"],
                    "preview_url": found["previewUrl"],
                    "kind": "full-mix commercial preview",
                    "segment": "first 15 seconds of preview; position in full song unknown",
                }
            )
        catalog.append(record)
        (ROOT / "catalog.json").write_text(json.dumps(catalog, indent=2))
        print(
            record["status"],
            artist,
            item["song"],
            record.get("recording_title", ""),
            flush=True,
        )
    return catalog


def run():
    catalog = json.loads((ROOT / "catalog.json").read_text())
    results = []
    with httpx.Client(base_url="http://127.0.0.1:8400/api", timeout=40) as client:
        token = None
        session_jobs = 0
        for item in catalog:
            record = dict(item)
            if item["status"] != "found":
                results.append(record)
                continue
            slug = str(item["track_id"])
            directory = ROOT / slug
            directory.mkdir(exist_ok=True)
            try:
                preview = directory / "preview.m4a"
                clip = directory / "clip.wav"
                url = item["preview_url"]
                host = urllib.parse.urlparse(url).hostname or ""
                if not url.startswith("https://") or not host.endswith(
                    (".apple.com", ".mzstatic.com")
                ):
                    raise ValueError("Unrecognized preview host")
                if not preview.exists():
                    with urllib.request.urlopen(url, timeout=30) as response:
                        content = response.read(20 * 1024 * 1024 + 1)
                    if len(content) > 20 * 1024 * 1024:
                        raise ValueError("Preview exceeded size bound")
                    preview.write_bytes(content)
                subprocess.run(
                    [
                        imageio_ffmpeg.get_ffmpeg_exe(),
                        "-nostdin",
                        "-v",
                        "error",
                        "-y",
                        "-i",
                        str(preview),
                        "-t",
                        "15",
                        "-ac",
                        "1",
                        "-ar",
                        "22050",
                        str(clip),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=30,
                )
                if not token or session_jobs >= 16:
                    token = client.post("/session").json()["token"]
                    session_jobs = 0
                headers = {"Authorization": "Bearer " + token}
                started = time.perf_counter()
                response = client.post(
                    "/transcriptions",
                    headers=headers,
                    files={
                        "file": (item["song"] + ".wav", clip.read_bytes(), "audio/wav")
                    },
                )
                response.raise_for_status()
                job_id = response.json()["id"]
                session_jobs += 1
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    response = client.get("/transcriptions/" + job_id, headers=headers)
                    response.raise_for_status()
                    job = response.json()
                    if job["state"] in ("complete", "failed"):
                        break
                    time.sleep(0.2)
                if job["state"] != "complete":
                    raise RuntimeError(job.get("error") or "Job timed out")
                result = job["result"]
                raw = result["raw_notes"]
                notes = result["notes"]
                sorted_raw = sorted(raw, key=lambda n: n["start"])
                overlap = sum(
                    any(other["end"] > n["start"] + 0.06 for other in sorted_raw[:i])
                    for i, n in enumerate(sorted_raw)
                )
                invalid = sum(
                    [40, 45, 50, 55, 59, 64][6 - n["string"]] + n["fret"] != n["pitch"]
                    for n in notes
                )
                record.update(
                    {
                        "status": "tested",
                        "raw_notes": len(raw),
                        "tab_notes": len(notes),
                        "discarded_fraction": round(1 - len(notes) / len(raw), 4)
                        if raw
                        else None,
                        "overlapping_onsets_fraction": round(overlap / len(raw), 4)
                        if raw
                        else None,
                        "model_seconds": result["seconds"],
                        "end_to_end_seconds": round(time.perf_counter() - started, 3),
                        "clip_seconds": job["duration"],
                        "invalid_tab_positions": invalid,
                        "model_sha256": result["model_sha256"],
                        "audio_sha256": hashlib.sha256(clip.read_bytes()).hexdigest(),
                        "accuracy_f1": None,
                        "accuracy_reason": "No annotated guitar-only reference for this preview segment.",
                        "pitch_range": [
                            min(n["pitch"] for n in raw),
                            max(n["pitch"] for n in raw),
                        ]
                        if raw
                        else None,
                    }
                )
                (directory / "transcription.json").write_text(
                    json.dumps(result, indent=2)
                )
                # Release private application storage; isolated benchmark files remain ignored by Git.
                client.delete(
                    "/transcriptions/" + job_id, headers=headers
                ).raise_for_status()
            except (
                OSError,
                ValueError,
                RuntimeError,
                KeyError,
                subprocess.SubprocessError,
                httpx.HTTPError,
            ) as error:
                record.update({"status": "failed", "error": str(error)})
            results.append(record)
            (ROOT / "results.json").write_text(json.dumps(results, indent=2))
            print(
                record["status"],
                item["artist"],
                item["song"],
                record.get("raw_notes"),
                record.get("tab_notes"),
                record.get("model_seconds"),
                record.get("error", ""),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["discover", "run"])
    args = parser.parse_args()
    discover() if args.mode == "discover" else run()
