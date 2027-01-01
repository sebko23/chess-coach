# Self-hosting CHESS COACH

CHESS COACH is a **self-hosted** application. There is no cloud service, no
account, and no telemetry: the backend runs on a machine you control, the
desktop app talks to it over HTTP, and everything the app stores lives in a
data directory you own.

This document is the user-facing description of how to run it yourself. It is
the counterpart to `BUILDING.md`, which is the developer-facing build guide.

- **Where the data lives** — the data directory, and what is in it.
- **How the desktop finds the backend** — the connection descriptor.
- **Two supported topologies** — one machine, or two.
- **What the limits are** — the parts that are not yet supported, stated plainly.
- **Updates** — how new versions reach you.

---

## 1. The data directory

Every piece of state CHESS COACH keeps — the SQLite database, the runtime
descriptor, downloaded engine binaries, logs, backups — lives under **one
directory**, selected by the environment variable `CHESS_COACH_DATA_DIR`.

If the variable is not set, each platform has a default:

| Platform | Default location |
|---|---|
| Linux | `~/.local/share/chess-coach` |
| macOS | `~/Library/Application Support/chess-coach` |
| Windows | `%LOCALAPPDATA%\chess-coach` |

Set the variable to choose a different one — to put the data on another disk,
or on a share that both the backend and the desktop can see:

```bash
export CHESS_COACH_DATA_DIR=/srv/chess-coach        # Linux / macOS
set CHESS_COACH_DATA_DIR=D:\chess-coach              # Windows (cmd)
$env:CHESS_COACH_DATA_DIR = "D:\chess-coach"         # Windows (PowerShell)
```

The backend and the desktop **must** be given the same value, or the desktop
will not find the backend. Both sides resolve it the same way, and the value is
used verbatim — an empty or whitespace-only value is *not* treated as unset, so
a typo produces a clear "cannot find the backend" rather than a silent
fallback to a different directory.

### What is inside it

```
<CHESS_COACH_DATA_DIR>/
├── runtime/
│   └── backend.json      <- the connection descriptor (see section 2)
├── sqlite/
│   └── chess_coach.db    <- the database
├── engines/              <- downloaded Stockfish builds
├── logs/                 <- backend and app logs
└── backups/              <- automatic database backups
```

---

## 2. How the desktop finds the backend

There is no URL to paste into the app and no "server address" setting. The
backend **publishes** itself.

When the backend starts and has bound a port, it writes a small JSON file —
the **connection descriptor** — to `<CHESS_COACH_DATA_DIR>/runtime/backend.json`:

```json
{
  "backend_version": "0.1.0",
  "host": "127.0.0.1",
  "port": 18080,
  "protocol_version": "1.0.0",
  "session_token": "…43 characters…"
}
```

The desktop reads that file and connects to the `host` and `port` it names,
using the `session_token` as a bearer credential on every request. The file is
written atomically (to a temporary file, then renamed), so a client re-reading
it never sees a half-written file. On Linux and macOS it is also `chmod 0600`,
because it contains a credential.

**The token is regenerated on every backend start.** That is deliberate: it
means a token captured from an old descriptor stops working when the backend
restarts. The desktop re-reads the descriptor **every 30 seconds**, so it picks
up the new token within half a minute of the backend restarting -- without an
app restart. (It reads it once at startup and then polls; a rejected request
does not by itself trigger a re-read.)

**The token is the security boundary.** The backend authenticates by
comparing the bearer token only. Anyone who can read `backend.json` — or who is
given the token — can drive the backend. On a shared or remote machine, treat
the data directory with the same care as an SSH private key.

The descriptor is removed when the backend shuts down cleanly.

### The `host` field

By default the gateway binds `0.0.0.0` (all interfaces) but **announces**
`127.0.0.1` in the descriptor, because `0.0.0.0` is not a routable destination
address on Windows and macOS. The announced address is what the desktop will
try to reach.

If you are running the backend somewhere the desktop can reach but loopback is
not it — a container, a VM, another machine on your LAN — set the announce
address explicitly:

```bash
export CHESS_COACH_ANNOUNCE_HOST=192.168.1.50
```

Then the descriptor names `192.168.1.50`, and the desktop will connect there.

---

## 3. Two topologies

### 3.1 One machine (the simple case)

Run the backend and the desktop on the same machine with the same
`CHESS_COACH_DATA_DIR` (or neither setting it, so both use the default).

