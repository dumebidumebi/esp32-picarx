#!/bin/bash
# Run PiCar-Controller on uap0 while wlan0 uses an upstream Wi-Fi network.
set -u

HOTSPOT_CONNECTION="PiCar-Hotspot"
UPSTREAM_CONNECTION="BartonBaes"
FALLBACK_CHANNEL="6"

log() { logger -t picar-dual-wifi "$*"; echo "$*"; }

rollback() {
    log "Dual Wi-Fi failed; restoring PiCar-Controller on wlan0"
    nmcli connection down "$UPSTREAM_CONNECTION" >/dev/null 2>&1 || true
    nmcli connection down "$HOTSPOT_CONNECTION" >/dev/null 2>&1 || true
    iw dev uap0 del >/dev/null 2>&1 || true
    nmcli connection modify "$HOTSPOT_CONNECTION" \
        connection.interface-name wlan0 \
        802-11-wireless.channel "$FALLBACK_CHANNEL"
    nmcli connection up "$HOTSPOT_CONNECTION" ifname wlan0
    exit 1
}

# The hotspot may already own wlan0 from an earlier/fallback boot.
nmcli connection down "$HOTSPOT_CONNECTION" >/dev/null 2>&1 || true
iw dev uap0 del >/dev/null 2>&1 || true

log "Connecting wlan0 to BartonBaes"
nmcli connection up "$UPSTREAM_CONNECTION" ifname wlan0 || rollback

# Wait for the station to receive an address and expose its selected channel.
for _ in $(seq 1 20); do
    CHANNEL=$(iw dev wlan0 info | awk '$1 == "channel" {print $2; exit}')
    IPV4=$(ip -4 -o addr show dev wlan0 | awk '{print $4; exit}')
    if [[ -n "${CHANNEL:-}" && -n "${IPV4:-}" ]]; then
        break
    fi
    sleep 1
done

[[ -n "${CHANNEL:-}" && -n "${IPV4:-}" ]] || rollback
log "BartonBaes connected on channel $CHANNEL with $IPV4"

iw dev wlan0 interface add uap0 type __ap || rollback
ip link set uap0 up || rollback
nmcli device set uap0 managed yes || rollback
sleep 1

# A single radio requires the AP to use the station's channel.
nmcli connection modify "$HOTSPOT_CONNECTION" \
    connection.interface-name uap0 \
    802-11-wireless.band bg \
    802-11-wireless.channel "$CHANNEL" \
    ipv4.method shared \
    ipv4.addresses 192.168.50.1/24 || rollback

nmcli connection up "$HOTSPOT_CONNECTION" ifname uap0 || rollback
log "PiCar-Controller is sharing BartonBaes through uap0"
