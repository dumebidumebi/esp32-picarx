#!/usr/bin/env bash
set -euo pipefail

CONNECTION_NAME="PiCar-Hotspot"
HOTSPOT_SSID="${PICAR_HOTSPOT_SSID:-PiCar-Controller}"
HOTSPOT_PASSWORD="${PICAR_HOTSPOT_PASSWORD:-}"
HOTSPOT_ADDRESS="192.168.50.1/24"

if [[ -z "$HOTSPOT_PASSWORD" ]]; then
    echo "Set PICAR_HOTSPOT_PASSWORD to a WPA2 password of at least 8 characters." >&2
    exit 2
fi

if (( ${#HOTSPOT_PASSWORD} < 8 )); then
    echo "PICAR_HOTSPOT_PASSWORD must contain at least 8 characters." >&2
    exit 2
fi

if ! command -v nmcli >/dev/null 2>&1; then
    echo "NetworkManager/nmcli is required." >&2
    exit 1
fi

if nmcli -t -f NAME connection show | grep -Fxq "$CONNECTION_NAME"; then
    sudo nmcli connection delete "$CONNECTION_NAME"
fi

sudo nmcli connection add \
    type wifi ifname wlan0 con-name "$CONNECTION_NAME" ssid "$HOTSPOT_SSID"

sudo nmcli connection modify "$CONNECTION_NAME" \
    802-11-wireless.mode ap \
    802-11-wireless.band bg \
    802-11-wireless.channel 6 \
    wifi-sec.key-mgmt wpa-psk \
    wifi-sec.psk "$HOTSPOT_PASSWORD" \
    ipv4.method shared \
    ipv4.addresses "$HOTSPOT_ADDRESS" \
    ipv6.method disabled \
    connection.autoconnect no \
    connection.autoconnect-priority 100

echo "Created hotspot profile '$CONNECTION_NAME' without activating it."
echo "SSID: $HOTSPOT_SSID"
echo "Pi address after activation: 192.168.50.1"
echo "Activate when ready: sudo nmcli connection up '$CONNECTION_NAME'"
