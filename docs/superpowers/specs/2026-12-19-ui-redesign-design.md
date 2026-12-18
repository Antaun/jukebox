# UI redesign (approved 2026-12-19)

Goal: simple, modern, intuitive. One plain page, no new libraries; matching and filing unchanged.

## Approaches
- Restyle only: cheap, but setup and the buried drop box stay.
- Rebuild index.html (picked): fixes layout and flow, server API unchanged.
- Add a UI framework: more to install and maintain for one page.

## Design
- Setup card with Spotify steps, dashboard link and copy button; gone once signed in.
- Playlist toolbar stays visible: progress, Add files, filters All / Missing / To check.
- Drop files anywhere; the whole window highlights.
- Larger artwork, one accent color, follows the system light/dark setting.

## Plan
1. Rewrite organizer/static/index.html.
2. Check in a browser with sample data (temporary folders, light, dark, narrow).
3. Run tests, commit.
