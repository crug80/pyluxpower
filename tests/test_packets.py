"""Tests for packet building, parsing, and streaming PacketDecoder."""

import pytest

from pyluxpower.const import DeviceErrorFunction, DeviceFunction
from pyluxpower.exceptions import LuxPowerProtocolError
from pyluxpower.packets import (
    HeartbeatPacket,
    PacketDecoder,
    ReadParamPacket,
    TranslatedDataErrorPacket,
    TranslatedDataPacket,
    WriteParamPacket,
    build_frame,
    parse_frame,
    validate_serial,
)

DATALOG = "2222222222"
SERIAL = "5555555555"


def test_validate_serial() -> None:
    assert validate_serial(DATALOG) == b"2222222222"

    with pytest.raises(LuxPowerProtocolError, match="ASCII"):
        validate_serial("123456789é")

    with pytest.raises(LuxPowerProtocolError, match="10 characters"):
        validate_serial("12345")


def test_parse_and_build_heartbeat() -> None:
    raw = bytes(
        [161, 26, 2, 0, 13, 0, 1, 193, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 0]
    )
    pkt = HeartbeatPacket(datalog=DATALOG)
    assert parse_frame(raw) == pkt
    assert build_frame(pkt) == raw


def test_build_and_parse_read_hold() -> None:
    req = TranslatedDataPacket(
        datalog=DATALOG,
        device_function=DeviceFunction.READ_HOLD,
        inverter=SERIAL,
        register=12,
        values=bytes([3, 0]),
    )
    expected_req = bytes(
        [
            161,
            26,
            1,
            0,
            32,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            18,
            0,
            0,
            3,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            12,
            0,
            3,
            0,
            112,
            38,
        ]
    )
    assert build_frame(req) == expected_req
    assert parse_frame(expected_req) == req

    reply_raw = bytes(
        [
            161,
            26,
            2,
            0,
            37,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            23,
            0,
            1,
            3,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            12,
            0,
            6,
            22,
            6,
            20,
            5,
            16,
            57,
            93,
            135,
        ]
    )
    parsed = parse_frame(reply_raw)
    assert parsed == TranslatedDataPacket(
        datalog=DATALOG,
        device_function=DeviceFunction.READ_HOLD,
        inverter=SERIAL,
        register=12,
        values=bytes([22, 6, 20, 5, 16, 57]),
    )
    assert isinstance(parsed, TranslatedDataPacket)
    assert parsed.pairs() == [(12, 1558), (13, 1300), (14, 14608)]
    assert parsed.first_u16() == 1558


def test_build_and_parse_read_inputs() -> None:
    req = TranslatedDataPacket(
        datalog=DATALOG,
        device_function=DeviceFunction.READ_INPUT,
        inverter=SERIAL,
        register=0,
        values=bytes([40, 0]),
    )
    expected_req = bytes(
        [
            161,
            26,
            1,
            0,
            32,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            18,
            0,
            0,
            4,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            0,
            0,
            40,
            0,
            42,
            132,
        ]
    )
    assert build_frame(req) == expected_req
    assert parse_frame(expected_req) == req

    reply_raw = bytes(
        [
            161,
            26,
            2,
            0,
            111,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            97,
            0,
            1,
            4,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            0,
            0,
            80,
            32,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            250,
            1,
            77,
            0,
            0,
            53,
            0,
            0,
            0,
            0,
            0,
            0,
            128,
            13,
            0,
            0,
            114,
            9,
            0,
            16,
            132,
            0,
            142,
            19,
            0,
            0,
            198,
            13,
            202,
            5,
            232,
            3,
            114,
            9,
            0,
            10,
            80,
            112,
            142,
            19,
            0,
            0,
            0,
            0,
            0,
            0,
            36,
            15,
            0,
            0,
            0,
            0,
            0,
            0,
            91,
            0,
            83,
            0,
            87,
            0,
            114,
            0,
            0,
            0,
            1,
            0,
            102,
            0,
            174,
            14,
            183,
            12,
            71,
            187,
        ]
    )
    parsed = parse_frame(reply_raw)
    assert isinstance(parsed, TranslatedDataPacket)
    assert parsed.register == 0
    assert len(parsed.values) == 80


