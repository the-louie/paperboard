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

- [ ] **B-152 · Add the German translation, credited to Expalmi** · 2h (4h with the dialogs) · prio P2 · src: issue #10, the file came by mail 2026-12-29
      WAITS (question 472)
      Checked: `i18n/de.json` has all 161 texts, none extra, 1 broken placeholder, 1 typing error, 18 texts left in English, 22 words to better.
      `translations/de.json` (152 texts) did not come. Plan: the file as it came with Expalmi as author, our changes in a commit of their own,
      the three tests that use "de" as a missing language (`test_layout_text_from_a_catalog_key`, `test_unknown_language_renders_english`,
      `test_renderer_follows_home_assistant`), "8. November" with a dot, README and CHANGELOG, thanks in the release notes.

## Cross-cutting

- [ ] **B-090 · Upstream: resvg-py releases the GIL** · 1h · prio P3 · src: B-088 · PARKED 2026-11-09 (by the owner)
      The issue is drafted in `docs/upstream/resvg-py-release-gil.md`; the owner posts it. If upstream
      releases the GIL, the worker process can go.
