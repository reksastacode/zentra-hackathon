# Design

<!-- impeccable:design-schema 1 -->

## World

Inherited from Web-Zentra: a dark control-room surface, cyan instrument accent, green/amber/red condition colors, rounded panels, Poppins. The new dashboard extends that world with one memorable element, a machine-dial score gauge, and a live three-axis waveform. The rest stays quiet.

## Direction contract

THESIS: a lathe condition monitor that reads like an instrument panel, not a generic SaaS dashboard. Refuse the equal-card grid and the big-number hero.
OWN-WORLD: near-black frame, graphite panels, cyan hairlines, a large arc gauge with threshold ticks, and a waveform drawn like a scope trace.
STORY: within one viewport the technician knows whether the machine is normal, how close the score is to the threshold, what the vibration and temperature are doing, and that the baseline is provisional.
FIRST VIEWPORT: compact top bar with machine selector and connection state; a thin amber provisional strip; a 5-column condition gauge, a 3-column temperature card, a 4-column device card; below, score and RMS trends; the waveform spans the full width.
FORM: code-led extension of the incumbent world.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.

## Color

- Ground: `#05070b`, frame `#0a0d14`, panel `#121622`, panel raised `#161c2c`.
- Line: `rgba(255,255,255,0.08)`.
- Text: `#f8fafc`, muted `#94a3b8`, dim `#64748b`.
- Instrument cyan: `#38bdf8`; deep cyan `#0e3753`.
- Condition: normal `#22c55e`, alert `#f59e0b`, danger `#ef4444`.
- Signal axes: X `#38bdf8`, Y `#a78bfa`, Z `#2dd4bf`.

## Type

Poppins for interface copy, falling back to Segoe UI. Numeric readouts use the system monospace stack with tabular numerals. Display sizes are tight and functional: 28/20/14/12/11 px. Labels are sentence case, not all caps.

## Layout

Collapsible icon sidebar on the left, 72 px closed and 224 px on hover. Main surface is a 12-column grid with 16 px gaps. Condition panel spans 5 columns, temperature 3, device 4. Score trend spans 7, RMS trend 5. Waveform spans 12. At 1100 px the grid collapses to two columns; at 760 px it becomes one column and the sidebar turns into a top strip.

## Components

- Arc gauge: 270-degree sweep, three threshold zones, needle, score in the center, status word below.
- Panel: graphite ground, 1 px hairline, 18 px radius, 20 px padding.
- Status badge: colored dot plus word, never color alone.
- Provisional strip: amber hairline and tint, one sentence, dismissible only by calibration.
- Scope trace: 512 samples, three colored lines, grid at 100 ms, amplitude in g.
- History table: 1-minute buckets, right-aligned numbers, sticky header.

## Motion

One entrance: panels settle in with a short stagger on first load. Live values update without movement. The connection dot pulses only while live. `prefers-reduced-motion` removes the entrance and the pulse.

## Data honesty

`calib` is shown in the interface. `provisional` keeps the amber strip and a "PROVISIONAL" chip beside the status. `calibrated` removes the strip. A stale feed dims the condition panel and says NO DATA instead of showing an old verdict.
