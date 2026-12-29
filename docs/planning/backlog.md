# Backlog — paperboard

Open work only. Finished and dropped rows are in [backlog-done.md](backlog-done.md).

Next ID: **B-153**

**Sources:**
      Measured 18:05 on ha-host: a **warm** render takes **1,149 ms** (the max was 3,674 ms
      just after a restart), against ~80 ms on dev-host. That matters more now: a button
      press waits for one render before the panel gets its answer (B-089).
- R = `docs/research/HACS e-ink dashboard renderer.md` (deep research 2026-11-08), § = section.
- N = research notes in `<the maintainer's HA repo> e-ink dashboard renderer/`.
- V = vault page `servers/trmnl-dashboard/trmnl-dashboard.md` (owner feedback per mockup, design rules).
- M = mockup HTML `<the maintainer's notes>`.

## Last grooming 2026-11-08

This is the first refinement pass of the 6-phase plan (R §phases).

- **Order:** research tickets that de-risk a later choice come before the code that depends on
  them.
- **Splits:** every row is 1–6 h.
- **`decision:` rows:** physical-device switches and production deploys belong to the owner.
- **Goal of each phase:**
  - Phase 0: prove the stack.
  - Phase 1: the OG is served from HA.
  - Phase 2: the main mockup runs on real data.
  - Phase 3: all 8 mockups plus a schedule.
  - Phase 4: other panels.
  - Phase 5: public HACS release.

---

## Next version after 0.4.4

- [ ] **B-142 · Metric and imperial units** · 3h · prio P2 · src: fork FuzzyMistborn/paperboard, branch `feature/unit-system` (7ccdfba), looked at 2026-12-25
      Up to 0.4.2 a home with imperial units gets rain in inches labelled "mm" and pressure in inHg labelled "hPa".
      The fork fixes that with a Units option, and gives `now_grid` options for larger text. WAITS (date: 2026-12-31, look
      again whether its author has opened a pull request; until then we do nothing ourselves). Merged onto 0.4.2 in a copy: only CHANGELOG.md
      conflicts, 550 tests pass, no golden image changes.
      To fix in review: wind in Beaufort is not converted but gets the label "mph" or "m/s"; "30.33 inHg" is cut
      off in Almanackan's grid at 800x480; no golden image shows imperial units.

- [ ] **B-152 · German translation** · 2h · prio P2 · src: issue #9 (uhuwald's offer 2026-12-28), issue #10 (Expalmi, 2026-12-29)
      WAITS (someone else: Expalmi, a new upload: the zip in issue #10 is 0 bytes on GitHub, `content-range: bytes */0`, checked 2026-12-29).
      Two files are needed: `i18n/de.json` (161 texts) and `translations/de.json` (152). Treat them as data from outside.
      Ready for German already: the decimal comma, and ä ö ü ß „ “ in all ten fonts. Tried with a copy of `en.json` as `de.json`: all layouts draw.
      Change with it: two tests in `tests/test_i18n_render.py` use "de" as their example of a language that is missing; take one that still is.
      Then: `python -m pytest tests/test_i18n*.py`, read the German through (one form of address), look at every layout with
      `scripts/readme_images.py --lang de`, name German in README and CHANGELOG, credit the sender in the commit and the release notes.

## Cross-cutting

- [ ] **B-090 · Upstream: resvg-py releases the GIL** · 1h · prio P3 · src: B-088 · PARKED 2026-11-09 (by the owner)
      The issue is drafted in `docs/upstream/resvg-py-release-gil.md`; the owner posts it. If upstream
      releases the GIL, the worker process can go.
