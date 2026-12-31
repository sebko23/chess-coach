# CHESS COACH Beta-1 — Start Here

For Beta-1 testers on Windows 10/11. Setup: 5–10 minutes.

**What this beta tests:** import a PGN → see the evaluation graph and blunders →
read an explanation. Engine analysis is free, with no account or API key; AI
narration is optional.

## 1. Download and verify

Open `https://github.com/sebko23/chess-coach/releases/tag/v0.1.0-beta.5` and
download the MSI (**recommended**), the NSIS setup, and `SHA256SUMS.txt`. In
PowerShell, compare each installer's hash with its line in `SHA256SUMS.txt`:

```
cd $HOME\Downloads
Get-FileHash -Algorithm SHA256 ".\Chess.Coach_0.1.0_x64_en-US.msi"
Get-FileHash -Algorithm SHA256 ".\Chess.Coach_0.1.0_x64-setup.exe"
Get-Content .\SHA256SUMS.txt
```

**SmartScreen (unsigned beta).** Windows may say *"Windows protected your PC"*.
That is expected; check the hash, click **More info → Run anyway**. Do not turn
off Windows Defender.

**MSI needs elevation.** Run the MSI **as administrator** (or use an elevated
`msiexec /i ".\Chess.Coach_0.1.0_x64_en-US.msi"`); without elevation Windows may
show **Error 1925/1603**.

## 2. Install Stockfish (required)

Stockfish does **not** ship inside the installer; engine analysis needs it.

1. Download the Windows build from `https://stockfishchess.org/download/`.
2. Unzip it, for example to `C:\Tools\stockfish\stockfish.exe`.
3. Add that folder to `PATH`, or run this once in PowerShell and restart CHESS
   COACH:

```
setx CHESS_COACH_STOCKFISH_PATH "C:\Tools\stockfish\stockfish.exe"
```

Confirm in **Settings → Diagnostics**: the **Stockfish** badge should be green
(`ok`). If it is orange or a "Stockfish not available" banner appears, analysis
cannot run.

## 3. Optional AI narration

**Engine-only works with no key:** the explanation comes from local Stockfish
analysis and shows an **Engine-only** badge.

For AI narration, get an OpenRouter API key, run this, and restart CHESS COACH:

```
setx OPENROUTER_API_KEY "sk-or-..."
```

Stored in your user environment; clear with `setx OPENROUTER_API_KEY ""`.
When you request narration, an egress notice appears and the current position
plus engine analysis is sent to **OpenRouter**; results are labelled AI
Explanation (engine-grounded) or AI Explanation (unverified).

## 4. Five-minute first test

1. Launch CHESS COACH. If a "Backend offline" banner appears, click **Start the
   bundled backend**.
2. Download the sample game from
   `https://raw.githubusercontent.com/sebko23/chess-coach/v0.1.0-beta.5/samples/beta-sample-game.pgn`
   (filename `beta-sample-game.pgn`).
3. Sidebar **Games → Import PGN**; choose the file ("Imported 1 game, 20
   positions").
4. Open **Sample Player vs Sample Opponent**. Wait for the **Blunders &
   Mistakes** table and find row **7 · Nxe5 · blunder** (counts and scores vary
   by Stockfish build).
5. Click **Explain this move**. Coach Analysis appears with an **Engine-only**
   badge (or an AI badge with a key).
6. Click **Practice this position**. The board opens *before* the move (White
   to move); replay **4.Nxe5** (knight f3 → e5). Practice checks against the
   recorded game (not the engine's best move) and marks it correct or shows
   "Correct move was".

## 5. Privacy and network use

Local by default: games, analysis and settings stay on your PC. **There is no
telemetry** — no analytics, crash reporting or usage tracking. The app is **not
fully offline** when you use these optional features:

| Action | What leaves your PC | Destination | When |
|---|---|---|---|
| AI narration | current position + engine analysis | OpenRouter | only with a key, on request |
| Experimental PDF import | page images | chessvision.ai | only if you enable Settings → Beta → Show experimental features and upload a PDF |

## 6. Feedback, diagnostics, uninstall and reset

- **Copy Diagnostic Bundle:** **Settings → Diagnostics → Copy Diagnostic
  Bundle** copies plain text with app version, OS, backend host/port/versions,
  backend presence, and health status. It does **not** contain your API key,
  session token, games, PGNs or database.
- **Feedback:** paste the bundle and a short note at
  `https://github.com/sebko23/chess-coach/issues`.
- **Uninstall:** close CHESS COACH, then Windows Settings → Apps → Installed
  apps → CHESS COACH → Uninstall.
- **Reset / wipe data:** close CHESS COACH and delete `%LOCALAPPDATA%\chess-coach`
  (games, analysis, backups); to also reset UI settings delete
  `%LOCALAPPDATA%\org.chesscoach.app`; if you set `CHESS_COACH_DATA_DIR`, delete
  that folder instead. Reopen the app for a clean start.

## 7. Licensing and source

The **GUI is GPL-3.0-only** (a fork of en-croissant; full text in
`apps/desktop/LICENSE`); the **backend is Apache-2.0**. The full map is
`LICENSING.md`. Source for this exact build (GPL-3.0 section 6):
`https://github.com/sebko23/chess-coach/tree/v0.1.0-beta.5`. Stockfish is a
separate GPL-3.0 program from its own official source. This beta ships no
auto-updater; new builds are announced on the releases page.
