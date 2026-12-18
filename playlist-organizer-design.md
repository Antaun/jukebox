# Playlist Organizer: design (draft for approval)

## Why
You want your playlists as files you own, without a command line. The app shows what's in a playlist, where to get each song, and files what you get into a matching folder.

## Goals
- Paste a Spotify playlist link and see every track with artwork.
- Show where to buy each song, and keep track of which ones you have.
- Name, tag and sort your files to match the playlist order.

**Not included:** downloading or extracting audio from streaming services or video sites, accounts, hosting for other people.
**It fails if:** it marks the wrong song as matched without asking, or damages or overwrites one of your files.

## What you see
```
 [ Paste a playlist link                          ] [Load]

 Road Trip · 42 songs · 17 in folder
 ┌───┬──────────────────┬───────────┬─────────────────────────┐
 │ 1 │ Song title       │ Artist    │ ✓ In folder             │
 │ 2 │ Song title       │ Artist    │ Buy: iTunes · Bandcamp  │
 │ 3 │ Song title       │ Artist    │ ? Check this match      │
 └───┴──────────────────┴───────────┴─────────────────────────┘
 [ Drop your audio files here ]
```

## Approaches
| Approach | Trade-off |
|---|---|
| **A. App on your computer, reads Spotify directly (pick)** | Paste a link and go. Needs a one-time Spotify developer setup and Spotify Premium. |
| B. Import an exported track list (CSV) | No Spotify setup or Premium, but an extra export step for every playlist. |
| C. Hosted website | Nothing to install, but needs hosting and file uploads, and Spotify's personal tier allows only five users. |

If you don't have Premium, choose B. Only the first step changes.

## How it works
- A small Python program serves one web page, on your computer only.
- **Playlist:** Spotify's official API, signing in as you.
- **Buy links:** Apple's iTunes Search API gives a direct store link. It allows about 20 lookups a minute, so links fill in gradually and are saved. Bandcamp is a search link.
- **Your files:** dropped files are matched on title and artist. Exact matches are filed; anything uncertain waits for your yes.
- **Output:** a folder per playlist, `01 - Artist - Title.ext`. Files are copied, never moved or overwritten.
- **Safety:** song names are cleaned before use in file names and shown as plain text. Sign-in tokens stay on your computer.

## Changed from what I described earlier
There is no one-click grab of free downloads. I haven't found a reliable way to detect them, so this version links to stores only.

## Left to the builder
Look and styling, how progress is saved, and the matching code, with tests for matching and file naming.

## Sources
- [Spotify February 2026 developer changes](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide) and [December 2026 changelog](https://developer.spotify.com/documentation/web-api/references/changes/december-2026)
- [Apple iTunes Search API](https://performance-partners.apple.com/search-api)