The backend writes the descriptor; the desktop reads it; nothing else to
configure.

```bash
# Terminal 1 — the backend
cd chess-coach
uv venv && source .venv/bin/activate
uv sync --frozen --extra dev
python -m chess_coach.gateway

# Terminal 2 — the desktop
cd chess-coach/apps/desktop
pnpm install
pnpm tauri dev
```

Or with Docker, which is the recommended path for a fresh install:

```bash
cd chess-coach
docker compose up -d
docker compose logs -f backend
```

The desktop also starts its own bundled backend if none is running, so on a
single machine you can often just launch the app.

### 3.2 Two machines (backend elsewhere)

The desktop does not need the backend to be on its own machine. It needs to be
able to **read the descriptor** and **reach the host in it**.

The supported way to do that is to give the desktop a copy (or a mount) of the
backend's data directory:

```
   machine A (the backend)                machine B (the desktop)
   ┌───────────────────────┐              ┌───────────────────────┐
   │ CHESS_COACH_DATA_DIR  │              │ CHESS_COACH_DATA_DIR  │
   │   runtime/            │   NFS, SMB   │   runtime/            │
   │     backend.json ─────┼──────────────►│     backend.json      │
   │   sqlite/  engines/   │   (or rsync) │                       │
   └───────────┬───────────┘              └───────────┬───────────┘
               │ :18080 (HTTP)                        │
               └──────────────────────────────────────┘
                        the desktop connects here
```

Concretely:

1. **On the backend machine**, start the gateway with the announce address set
   to the address the desktop can reach:

   ```bash
   export CHESS_COACH_DATA_DIR=/srv/chess-coach
   export CHESS_COACH_ANNOUNCE_HOST=192.168.1.50
   python -m chess_coach.gateway
   ```

2. **Make the data directory reachable** from the desktop machine — an NFS
   mount, a Windows network share, or a `rsync` of the `runtime/` directory
   after each backend start.

3. **On the desktop machine**, point the app at the same directory:

   ```bash
   export CHESS_COACH_DATA_DIR=/mnt/chess-coach
   ```

   On Windows, the equivalent is the directory the share is mounted at, e.g.
   `\\nas\chess-coach`.

   The desktop only needs `runtime/backend.json` from that directory. It does
   **not** need the database, the engines, or the logs — those belong to the
   backend.

4. **Open the firewall** on the backend machine for the gateway port (18080 by
   default), from the desktop machine's address only.

### A note on the copy step

If you `rsync` the descriptor rather than mounting the directory, copy it
**after** each backend start, because the token changes on every start. A stale
copy gives the desktop a token the backend no longer accepts — the desktop
then re-reads the descriptor, so a *fresh* copy fixes it; a stale one keeps it
broken.

Mounting the directory is preferable, because then the re-read on a rejected
request finds the current token by itself.

### 3.3 AI providers and API keys

AI narration is optional; engine-only analysis works with no provider or key.
Configure providers in the desktop app under **Settings → AI / Models**.

| Preset | Default base URL | Key notes |
|---|---|---|
| OpenRouter (default) | `https://openrouter.ai/api/v1` | Legacy keyring ref `OPENROUTER_API_KEY`; defaults `z-ai/glm-5.2` / `z-ai/glm-4.5-air` |
| OpenAI | `https://api.openai.com/v1` | `sk-…` |
| Anthropic (Claude) | `https://api.anthropic.com/v1/` | `sk-ant-…`; OpenAI-compatible endpoint — plain chat and `/models` only |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai/` | Non-`sk-` key (for example `AIza…`); beta compatibility layer |
| MiniMax | `https://api.minimax.io/v1` | Global endpoint; for the US endpoint set the base URL to `https://api-us.minimax.io/v1` |
| Ollama (local) | `http://localhost:11434/v1` | Loopback; key optional |
| LM Studio (local) | `http://localhost:1234/v1` | Loopback; key optional |
| Custom OpenAI-compatible | user supplied | `https://` required for remote hosts; `http://` only for loopback or an explicit insecure opt-in |

Keys entered in the UI are stored in the OS keyring (service `chess-coach`),
one entry per profile (`OPENROUTER_API_KEY` for OpenRouter, `llm_key:<id>` for
the others). They are never written to SQLite, `localStorage`, logs, or the
diagnostic bundle. The legacy `OPENROUTER_API_KEY` environment variable still
fills the OpenRouter preset when no keyring entry exists (a warning and UI
migration hint are shown); non-OpenRouter environment variables are ignored
unless the gateway is started with `--dev-secrets` (dev-only
`CHESS_COACH_LLM_KEY_<PROFILE>`). Beta-3 will require `--dev-secrets` for all
environment fallbacks.

