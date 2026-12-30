"""Wire-level packet encoding, decoding, and streaming frame parser."""

from dataclasses import dataclass
import struct

from pyluxpower.const import (
    CRC_LEN,
    FRAME_HEADER_BODY_LEN,
    FRAME_HEADER_LEN,
    FRAME_PREFIX,
    FRAME_PREFIX_LEN,
    FRAME_RESERVED_BYTE,
    HEARTBEAT_BODY,
    HEARTBEAT_FRAME_LEN,
    PACKET_SOURCE_CLIENT,
    PACKET_SOURCE_INVERTER,
    PROTOCOL_V1,
    PROTOCOL_V2,
    READ_PARAM_REQ_LEN,
    READ_PARAM_V1_MIN_LEN,
    READ_PARAM_V2_MIN_LEN,
    REGISTER_BYTE_LEN,
    SERIAL_LENGTH,
    TRANSLATED_DATA_HEADER_OFFSET,
    TRANSLATED_DATA_MIN_LEN,
    WRITE_PARAM_REPLY_MIN_LEN,
    WRITE_PARAM_REQ_MIN_LEN,
    DeviceErrorFunction,
    DeviceFunction,
    TcpFunction,
)
from pyluxpower.crc import crc16_modbus_bytes
from pyluxpower.exceptions import LuxPowerProtocolError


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
        (
            start_register + idx,
            struct.unpack_from("<H", values, idx * REGISTER_BYTE_LEN)[0],
        )
        for idx in range(len(values) // REGISTER_BYTE_LEN)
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
        if len(self.values) < REGISTER_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"Expected at least {REGISTER_BYTE_LEN} value bytes"
            )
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
        if len(self.values) < REGISTER_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"Expected at least {REGISTER_BYTE_LEN} value bytes"
            )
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
        if len(self.values) < REGISTER_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"Expected at least {REGISTER_BYTE_LEN} value bytes"
            )
        return int(struct.unpack_from("<H", self.values, 0)[0])


@dataclass(frozen=True)
class TranslatedDataErrorPacket:
    """TranslatedData error frame returned by the inverter for a failed command."""

    datalog: str
    error_function: DeviceErrorFunction
    inverter: str
    register: int
    error_code: int


type Packet = (
    HeartbeatPacket
    | TranslatedDataPacket
    | TranslatedDataErrorPacket
    | ReadParamPacket
    | WriteParamPacket
)


def build_frame(packet: Packet) -> bytes:
    """Serialize a packet into its raw LuxPower TCP wire frame."""
    datalog_bytes = validate_serial(packet.datalog)

    if isinstance(packet, HeartbeatPacket):
        protocol = PROTOCOL_V2
        tcp_function = TcpFunction.HEARTBEAT
        body = HEARTBEAT_BODY
    elif isinstance(packet, TranslatedDataPacket):
        inverter_bytes = validate_serial(packet.inverter)
        tcp_function = TcpFunction.TRANSLATED_DATA
        if packet.device_function == DeviceFunction.WRITE_MULTI:
            protocol = PROTOCOL_V2
            reg_count = len(packet.values) // REGISTER_BYTE_LEN
            inner = (
                bytes((PACKET_SOURCE_CLIENT, int(packet.device_function)))
                + inverter_bytes
                + struct.pack("<HHB", packet.register, reg_count, len(packet.values))
                + packet.values
            )
        else:
            protocol = PROTOCOL_V1
            inner = (
                bytes((PACKET_SOURCE_CLIENT, int(packet.device_function)))
                + inverter_bytes
                + struct.pack("<H", packet.register)
                + packet.values
            )
        body = (
            struct.pack("<H", len(inner) + CRC_LEN) + inner + crc16_modbus_bytes(inner)
        )
    elif isinstance(packet, TranslatedDataErrorPacket):
        inverter_bytes = validate_serial(packet.inverter)
        protocol = PROTOCOL_V2
        tcp_function = TcpFunction.TRANSLATED_DATA
        inner = (
            bytes((PACKET_SOURCE_INVERTER, int(packet.error_function)))
            + inverter_bytes
            + struct.pack("<HH", packet.register, packet.error_code)
        )
        body = (
            struct.pack("<H", len(inner) + CRC_LEN) + inner + crc16_modbus_bytes(inner)
        )
    elif isinstance(packet, ReadParamPacket):
        protocol = PROTOCOL_V2
        tcp_function = TcpFunction.READ_PARAM
        body = struct.pack("<H", packet.register)
    else:
        protocol = PROTOCOL_V2
        tcp_function = TcpFunction.WRITE_PARAM
        body = struct.pack("<HH", packet.register, len(packet.values)) + packet.values

    frame_payload_len = FRAME_HEADER_BODY_LEN + len(body)
    header = (
        FRAME_PREFIX
        + struct.pack(
            "<HHBB",
            protocol,
            frame_payload_len,
            FRAME_RESERVED_BYTE,
            int(tcp_function),
        )
        + datalog_bytes
    )
    return header + body


