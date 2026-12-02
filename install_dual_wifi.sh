#!/bin/bash
set -euo pipefail

BASE="$(cd "$(dirname "$0")" && pwd)"
PI="pi@192.168.50.1"
TEMP_PASSWORD="$(mktemp)"
trap 'rm -f "$TEMP_PASSWORD"' EXIT

read -r -s -p "BartonBaes Wi-Fi password: " BARTON_PASSWORD
echo
printf '%s' "$BARTON_PASSWORD" > "$TEMP_PASSWORD"
unset BARTON_PASSWORD

scp "$BASE/raspberry_pi/picar-dual-wifi.sh" "$PI:/tmp/picar-dual-wifi.sh"
scp "$BASE/raspberry_pi/picar-dual-wifi.service" "$PI:/tmp/picar-dual-wifi.service"
scp "$TEMP_PASSWORD" "$PI:/tmp/barton-wifi-password"

ssh -t "$PI" '
set -e
sudo install -m 755 /tmp/picar-dual-wifi.sh /usr/local/sbin/picar-dual-wifi
sudo install -m 644 /tmp/picar-dual-wifi.service /etc/systemd/system/picar-dual-wifi.service
PSK=$(cat /tmp/barton-wifi-password)
rm -f /tmp/barton-wifi-password
sudo nmcli connection delete BartonBaes >/dev/null 2>&1 || true
sudo nmcli connection add type wifi ifname wlan0 con-name BartonBaes ssid BartonBaes
sudo nmcli connection modify BartonBaes \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PSK" \
  ipv4.method auto ipv6.method auto \
  connection.autoconnect yes connection.autoconnect-priority 200
unset PSK
sudo systemctl daemon-reload
sudo systemctl enable picar-dual-wifi.service
echo
echo "The SSH connection will drop while Wi-Fi roles switch."
echo "PiCar-Controller should return within about 30 seconds."
sudo systemd-run --unit=picar-dual-wifi-transition --on-active=3s /usr/local/sbin/picar-dual-wifi
'

echo
echo "Wait 30 seconds, reconnect the Mac to PiCar-Controller, then test:"
echo "  ping 192.168.50.1"
echo "  curl -I https://www.raspberrypi.com"
