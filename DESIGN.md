# Blitz Trader — Design System (`Operate` Mode)

## Aesthetic & Hierarchy
- **Surface Mode**: Operate (precision, scannability, calm contrast, zero decorative clutter).
- **Numeric Discipline**: All prices, share counts, percentages, P&L, and R-multiples render with `font-variant-numeric: tabular-nums` so columns align vertically.
- **Safety Visibility**: Paper vs Live trading mode and De-Risk Level (`0–3`) remain persistently visible in the navigation chrome.

## Tokens & Accessibility Floor
- All theme colors and fonts (`--bg-page`, `--spruce-dark`, `--emerald-primary`, `Plus Jakarta Sans`, `JetBrains Mono`) are declared in `frontend/app/globals.css` under `:root`.
- `overflow-x: clip` on `html, body` (never `100vw` on `.app-container`).
- Instant `:focus-visible` outlines (`--emerald-primary`) on all interactive controls.
- `@media (prefers-reduced-motion: reduce)` disables transitions and keyframe animations.
- Explicit empty, loading, and degraded/error states on every data panel—never fabricate placeholder metrics.
