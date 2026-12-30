# Eureka — design system

**Direction:** quiet confidence. A calm, editorial product surface inspired by
Schoolhouse's restraint, not its brand. Eureka blue is the interface accent; the one deep
navy band is reserved for the Home active sprint.

**Last updated:** 2026-12-29

---

## Principles

1. **One focal point per view.** Decide what the screen is for, then let one element win
   through size, weight, contrast or surrounding space. Demote everything else.
2. **Hierarchy comes from weight and colour, not size alone.** Headings 700 · card titles 700 ·
   labels 500 · meta 400/muted. If you squint, the hierarchy should still read.
3. **One interface accent.** Eureka blue (`#0061EF`) is for actions, links and active states.
   The deep navy `#1b2a6b` is reserved for the single Home active-sprint band. Green means
   confirmed/eligible; amber means deadline pressure. Neither is decoration.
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
| Action blue | `#0061EF` (`--color-primary-container`) |
| Logo blue | `#0061EF` (asset, same as action blue) |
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

- Radii: controls 6px, cards 8–12px, course tiles 16px, overlays 12–16px.
- Spacing: 4/8/12/16/20/24/32/48/64. Section gaps 40–48px; card padding 20px.
- Shell: sidebar 264px (12px inset), mobile header 56px, content max 1120px, page padding
  32px desktop.
- Depth: borders only. Shadow only on menus/popovers (`--shadow-md`).

---

## Components

- **Sidebar (desktop/tablet, ≥768px):** one persistent floating surface, 264px wide, inset
  12px from the top, left and bottom edges. White, hairline border, 16px radius, whisper
  shadow. It does not collapse or expand on hover — nothing moves under the pointer.
  1. **Brand row:** logo + wordmark (links home), with a small admin/mentor chip when the
     role is elevated. A hairline under the row separates it from navigation.
  2. **Navigation:** grouped by intent. A top item (Home, or the role dashboard), then an
     "Explore" group labelled 11px/500 muted. Rows are 40px, 8px radius, 13px/500, 19px
     icons; active = `#eef2ff` + action-blue text + filled icon. A hairline separates the
     groups from the footer.
  3. **Footer:** Notifications with its unread dot, the account row (avatar, name, role)
     linking to the profile, and a sign-out icon action.
     Phones (<768px) use the same content in a 286px drawer with 44px rows, a focus trap,
     scroll lock and Escape to close.
- **Header:** phones only (<768px), 56px tall, with the menu control. Desktop and tablet
  have no top bar; notifications and sign-out live in the sidebar. The profile page carries
  a small sign-out action.
- **Page header:** 30px/700 title, one 13px muted line, then content. No hero card.
- **Primary button:** 40px high, 6px radius, action blue, white 13px/600 text.
  Secondary: white, 1px hairline, ink text. Text link: 12px/600 action blue.
- **Card:** white, 1px hairline, 8–12px radius, 20px padding, no shadow.
  Title first (18/700); then one meta line, one award line, deadline, text link.
  Maximum two status statements; never a wall of chips.
- **Filters:** 12px/600 text chips, 28–32px high, 6px radius. Active = tint + blue text;
  inactive = muted text, hover tint. No filled blue chips.
- **Deadline rail (signature):** on detail pages, a 300px right column with the deadline,
  match, award, level, funding, primary apply button and save. Uses hairline rules, not boxes.
- **Inputs:** 40px high, white, 1px hairline, 13px text, 6px radius; focus = blue border +
  2px `#eef2ff` ring. Labels above, 12px/500, sentence case.
- **Icons:** Material Symbols, 15–19px, `currentColor`, outline by default, fill only for
  active states, `aria-hidden` when decorative. Icon stroke/size must match adjacent text.

---

## Page patterns

- **Auth:** single 360–400px column, logo, 28px/700 heading, one muted line, no card. Form
  fields stacked; one primary button; one text link; small note.
- **Home:** greeting and one line (“Choose a sprint and begin applying”), then the active
  sprint in the one deep-navy band (large title, generous padding), one featured opportunity
  + two smaller bordered tiles, then a two-column agenda: live sessions as a timeline and
  upcoming sprints as tiles. Sprint tiles lead with a small month/day block.
- **Catalogue:** title, one-line intro, search, text filters, count toolbar, two-column
  cards at desktop. Card = match, title, level, award, deadline, text link.
- **Public discovery (`/opportunities`, signed out):** follows the product system rather
  than the landing-page marketing exception. White hero with a 30–32px/700 title, one 13px
  muted line, a 48px hairline search field with rotating placeholder, 32px filter chips
  (active = `#eef2ff` tint + blue text) and a `Categories` panel. Results sit on the
  `#f7f8fa` page surface with white hairline cards (12px radius, no shadows). Sections run
  Featured (admin-curated; 1 large + 3 compact cards when 4+), Closing soon (next 10 days),
  Recently added, then All opportunities (20 per page, numbered pagination). Category pills
  use the single blue tint, not per-category colours; deadline pressure uses `#8a4b08`;
  Checked uses the green confirmation token. Any active search/filter replaces the curated
  sections with one paginated results grid.
