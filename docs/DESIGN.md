# Eureka — design system

**Direction:** quiet confidence. A calm, editorial product surface inspired by
Schoolhouse's restraint, not its brand. Eureka blue is an accent, not a wash.

**Last updated:** 2026-12-02

---

## Principles

1. **One focal point per view.** Decide what the screen is for, then let one element win
   through size, weight, contrast or surrounding space. Demote everything else.
2. **Hierarchy comes from weight and colour, not size alone.** Value 600 · label 500 ·
   meta 400/muted. If you squint, the hierarchy should still read.
3. **One accent.** Eureka blue (`#3b5af0` for UI actions, `#5170ff` in the logo) appears
   only for primary actions, active states, links and one status. Body and structure are
   neutral. Green means confirmed/eligible; amber means deadline pressure. Neither is decoration.
4. **Whitespace is structure.** 8px base, generous section rhythm, fewer borders and boxes.
5. **Borders for structure, shadows for overlays only.** Surfaces are white; the page is
   `#f7f8fa`; 1px `#e8eaee` hairline. No drop shadows on cards.
6. **Less text, read once.** Titles, one-line awards and deadlines. Detail pages carry the
   long copy.
7. **States are not optional.** Hover, focus, active, disabled, empty, error. 44px touch targets.
8. **Motion is felt, not watched.** ≤ 200ms, custom ease-out, transform/opacity only,
   reduced-motion respected.

---

## Tokens

| Role | Value |
| --- | --- |
| Page | `#f7f8fa` (`--color-surface`) |
| Card | `#ffffff` (`--color-surface-container-lowest`) |
| Ink | `#1a1d26` (`--color-primary` / `--color-on-surface`) |
| Muted | `#6b7280` (`--color-on-surface-variant`) |
| Hairline | `#e8eaee` (`--color-line`), `#e6e8ec` (`--color-outline-variant`) |
| Action blue | `#3b5af0` (`--color-primary-container`) |
| Logo blue | `#5170ff` (asset only) |
| Tint | `#eef2ff` (`--color-primary-fixed`) |
| Success | `#127a47` (`--color-secondary`) |
| Deadline | `#8a4b08` (`--color-tertiary`) |

### Type — Poppins, 1.25 scale

| Token | Size / line | Weight | Use |
| --- | --- | --- | --- |
| display | 40/48 | 600 | Rare marketing/empty states |
| h1 | 24–30/32–38 | 600 | Page and detail titles |
| h2 | 18/26 | 600 | Section headings |
| body-lg | 17/28 | 400 | Detail intros |
| body | 15/24 | 400 | Default |
| body-sm | 13/20 | 400 | Dense UI, cards |
| label | 12/16 | 500 | Form labels, buttons |
| caption | 11/14 | 500 | Metadata, eyebrows (sentence case, never all-caps runs) |

Headings use `text-balance`; body uses `text-pretty`. Numbers use `tabular-nums`.
Never use 700/800 for headings; 600 is the ceiling.

### Shape and space

- Radii: inputs/buttons 6px, cards 8–12px, overlays 12px. No 24px card radius.
- Spacing: 4/8/12/16/20/24/32/48/64. Section gaps 40–48px; card padding 20px.
- Shell: sidebar 248px, header 56px, content max 1120px, page padding 32px desktop.
- Depth: borders only. Shadow only on menus/popovers (`--shadow-md`).

---

## Components

- **Sidebar (desktop):** three separate floating surfaces, left inset 16px.
  1. **Logo** on the page above the rail, centred, static — no wordmark on hover.
  2. **Navigation rail** (72px → 240px on hover/focus) with 19px outline icons and
     13px/500 labels. Active = `#eef2ff` + action-blue text. Choosing a destination
     closes the rail immediately.
  3. **Account tile** 16px below the rail: a 44px surface holding the avatar only. It is
     a link to the profile, never expands with the rail, and carries no name or sign-out.
  The rail expands quickly (150ms) over content and collapses on leave. Mobile uses a drawer.
- **Header:** 56px, hairline bottom border, right-aligned bell + sign-out. Profile lives in
  the sidebar account tile, not in either menu.
