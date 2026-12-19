# Jukebox design system

Direction: **record sleeve meets record-store crate.** A quiet, minimal layout (paper, ink, one hot accent) with retro print details: hard offset shadows, dashed "drop here" outlines, rubber-stamp marks, heavy grotesque headlines and typewriter-style mono metadata. Built for a desktop window and for playlists of about 200 tracks, so it is dense and scannable, not card-based.

Tokens live in `tokens.css`. Reference screens are in `mockups/` (HTML + 2x PNG). Where this document and a mockup disagree, ask; the mockups are static and use invented data.

## Principles

1. **One accent, used as a fill.** `--accent` (#FF5A3C) is never body text. Text on it is `--ink`. For large accent-colored text use `--accent-text` (#E8431A).
2. **Sharp boxes, round chips.** Buttons, inputs, cards, slots and stat boxes have 0 radius. Chips, tabs and secondary buttons are fully pill-shaped. Nothing in between.
3. **Hard shadows only.** Offset shadows with zero blur in `--accent`. No soft or blurred shadows anywhere.
4. **Dashed means "put something here".** Dashed outline = a drop target or empty file slot. Solid outline = something that exists.
5. **Mono for facts, grotesque for names.** Track and playlist names are Archivo. File names, paths, counts, numbers and column labels are DM Mono.
6. **Reassure about the files.** "Local only / never downloads audio" and "your originals are never touched" appear in the sidebar and on the match and done screens. Keep that language.

## Color

| Token | Hex | Use |
|---|---|---|
| `--paper` | #F1EDE4 | App background, main area |
| `--paper-raised` | #FFF8EA | Inputs and cards on paper |
| `--ink` | #16140F | Text, borders, sidebar, primary button |
| `--muted` | #5C574B | Secondary text on paper |
| `--muted-on-ink` | #B5AE9F | Secondary text on ink |
| `--rule` | #CFC8B8 | Row dividers |
| `--track` | #D9D2C1 | Empty progress bar, scrollbar track |
| `--slot-dash` | #7A7466 | Dashed empty file slot |
| `--accent` | #FF5A3C | Fills: progress, check box, shadows, "New from link" |
| `--accent-text` | #E8431A | Large accent text only (stamp, step numerals) |
| `--accent-tint` | #FFE9E1 | Highlighted row (check match) |
| `--accent-tint-strong` | #FFE3DA | Pill and stat fill (check match) |

Contrast: `--ink` on `--paper` ~15:1, `--muted` on `--paper` ~6:1, `--ink` on `--accent` ~5.6:1. Do not put `--muted` on `--accent-tint` for small text without checking.

## Typography

- **Archivo** (UI): 400, 600, 700, 800, 900. Headlines are 900 with tight negative tracking.
- **DM Mono**: 400 and 500. Meta labels are UPPERCASE with +0.08 to +0.1em tracking, 11px, `--muted`.
- **Fraunces italic 800**: only the wordmark ("Jukebox") and the big 1-2-3 step numerals on the start screen.

Scale: counter 104, hero 76, start headline 62, h1 44, wordmark 32, row title 15, body 14, small 13, chip 12, meta 11, mono 12, button 14. Exact weights and tracking are in `tokens.css`.

## Layout

Desktop window, designed at 1280x800. Two columns:

- **Sidebar**, 240px, `--ink` background, 30/22 padding. Top to bottom: wordmark, "NEW FROM LINK +" button (accent fill, ink text), PLAYLISTS label, playlist items, then the LOCAL ONLY stamp and one-line promise pinned to the bottom. The active playlist is a `--paper` block with `--ink` text. Each item shows name (14/700) and a mono sub-line such as `131 / 200 on disk`, `42 / 42 · done`, `sorting…`.
- **Main**, flexible, padding 28/36/20/36. Vertical stack with 14-16px gaps. Make it fluid: only the track column should flex; the other table columns are fixed widths.

Playlist table columns (at 968px main width): No. 52px, Track 1fr, Where to get it 250px, On disk 230px. Row height 43px, 1px `--rule` bottom border. The track cell is one line: title (15/700) + " — " + artist (13, `--muted`), truncated with ellipsis. Playlists of 200 tracks need a scrollable list: keep the header row and footer fixed, scroll only the rows, and show a slim 8px scrollbar (`--track` rail, `--ink` thumb).

## Components

**Primary button.** `--ink` fill, `--paper` text, 14px/800 uppercase, +0.1em tracking, padding 13/22, 0 radius, `--shadow-btn`. Label ends with an arrow, e.g. `SORT 131 FILES →`. Hover: shift 1px down-right and shrink the shadow to 3px (suggested; not in the static mockups).

**Accent button.** `--accent` fill, `--ink` text. Used only for "NEW FROM LINK +" in the sidebar. Every other primary action is the ink button above.

**Secondary pill.** 1.5px `--ink` border, pill radius, 13/700, padding ~8/16. Hover: `--ink` fill, `--paper` text.

**Store sticker (chip).** 1.5px `--ink` border, pill, 11-12/600, padding 2/9. Opens the store in the user's browser. Hover: inverts to ink fill. Show at most 3 per row.

**Filter tab.** Pill with count in mono: `All 200`, `Missing 69`, `On disk 128`, `Check match 3`. Active tab is ink-filled. The "Check match" tab always uses the accent outline and `--accent-tint-strong` fill so it reads as needing attention.

**Search field.** 1.5px ink border, 0 radius, magnifier icon, 13px placeholder `Search 200 tracks`, 230px wide, right-aligned in the filter row.

**Drop strip.** 2px dashed `--ink` border, 0 radius, download-arrow icon, one bold sentence + one muted sentence. Means "drop anywhere in this window"; the whole window is the drop target, the strip is the hint. While a drag is over the window, show the strip in `--accent-tint` with a solid border (not drawn in the mockups).

**File slot (the "On disk" cell)** has three states:
1. *On disk*: 18px `--accent` square with an ink check, then the file name in mono 12, ellipsized.
2. *Empty*: 1.5px dashed `--slot-dash` box, text `drop file here` in mono 12 `--muted`. Also a drop target for a single file.
3. *Check match*: ink badge `CHECK` (10px/800, +0.08em) followed by the matched file name; the whole row gets `--accent-tint`.

**Progress bar.** Playlist: 8px tall, `--accent` fill on `--track`. Sorting: 14px tall. Counter beside it shows `131 / 200` where the numerator is 900-weight and the denominator `--muted`.

**Stat box (match screen).** Three cells in one 2px ink border, separated by 2px ink rules: number (28/900) over a mono 10px label. The "need a look" cell is `--accent-tint-strong`.

**Confidence meter.** 64x6px bar on `--track` plus a mono percentage. Ink fill when confident, accent fill when it needs review, empty with `—` for no match.

**Row actions (match screen).** Confident: `Change` pill. Needs review: `Change` pill + `Accept` (ink-filled pill). No match: dashed-border `Choose track` button.

**"Now" strip (sorting).** 2px ink border, three cells: `NOW` label, current track (mono number, 700 title, muted artist), and four stages `Copy ✓  Name ✓  [Tag …]  File`. The active stage is an accent-filled tag; upcoming stages are `--slot-dash` colored.

**Log row (sorting).** 34px icon cell (accent check square when done, dashed empty square when queued), new file name in mono 13, status in mono 11 (`filed`, `tagging`, `queued`). Queued rows are at 80% and 70% opacity.

**Stamp.** Circle with dashed border, rotated about -10 to -12 degrees. Sidebar: 64px, ink background, `LOCAL ONLY` in 9px mono. Done screen: 132px, 3px dashed `--accent-text`, `FILED` 26/900 over `131 / 200` mono. Static decoration only.

**Folder preview card (done screen).** `--paper-raised`, 2px ink border, `--shadow-card`, mono 12 file list with 2.0 line height, ending with `… and N more`.

## Screens and states

1. **Start** (`01-start`): sidebar plus a centered column: mono label, 3-line 62px headline, big link field (2px ink border, `--paper-raised`, 7px accent shadow, FETCH button inside), then a dashed rule and three steps (Fraunces italic numerals in `--accent-text`).
2. **Playlist** (`02-playlist`): title and counter, filter tabs and search, drop strip, scrolling table, footer with destination path and Sort button. Sort button count = files that are matched and ready.
3. **After drop** (`03-after-drop`): stats, an "originals are never touched" notice, a table of dropped file -> matched track with confidence and actions, and footer actions (`Decide the 3 later` text link, `ACCEPT 11 MATCHES →`).
4. **Sorting** (`04-sorting`): copy-only label, big counter, progress bar, now strip, scrolling log, destination path. Cancel is a secondary pill top right.
5. **Done** (`05-done`): stamp, `All done.` headline, one sentence, `OPEN FOLDER →` and `Back to playlist`, folder preview card, bottom dashed strip for songs still missing with `Show missing`.

Not drawn yet and needed: drag-over state, empty playlist, fetch loading and error (bad link, private playlist), a sort conflict (file already exists), a failed copy, a cancelled sort, settings (destination folder, naming pattern).

## Content and behavior rules shown in the mockups

- Output folder: `~/Music/Jukebox/<Playlist name>/`.
- File name: `NNN Artist - Title.ext`, with the number zero-padded to the playlist's width and following playlist order. Extension keeps the source format. Strip characters illegal in file names.
- Tags written: title, artist, album, track number.
- Sorting makes **copies**. Originals are never moved, renamed or edited. The app never downloads audio.
- Match confidence (suggested thresholds, tune with real data): 90% and up auto-accepts into the "matched" group, 60-89% needs review, below 60% is no match.
- Store links open in the user's browser. Prices are not shown (they change); show stores only.
- Counts must stay consistent: `On disk` + `Check match` = matched total; `Sort N files` uses the ready count.

## Accessibility

- Visible focus on every interactive element: `--focus-ring` with `--focus-offset`.
- All controls are real `<button>` and `<a>`; the whole window drop target also needs a keyboard path (an "Add files…" button).
- Do not rely on color alone: the review state also has the `CHECK` badge, and the missing state has dashed outlines and text.
- Respect `prefers-reduced-motion`: no animation is required by this design.
- Minimum hit area 28px high in dense rows (rows are 43px).
- Keep body text 13px or larger; 11px is for mono meta labels only.

## Alternative surface: menu-bar popup

Reference: `mockups/06-menubar-popup` (1000x760 canvas; only the popup and the tray icon are Jukebox, the Finder menu bar and wallpaper are mock context).

A small popover opened from a tray icon in the macOS menu bar. It is a **quick view and drop target** for the current playlist, not a replacement for the full window: reviewing matches and watching a long sort need the room of the full window. Whether Jukebox ships as a window, a menu-bar app, or both is an open product decision.

- **Tray icon.** 26x20 `--ink` rounded square (5px radius), a `--paper` ring with an `--accent` center dot. Use a proper template image for the real menu bar.
- **Popover.** 388px wide, `--paper` background, 12px radius (the one rounded box, to sit with the OS), 16px padding, 12px vertical gap, a 14px caret pointing at the tray icon. It is allowed one soft OS-style shadow (`0 18px 50px rgba(0,0,0,.45)`); everything inside still follows the hard-shadow rule.
- **Contents, top to bottom:** wordmark (26px) with small LOCAL ONLY stamp (26px) and "never downloads audio"; link field + FETCH (ink); playlist name (19/900) with `131 / 200 on disk` and a 6px progress bar; tabs `All`, `Missing`, `Check` with counts; list; `+ N more in the full window`; drop strip (50px high); full-width Sort button with a 4px accent shadow; footer row with `Open full window ↗` (underlined mono link) and the destination folder.
- **Rows.** 43px, three parts: mono number (28px wide), two-line name (13/700 title, 11 muted artist), and a status on the right: accent check box (on disk), `CHECK` badge on an `--accent-tint` row (needs a look), or a `Where to buy ▾` pill (missing). The pill opens a small menu of stores instead of showing sticker chips, because there is no room for them. Show about 5 rows and a "more in the full window" line; do not make the popover scroll.
- **Handing off to the full window.** Matching review, the sorting log and the done screen open the full window (or show only a progress bar and a "Done, open folder" line in the popover). Not designed yet: popover during sort, popover after drop, popover empty/start state, popover error states.

## App icon

Files are in `icon/`. The chosen direction is **B, record on a coral tile**: an `--accent` tile, an `--ink` record with three faint grooves (#2E2A24, a slightly lighter ink so grooves show), a `--paper` label with an `--ink` center hole, and a hard `--paper` offset copy of the record behind it. The offset follows the same no-blur hard-shadow rule as the buttons. It has the strongest silhouette of the three explored, so it holds at 16px.

- **Construction.** 1024 canvas. macOS style: an 824px rounded square (radius 185) centered, 100px transparent margin. Use `icon.svg` / `icon-1024.png`. `AppIcon.iconset/` is a ready set of PNGs; on a Mac run `iconutil -c icns AppIcon.iconset` to make the `.icns`.
- **Full-bleed variant** (`icon-fullbleed.svg`, `icon-1024-fullbleed.png`): square, no margin, no rounding, for platforms or tools that apply their own mask (Windows, Linux, Android-style, some packagers).
- **Menu-bar icon** (`tray-template.svg`, `trayTemplate.png` 18px, `trayTemplate@2x.png` 36px): monochrome black ring with a center dot on transparent. It is a *template image*: the OS recolors it for light and dark menu bars and the pressed state. The `Template` suffix follows Electron's convention; rename or re-export for other stacks. It is a simplified record, not a scaled-down copy of the app icon.
- **Colors used:** `--accent`, `--paper`, `--ink`, plus #2E2A24 for grooves only.
- **Do not:** add a gradient or glossy highlight, put the wordmark in the icon, add a soft shadow, or add more grooves or detail. macOS adds its own drop shadow.
- **Later option, A:** a Fraunces italic "J" with an accent offset shadow on an ink tile (`icon/later/`). It matches the wordmark but thins out at 16px and fades on dark docks, so it is not the launch icon. It could suit a larger brand moment such as a website, an about screen or a splash.
- **Also explored, C:** a record rising out of a paper sleeve (`icon/concepts/`). Most literal, but too busy at small sizes. `concepts/comparison-sheet.png` shows all three on light and dark.