- **Resource Hub:** title, intro, search, then two underlined tabs — Courses and Resources.
  Courses tab shows a continue band only for a started course, then “Explore courses” cards
  with the original gradient covers, topic chips, stats and a full-width CTA.
  Resources tab is a standalone grid of downloads (resume templates, past essays, guides),
  each marked Free or paid. No category rail, no decorative icon block. Selecting a resource
  opens a preview: free resources download from the preview, paid resources show the price
  and a disabled “Checkout coming soon” action until payments ship.
- **Sprints:** title, one line, two underlined tabs (My sprints / Browse). Cards use a white
  surface, hairline sections for objectives, milestones, mentors and sessions, a solid
  progress line, and a bold “spots left” figure.
- **Services:** title, one line, search, text filters. Every service card follows one
  pattern: category, price, title, short description, benefits list, mentor line, text CTA.
  Fees are arranged with the mentor; the platform collects no payment in this version.
- **Notifications:** 30px title with an unread count pill, one list inside a bordered container.
  Unread rows use the blue tint and a bold title; icons are tinted by notification type.
- **Detail:** white editorial hero card on the `#f7f8fa` surface — Back / Share / Save utility
  bar, organiser logo + name + checked badge, large 32–40px/700 title, direct **Apply now**
  action and a 4:3 hero image (official image, or a branded category/pattern fallback). Below
  the title sits a five-cell hairline indicator strip: type, funding, location, deadline and
  age (missing values read “Not specified”). Sections follow inside hairline cards: About
  this opportunity (≤70 words), a two-column What you get / What you’ll do pair, Key dates as
  compact cards plus linked info sessions, Who can apply? with optional signed-in eligibility
  verdict, and Notes (caveats, documents, collapsible How to apply, contact email). More like
  this uses the existing opportunity card grid (4-up desktop). A quiet disclaimer line sits
  above the full-width blue application-mentorship CTA, which pairs a dynamic verified-benefit
  headline with a 3-step sprint preview. Long copy capped at ~68ch.

---

## Public landing (marketing, signed out)

The landing is the only surface outside the app shell and is deliberately bolder than
the product. Signed-out visitors see it at `/`; the shell takes over once a session
exists. Auth pages share the same white base.

- **Base:** clear white (`#ffffff`), ink `#14161c`, body `#5d626d`. No cream or tinted
  page background.
- **One colour moment:** a full-bleed statement band on a **blue-dominant** gradient
  (`#f8fbff → #e6eeff → #d9e5ff → #eef4ff`) with a white bloom at the top. It carries one
  centred statement in ink, with a hand-drawn blue underline under the closing phrase, a
  three-stroke doodle above the left edge and one tiny sparkle. Six small floating white
  chips frame the copy - three per side on wide screens - each pairing a flat blue-and-orange
  line illustration with one plain promise: scholarships, fellowships and internships on
  the left; mentorship, guidance and personalised support on the right. On tablet/mobile
  the chips move into a readable two-column grid below the statement. No other section uses
  a gradient, dot field or floating chips.
- **Photography:** a four-tile hero collage arranged on the logo's offset-square diagonal,
  with a pixel field of solid and outlined Eureka-blue squares and a slow vertical drift
  on each photo. Photos are licensed and credited in `public/landing/CREDITS.md`.
- **Section rhythm:** white hero → floating-chip statement band → pale-blue live catalogue
  marquee → white How It Works → white FAQ → compact dark footer. The footer is the only
  dark surface. The hero and statement band content/animation remain unchanged.
- **Shared navbar:** `PublicHeader` is reused on the landing page and `/opportunities`
  (and public detail pages). Links are exactly `Home`, `Opportunities`, `How It Works`,
  `FAQ`. At top it is a flat white sticky bar; after scrolling it becomes the rounded
  floating pill with shadow and blue active underline. Scroll-spy behaviour on the
  homepage: hero → Home, Live Catalog → no section underline, How It Works → How It Works,
  FAQ → FAQ. On the dedicated Opportunities page the Opportunities item is underlined.
  Home scrolls to the hero top; section links smooth-scroll on the homepage and cross-page
  hash links scroll after navigation. Mobile has the same items in a dropdown panel.
- **Live catalogue:** immediately after the statement band, up to 20 published opportunities
  run in a continuous horizontal marquee of larger cards built with the shared
  `OpportunityCard` component - the same typography, spacing, media, category tab, save
  button and deadline hierarchy as the dedicated Opportunities page. Edge fades frame the
  loop; hover or keyboard focus pauses it; duplicate marquee copy is inert.
