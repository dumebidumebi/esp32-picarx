#!/usr/bin/env python3
"""Receive ESP32 joystick packets and safely control a Fusion HAT PiCar-X."""

from __future__ import annotations

import argparse
import json
import math
import signal
import socket
import sys
import time
from dataclasses import dataclass


LISTEN_ADDRESS = "0.0.0.0"
LISTEN_PORT = 3333
ADC_MIN = 0
ADC_MAX = 4095
ADC_CENTER = 2048
ADC_DEAD_ZONE = 400
PACKET_TIMEOUT_SECONDS = 0.35
MAX_STEERING_ANGLE = 25.0


@dataclass(frozen=True)
class ControlCommand:
    """Normalized command produced from one validated controller packet."""

    sequence: int
    throttle: float
    steering: float
    raw_x: int
    raw_y: int


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Receive ESP32 joystick UDP packets and control the PiCar-X."
    )
    parser.add_argument(
        "--arm", action="store_true",
        help="Enable the Fusion HAT motors and steering servo."
    )
    parser.add_argument(
        "--max-power", type=float, default=20.0,
        help="Maximum motor power percentage while armed (default: 20)."
    )
    parser.add_argument(
        "--port", type=int, default=LISTEN_PORT,
        help=f"UDP listen port (default: {LISTEN_PORT})."
    )
    return parser.parse_args()


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def normalize_axis(raw_value: int, *, inverted: bool = False) -> float:
    """Map a raw ADC value to -1.0..1.0 with a center dead zone."""
    offset = raw_value - ADC_CENTER
    if abs(offset) <= ADC_DEAD_ZONE:
        return 0.0

    usable_range = (ADC_MAX - ADC_CENTER) - ADC_DEAD_ZONE
    magnitude = (abs(offset) - ADC_DEAD_ZONE) / usable_range
    normalized = math.copysign(clamp(magnitude, 0.0, 1.0), offset)
    return -normalized if inverted else normalized


def validate_packet(packet: object) -> dict:
    """Reject malformed or out-of-range network input before hardware use."""
    if not isinstance(packet, dict):
        raise ValueError("packet is not a JSON object")

    required = {"source", "sequence", "x", "y", "uptime_ms"}
    if not required.issubset(packet):
        raise ValueError("packet is missing required fields")

    sequence = packet["sequence"]
    x_value = packet["x"]
    y_value = packet["y"]
    uptime_ms = packet["uptime_ms"]

    # Temporary safety isolation: ignore the faulty ESP32 controller until its
    # ADC wiring is repaired. Only the Mac keyboard client may command the car.
    if packet["source"] != "mac_keyboard":
        raise ValueError("packet is not from the Mac keyboard controller")

    if type(sequence) is not int or sequence < 0:
        raise ValueError("invalid sequence number")
    if type(x_value) is not int or not ADC_MIN <= x_value <= ADC_MAX:
        raise ValueError("x is outside the ADC range")
    if type(y_value) is not int or not ADC_MIN <= y_value <= ADC_MAX:
        raise ValueError("y is outside the ADC range")
    if type(uptime_ms) is not int or uptime_ms < 0:
        raise ValueError("invalid uptime value")
    return packet


def packet_to_command(packet: dict) -> ControlCommand:
    return ControlCommand(
        sequence=packet["sequence"],
        throttle=normalize_axis(packet["y"]),
        steering=normalize_axis(packet["x"]),
        raw_x=packet["x"],
        raw_y=packet["y"],
    )


class DryRunVehicle:
    """Accept commands without importing or energizing hardware."""

    def apply(self, command: ControlCommand) -> None:
        return

    def stop(self, *, center_steering: bool = True) -> None:
        return


class FusionHatVehicle:
    """Hardware adapter for steering P0 and drive motors M0/M1."""

    def __init__(self, max_power: float) -> None:
        from fusion_hat.motor import Motor
        from fusion_hat.servo import Servo

        self.max_power = clamp(max_power, 1.0, 35.0)
        self.steering = Servo(0)
        self.left_motor = Motor("M0", is_reversed=False)
        self.right_motor = Motor("M1", is_reversed=True)
        self.stop(center_steering=True)

    def apply(self, command: ControlCommand) -> None:
        self.steering.angle(command.steering * MAX_STEERING_ANGLE)
        motor_power = command.throttle * self.max_power
        self.left_motor.power(motor_power)
        self.right_motor.power(motor_power)

    def stop(self, *, center_steering: bool = True) -> None:
        self.left_motor.stop()
        self.right_motor.stop()
        if center_steering:
            self.steering.angle(0)


def draw_dashboard(
    command: ControlCommand | None,
    source: tuple[str, int] | None,
    packet_count: int,
    armed: bool,
    status: str,
) -> None:
    sys.stdout.write("\033[H\033[J")
    print("ESP32 PiCar-X Fusion HAT Controller")
    print("=" * 48)
    print(f"Mode:          {'ARMED' if armed else 'DRY RUN'}")
    print(f"Status:        {status}")
    print(f"Packets seen:  {packet_count}")
    if source is not None:
        print(f"ESP32 source:  {source[0]}:{source[1]}")
    if command is not None:
        print(f"Sequence:      {command.sequence}")
        print(f"Raw joystick:  X={command.raw_x:4d} Y={command.raw_y:4d}")
        print(f"Steering:      {command.steering:+.2f}")
        print(f"Throttle:      {command.throttle:+.2f}")
    print()
    print("Center the joystick or press Ctrl+C to stop.")
    sys.stdout.flush()


def main() -> int:
    args = parse_arguments()
    if not 1.0 <= args.max_power <= 35.0:
        print("--max-power must be between 1 and 35", file=sys.stderr)
        return 2

    vehicle = FusionHatVehicle(args.max_power) if args.arm else DryRunVehicle()
    running = True

    def request_stop(_signum: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)

    udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    udp_socket.bind((LISTEN_ADDRESS, args.port))
    udp_socket.settimeout(0.05)

    packet_count = 0
    last_packet_time: float | None = None
    last_sequence: int | None = None
    last_command: ControlCommand | None = None
    last_source: tuple[str, int] | None = None
    failsafe_active = True
    draw_dashboard(None, None, 0, args.arm, "WAITING - motors stopped")

    try:
        while running:
            now = time.monotonic()
            try:
                raw_data, source = udp_socket.recvfrom(2048)
            except socket.timeout:
                raw_data = None

            if raw_data is not None:
                try:
                    decoded = json.loads(raw_data.decode("utf-8"))
                    packet = validate_packet(decoded)
                    command = packet_to_command(packet)
                    if last_sequence is not None and command.sequence < last_sequence:
                        raise ValueError("stale sequence number")

                    last_sequence = command.sequence
                    last_packet_time = now
                    last_command = command
                    last_source = source
                    packet_count += 1
                    failsafe_active = False
                    vehicle.apply(command)
                    draw_dashboard(command, source, packet_count, args.arm, "RECEIVING")
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                    print(f"Ignored invalid packet from {source}: {error}")

            timed_out = (
                last_packet_time is None
                or now - last_packet_time > PACKET_TIMEOUT_SECONDS
            )
            if timed_out and not failsafe_active:
                vehicle.stop(center_steering=True)
                failsafe_active = True
                draw_dashboard(
                    last_command, last_source, packet_count, args.arm,
                    "FAILSAFE - UDP timeout; motors stopped"
                )
    finally:
        vehicle.stop(center_steering=True)
        udp_socket.close()
        print("\nReceiver stopped; motors stopped and steering centered.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
