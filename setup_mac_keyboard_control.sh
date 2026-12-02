#!/bin/bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
PI_HOST="pi@192.168.50.1"

echo "Installing the button-free receiver on the PiCar..."
echo "Enter the Pi SSH password when prompted."

scp "$PROJECT_DIR/raspberry_pi/udp_receiver.py" "$PI_HOST:/tmp/udp_receiver.py"
scp "$PROJECT_DIR/raspberry_pi/picar-controller.service" "$PI_HOST:/tmp/picar-controller.service"

ssh -t "$PI_HOST" \
  'sudo install -m 755 /tmp/udp_receiver.py /opt/picar-controller/udp_receiver.py && sudo install -m 644 /tmp/picar-controller.service /etc/systemd/system/picar-controller.service && sudo systemctl daemon-reload && sudo systemctl enable --now picar-controller.service && sudo systemctl restart picar-controller.service && sudo systemctl --no-pager --full status picar-controller.service'

echo
echo "Setup complete. Start driving with:"
printf 'python3 "%s/mac_keyboard_controller.py"\n' "$PROJECT_DIR"