def test_parse_read_inputs_all_protocol5_reply() -> None:
    raw = bytes(
        [
            161,
            26,
            5,
            0,
            29,
            1,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            15,
            1,
            1,
            4,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            0,
            0,
            254,
            16,
            0,
            0,
            0,
            0,
            0,
            121,
            15,
            247,
            1,
            100,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            74,
            9,
            0,
            0,
            0,
            0,
            141,
            19,
            0,
            0,
            0,
            0,
            120,
            0,
            0,
            0,
            73,
            9,
            212,
            1,
            193,
            124,
            140,
            19,
            0,
            0,
            0,
            0,
            0,
            0,
            8,
            2,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            9,
            0,
            8,
            0,
            1,
            0,
            0,
            0,
            0,
            0,
            55,
            0,
            118,
            15,
            232,
            13,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            232,
            1,
            0,
            0,
            177,
            1,
            0,
            0,
            61,
            0,
            0,
            0,
            41,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            217,
            10,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            24,
            0,
            25,
            0,
            39,
            0,
            24,
            0,
            0,
            0,
            75,
            52,
            30,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            34,
            0,
            0,
            0,
            136,
            19,
            23,
            2,
            0,
            0,
            0,
            0,
            1,
            8,
            0,
            16,
            16,
            220,
            255,
            42,
            48,
            18,
            255,
            171,
            14,
            131,
            240,
            96,
            157,
            16,
            2,
            0,
            1,
            0,
            50,
            0,
            76,
            255,
            0,
            0,
            245,
            1,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            3,
            16,
            246,
            1,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            4,
            1,
            0,
            0,
            50,
            48,
            52,
            51,
            48,
            50,
            50,
            52,
            48,
            49,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            189,
            20,
        ]
    )
    parsed = parse_frame(raw)
    assert isinstance(parsed, TranslatedDataPacket)
    assert parsed.datalog == DATALOG
    assert parsed.device_function == DeviceFunction.READ_INPUT
    assert parsed.inverter == SERIAL
    assert parsed.register == 0
    assert len(parsed.values) == 254


def test_build_and_parse_write_single() -> None:
    req = TranslatedDataPacket(
        datalog=DATALOG,
        device_function=DeviceFunction.WRITE_SINGLE,
        inverter=SERIAL,
        register=66,
        values=bytes([100, 0]),
    )
    expected_req = bytes(
        [
            161,
            26,
            1,
            0,
            32,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            18,
            0,
            0,
            6,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            66,
            0,
            100,
            0,
            136,
            61,
        ]
    )
    assert build_frame(req) == expected_req
    assert parse_frame(expected_req) == req

    reply_raw = bytes(
        [
            161,
            26,
            2,
            0,
            32,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            18,
            0,
            1,
            6,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            66,
            0,
            100,
            0,
            73,
            173,
        ]
    )
    assert parse_frame(reply_raw) == req


def test_build_and_parse_write_multi() -> None:
    req = TranslatedDataPacket(
        datalog=DATALOG,
        device_function=DeviceFunction.WRITE_MULTI,
        inverter=SERIAL,
        register=12,
        values=bytes([22, 6, 19, 20, 23, 33]),
    )
    expected_req = bytes(
        [
            161,
            26,
            2,
            0,
            39,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            25,
            0,
            0,
            16,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            12,
            0,
            3,
            0,
            6,
            22,
            6,
            19,
            20,
            23,
            33,
            115,
            71,
        ]
    )
    assert build_frame(req) == expected_req
    assert parse_frame(expected_req) == req

    reply_raw = bytes(
        [
            161,
            26,
            2,
            0,
            32,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            18,
            0,
            1,
            16,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            12,
            0,
            3,
            0,
            226,
            187,
        ]
    )
    assert parse_frame(reply_raw) == TranslatedDataPacket(
        datalog=DATALOG,
        device_function=DeviceFunction.WRITE_MULTI,
        inverter=SERIAL,
        register=12,
        values=bytes([3, 0]),
    )


