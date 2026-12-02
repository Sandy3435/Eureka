# Eureka — design system

**Direction:** quiet confidence. A calm, editorial product surface inspired by
Schoolhouse's restraint, not its brand. Eureka blue is an action accent; deep navy carries
the few high-emphasis moments.

**Last updated:** 2026-12-02

---

## Principles

1. **One focal point per view.** Decide what the screen is for, then let one element win
   through size, weight, contrast or surrounding space. Demote everything else.
2. **Hierarchy comes from weight and colour, not size alone.** Headings 700 · card titles 700 ·
   labels 500 · meta 400/muted. If you squint, the hierarchy should still read.
3. **Two purposeful accents.** Eureka blue (`#3b5af0`) is for actions, links and active states.
   Deep navy (`#1b2a6b`) is for high-emphasis bands — the active sprint, continue-learning,
   joined cohorts and unread notifications. Green means confirmed/eligible; amber means
   deadline pressure. Neither is decoration.
4. **Whitespace is structure.** 8px base, generous section rhythm, fewer borders and boxes.
5. **Borders for structure, soft depth for lift.** Surfaces are white; the page is `#f7f8fa`;
   1px `#e8eaee` hairline. A light shadow is allowed on hover, never as the default card weight.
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
| Deep navy | `#1b2a6b` (`--color-midnight`) |
| Navy tint | `#e9edfb` (`--color-midnight-soft`) |
| Logo blue | `#5170ff` (asset only) |
| Tint | `#eef2ff` (`--color-primary-fixed`) |
| Success | `#127a47` (`--color-secondary`) |
| Deadline | `#8a4b08` (`--color-tertiary`) |

### Type — Poppins, 1.25 scale

| Token | Size / line | Weight | Use |
| --- | --- | --- | --- |
| display | 40/48 | 600 | Rare marketing/empty states |
| h1 | 30–32/36–40 | 700 | Page and detail titles |
| h2 | 18–20/26 | 700 | Section headings |
| h3 | 18/24 | 700 | Card and course titles |
| body-lg | 17/28 | 400 | Detail intros |
| body | 15/24 | 400 | Default |
| body-sm | 13/20 | 400 | Dense UI, cards |
| label | 12/16 | 500 | Form labels, buttons |
| caption | 11/14 | 500 | Metadata, eyebrows (sentence case, never all-caps runs) |

Headings use `text-balance`; body uses `text-pretty`. Numbers use `tabular-nums`.
Page titles and card titles are bold (700); body copy stays 400. Do not use 800.

### Shape and space

- Radii: controls 12px, tiles/cards 16–24px, overlays 24–32px. Square cards are off-system.
- Spacing: 4/8/12/16/20/24/32/48/64. Section gaps 40–48px; card padding 20px.
- Shell: sidebar 248px, mobile header 56px, content max 1120px, page padding 32px desktop.
- Depth: borders by default; shadow only on hover or overlays (`--shadow-sm` / `--shadow-xl`).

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
- **Header:** mobile only (56px) with the menu control. Desktop has no top bar; notifications
  and sign-out live in the sidebar / profile. The profile page carries a small sign-out action.
- **Page header:** 30px/700 title, one 13px muted line, then content. No hero card.
- **Primary button:** 40px high, 12px radius, action blue, white 13px/600 text.
  Secondary: white, 1px hairline, ink text. Text link: 12px/600 action blue.
- **Card:** white, 1px hairline, 16–24px radius, 20px padding. Shadow only on hover.
  Title first (18/700); then one meta line, one award line, deadline, text link.
  Maximum two status statements; never a wall of chips.
- **Feature band:** deep navy, 24–32px radius, white text and a white primary action.
  Used for the active sprint, continue-learning and joined-cohort surfaces.
- **Filters:** 12px/600 pill chips, active = tint + blue or navy text; inactive = muted text,
  hover tint. No filled blue chips.
- **Deadline rail (signature):** on detail pages, a 300px right column in a rounded card with
  the deadline, match, award, level, funding, primary apply button and save.
- **Inputs:** 40px high, white, 1px hairline, 13px text, 12px radius; focus = blue border +
  2px `#eef2ff` ring. Labels above, 12px/500, sentence case.
- **Icons:** Material Symbols, 15–19px, `currentColor`, outline by default, fill only for
  active states, `aria-hidden` when decorative. Icon stroke/size must match adjacent text.

---

## Page patterns

- **Auth:** single 360–400px column, logo, 28px/700 heading, one muted line, no card. Form
  fields stacked; one primary button; one text link; small note.
- **Home:** greeting and one line (“Choose a sprint and begin applying”), then the active
  sprint in the deep-navy band, one featured opportunity + two smaller bordered tiles, then
  a two-column agenda: live sessions as a timeline and upcoming sprints as tiles. Sprint
  tiles lead with a small month/day block, not a generic icon.
- **Catalogue:** title, one-line intro, search, text filters, count toolbar, two-column
  rounded cards at desktop. Card = match, title, level, award, deadline, text link.
- **Resource Hub:** title, intro, search, then two underlined tabs — Courses and Resources.
  Courses tab shows a navy continue band only for a started course, then “Explore courses”
  cards with the original gradient covers, topic chips, stats and a full-width CTA.
  Resources tab is a standalone grid of downloads (resume templates, past essays, guides),
  each marked Free or paid. Selecting one opens a preview: free resources download from the
  preview, paid resources show the price and a “Pay to access” action.
- **Sprints:** title, one line, two underlined tabs (My sprints / Browse). Joined cards carry
  a navy header strip. Cards use a white rounded surface, hairline sections for objectives,
  milestones, mentors and sessions, a solid progress line, and a bold “spots left” figure.
- **Services:** title, one line, search, text filters. Every service card follows one
  pattern: category, price, title, short description, benefits list, mentor line, text CTA.
- **Notifications:** 30px title with an unread count pill, one list inside a rounded container.
  Unread rows use the navy tint and a bold title; icons are tinted by notification type.
- **Detail:** back/save bar, 32px/700 title, 14px summary, two-column body + rounded deadline
  rail, sections separated by hairlines. Long copy capped at ~68ch.

---

## Do / don’t

| Do | Don’t |
| --- | --- |
| Use one blue action and one navy band per screen | Fill nav, chips, badges and buttons with blue |
| Use 400/500 for body copy | Use 700 for paragraphs or metadata |
| Bold page, section and card titles | Leave major headings at 600 and 16px |
| Use 16–24px radii on cards and tiles | Use square, border-only cards |
| Let white space separate groups | Wrap every group in a rounded card |
| Use a hairline + slight tint | Use heavy shadows on default cards |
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

**Migrated:** tokens, shell (floating rail, static logo, profile account tile, mobile-only
header), login, signup, home, opportunities, opportunity detail, profile, Resource Hub,
course detail, sprints, services, notifications.

**Removed:** the Community section (nav, routes, pages, mentor questions tab) and
community notifications.

**Next:** admin and mentor surfaces.