def parse_frame(data: bytes) -> Packet:
    """Parse a complete raw LuxPower TCP frame into a typed packet."""
    if len(data) < FRAME_HEADER_LEN:
        raise LuxPowerProtocolError(f"Packet too short ({len(data)} bytes)")
    if data[: len(FRAME_PREFIX)] != FRAME_PREFIX:
        raise LuxPowerProtocolError(f"Invalid packet prefix: {data[:2]!r}")

    protocol, payload_len = struct.unpack_from("<HH", data, len(FRAME_PREFIX))
    frame_len = FRAME_PREFIX_LEN + payload_len
    if len(data) < frame_len:
        raise LuxPowerProtocolError(
            f"Incomplete frame: got {len(data)} bytes, expected {frame_len}"
        )

    frame = data[:frame_len]
    try:
        tcp_function = TcpFunction(frame[7])
    except ValueError as err:
        raise LuxPowerProtocolError(f"Unknown TcpFunction: {frame[7]}") from err

    datalog = _decode_serial(frame[8:FRAME_HEADER_LEN])

    if tcp_function == TcpFunction.HEARTBEAT:
        return _parse_heartbeat(frame, datalog)
    if tcp_function == TcpFunction.TRANSLATED_DATA:
        return _parse_translated_data(frame, protocol, datalog)
    if tcp_function == TcpFunction.READ_PARAM:
        return _parse_read_param(frame, protocol, datalog)
    return _parse_write_param(frame, datalog)


def _parse_heartbeat(frame: bytes, datalog: str) -> HeartbeatPacket:
    if len(frame) < HEARTBEAT_FRAME_LEN:
        raise LuxPowerProtocolError("Heartbeat packet too short")
    if frame[FRAME_HEADER_LEN] != 0:
        raise LuxPowerProtocolError(
            f"Heartbeat with non-zero length byte: {frame[FRAME_HEADER_LEN]}"
        )
    return HeartbeatPacket(datalog=datalog)