- **How It Works:** after the live catalogue, five compact side-by-side blue cards, one per
  step. Each preview shows only an icon badge, the step number and the title. On hover, tap
  or keyboard focus the card expands horizontally and vertically, turns white with a blue
  border and dark text, and reveals the description; the remaining cards narrow. Below
  `md`, the cards stack vertically.
- **Footer:** compact two-sided layout inspired by Leaders of Today, scaled to Eureka's
  Poppins type and `#14161c` surface. Left: Eureka logo/wordmark, tagline "Guided pathways
  to winning applications." and a visible `WORK WITH US` pill button (non-routing until the
  Work With Us flow ships). Right: contact email, TikTok/Instagram links with icons,
  "© 2026 Eureka. All rights reserved.", Privacy Policy and Terms of Use, right-aligned on
  desktop and stacked cleanly on mobile.
- **No sign-in link in the header:** the public nav keeps one action (Get started); sign-in
  lives in the mobile panel/site routes as before.
- **Type:** Poppins throughout; display 700 with tight tracking; one gradient phrase in
  the hero, never more. Opportunity titles are concise: 6-7 words preferred, never over
  10 words.
- **Category taxonomy:** Scholarship, Fellowship, Grant, Internship, Award, Competition,
  Conference, Workshop, Exchange, Volunteer. "Awards" legacy values/URLs normalise to
  "Award". Definitions live in `src/lib/discovery.ts` and the scraper vetting prompt to
  guide future classification; filters show plain labels without description paragraphs.
- **Fallback media cards:** when a card has no verified source photo it renders the
  Eureka-branded logo/monogram card. Extra bottom padding keeps the bottom-left category
  tab clear of organizer text on fallback cards.
- **Responsive:** desktop composition starts at `xl`; below it the landing uses deliberate
  touch layouts and readable type rather than shrinking everything. The header collapses
  to a 44px menu button and dropdown panel, the hero stacks with the collage below the copy,
  the statement chips become a two-column grid, How It Works cards stack and expand
  vertically on tap with a chevron affordance, the FAQ becomes a single column, and the
  footer stacks into left/right groups vertically. Desktop keeps fluid `clamp()` scaling.

## Do / don’t

| Do | Don’t |
| --- | --- |
| Use one blue action per screen | Fill nav, chips, badges and buttons with blue |
| Use 400/500 for body copy | Use 700 for paragraphs or metadata |
| Bold page, section and card titles | Leave major headings at 600 and 16px |
| Use 8–12px radii on cards | Use 20–32px card radii |
| Let white space separate groups | Wrap every group in a rounded card |
| Use a hairline + slight tint | Use heavy shadows or gradient fills |
| Show two facts and a deadline | Stack six pills before the title |
| Use sentence case | Use all-caps eyebrows on every section |

**Marketing exception:** the public landing (see above) may use one pastel gradient band,
a photographic hero and a black footer. Everything inside the signed-in app still follows
the rules in this table.

**Public-site guardrails:** never fork a second navbar/footer for `/opportunities`; both
pages use `PublicHeader`/`PublicFooter` with the exact nav order `Home, Opportunities,
How It Works, FAQ` and shared scroll treatment. Keep homepage order Hero → Statement band
→ Live Catalog → How It Works → FAQ. Category filters show plain labels only (definitions
live in data/AI prompts, not filter prose), `Award` is singular with legacy `Awards`
normalised, and titles never exceed 10 words. Fallback media cards keep bottom clearance
for the category tab.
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
- **Reference:** Middle (middle.finance) — floating feature chips and hand-drawn accent
  strokes, adapted to Eureka with a blue-dominant palette and the original blue-and-orange
  line illustrations.

---

## Status

**Migrated:** tokens, shell (persistent grouped sidebar, mobile drawer, profile account
row, mobile-only header), public landing, login, signup, home, opportunities,
opportunity detail, profile, Resource Hub, course detail, sprints, services,
notifications, admin dashboard, mentor dashboard.

**Removed:** the Community section (nav, routes, pages, mentor questions tab) and
community notifications.

**Design pass (2026-12-07):** admin and mentor moved from rounded/shadowed cards to the
hairline card system (8–12px radii, no card shadows, 40px inputs, text filters). The
remaining work is visual QA and splitting the ~520 kB vendor chunk (React Router +
Supabase) from the app shell.

**Design pass (2026-12-29):** public discovery page, opportunity cards, public header,
auth prompt modal and detail CTAs rebuilt on Eureka tokens — Poppins type scale, `#f7f8fa`
surface, white hairline cards with 12px radii and no card shadows, single `#0061EF` accent
and `#eef2ff` tint, amber deadline pressure, green Checked state, and 200ms
reduced-motion-aware transitions. Reference layout: leadersoftoday.com, adapted to brand.
