# Backlog — paperboard

Open work only. Finished and dropped rows are in [backlog-done.md](backlog-done.md).

Next ID: **B-142**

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

## Phase 5 — Publish (goal: a public HACS install another home can configure with no code)

- [ ] **B-072 · Upstream offer to cryptomilk** · 1h · prio P3 · needs: B-071 · src: R §build new
      Claude drafts an issue offering the device-API views; the owner posts it.

## Next version after 0.4.2

- [ ] **B-140 · A panel without a key keeps its Wi-Fi** · 2h · prio P2 · src: review of 0.4.2
      `/api/display` answers JSON 500 also when `Access-Token` is empty; older firmware then clears its
      Wi-Fi. That happens when setup times out or gets an HTTP 5xx. Answer 202 for an empty token, after
      reading what 1.5.12 to 1.8.23 do with it. A wrong key keeps the 500.
- [ ] **B-141 · Wind and rain warnings outside a low forecast row** · 1h · prio P3 · src: review of 0.4.2
      In a low row (Bento at 400x240) the "20 mm" note is drawn below the row, in paper colour.

## Cross-cutting

- [ ] **B-090 · Upstream: resvg-py releases the GIL** · 1h · prio P3 · src: B-088 · parked by the owner 2026-11-09
      The issue is drafted in `docs/upstream/resvg-py-release-gil.md`; the owner posts it. If upstream
      releases the GIL, the worker process can go.