def _parse_translated_data(
    frame: bytes, protocol: int, datalog: str
) -> TranslatedDataPacket | TranslatedDataErrorPacket:
    if len(frame) < TRANSLATED_DATA_MIN_LEN:
        raise LuxPowerProtocolError("TranslatedData packet too short")

    payload = frame[TRANSLATED_DATA_HEADER_OFFSET:-CRC_LEN]
    checksum = frame[-CRC_LEN:]
    expected_checksum = crc16_modbus_bytes(payload)
    if checksum != expected_checksum:
        raise LuxPowerProtocolError(
            f"CRC mismatch: got {checksum!r}, expected {expected_checksum!r}"
        )

    raw_func = payload[1]
    if raw_func in DeviceErrorFunction._value2member_map_:
        err_func = DeviceErrorFunction(raw_func)
        inverter = _decode_serial(payload[2 : 2 + SERIAL_LENGTH])
        register = struct.unpack_from("<H", payload, 12)[0]
        error_code = int(struct.unpack_from("<H", payload, 14)[0])
        return TranslatedDataErrorPacket(
            datalog=datalog,
            error_function=err_func,
            inverter=inverter,
            register=register,
            error_code=error_code,
        )

    try:
        device_function = DeviceFunction(raw_func)
    except ValueError as err:
        raise LuxPowerProtocolError(f"Unknown DeviceFunction: {raw_func}") from err

    inverter = _decode_serial(payload[2 : 2 + SERIAL_LENGTH])
    register = struct.unpack_from("<H", payload, 12)[0]
    is_client_request = payload[0] == PACKET_SOURCE_CLIENT

    if (
        device_function == DeviceFunction.WRITE_MULTI
        and protocol != PROTOCOL_V1
        and is_client_request
    ):
        value_len = payload[16]
        values = payload[17:]
    elif (
        protocol != PROTOCOL_V1
        and not is_client_request
        and device_function in (DeviceFunction.READ_HOLD, DeviceFunction.READ_INPUT)
    ):
        value_len = payload[14]
        values = payload[15:]
    else:
        value_len = REGISTER_BYTE_LEN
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
    if len(frame) == READ_PARAM_REQ_LEN:
        register = struct.unpack_from("<H", frame, FRAME_HEADER_LEN)[0]
        return ReadParamPacket(datalog=datalog, register=register)

    min_len = (
        READ_PARAM_V2_MIN_LEN if protocol == PROTOCOL_V2 else READ_PARAM_V1_MIN_LEN
    )
    if len(frame) < min_len:
        raise LuxPowerProtocolError("ReadParam packet too short")

    register = struct.unpack_from("<H", frame, FRAME_HEADER_LEN)[0]
    if protocol == PROTOCOL_V2:
        value_len = struct.unpack_from("<H", frame, READ_PARAM_REQ_LEN)[0]
        values = frame[READ_PARAM_V1_MIN_LEN:]
    else:
        value_len = REGISTER_BYTE_LEN
        values = frame[READ_PARAM_REQ_LEN:]

    if len(values) != value_len:
        raise LuxPowerProtocolError(
            f"ReadParam length mismatch: values={len(values)}, expected={value_len}"
        )

    return ReadParamPacket(datalog=datalog, register=register, values=values)


def _parse_write_param(frame: bytes, datalog: str) -> WriteParamPacket:
    if len(frame) >= WRITE_PARAM_REQ_MIN_LEN:
        register, value_len = struct.unpack_from("<HH", frame, FRAME_HEADER_LEN)
        values = frame[READ_PARAM_V1_MIN_LEN:]
        if len(values) != value_len:
            msg = (
                f"WriteParam length mismatch: values={len(values)}, "
                f"expected={value_len}"
            )
            raise LuxPowerProtocolError(msg)
        return WriteParamPacket(datalog=datalog, register=register, values=values)

    if len(frame) < WRITE_PARAM_REPLY_MIN_LEN:
        raise LuxPowerProtocolError("WriteParam packet too short")

    register = frame[FRAME_HEADER_LEN]
    values = frame[HEARTBEAT_FRAME_LEN:]
    if len(values) != REGISTER_BYTE_LEN:
        raise LuxPowerProtocolError(
            f"WriteParam length mismatch: values={len(values)}, "
            f"expected={REGISTER_BYTE_LEN}"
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
        while len(self._buffer) >= FRAME_PREFIX_LEN:
            if bytes(self._buffer[: len(FRAME_PREFIX)]) != FRAME_PREFIX:
                bad_prefix = bytes(self._buffer[: len(FRAME_PREFIX)])
                self._buffer.clear()
                raise LuxPowerProtocolError(f"Invalid frame header: {bad_prefix!r}")

            payload_len = struct.unpack_from("<H", self._buffer, 4)[0]
            frame_len = FRAME_PREFIX_LEN + payload_len
            if len(self._buffer) < frame_len:
                break

            raw_frame = bytes(self._buffer[:frame_len])
            del self._buffer[:frame_len]
            packets.append(parse_frame(raw_frame))

        return packets
