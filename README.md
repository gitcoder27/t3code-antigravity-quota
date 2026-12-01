# t3code-antigravity-quota

View live **Google Antigravity** (Gemini 5-hour & Weekly) usage limits inside **[T3 Code](https://github.com/pingdotgg/t3code)** (`Usage → Limits` and thread detail cards) and in your terminal — using only the unmodified `agy` CLI in headless mode (**0 tokens consumed**, **no OAuth token scraping**).

## Why this exists

T3 Code removed built-in Antigravity quota probing so it stays compliant with [Google Antigravity’s Terms of Service](https://antigravity.google/terms/), which prohibit extracting OAuth tokens or calling internal Google APIs outside the official Antigravity runtime.

Those same terms explicitly permit running the **unmodified Antigravity CLI (`agy`) in headless mode**, and T3 Code natively supports custom **HTTP quota sources** (`Settings → Providers → Usage providers → Add HTTP source`).

This project bridges the two on `127.0.0.1`:
- Calls the unmodified `agy -p /usage --output-format json` (consumes **0 tokens**)
- Never reads, copies, or touches OAuth tokens outside `agy`
- Serves T3 Code’s `HttpQuotaResponse` (v1) JSON on `http://127.0.0.1:41789/usage`
- **Lazy-only 10-minute cache**: answers T3 Code instantly (`<10ms`), never polls while you are idle, and caps CLI checks to at most once per TTL window
- Zero external dependencies (Python 3.10+ standard library only; works on Linux & macOS)

## Quick start (single account)

Prerequisites:
- Python 3.10+
- [Antigravity CLI (`agy`)](https://antigravity.google/docs/install) installed and signed in (`agy`)
- T3 Code with HTTP quota source support

### 1. Install

```bash
git clone https://github.com/gitcoder27/t3code-antigravity-quota.git
cd t3code-antigravity-quota
./install.sh
```

`install.sh` installs `agy-quota` (symlinked as `aq`) and `agy-quota-server` into `~/.local/bin`, and automatically sets up a background service:
- **Linux**: user systemd unit (`agy-quota-server.service`)
- **macOS**: LaunchAgent (`~/Library/LaunchAgents/com.agy-quota.server.plist`)

### 2. Verify

```bash
aq
curl -s http://127.0.0.1:41789/usage
```

### 3. Connect in T3 Code

1. Open **Settings → Providers** and scroll below the Providers box to **Usage providers** (or press `/` and search `Usage providers`).
2. Click **`+ Add HTTP source`**.
3. Enter:
   - **URL**: `http://127.0.0.1:41789/usage`
   - **Label**: `Antigravity`
   - **Token**: *(leave blank unless you set `AGY_QUOTA_TOKEN`)*

Your live **Gemini · 5h** and **Gemini · Weekly** limits now appear under **Usage → Limits** and on Antigravity thread detail cards.

## Multiple profiles & pooled totals

If you use multiple Antigravity provider instances in T3 Code, edit `~/.config/agy-quota/profiles.json` (see [examples/profiles.multi.json](examples/profiles.multi.json)) with distinct isolated `home` directories and matching `providerInstanceId` values:

```json
{
  "models": "gemini",
  "profiles": [
    {
      "slot": 1,
      "id": "antigravity",
      "label": "Antigravity",
      "providerInstanceId": "antigravity",
      "home": "~/.agy-quota-profiles/1"
    },
    {
      "slot": 2,
      "id": "antigravity_2",
      "label": "Antigravity 2",
      "providerInstanceId": "antigravity_2",
      "home": "~/.agy-quota-profiles/2"
    }
  ]
}
```

Sign each profile in once via the official `agy` OAuth flow:

```bash
aq login 1
aq login 2
```

When 2 or more profiles are active, both `aq` and `GET /usage` automatically prepend a **`Pooled Total`** summary showing combined `% left`, account equivalents (e.g. `2.69/4`), nearest reset time, and the capacity restored at the next reset wave.

## CLI commands

```bash
aq                 # Show quota tables (uses cache if fresh)
aq --fresh         # Bypass cache and query live
aq refresh         # Force live refresh & update HTTP server cache
aq 1               # Check a single profile slot
aq 1 --credits     # Include AI credits (`agy -p /credits`)
aq --all           # Include Claude/GPT buckets alongside Gemini
aq --json          # Output T3 Code HttpQuotaResponse JSON
aq status          # Show profile states, cache age, and server health
aq login <slot>           # Interactive OAuth login (auto-detects signed-in email)
aq sync-emails            # Auto-detect signed-in emails via agy's statusLine hook (0 tokens)
aq set-email <slot> <em.> # Manually set (or clear) the email shown in brackets
aq logout <slot>          # Remove an isolated profile directory
```

## Configuration

| Setting | Default | Description |
| :--- | :--- | :--- |
| `~/.config/agy-quota/profiles.json` | auto-created | Profile list and `"models": "gemini" \| "all"` |
| `AGY_QUOTA_PORT` | `41789` | Localhost port (`127.0.0.1` only) |
| `AGY_QUOTA_TTL_SECONDS` | `600` | Minimum seconds between live `agy` refreshes (min `60`) |
| `AGY_QUOTA_MODELS` | `gemini` | Override model filter (`gemini` or `all`) |
| `AGY_QUOTA_TOKEN` | *(empty)* | Optional Bearer token required on `GET /usage` and `POST /refresh` |
| `AGY_BIN` | `agy` on `PATH` | Explicit path to the `agy` binary |

## HTTP endpoints

- `GET /usage` (aliases: `/`, `/quotas`) — returns T3 Code `HttpQuotaResponse` JSON (`version: 1`) immediately from cache, triggering an async refresh only when the cache is older than `AGY_QUOTA_TTL_SECONDS`
- `GET /health` — returns server status, cache age, and per-profile health
- `POST /refresh` — triggers an async refresh (`?force=1` bypasses the 30s manual cooldown)

## Running tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
