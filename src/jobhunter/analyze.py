"""Phase 2 step of the hourly run: read new ads with Claude, then score them against the profile.

Prints counts only (public Actions logs). The profile comes from the file named by
JOBHUNTER_PROFILE, which the workflow writes from the PROFILE_YAML secret.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml

from .score import build_skill_index, profile_hash, score

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LIMIT = 150          # max ads read by Claude per run (cost cap, ~$0.0005 each on Haiku 5.5)


def load_profile() -> tuple[dict, bytes] | None:
    path = Path(os.environ.get("JOBHUNTER_PROFILE", ROOT / "private" / "master_profile.yaml"))
    if not path.is_file() or path.stat().st_size == 0:
        return None
    raw = path.read_bytes()
    return yaml.safe_load(raw), raw


def run_analysis(store, limit: int = DEFAULT_LIMIT) -> list[str]:
    """Returns error strings (no URLs, no personal data)."""
    errors: list[str] = []
    loaded = load_profile()
    if loaded is None:
        print("analysis: skipped (PROFILE_YAML secret not set)")
        return errors
    profile, raw = loaded

    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic

        from .extract import ExtractionError, extract, make_client
        client = make_client()
        todo = store.jobs_to_extract(limit)
        done = failed = tok_in = tok_out = 0
        for job in todo:
            try:
                ex, usage = extract(client, job)
            except ExtractionError as e:
                failed += 1
                errors.append(f"extract job {job['id']}: {e}")
                continue
            except anthropic.AuthenticationError:
                errors.append("extract: ANTHROPIC_API_KEY rejected (401). Create a new key in "
                              "platform.claude.com > API keys and paste the whole key into the GitHub secret")
                break
            except Exception as e:  # network/API errors: keep going, retry next hour
                failed += 1
                errors.append(f"extract job {job['id']}: {type(e).__name__}")
                if failed >= 5 and done == 0:
                    errors.append("extract: stopping after 5 failures in a row")
                    break
                continue
            store.save_extraction(job["id"], ex)
            done += 1
            tok_in += usage["in"]
            tok_out += usage["out"]
        cost = tok_in / 1e6 * 0.10 + tok_out / 1e6 * 0.50
        print(f"analysis: read {done} ads with Claude ({failed} failed), tokens in/out {tok_in}/{tok_out}, ~${cost:.3f}")
    else:
        errors.append("analysis: ANTHROPIC_API_KEY not set, ads not read")

    ph = profile_hash(raw)
    index = build_skill_index(profile)
    rows = []
    for j in store.extracted_unscored(ph):
        s = score(j["extraction"], j, profile, index)
        rows.append({"job_id": j["id"], "profile_hash": ph, "total": s["total"],
                     "components": {**s["components"], "band": s["band"]},
                     "flags": s["flags"], "explanation": s["explanation"]})
    store.save_scores(rows)
    bands: dict[str, int] = {}
    for r in rows:
        bands[r["components"]["band"]] = bands.get(r["components"]["band"], 0) + 1
    print(f"scored: {len(rows)} jobs {bands}")

    threshold = int(_search_cfg().get("alert_threshold", 75))
    limit = int(os.environ.get("JOBHUNTER_DRAFTS_PER_RUN", "5"))
    if limit > 0:
        from .prepare import run_prepare
        try:
            errors += run_prepare(store, profile, ph, threshold, limit)
        except Exception as e:
            msg = str(e)[:160]
            hint = " -> run db/migrations/003_applications.sql" if "tailoring" in msg or "profile_hash" in msg else ""
            errors.append(f"prepare: {type(e).__name__}: {msg}{hint}")
    return errors


def _search_cfg() -> dict:
    with open(ROOT / "config" / "search.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


if __name__ == "__main__":
    from .store import Store
    errs = run_analysis(Store(), int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LIMIT)
    for e in errs:
        print("ERROR", e)
