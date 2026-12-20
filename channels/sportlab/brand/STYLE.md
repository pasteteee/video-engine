# Sport Lab: style guide (provisional)

Working name and values until the owner names the channel and the sport kit (sport-video-engine WP9) exports
`kit/src/design/tokens.json`. When that file lands, copy its values into `channel.json` `style.tokens` and drop
`tokens_source`.

## What the viewer sees
- Data first. Tactical boards, 3D re-creations and stat cards are drawn from tracking data with neutral avatars.
  Real footage only when its license passes the gate for the target (`sengine validate --target monetized`).
- One thing to look at. The accent marks only that thing (the runner, the lane, the number); never a team.
- Numbers keep their honesty on screen: tier A with its source label, tier B plain, tier C with ≈ or a range and
  the muted tier mark. Tier D never appears. Text comes only from `sengine.confidence.format_measure`.

## Palette (provisional, from docs/research/notes/design_storytelling_rendering.md)
| Token | Hex | Use |
|---|---|---|
| INK | #0B0F14 | ground |
| PANEL | #151B23 | cards, board surface |
| BONE | #F2F4F7 | text, lines |
| MUTED | #8A94A3 | secondary text, tier C mark |
| ACCENT | #C6FF3D | the thing to look at, once per frame |
| TEAM_A / TEAM_B | #3D7BFF / #FF6B3D | default team colours when real ones fail the contrast or colour-blind check |

## Type
Barlow Condensed for titles and big numbers, Inter with tabular figures for labels and callouts, a mono face for
tier marks and sources. Minimum type height: 2.5% of the frame height in 16:9, 2% in 9:16 (sengine vocab design).

## Motion and sound
Durations of 6, 12 and 24 frames. Whoosh on a rewind, a low thud on a freeze, a soft tick per callout, music
ducked under the voice and gone for a beat at the main reveal. At most three callouts per freeze, two overlay types
at full speed, four on a freeze.
