"""Tests for CRC-16/MODBUS calculation."""

from pyluxpower.crc import crc16_modbus, crc16_modbus_bytes


def test_crc16_modbus_standard_vector() -> None:
    """Standard Modbus CRC-16 check value for ASCII '123456789' is 0x4B37."""
    assert crc16_modbus(b"123456789") == 0x4B37
    assert crc16_modbus_bytes(b"123456789") == b"\x37\x4b"


def test_crc16_modbus_matches_lxp_bridge_frame() -> None:
    """CRC matches known ReadHold request payload from lxp-bridge tests."""
    # Inner payload of ReadHold register 12 count 3 for serial 5555555555
    inner = bytes([0, 3]) + b"5555555555" + bytes([12, 0, 3, 0])
    assert crc16_modbus_bytes(inner) == bytes([112, 38])