def test_build_and_parse_read_param() -> None:
    req = ReadParamPacket(datalog=DATALOG, register=7)
    req_raw = bytes(
        [161, 26, 2, 0, 14, 0, 1, 195, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 7, 0]
    )
    assert build_frame(req) == req_raw
    assert parse_frame(req_raw) == req

    reply_raw = bytes(
        [
            161,
            26,
            2,
            0,
            18,
            0,
            1,
            195,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            0,
            0,
            2,
            0,
            44,
            1,
        ]
    )
    parsed = parse_frame(reply_raw)
    assert parsed == ReadParamPacket(datalog=DATALOG, register=0, values=bytes([44, 1]))
    assert isinstance(parsed, ReadParamPacket)
    assert parsed.pairs() == [(0, 300)]
    assert parsed.first_u16() == 300

    # Protocol 1 ReadParam reply (no 2-byte length field)
    p1_reply = bytes(
        [
            161,
            26,
            1,
            0,
            16,
            0,
            1,
            195,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            0,
            0,
            44,
            1,
        ]
    )
    assert parse_frame(p1_reply) == ReadParamPacket(
        datalog=DATALOG, register=0, values=bytes([44, 1])
    )


def test_build_and_parse_write_param() -> None:
    req = WriteParamPacket(datalog=DATALOG, register=7, values=bytes([0, 3]))
    req_raw = bytes(
        [
            161,
            26,
            2,
            0,
            18,
            0,
            1,
            196,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            7,
            0,
            2,
            0,
            0,
            3,
        ]
    )
    assert build_frame(req) == req_raw
    assert parse_frame(req_raw) == req

    reply_raw = bytes(
        [161, 26, 2, 0, 15, 0, 1, 196, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 7, 0, 3]
    )
    parsed = parse_frame(reply_raw)
    assert parsed == WriteParamPacket(datalog=DATALOG, register=7, values=bytes([0, 3]))
    assert isinstance(parsed, WriteParamPacket)
    assert parsed.pairs() == [(7, 768)]
    assert parsed.first_u16() == 768


def test_packet_first_u16_short_values() -> None:
    for pkt in (
        TranslatedDataPacket(DATALOG, DeviceFunction.READ_HOLD, SERIAL, 0, b"\x01"),
        ReadParamPacket(DATALOG, 0, b""),
        WriteParamPacket(DATALOG, 0, b"\x00"),
    ):
        with pytest.raises(LuxPowerProtocolError, match="at least 2 value bytes"):
            pkt.first_u16()