- **Page header:** 24px/600 title, one 13px muted line, then content. No hero card.
- **Primary button:** 40px high, 6px radius, action blue, white 13px/500 text.
  Secondary: white, 1px hairline, ink text. Text link: 12px/500 action blue.
- **Card:** white, 1px hairline, 8–12px radius, 20px padding, no shadow.
  Title first (16–17/600); then one meta line, one award line, deadline, text link.
  Maximum two status statements; never a wall of chips.
- **Filters:** 12px/500 text chips, 28–32px high, 6px radius. Active = tint + blue text;
  inactive = muted text, hover tint. No filled blue chips.
- **Deadline rail (signature):** on detail pages, a 300px right column with the deadline,
  match, award, level, funding, primary apply button and save. Uses hairline rules, not boxes.
- **Inputs:** 40px high, white, 1px hairline, 13px text, 6px radius; focus = blue border +
  2px `#eef2ff` ring. Labels above, 12px/500, sentence case.
- **Icons:** Material Symbols, 15–19px, `currentColor`, outline by default, fill only for
  active states, `aria-hidden` when decorative. Icon stroke/size must match adjacent text.

---

## Page patterns

- **Auth:** single 360–400px column, logo, 24px heading, one muted line, no card. Form
  fields stacked; one primary button; one text link; small note.
- **Home:** greeting and one line (“Choose a sprint and begin applying”), then the active
  sprint band, one featured opportunity + two smaller bordered tiles, then a two-column
  agenda: live sessions as a timeline and upcoming sprints as tiles. Sprint tiles lead with
  a small month/day block, not a generic icon.
- **Catalogue:** title, one-line intro, search, text filters, count toolbar, two-column
  cards at desktop. Card = match, title, level, award, deadline, text link.
- **Resource Hub:** title, intro, search, then two underlined tabs — Courses and Resources.
  Courses tab shows a continue band only for a started course, then “Explore courses” cards.
  Resources tab is a hairline-separated list of worksheets, checklists and templates grouped
  by their course.
- **Sprints:** title, one line, two underlined tabs (My sprints / Browse). Cards use a white
  surface, hairline sections for objectives, milestones, mentors and sessions, and a solid
  progress line only when the cohort has a capacity.
- **Services:** title, one line, search, text filters. Every service card follows one
  pattern: category, price, title, short description, benefits list, mentor line, text CTA.
- **Detail:** back/save bar, 30px title, 14px summary, two-column body + deadline rail,
  sections separated by hairlines. Long copy capped at ~68ch.

---

## Do / don’t

| Do | Don’t |
| --- | --- |
| Use one blue action per screen | Fill nav, chips, badges and buttons with blue |
| Use 400/500 for most text | Use 700/800 headings and uppercase labels everywhere |
| Let white space separate groups | Wrap every group in a rounded card |
| Use a hairline + slight tint | Use heavy shadows or gradient fills |
| Show two facts and a deadline | Stack six pills before the title |
| Use sentence case | Use all-caps eyebrows on every section |
| 44px touch targets | Tiny icon-only controls without labels |

---

## Sources applied

- **UI Skills — Impeccable** (pbakaus): Operate-mode restraint, focal point, craft floor,
  visual verification.
- **UI Skills — Better UI** (jakubkrehel): borders vs shadows, concentric radius, optical
  alignment, icon stroke, hover-capable pointers.
- **UI Skills — Interface Design** (Dammyjay93): 1.25 type scale, weight/opacity hierarchy,
  60/30/10 colour, density decisions, states.
- **UI Skills — Swiss Design** (zeke): 8px grid, whitespace as structure, opacity hierarchy,
  one accent, narrow measures, tabular numbers.
- **Reference:** Schoolhouse.world (layout, restraint, type scale, strategic colour).

---

## Status

**Migrated:** tokens, shell (floating rail, static logo, profile account tile), login, signup,
home, opportunities, opportunity detail, profile, Resource Hub, course detail, sprints,
services.

**Removed:** the Community section (nav, routes, pages, mentor questions tab) and
community notifications.

**Next:** notifications and admin.
