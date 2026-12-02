#!/usr/bin/env python3
"""Hardware-free checks for joystick mapping and packet validation."""

import unittest

import udp_receiver


class ControllerMappingTests(unittest.TestCase):
    def test_center_is_zero(self) -> None:
        self.assertEqual(udp_receiver.normalize_axis(2048), 0.0)
        self.assertEqual(udp_receiver.normalize_axis(2200), 0.0)

    def test_axis_reaches_both_ends(self) -> None:
        self.assertAlmostEqual(udp_receiver.normalize_axis(0), -1.0)
        self.assertAlmostEqual(udp_receiver.normalize_axis(4095), 1.0)

    def test_valid_packet_becomes_command(self) -> None:
        packet = {
            "source": "mac_keyboard",
            "sequence": 7,
            "x": 2048,
            "y": 4095,
            "direction": "UP",
            "uptime_ms": 1000,
        }
        command = udp_receiver.packet_to_command(
            udp_receiver.validate_packet(packet)
        )
        self.assertEqual(command.steering, 0.0)
        self.assertAlmostEqual(command.throttle, 1.0)

    def test_out_of_range_packet_is_rejected(self) -> None:
        packet = {
            "source": "mac_keyboard",
            "sequence": 0,
            "x": 9000,
            "y": 2048,
            "uptime_ms": 0,
        }
        with self.assertRaises(ValueError):
            udp_receiver.validate_packet(packet)


if __name__ == "__main__":
    unittest.main()
