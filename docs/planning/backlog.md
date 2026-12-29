# Backlog — paperboard

Open work only. Finished and dropped rows are in [backlog-done.md](backlog-done.md).

Next ID: **B-156**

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

- [ ] **B-155 · The sender's corrections of the German texts** · 0.5h · prio P2 · src: issue #10
      WAITS (someone else: Expalmi, reads the dialogs and our changes on the branch `german-translation`). Ask too: "SOLAR" or "PV" in the charts.
      No answer by the next release: the texts go out as they are.
- [ ] **B-153 · The white box behind sunset and sunrise fits the text** · 1h · prio P3 · src: the reading of the German texts 2026-12-29
      `night_shading` in `widgets_series.py` has fixed boxes of 74 and 70 px. "Untergang 16:02" is 93 px, "Aufgang 07:33" 84 px, and Dutch is
      longer still, so the text runs out over the night pattern. Measure the text instead; the English golden images must stay the same.
- [ ] **B-154 · The English pairing warning names the button and says which panel it means** · 0.5h · prio P3 · src: same reading
      `issues.repair_wanted`: "do not press Pair" should be **Pair device**, and "This panel last checked in from" means the panel already
      paired, not the one asking. Change `strings.json`, `en`, `sv` and `nl`; the German has it right.

## Cross-cutting

- [ ] **B-090 · Upstream: resvg-py releases the GIL** · 1h · prio P3 · src: B-088 · PARKED 2026-11-09 (by the owner)
      The issue is drafted in `docs/upstream/resvg-py-release-gil.md`; the owner posts it. If upstream
      releases the GIL, the worker process can go.
