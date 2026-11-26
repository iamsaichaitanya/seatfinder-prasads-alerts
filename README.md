# SeatFinder + Telegram — Prasads Multiplex only

This setup monitors **Avengers: Doomsday** at **Prasads Multiplex, Hyderabad** on **BookMyShow**, looking for at least **2 contiguous seats**.

Venue filter:
- BookMyShow venue code from the supplied URL: `PRHN`
- Venue name fallback: `Prasads Multiplex`
- Date from the supplied booking URL: `2026-11-26`

The watcher uses SeatFinder's Python service API to retrieve show listings, filter them to Prasads by venue ID/name, and fetch seat maps only for matching Prasads shows. It does not fetch seat maps for other cinemas.

## Important limitations

- GitHub Actions is a scheduled job runner, not a permanently running server. The schedule is every 5 minutes, but GitHub may delay scheduled runs.
- Public repositories can use standard GitHub-hosted runners without consuming private-repository minutes, subject to GitHub's applicable usage policies.
- BookMyShow may block cloud-hosted IP addresses. SeatFinder's README says a home connection in India is the most reliable network for BMS. Cloud checks can fail intermittently.
- The date is fixed initially to November 26, 2026, from the supplied URL. Change it manually when monitoring another date.
- If the current SeatFinder release returns a different venue identifier/name than `PRHN` / `Prasads Multiplex`, the workflow will report zero venue matches rather than silently checking other cinemas. Confirm the exact venue fields in the first run's logs.
- Alerts are read-only. The script does not book, hold, or pay for seats.

## Setup

1. Create a new **public** GitHub repository (e.g. `seatfinder-prasads-alerts`).
2. Upload all files from this folder to the repository root, including the hidden `.github` directory.
3. In `Settings` → `Secrets and variables` → `Actions`, add:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
4. In `Settings` → `Actions` → `General`, allow GitHub Actions and set workflow permissions to **Read and write permissions** (needed to save manual movie/date changes).
5. Open `Actions` → `SeatFinder Telegram Monitor` → `Run workflow`.

## Change movie or date

Use `Run workflow`:
- Movie: enter the new movie title, or leave blank to keep the current title.
- City: Hyderabad.
- Platform: BookMyShow.
- Minimum adjacent seats: choose 2, 3, or 4.
- Date: enter `earliest` or `YYYY-MM-DD`.

Venue remains fixed to Prasads Multiplex.

## Stop

Go to `Actions` → `SeatFinder Telegram Monitor` → ⋯ → Disable workflow.

## Duplicate alerts

The workflow keeps a snapshot of currently available blocks in `.seatfinder-state.json` via GitHub Actions cache. It sends a message only when a block appears that was not present in the previous successful check. If a block disappears and later returns, it can alert again. If Telegram delivery fails, the state is not advanced, so the next run retries.

Cache entries can be evicted, so a reset may cause currently available blocks to be reported again.
