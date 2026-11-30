# Sprint 07 — Pre-release testing
**Status:** active (opened 2026-11-30)
**Current ticket:** T-01
**Last completed:** —
**Budget:** 17h estimated. Below the band: it is the whole of the owner's testing request.

## Goal
Prove the repo version (two sprints ahead of the 0.2.2 running on the owner's HA) on the
owner's real data, on the production HA version, and under bad data, before the owner releases it.

## Demo
- Suite result on HA 2026.11.3; a contact sheet of every layout rendered from live states.
- Fuzz and upgrade tests in the suite; soak numbers from a staging HA; a release checklist.

## Tickets
| ID | Title | Est h | Deps | From | Status | Notes |
|---|---|---|---|---|---|---|
| T-01 | Suite on the production HA version | 1 | — | B-128 | todo | |
| T-02 | Live-states render matrix | 3 | — | B-129 | todo | |
| T-03 | Degradation fuzz | 3 | — | B-130 | todo | |
| T-04 | Upgrade from 0.2.2 | 2 | — | B-131 | todo | |
| T-05 | Staging soak | 4 | T-01 | B-132 | todo | |
| T-06 | Coverage gaps | 3 | — | B-133 | todo | |
| T-07 | Release checklist | 1 | all | B-134 | todo | |

## Scope changes

## Retro
