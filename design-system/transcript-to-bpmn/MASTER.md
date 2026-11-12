# Transcript to BPMN: design system (MASTER)

Source of truth for the web app. Tokens live in `web/src/index.css`; motion pieces in `web/src/components/motion.tsx`.

## Direction: Editorial luxury (2026-11-12)

Chosen by the user via the high-end-visual-design skill, with the brief "user friendly, same skeleton". Warm cream,
espresso ink, muted sage and clay. Floating white cards with soft diffused shadows, pill buttons, generous space,
a faint paper grain, spring motion. Light only. It replaces the industrial print look; the structure is unchanged.

## Structure: guided steps (kept)

- A process is four steps, **01 Meetings → 02 Review → 03 Improve → 04 Share**, one on screen at a time, shown in a
  bezel tray: the current step is the raised white card.
- Every step opens with a heading and one line on what to do here (`StepIntro`), and ends with **Next: … →**. That Next
  button is the espresso primary when nothing on the step still needs you, and an outline pill when something does.
- **One primary per view.** Meetings: "Choose files" when there are no meetings yet, otherwise Next. Review: settling.
  Improve: Next. Share: "Ask someone to sign off…". "Open the map" lives in the page header as an outline pill.
- **Review is a short list; open one.** Each row is a white card: a kind pill (clay for disagreements and policy
  differences, neutral for gaps), the one-line question, a one-line subtitle, a disc with a chevron. One open at a time.
- The page opens on the first step that needs you and pins it in `?step=`.

## Colour (contrast measured against cream #FDFBF7)

| Token         | Hex     | Use                                                | Contrast       |
| ------------- | ------- | -------------------------------------------------- | -------------- |
| `bg`          | #FDFBF7 | cream page                                         |                |
| `surface`     | #F5F0E8 | quiet panels, hover rows                           |                |
| `raised`      | #FFFFFF | cards, fields, menus, diagram shapes               |                |
| `fg`          | #1F1915 | espresso: text, the primary button, focus ring     | 16.8           |
| `fg-muted`    | #5B5048 | secondary text, labels                             | 7.6            |
| `fg-subtle`   | #7B6F66 | tertiary (on cream and white only)                 | 4.7            |
| `control`     | #8A7E74 | disabled edges                                     | 3.8 (≥3 UI)    |
| `line`        | #E8E1D6 | dividers                                           |                |
| `line-strong` | #D8CFC2 | field and outline-button edges                     |                |
| `signal`      | #B04E33 | clay: **needs you** text, dots and pills           | 5.1            |
| `signal-tint` | #F7E6DE | behind clay pills                                  |                |
| `sage`        | #4B5E43 | done, approved, the demo chip                      | 6.8            |
| `sage-tint`   | #E9EEE4 | behind sage pills, text selection                  |                |

Cream on espresso is 16.8; white on `signal-hover` (#9A4229) is 6.6. Clay means one thing: needs you. The primary
action is espresso. Status is always glyph + words, never colour alone.

## Typography (self-hosted, @fontsource-variable 5.3.0)

- **Geist** for everything: headings at 600 with -0.03em tracking and 1.04 leading; sentences at 16px, line-height 1.6.
  Page title `clamp(2.25rem, 5.5vw, 4.25rem)`; step heading `clamp(1.85rem, 4vw, 2.6rem)`; section heading 1.4rem.
- **Geist Mono** only for keys and codes.
- `.eyebrow`: the small pill above a heading (11px, uppercase, 0.18em tracking). `.label`: 12px uppercase over fields.
- No uppercase sentences, no ASCII ornament, no fake telemetry.

## Surfaces & layout

- Radii: 1rem fields, 1.5rem menus, 2rem cards (`rounded-3xl`), pills for buttons.
- Shadows: `--shadow-soft` on resting cards, `--shadow-float` on hover, menus and the nav. Never a hard drop shadow.
- **Double bezel** (`.bezel` + `.bezel-core`): an outer tray tinted 4% espresso with a 6% ring, 6px padding, 2rem radius;
  an inner white core with a concentric radius and a 1px white inner highlight. Used for the step tray, the sign-in
  card and empty states.
- **Floating pill nav**: detached from the top (`pt-4`), `w-max`, glass (`bg-raised/75` + `backdrop-blur-xl`), sticky.
  On phones it shows "T2B" (full name for screen readers) and a menu button whose two bars rotate into a cross; the menu
  is a full-screen glass overlay whose links slide up one after another.
- Content max-width 1120px; 16px gutter on phones, 32px from sm up. No horizontal scroll at 375px (checked).
- Grain: one fixed, 3%-opacity SVG noise layer, `pointer-events: none`.

## Motion

- One curve: `--ease-spring: cubic-bezier(0.32, 0.72, 0, 1)`. Buttons 500ms, press `scale(0.98)`.
- **Scroll reveal** (`<Reveal>`): blocks start `translateY(1.25rem)`, blurred 6px, transparent, and resolve over 800ms
  once an IntersectionObserver sees them; `delay` staggers siblings (≤300ms). Headers, sections, step tray, list rows.
- **Button-in-button** (`<ArrowBubble>`): the trailing arrow sits in its own disc that nudges right/up and scales 1.05
  on hover.
- Only `transform`, `opacity` and `filter` (entry only) are animated. `backdrop-blur` is on the fixed nav and overlay
  only. `prefers-reduced-motion` turns reveals and transitions off.

## Icons

Lucide at stroke-width 1.5 (set globally), decorative ones `aria-hidden`.

## The diagram

bpmn-js is themed for rendering only: white shapes with espresso strokes on cream, Geist labels, a 14px-radius palette.
Disputed steps get a clay outline and a small numbered tag with white text. Saved XML and exports keep standard styling.

## Avoid

- Clay for anything other than "needs you"; a second primary button in a view.
- Hard borders, dark shadows, square corners, uppercase sentences, codes in place of words.
- Showing every section at once: one step per screen.
