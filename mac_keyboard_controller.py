#!/usr/bin/env python3
"""Control the PiCar-X over its local Wi-Fi hotspot using Mac arrow keys."""

import curses
import json
import socket
import time

PI_ADDRESS = "192.168.50.1"
PI_PORT = 3333
CENTER = 2048
LOW = 700
HIGH = 3395
COMMAND_HOLD_SECONDS = 0.22
SEND_INTERVAL_SECONDS = 0.05


def packet(sequence: int, x: int, y: int) -> bytes:
    return json.dumps({
        "source": "mac_keyboard",
        "sequence": sequence,
        "x": x,
        "y": y,
        "direction": "MAC_KEYBOARD",
        "uptime_ms": int(time.monotonic() * 1000),
    }).encode("utf-8")


def run(screen) -> None:
    curses.curs_set(0)
    screen.nodelay(True)
    screen.keypad(True)

    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    destination = (PI_ADDRESS, PI_PORT)
    sequence = 0
    x = CENTER
    y = CENTER
    active_until = 0.0
    status = "STOPPED"

    try:
        while True:
            key = screen.getch()
            now = time.monotonic()

            if key in (ord("q"), ord("Q")):
                break
            if key == ord(" "):
                x, y = CENTER, CENTER
                active_until = 0.0
                status = "EMERGENCY STOP"
            elif key in (curses.KEY_UP, ord("w"), ord("W")):
                x, y = CENTER, HIGH
                active_until = now + COMMAND_HOLD_SECONDS
                status = "FORWARD"
            elif key in (curses.KEY_DOWN, ord("s"), ord("S")):
                x, y = CENTER, LOW
                active_until = now + COMMAND_HOLD_SECONDS
                status = "REVERSE"
            elif key in (curses.KEY_LEFT, ord("a"), ord("A")):
                x, y = LOW, CENTER
                active_until = now + COMMAND_HOLD_SECONDS
                status = "LEFT"
            elif key in (curses.KEY_RIGHT, ord("d"), ord("D")):
                x, y = HIGH, CENTER
                active_until = now + COMMAND_HOLD_SECONDS
                status = "RIGHT"

            # A command expires quickly unless key-repeat supplies another event.
            if active_until and now >= active_until:
                x, y = CENTER, CENTER
                active_until = 0.0
                status = "STOPPED"

            udp.sendto(packet(sequence, x, y), destination)
            sequence += 1

            screen.erase()
            screen.addstr(0, 0, "PiCar Mac Keyboard Controller")
            screen.addstr(2, 0, "Arrow keys or WASD: move")
            screen.addstr(3, 0, "SPACE: emergency stop")
            screen.addstr(4, 0, "Q: stop and quit")
            screen.addstr(6, 0, f"Status: {status}")
            screen.addstr(7, 0, f"Sending to {PI_ADDRESS}:{PI_PORT}")
            screen.refresh()
            time.sleep(SEND_INTERVAL_SECONDS)
    finally:
        # Send several neutral packets before closing.
        for _ in range(5):
            udp.sendto(packet(sequence, CENTER, CENTER), destination)
            sequence += 1
            time.sleep(0.03)
        udp.close()


if __name__ == "__main__":
    curses.wrapper(run)