Primary and fallback models belong to the same profile/base URL, so narration
never falls back silently to a different provider origin. Redirects are not
followed, including `https`→`http` redirects and cross-host redirects.
Enabling the custom insecure `http://` opt-in sends position and engine
analysis over plaintext HTTP to a remote host; use it only on a trusted
network.

Changing the active profile, model, or key takes effect without restarting the
gateway.

---

## 4. What the limits are

These are the parts that do **not** work yet. They are stated here so nobody
spends an evening discovering them.

### A remote desktop origin is not in the CORS allow-list

The desktop's webview sends requests with an `Origin` header, and the backend
answers with a CORS policy that allows exactly four origins:

```
http://localhost:1420      (the Tauri dev server)
tauri://localhost          (production desktop app — macOS/Linux)
http://tauri.localhost     (production desktop app — Windows webview default)
https://tauri.localhost    (production desktop app — Windows with https scheme)
```

Measured behaviour: a request carrying any other origin — for example
`http://192.168.1.50:1420` — receives **no `Access-Control-Allow-Origin`
header**, and the browser blocks the response.

**What this means in practice.** The *backend* may live anywhere you like; the
*desktop* must be running on the machine whose webview emits one of the four
origins above (`http://localhost:1420` in dev, `tauri://localhost` on
macOS/Linux, or the `tauri.localhost` origin on Windows). In the two-machine
setup in section 3.2, that is satisfied: the desktop is on machine B and its
origin is one of those desktop origins; the origin never becomes the backend's
address, because the desktop loads its own UI locally and calls the backend
over HTTP.

What this rules out is running the **desktop app's webview** against a remote
backend from a browser tab — that is a different thing, and it is not
supported.

### The bundled engine binaries are not portable by copy

Engine binaries are downloaded for the machine that runs the backend. If you
move the database to another machine, download the engines again there.

### The installer does not include a backend

The desktop installer ships the app and its sidecar; the backend can be run
from the sidecar, from source, or from Docker. See `BUILDING.md` for the
build, and `infra/installer/COMPONENTS.md` for exactly what is in the
installer.

---

## 5. Updates

**CHESS COACH ships no automatic updater.** Updates are **out of band**: you
obtain a new version yourself and install it the same way you installed the
old one.

This is a deliberate decision, recorded in
`docs/08_security/security-strategy.md`:

- No background update check, no "check for updates" menu entry, and no
  updater plugin are present in the app.
- No release artifact is signed with an updater key, and no update server is
  contacted.
- The updater's public key stays in the configuration, but nothing uses it —
  the keypair's existence is not the same thing as shipping an updater.

The practical consequences:

- **Nothing changes under you.** The app does not contact a server to check for
  a new version, so it cannot update itself, and it makes no update-related
  network request at all.
- **You choose when to upgrade.** For a packaged build, download the new
  installer and run it over the old installation. For a source install, pull
  the new revision and re-run the build.
- **Your data is not touched by an upgrade.** The database lives in
  `CHESS_COACH_DATA_DIR`, outside the application directory. Back it up before
  a major version change, as with any database.
- **Shipping an updater later is a separate decision** that would have to
  update the security strategy first — including a user-facing opt-out and the
  ability to point the app at a different update server.

---

## 6. Quick reference

| What | Where |
|---|---|
| Data directory | `CHESS_COACH_DATA_DIR`, or the per-platform default |
| Connection descriptor | `<CHESS_COACH_DATA_DIR>/runtime/backend.json` |
| Gateway port | `18080` by default (`CHESS_COACH_PORT`) |
| Address the desktop is told to use | `CHESS_COACH_ANNOUNCE_HOST` |
| Bearer token | in the descriptor; regenerated on every backend start |
| Backend bind address | `CHESS_COACH_HOST` (default `0.0.0.0`) |
| Disable the descriptor | `CHESS_COACH_ENABLE_DESCRIPTOR=false` |
| Developer build guide | `BUILDING.md` |
| What the installer ships | `infra/installer/COMPONENTS.md` |
| The updater decision | `docs/08_security/security-strategy.md` |
