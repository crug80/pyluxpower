"""CRC-16/MODBUS calculation helpers."""

import struct


def crc16_modbus(data: bytes) -> int:
    """Compute standard CRC-16/MODBUS checksum over ``data``."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def crc16_modbus_bytes(data: bytes) -> bytes:
    """Compute CRC-16/MODBUS checksum encoded as 2 little-endian bytes."""
    return struct.pack("<H", crc16_modbus(data))
