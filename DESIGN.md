# AI Factory — design system

The dashboard is a calm control room: dark by default (it is watched at night and on a phone),
with a full light theme that follows the system setting. One accent colour means "act",
one live colour means "an agent is working right now". Everything else stays quiet so the
live feed is the loudest thing on screen.

## 1. Colour

All colours are CSS custom properties in `dashboard/src/styles/tokens.css`. Text pairs below
meet WCAG AA (4.5:1) on their background.

| Token              | Dark      | Light     | Use                                          |
| ------------------ | --------- | --------- | -------------------------------------------- |
| `--bg`             | `#0B0D12` | `#F6F7F9` | App background                               |
| `--surface`        | `#12151C` | `#FFFFFF` | Cards, sheets                                |
| `--surface-2`      | `#1A1F29` | `#EEF0F4` | Inputs, code blocks, pressed rows            |
| `--border`         | `#262C38` | `#DDE1E8` | Hairlines                                    |
| `--text`           | `#E8EBF1` | `#141821` | Primary text                                 |
| `--text-2`         | `#9AA3B2` | `#596273` | Secondary text, metadata                     |
| `--primary`        | `#F0835A` | `#C2502A` | The one action per screen (Start, Send)      |
| `--on-primary`     | `#1A0E08` | `#FFFFFF` | Text on primary                              |
| `--live`           | `#3CC8B4` | `#0E8A7A` | Running agents, live indicators              |
| `--success`        | `#4ADE80` | `#15803D` | Finished                                     |
| `--warning`        | `#FBBF24` | `#A16207` | Waiting: for GitHub, or for you              |
| `--danger`         | `#F87171` | `#B91C1C` | Failed, Stop                                 |
| `--info`           | `#7AA7FF` | `#1D4ED8` | Tool calls in the feed                       |

Status always pairs colour with an icon and a word, never colour alone.

## 2. Typography

- UI: the system stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif`),
  so it feels native on iPhone and on the computer and costs no download.
- Feed and paths: `ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace`.
- Scale (px / line-height): 12/16 caption · 14/20 body-small · 16/24 body (inputs are 16 so iOS
  never zooms) · 20/28 title · 28/34 display. Weights 400, 500, 650.

## 3. Spacing, shape, elevation

- 4 px base grid: `--s1` 4 · `--s2` 8 · `--s3` 12 · `--s4` 16 · `--s5` 24 · `--s6` 32 · `--s7` 48.
- Radius: 8 (inputs, chips) · 12 (cards) · 20 (sheets, FAB).
- Content column max 760 px; 16 px side padding on phones, 24 on wide screens.
- Elevation is a border plus one soft shadow for sheets only. Safe-area insets are respected
  on every edge so nothing hides under the notch or home bar.

## 4. Interaction and feedback

| State        | Treatment                                                                 |
| ------------ | ------------------------------------------------------------------------- |
| Hover        | Surface lightens one step (pointer devices only, `@media (hover: hover)`) |
| Pressed      | `scale(0.97)` for 120 ms — tactile on touch                               |
| Focus        | 2 px `--primary` ring with 2 px offset, keyboard only (`:focus-visible`)  |
| Disabled     | 45% opacity, no pointer events, reason shown as helper text               |
| Loading      | Button keeps its width and shows a spinner; lists show skeleton rows      |
| Running      | `--live` dot with a soft 1.6 s pulse                                      |
| New feed row | Fades and rises 6 px in 180 ms; the feed follows the bottom unless you scroll up, then a "Jump to latest" pill appears |
| Success      | Toast from the top, 2.5 s, plus the status pill turns green              |
| Error        | Inline message under the field that failed, in plain words, with the fix  |

All motion is disabled under `prefers-reduced-motion`.

## 5. User journey (zero friction)

1. **First open** — an empty state with two cards: "Connect your computer" and "Connect the cloud".
   Scanning the QR code the runner prints opens a pairing link that fills in the address and
   token for you; nothing to type on the phone.
2. **Home** — jobs and single agents in one list. What needs you comes first, then the newest. Each
   card shows the status, the task in one line, the folder, and one line on what matters now; a job
   also shows its place on the line. A filter row (All · Needs you · Working · Ideas · Done, plus
   Computer · Cloud when both are connected). One floating "New work" button in thumb reach.
3. **New work** — a sheet: the agent, what to do, "done when", where, how (factory line or one agent)
   and the folder. The rest is folded away with sensible defaults. The main button is always the next
   sensible step: "Draft a plan" while there is no "done when" list, "Start building" once there is one.
4. **Job** — the line on top (Plan · Build · Check · Your call), then the "done when" list with the evidence for each
   item, the plan, the task and what happened. The footer holds only the actions that fit the stage:
   set up, stop, approve, send back or accept.
5. **Agent** — the live feed: Claude's messages as text, each tool call as a compact row with an
   icon and the key argument (file path, command), expandable for full input and output. A
   sticky footer holds Stop, and for computer agents a box to send a follow-up message.
6. **Your agents** — per ready agent: its version, how often its work was right the first time, why you
   sent work back, and its house rules.
7. **Settings** — the two connections, each with a "Test" button that shows a green check or the
   exact problem.

## 6. Accessibility

- Contrast AA everywhere; status never by colour alone.
- Touch targets at least 44 × 44 px.
- Landmarks (`header`, `main`, `nav`), real `<button>`s, labelled inputs.
- The feed is a `role="log"` with `aria-live="polite"`; status changes are announced.
- Everything works with the keyboard; `Esc` closes sheets; focus returns to the opener.
