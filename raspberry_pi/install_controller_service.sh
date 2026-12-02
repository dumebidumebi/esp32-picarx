#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/opt/picar-controller"
SERVICE_NAME="picar-controller.service"

sudo install -d -o pi -g pi -m 0755 "$INSTALL_DIR"
sudo install -o pi -g pi -m 0755 "$SCRIPT_DIR/udp_receiver.py" \
    "$INSTALL_DIR/udp_receiver.py"
sudo install -o root -g root -m 0644 "$SCRIPT_DIR/$SERVICE_NAME" \
    "/etc/systemd/system/$SERVICE_NAME"
sudo systemctl daemon-reload

# Install the unit but leave it disabled until the raised-wheel test passes.
sudo systemctl disable --now "$SERVICE_NAME" 2>/dev/null || true

echo "Installed $SERVICE_NAME but left it disabled."
echo "Dry run: python3 $INSTALL_DIR/udp_receiver.py"
echo "Raised-wheel test: python3 $INSTALL_DIR/udp_receiver.py --arm --max-power 20"
echo "After testing: sudo systemctl enable --now $SERVICE_NAME"
