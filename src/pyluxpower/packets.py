"""Wire-level packet encoding, decoding, and streaming frame parser."""

from dataclasses import dataclass
import struct

from pyluxpower.const import (
    FRAME_PREFIX,
    SERIAL_LENGTH,
    DeviceErrorFunction,
    DeviceFunction,
    TcpFunction,
)
from pyluxpower.crc import crc16_modbus_bytes
from pyluxpower.exceptions import LuxPowerCommandError, LuxPowerProtocolError


def validate_serial(serial: str) -> bytes:
    """Validate and ASCII-encode a 10-character inverter/datalogger serial."""
    try:
        encoded = serial.encode("ascii")
    except UnicodeEncodeError as err:
        raise LuxPowerProtocolError(f"Serial {serial!r} must be ASCII") from err
    if len(encoded) != SERIAL_LENGTH:
        raise LuxPowerProtocolError(
            f"Serial {serial!r} must be exactly {SERIAL_LENGTH} characters"
        )
    return encoded


def _decode_serial(raw: bytes) -> str:
    """Decode a 10-byte ASCII serial field."""
    try:
        return raw.decode("ascii")
    except UnicodeDecodeError as err:
        raise LuxPowerProtocolError(f"Invalid non-ASCII serial bytes: {raw!r}") from err


