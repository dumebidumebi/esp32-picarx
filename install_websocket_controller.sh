#!/bin/bash
set -euo pipefail
BASE="$(cd "$(dirname "$0")" && pwd)"
PI="${PICAR_SSH_TARGET:-pi@192.168.50.1}"

scp "$BASE/raspberry_pi/websocket_control_server.py" "$PI:/tmp/websocket_control_server.py"
scp "$BASE/raspberry_pi/picar-websocket.service" "$PI:/tmp/picar-websocket.service"
ssh -t "$PI" 'sudo install -d -o pi -g pi /opt/picar-controller; sudo install -m 755 /tmp/websocket_control_server.py /opt/picar-controller/websocket_control_server.py; sudo install -m 644 /tmp/picar-websocket.service /etc/systemd/system/picar-websocket.service; sudo systemctl disable --now picar-controller.service 2>/dev/null || true; sudo systemctl daemon-reload; sudo systemctl enable picar-websocket.service; sudo systemctl restart picar-websocket.service; sudo systemctl --no-pager --full status picar-websocket.service'

echo "Deployed steering calibration:"
ssh "$PI" 'grep "^STEERING_CENTER_OFFSET" /opt/picar-controller/websocket_control_server.py'
