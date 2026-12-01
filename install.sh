#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"

mkdir -p "$BIN_DIR"
install -m 0755 "$REPO_DIR/bin/agy-quota" "$BIN_DIR/agy-quota"
install -m 0755 "$REPO_DIR/bin/agy-quota-server" "$BIN_DIR/agy-quota-server"
ln -sf "$BIN_DIR/agy-quota" "$BIN_DIR/aq"

echo "Installed:"
echo "  $BIN_DIR/agy-quota (symlinked as $BIN_DIR/aq)"
echo "  $BIN_DIR/agy-quota-server"

if [[ "$(uname -s)" == "Linux" ]] && command -v systemctl >/dev/null 2>&1 && systemctl --user status >/dev/null 2>&1; then
  UNIT_DIR="${HOME}/.config/systemd/user"
  mkdir -p "$UNIT_DIR"
  sed "s|__HOME__|${HOME}|g" "$REPO_DIR/examples/agy-quota-server.service" > "$UNIT_DIR/agy-quota-server.service"
  systemctl --user daemon-reload
  systemctl --user enable --now agy-quota-server.service
  echo "Started systemd user service: agy-quota-server.service"
  echo "Endpoint: http://127.0.0.1:41789/usage"
elif [[ "$(uname -s)" == "Darwin" ]]; then
  PLIST_DIR="${HOME}/Library/LaunchAgents"
  mkdir -p "$PLIST_DIR"
  PLIST="$PLIST_DIR/com.agy-quota.server.plist"
  sed "s|__HOME__|${HOME}|g" "$REPO_DIR/examples/com.agy-quota.server.plist" > "$PLIST"
  launchctl unload "$PLIST" 2>/dev/null || true
  launchctl load -w "$PLIST"
  echo "Loaded macOS LaunchAgent: $PLIST"
  echo "Endpoint: http://127.0.0.1:41789/usage"
else
  echo "No systemd user daemon or macOS LaunchAgent detected."
  echo "Run the server manually with: agy-quota-server"
fi

echo
echo "Next step: open T3 Code -> Settings -> Providers -> Usage providers -> Add HTTP source"
echo "  URL: http://127.0.0.1:41789/usage"
