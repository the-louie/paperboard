# Sprint 08: release 0.4.2, older TRMNL firmware can pair
**Status:** done (opened and closed 2026-12-25)
**Current ticket:** none
**Budget:** 4 h estimated, under the band: the only rows that can be worked on

## Goal
A panel with TRMNL firmware 1.6.9 or older pairs with Paperboard (issue #8).

## Demo
`scripts/fake_trmnl.py` as firmware 1.5.12 pairs and gets its image from a real Home Assistant.

## Tickets
| ID | Title | Est h | Deps | From | Status | Notes |
|---|---|---|---|---|---|---|
| T-01 | Answer the device addresses with a slash at the end | 1 | none | B-139 | done | 6 new tests failed before the fix; 3 deliberate breaks caught |
| T-02 | The low temperature is not cut off in low forecast rows | 1 | none | B-138 | done | 224 frames compared, 37 changed, 800x480 none; 3 deliberate breaks caught |
| T-03 | Prepare 0.4.2: CI pin, install text, changelog, version, notes | 2 | T-01, T-02 | none | done | 530 tests, ruff clean; the maintainer pushes and publishes |

## Scope changes
None.

## Retro
**Shipped (3/3).** The emulated device only knew the newest firmware's addresses, so no test
could see issue #8. It now takes a firmware version.
**Independent review:** nothing that stops the release. Fixed: README and comments on what older
firmware does. Logged: B-140 (empty key clears the Wi-Fi), B-141 (warnings outside a low row).
