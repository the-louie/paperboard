# Sprint 06 — Charts without solar or an hourly price
**Status:** active (opened 2026-11-30)
**Current ticket:** T-01
**Last completed:** —
**Budget:** 21h estimated. Below the band on purpose: it is the whole of B-119, the owner's P1.

## Goal
A home without solar, a battery or an hourly electricity price still gets a useful timeline
chart: temperature, precipitation or any numeric sensor's history, on the same shared time axis.

## Demo
- Goldens: temperature + precipitation stacked, a sensor's past 12 h plus the next 12 h,
  and a no-rain day.
- The empty-house fixture with only a weather entity renders a temperature/rain chart where
  it rendered nothing before; the owner goldens (price + solar) are byte-identical.

## Tickets
| ID | Title | Est h | Deps | From | Status | Notes |
|---|---|---|---|---|---|---|
| T-01 | Design note: chart series sources | 2 | — | B-120 | todo | |
| T-02 | Series-source registry | 4 | T-01 | B-121 | todo | goldens unchanged |
| T-03 | Temperature forecast series | 3 | T-02 | B-122 | todo | |
| T-04 | Precipitation forecast series | 3 | T-02 | B-123 | todo | |
| T-05 | Sensor history series + past hours on the axis | 4 | T-02 | B-124 | todo | |
| T-06 | Mixed units in one stack | 1 | T-03, T-04 | B-125 | todo | est cut from 3 h: stacking already gives each series its own scale |
| T-07 | Fallback series and the chart-sensor role | 3 | T-03, T-04, T-05 | B-126 | todo | |
| T-08 | Docs and changelog | 1 | all | B-127 | todo | release is the owner's |

## Scope changes

## Retro