def _pairs_from_bytes(values: bytes, start_register: int) -> list[tuple[int, int]]:
    """Decode little-endian 16-bit register pairs starting at ``start_register``."""
    return [
        (start_register + idx, struct.unpack_from("<H", values, idx * 2)[0])
        for idx in range(len(values) // 2)
    ]


@dataclass(frozen=True)
class HeartbeatPacket:
    """Heartbeat frame exchanged with the datalogger."""

    datalog: str


@dataclass(frozen=True)
class TranslatedDataPacket:
    """TranslatedData frame carrying Modbus-like inverter read/write payloads."""

    datalog: str
    device_function: DeviceFunction
    inverter: str
    register: int
    values: bytes

    def pairs(self) -> list[tuple[int, int]]:
        """Return ``(register, value)`` pairs decoded as little-endian u16 values."""
        return _pairs_from_bytes(self.values, self.register)

    def first_u16(self) -> int:
        """Return the first register value as an unsigned 16-bit integer."""
        if len(self.values) < 2:
            raise LuxPowerProtocolError("Expected at least 2 value bytes")
        return int(struct.unpack_from("<H", self.values, 0)[0])


@dataclass(frozen=True)
class ReadParamPacket:
    """Datalogger parameter read packet."""

    datalog: str
    register: int
    values: bytes = b""

    def pairs(self) -> list[tuple[int, int]]:
        """Return ``(register, value)`` pairs decoded as little-endian u16 values."""
        return _pairs_from_bytes(self.values, self.register)

    def first_u16(self) -> int:
        """Return the first parameter value as an unsigned 16-bit integer."""
        if len(self.values) < 2:
            raise LuxPowerProtocolError("Expected at least 2 value bytes")
        return int(struct.unpack_from("<H", self.values, 0)[0])


@dataclass(frozen=True)
class WriteParamPacket:
    """Datalogger parameter write packet."""

    datalog: str
    register: int
    values: bytes

    def pairs(self) -> list[tuple[int, int]]:
        """Return ``(register, value)`` pairs decoded as little-endian u16 values."""
        return _pairs_from_bytes(self.values, self.register)

    def first_u16(self) -> int:
        """Return the first parameter value as an unsigned 16-bit integer."""
        if len(self.values) < 2:
            raise LuxPowerProtocolError("Expected at least 2 value bytes")
        return int(struct.unpack_from("<H", self.values, 0)[0])


type Packet = (
    HeartbeatPacket | TranslatedDataPacket | ReadParamPacket | WriteParamPacket
)


def build_frame(packet: Packet) -> bytes:
    """Serialize a packet into its raw LuxPower TCP wire frame."""
    datalog_bytes = validate_serial(packet.datalog)

    if isinstance(packet, HeartbeatPacket):
        protocol = 2
        tcp_function = TcpFunction.HEARTBEAT
        body = b"\x00"
    elif isinstance(packet, TranslatedDataPacket):
        inverter_bytes = validate_serial(packet.inverter)
        tcp_function = TcpFunction.TRANSLATED_DATA
        if packet.device_function == DeviceFunction.WRITE_MULTI:
            protocol = 2
            reg_count = len(packet.values) // 2
            inner = (
                bytes((0, int(packet.device_function)))
                + inverter_bytes
                + struct.pack("<HHB", packet.register, reg_count, len(packet.values))
                + packet.values
            )
        else:
            protocol = 1
            inner = (
                bytes((0, int(packet.device_function)))
                + inverter_bytes
                + struct.pack("<H", packet.register)
                + packet.values
            )
        body = struct.pack("<H", len(inner) + 2) + inner + crc16_modbus_bytes(inner)
    elif isinstance(packet, ReadParamPacket):
        protocol = 2
        tcp_function = TcpFunction.READ_PARAM
        body = struct.pack("<H", packet.register)
    else:
        protocol = 2
        tcp_function = TcpFunction.WRITE_PARAM
        body = struct.pack("<HH", packet.register, len(packet.values)) + packet.values

    frame_payload_len = 12 + len(body)
    header = (
        FRAME_PREFIX
        + struct.pack("<HHBB", protocol, frame_payload_len, 1, int(tcp_function))
        + datalog_bytes
    )
    return header + body


def parse_frame(data: bytes) -> Packet:
    """Parse a complete raw LuxPower TCP frame into a typed packet."""
    if len(data) < 18:
        raise LuxPowerProtocolError(f"Packet too short ({len(data)} bytes)")
    if data[:2] != FRAME_PREFIX:
        raise LuxPowerProtocolError(f"Invalid packet prefix: {data[:2]!r}")

    protocol, payload_len = struct.unpack_from("<HH", data, 2)
    frame_len = 6 + payload_len
    if len(data) < frame_len:
        raise LuxPowerProtocolError(
            f"Incomplete frame: got {len(data)} bytes, expected {frame_len}"
        )

    frame = data[:frame_len]
    try:
        tcp_function = TcpFunction(frame[7])
    except ValueError as err:
        raise LuxPowerProtocolError(f"Unknown TcpFunction: {frame[7]}") from err

    datalog = _decode_serial(frame[8:18])

    if tcp_function == TcpFunction.HEARTBEAT:
        return _parse_heartbeat(frame, datalog)
    if tcp_function == TcpFunction.TRANSLATED_DATA:
        return _parse_translated_data(frame, protocol, datalog)
    if tcp_function == TcpFunction.READ_PARAM:
        return _parse_read_param(frame, protocol, datalog)
    return _parse_write_param(frame, datalog)


def _parse_heartbeat(frame: bytes, datalog: str) -> HeartbeatPacket:
    if len(frame) < 19:
        raise LuxPowerProtocolError("Heartbeat packet too short")
    if frame[18] != 0:
        raise LuxPowerProtocolError(f"Heartbeat with non-zero length byte: {frame[18]}")
    return HeartbeatPacket(datalog=datalog)


def _parse_translated_data(
    frame: bytes, protocol: int, datalog: str
) -> TranslatedDataPacket:
    if len(frame) < 38:
        raise LuxPowerProtocolError("TranslatedData packet too short")

    payload = frame[20:-2]
    checksum = frame[-2:]
    expected_checksum = crc16_modbus_bytes(payload)
    if checksum != expected_checksum:
        raise LuxPowerProtocolError(
            f"CRC mismatch: got {checksum!r}, expected {expected_checksum!r}"
        )

    raw_func = payload[1]
    if raw_func in DeviceErrorFunction._value2member_map_:
        err_func = DeviceErrorFunction(raw_func)
        raise LuxPowerCommandError(
            f"Inverter returned error function {err_func.name} ({raw_func})"
        )

    try:
        device_function = DeviceFunction(raw_func)
    except ValueError as err:
        raise LuxPowerProtocolError(f"Unknown DeviceFunction: {raw_func}") from err

    inverter = _decode_serial(payload[2:12])
    register = struct.unpack_from("<H", payload, 12)[0]
    is_client_request = payload[0] == 0

    if (
        device_function == DeviceFunction.WRITE_MULTI
        and protocol != 1
        and is_client_request
    ):
        value_len = payload[16]
        values = payload[17:]
    elif (
        protocol != 1
        and not is_client_request
        and device_function in (DeviceFunction.READ_HOLD, DeviceFunction.READ_INPUT)
    ):
        value_len = payload[14]
        values = payload[15:]
    else:
        value_len = 2
        values = payload[14:]

    if len(values) != value_len:
        msg = (
            f"TranslatedData length mismatch: values={len(values)}, "
            f"expected={value_len}"
        )
        raise LuxPowerProtocolError(msg)

    return TranslatedDataPacket(
        datalog=datalog,
        device_function=device_function,
        inverter=inverter,
        register=register,
        values=values,
    )


def _parse_read_param(frame: bytes, protocol: int, datalog: str) -> ReadParamPacket:
    if len(frame) == 20:
        register = struct.unpack_from("<H", frame, 18)[0]
        return ReadParamPacket(datalog=datalog, register=register)

    min_len = 24 if protocol == 2 else 22
    if len(frame) < min_len:
        raise LuxPowerProtocolError("ReadParam packet too short")

    register = struct.unpack_from("<H", frame, 18)[0]
    if protocol == 2:
        value_len = struct.unpack_from("<H", frame, 20)[0]
        values = frame[22:]
    else:
        value_len = 2
        values = frame[20:]

    if len(values) != value_len:
        raise LuxPowerProtocolError(
            f"ReadParam length mismatch: values={len(values)}, expected={value_len}"
        )

    return ReadParamPacket(datalog=datalog, register=register, values=values)


def _parse_write_param(frame: bytes, datalog: str) -> WriteParamPacket:
    if len(frame) >= 24:
        register, value_len = struct.unpack_from("<HH", frame, 18)
        values = frame[22:]
        if len(values) != value_len:
            msg = (
                f"WriteParam length mismatch: values={len(values)}, "
                f"expected={value_len}"
            )
            raise LuxPowerProtocolError(msg)
        return WriteParamPacket(datalog=datalog, register=register, values=values)

    if len(frame) < 21:
        raise LuxPowerProtocolError("WriteParam packet too short")

    register = frame[18]
    values = frame[19:]
    if len(values) != 2:
        raise LuxPowerProtocolError(
            f"WriteParam length mismatch: values={len(values)}, expected=2"
        )

    return WriteParamPacket(datalog=datalog, register=register, values=values)


class PacketDecoder:
    """Incremental TCP stream decoder producing complete LuxPower packets."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def clear(self) -> None:
        """Discard any buffered incomplete bytes."""
        self._buffer.clear()

    def feed(self, chunk: bytes) -> list[Packet]:
        """Append ``chunk`` and return all complete decoded packets."""
        if chunk:
            self._buffer.extend(chunk)

        packets: list[Packet] = []
        while len(self._buffer) >= 6:
            if bytes(self._buffer[:2]) != FRAME_PREFIX:
                bad_prefix = bytes(self._buffer[:2])
                self._buffer.clear()
                raise LuxPowerProtocolError(f"Invalid frame header: {bad_prefix!r}")

            payload_len = struct.unpack_from("<H", self._buffer, 4)[0]
            frame_len = 6 + payload_len
            if len(self._buffer) < frame_len:
                break

            raw_frame = bytes(self._buffer[:frame_len])
            del self._buffer[:frame_len]
            packets.append(parse_frame(raw_frame))

        return packets