def test_parse_frame_error_cases() -> None:
    with pytest.raises(LuxPowerProtocolError, match="Packet too short"):
        parse_frame(b"\xa1\x1a\x00" * 3)

    with pytest.raises(LuxPowerProtocolError, match="Invalid packet prefix"):
        parse_frame(b"\x00\x00" + b"\x00" * 16)

    with pytest.raises(LuxPowerProtocolError, match="Incomplete frame"):
        parse_frame(bytes([161, 26, 2, 0, 50, 0]) + b"\x00" * 12)

    with pytest.raises(LuxPowerProtocolError, match="Unknown TcpFunction"):
        parse_frame(bytes([161, 26, 2, 0, 13, 0, 1, 250]) + b"2" * 10 + b"\x00")

    with pytest.raises(LuxPowerProtocolError, match="non-ASCII serial"):
        parse_frame(bytes([161, 26, 2, 0, 13, 0, 1, 193]) + b"\xff" * 10 + b"\x00")

    # Heartbeat errors
    with pytest.raises(LuxPowerProtocolError, match="Heartbeat packet too short"):
        parse_frame(bytes([161, 26, 2, 0, 12, 0, 1, 193]) + b"2" * 10)

    with pytest.raises(LuxPowerProtocolError, match="non-zero"):
        parse_frame(bytes([161, 26, 2, 0, 13, 0, 1, 193]) + b"2" * 10 + b"\x01")

    # TranslatedData errors
    with pytest.raises(LuxPowerProtocolError, match="TranslatedData packet too short"):
        parse_frame(bytes([161, 26, 2, 0, 14, 0, 1, 194]) + b"2" * 10 + b"\x00\x00")

    # Bad CRC on TranslatedData
    bad_crc = bytearray(
        [
            161,
            26,
            2,
            0,
            32,
            0,
            1,
            194,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            50,
            18,
            0,
            1,
            6,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            53,
            66,
            0,
            100,
            0,
            0,
            0,
        ]
    )
    with pytest.raises(LuxPowerProtocolError, match="CRC mismatch"):
        parse_frame(bytes(bad_crc))

    # Device error function (134 = WRITE_SINGLE_ERROR)
    from pyluxpower.crc import crc16_modbus_bytes

    err_inner = bytes([1, 134]) + b"5" * 10 + bytes([66, 0, 3, 0])
    err_frame = (
        bytes([161, 26, 2, 0, 32, 0, 1, 194])
        + b"2" * 10
        + bytes([18, 0])
        + err_inner
        + crc16_modbus_bytes(err_inner)
    )
    parsed_err = parse_frame(err_frame)
    assert parsed_err == TranslatedDataErrorPacket(
        datalog="2" * 10,
        error_function=DeviceErrorFunction.WRITE_SINGLE_ERROR,
        inverter="5" * 10,
        register=66,
        error_code=3,
    )
    assert build_frame(parsed_err) == err_frame

    # Unknown DeviceFunction (99)
    unk_inner = bytes([1, 99]) + b"5" * 10 + bytes([66, 0, 3, 0])
    unk_frame = (
        bytes([161, 26, 2, 0, 32, 0, 1, 194])
        + b"2" * 10
        + bytes([18, 0])
        + unk_inner
        + crc16_modbus_bytes(unk_inner)
    )
    with pytest.raises(LuxPowerProtocolError, match="Unknown DeviceFunction"):
        parse_frame(unk_frame)

    # TranslatedData length mismatch (value_len byte = 10, actual = 2)
    len_inner = bytes([1, 3]) + b"5" * 10 + bytes([12, 0, 10, 1, 2])
    len_frame = (
        bytes([161, 26, 2, 0, 33, 0, 1, 194])
        + b"2" * 10
        + bytes([19, 0])
        + len_inner
        + crc16_modbus_bytes(len_inner)
    )
    with pytest.raises(LuxPowerProtocolError, match="TranslatedData length mismatch"):
        parse_frame(len_frame)

    # ReadParam errors
    with pytest.raises(LuxPowerProtocolError, match="ReadParam packet too short"):
        parse_frame(
            bytes([161, 26, 2, 0, 16, 0, 1, 195]) + b"2" * 10 + b"\x00\x00\x02\x00"
        )

    with pytest.raises(LuxPowerProtocolError, match="ReadParam length mismatch"):
        parse_frame(
            bytes([161, 26, 2, 0, 18, 0, 1, 195])
            + b"2" * 10
            + bytes([0, 0, 5, 0, 44, 1])
        )

    # WriteParam errors
    with pytest.raises(LuxPowerProtocolError, match="WriteParam packet too short"):
        parse_frame(bytes([161, 26, 2, 0, 14, 0, 1, 196]) + b"2" * 10 + b"\x07\x00")

    with pytest.raises(LuxPowerProtocolError, match="WriteParam length mismatch"):
        parse_frame(
            bytes([161, 26, 2, 0, 16, 0, 1, 196]) + b"2" * 10 + bytes([7, 0, 3, 4])
        )

    with pytest.raises(LuxPowerProtocolError, match="WriteParam length mismatch"):
        parse_frame(
            bytes([161, 26, 2, 0, 18, 0, 1, 196])
            + b"2" * 10
            + bytes([7, 0, 9, 0, 0, 3])
        )


def test_packet_decoder_streaming_and_errors() -> None:
    decoder = PacketDecoder()
    assert decoder.feed(b"") == []

    hb = build_frame(HeartbeatPacket(datalog=DATALOG))
    wh = build_frame(
        TranslatedDataPacket(
            datalog=DATALOG,
            device_function=DeviceFunction.WRITE_SINGLE,
            inverter=SERIAL,
            register=66,
            values=bytes([100, 0]),
        )
    )

    # Split across partial chunks and combined two frames
    assert decoder.feed(hb[:4]) == []
    assert decoder.feed(hb[4:10]) == []
    assert decoder.feed(hb[10:] + wh) == [
        HeartbeatPacket(datalog=DATALOG),
        TranslatedDataPacket(
            datalog=DATALOG,
            device_function=DeviceFunction.WRITE_SINGLE,
            inverter=SERIAL,
            register=66,
            values=bytes([100, 0]),
        ),
    ]

    # Invalid prefix clears buffer and raises
    decoder.feed(b"\x00\x01\x02\x03\x04")
    with pytest.raises(LuxPowerProtocolError, match="Invalid frame header"):
        decoder.feed(b"\x05")
    assert decoder.feed(hb) == [HeartbeatPacket(datalog=DATALOG)]
