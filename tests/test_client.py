"""End-to-end async tests for LuxPowerClient using a local fake TCP inverter."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
import struct

import pytest

from pyluxpower import (
    FRAME_PREFIX,
    DeviceFunction,
    GenericLXPModel,
    HeartbeatPacket,
    HoldRegister,
    InputData,
    LuxPowerClient,
    LuxPowerCommandError,
    LuxPowerConnectionError,
    LuxPowerProtocolError,
    LuxPowerTimeoutError,
    LXP6KHybridModel,
    PacketDecoder,
    ReadParamPacket,
    TcpFunction,
    TimeSlot,
    TimeSlotType,
    TranslatedDataPacket,
    WriteParamPacket,
    build_frame,
    crc16_modbus_bytes,
)

DATALOG = "2222222222"
SERIAL = "5555555555"


def make_inverter_td_reply(
    device_function: DeviceFunction,
    register: int,
    values: bytes,
    *,
    datalog: str = DATALOG,
    serial: str = SERIAL,
) -> bytes:
    """Build an authentic inverter->client TranslatedData reply frame (protocol 2)."""
    if device_function in (DeviceFunction.READ_HOLD, DeviceFunction.READ_INPUT):
        inner = (
            bytes((1, int(device_function)))
            + serial.encode("ascii")
            + struct.pack("<HB", register, len(values))
            + values
        )
    else:
        inner = (
            bytes((1, int(device_function)))
            + serial.encode("ascii")
            + struct.pack("<H", register)
            + values
        )
    body = struct.pack("<H", len(inner) + 2) + inner + crc16_modbus_bytes(inner)
    return (
        FRAME_PREFIX
        + struct.pack("<HHBB", 2, 12 + len(body), 1, int(TcpFunction.TRANSLATED_DATA))
        + datalog.encode("ascii")
        + body
    )


def make_inverter_error_reply(
    error_code: int, register: int, *, datalog: str = DATALOG, serial: str = SERIAL
) -> bytes:
    inner = (
        bytes((1, error_code))
        + serial.encode("ascii")
        + struct.pack("<H", register)
        + b"\x03\x00"
    )
    body = struct.pack("<H", len(inner) + 2) + inner + crc16_modbus_bytes(inner)
    return (
        FRAME_PREFIX
        + struct.pack("<HHBB", 2, 12 + len(body), 1, int(TcpFunction.TRANSLATED_DATA))
        + datalog.encode("ascii")
        + body
    )


def make_read_param_reply(register: int, values: bytes) -> bytes:
    body = struct.pack("<HH", register, len(values)) + values
    return (
        FRAME_PREFIX
        + struct.pack("<HHBB", 2, 12 + len(body), 1, int(TcpFunction.READ_PARAM))
        + DATALOG.encode("ascii")
        + body
    )


def make_write_param_reply(register: int, value: int) -> bytes:
    body = bytes((register,)) + struct.pack("<H", value)
    return (
        FRAME_PREFIX
        + struct.pack("<HHBB", 2, 12 + len(body), 1, int(TcpFunction.WRITE_PARAM))
        + DATALOG.encode("ascii")
        + body
    )


class FakeInverterServer:
    """Minimal asyncio TCP fake inverter for testing client behavior."""

    def __init__(
        self,
        handler: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]
        | None = None,
    ) -> None:
        self._custom_handler = handler
        self.server: asyncio.Server | None = None
        self.port: int = 0
        self.received_packets: list[object] = []
        self.holdings: dict[int, int] = {
            12: struct.unpack("<H", bytes((26, 12)))[0],
            13: struct.unpack("<H", bytes((18, 10)))[0],
            14: struct.unpack("<H", bytes((30, 0)))[0],
            21: 0,
            68: struct.unpack("<H", bytes((1, 0)))[0],
            69: struct.unpack("<H", bytes((5, 30)))[0],
        }
        self.params: dict[int, int] = {0: 300}
        self.echo_override: dict[int, int] = {}
        self.write_multi_count_override: int | None = None
        self.write_param_reply_value: int = 0

    async def __aenter__(self) -> "FakeInverterServer":
        self.server = await asyncio.start_server(self._handle_client, "127.0.0.1", 0)
        sock = self.server.sockets[0]
        self.port = int(sock.getsockname()[1])
        return self

    async def __aexit__(self, *_: object) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        if self._custom_handler is not None:
            await self._custom_handler(reader, writer)
            return

        decoder = PacketDecoder()
        try:
            while chunk := await reader.read(4096):
                for pkt in decoder.feed(chunk):
                    self.received_packets.append(pkt)
                    reply = self._build_reply(pkt)
                    if reply is not None:
                        writer.write(reply)
                        await writer.drain()
        finally:
            writer.close()

    def _build_reply(self, pkt: object) -> bytes | None:
        if isinstance(pkt, HeartbeatPacket):
            return None
        if isinstance(pkt, ReadParamPacket):
            val = self.params.get(pkt.register, 0)
            return make_read_param_reply(pkt.register, struct.pack("<H", val))
        if isinstance(pkt, WriteParamPacket):
            self.params[pkt.register] = pkt.first_u16()
            return make_write_param_reply(pkt.register, self.write_param_reply_value)
        if not isinstance(pkt, TranslatedDataPacket):
            return None

        if pkt.device_function == DeviceFunction.READ_INPUT:
            count = pkt.first_u16()
            payload = bytearray(count * 2)
            if pkt.register == 0:
                struct.pack_into("<H", payload, 0, 0x04)
                struct.pack_into("<b", payload, 10, 75)
            return make_inverter_td_reply(
                DeviceFunction.READ_INPUT, pkt.register, bytes(payload)
            )
        if pkt.device_function == DeviceFunction.READ_HOLD:
            count = pkt.first_u16()
            raw = b"".join(
                struct.pack("<H", self.holdings.get(pkt.register + i, 0))
                for i in range(count)
            )
            return make_inverter_td_reply(DeviceFunction.READ_HOLD, pkt.register, raw)
        if pkt.device_function == DeviceFunction.WRITE_SINGLE:
            val = pkt.first_u16()
            self.holdings[pkt.register] = val
            echo = self.echo_override.get(pkt.register, val)
            return make_inverter_td_reply(
                DeviceFunction.WRITE_SINGLE, pkt.register, struct.pack("<H", echo)
            )
        # WRITE_MULTI
        if self.write_multi_count_override is not None:
            reg_count = struct.pack("<H", self.write_multi_count_override)
        else:
            for reg, val in pkt.pairs():
                self.holdings[reg] = val
            reg_count = struct.pack("<H", len(pkt.values) // 2)
        return make_inverter_td_reply(
            DeviceFunction.WRITE_MULTI, pkt.register, reg_count
        )


async def test_client_poll_and_commands_lxp6k() -> None:
    received_inputs: list[InputData] = []
    holding_updates: list[dict[int, int]] = []

    async def on_input(data: InputData) -> None:
        received_inputs.append(data)

    async with FakeInverterServer() as srv:
        async with LuxPowerClient(
            host="127.0.0.1",
            port=srv.port,
            datalog=DATALOG,
            serial=SERIAL,
            model="lxp_6k_hybrid",
            read_timeout=0,
            on_input_data=on_input,
            on_holding_update=holding_updates.append,
        ) as client:
            assert client.connected is True
            assert isinstance(client.model, LXP6KHybridModel)
            await client.connect()  # idempotent when already connected

            inputs = await client.poll_inputs()
            await asyncio.sleep(0)
            assert inputs.status == 0x04
            assert inputs.soc == 75
            assert client.inputs == inputs
            assert received_inputs == []

            # Active polling never emits spontaneous on_input_data callbacks
            await client.poll_inputs()
            await asyncio.sleep(0)
            assert received_inputs == []

            holdings = await client.read_all_holdings()
            assert client.holdings is holdings
            assert holdings.get(21) == 0
            assert holding_updates == []

            # Bitmask commands
            val = await client.set_ac_charge(True)
            assert val == (1 << 7)
            val = await client.set_charge_priority(True)
            assert val == ((1 << 7) | (1 << 11))
            val = await client.set_forced_discharge(True)
            assert val == ((1 << 7) | (1 << 10) | (1 << 11))
            val = await client.set_ac_charge(False)
            assert val == ((1 << 10) | (1 << 11))
            val = await client.set_eps(True)
            assert val == ((1 << 10) | (1 << 11) | (1 << 0))
            val = await client.set_feed_in_grid(True)
            assert val == ((1 << 10) | (1 << 11) | (1 << 0) | (1 << 15))
            val = await client.set_eps(False)
            assert val == ((1 << 10) | (1 << 11) | (1 << 15))
            val = await client.set_feed_in_grid(False)
            assert val == ((1 << 10) | (1 << 11))
            assert await client.set_fast_zero_export(True) == (1 << 1)
            assert await client.set_fast_zero_export(False) == 0

            # Time slots
            slot = await client.read_time_slot(TimeSlotType.AC_CHARGE, 1)
            assert slot == TimeSlot(1, 0, 5, 30)
            new_slot = TimeSlot(2, 15, 6, 45)
            assert (
                await client.set_time_slot(TimeSlotType.AC_FIRST, 2, new_slot)
                == new_slot
            )
            assert await client.read_time_slot(TimeSlotType.AC_FIRST, 2) == new_slot

            with pytest.raises(ValueError, match="Invalid time slot"):
                await client.read_time_slot(TimeSlotType.AC_CHARGE, 9)
            with pytest.raises(ValueError, match="Invalid time slot"):
                await client.set_time_slot(TimeSlotType.AC_CHARGE, 0, new_slot)

            # Param read/write
            assert await client.read_param(0) == {0: 300}
            await client.write_param(7, 500)
            assert srv.params[7] == 500

            srv.write_param_reply_value = 1
            with pytest.raises(LuxPowerCommandError, match="Failed to set param"):
                await client.write_param(7, 501)

            # Write holding mismatch invalidates the register instead of caching 99
            assert client.holdings.get(HoldRegister.AC_CHARGE_POWER_CMD) is not None
            srv.echo_override[66] = 99
            with pytest.raises(LuxPowerCommandError, match="Failed to set holding"):
                await client.write_holding(HoldRegister.AC_CHARGE_POWER_CMD, 80)
            assert client.holdings.get(HoldRegister.AC_CHARGE_POWER_CMD) is None

            # Subsequent valid write on another register must not publish 99 for reg 66
            await client.write_holding(HoldRegister.AC_CHARGE_SOC_LIMIT, 90)
            assert client.holdings.get(HoldRegister.AC_CHARGE_SOC_LIMIT) == 90
            assert client.holdings.get(HoldRegister.AC_CHARGE_POWER_CMD) is None

            # Time read and sync
            inv_dt = await client.read_time()
            assert inv_dt == datetime(2026, 12, 18, 10, 30, 0)
            assert await client.sync_time(datetime(2026, 12, 18, 10, 31, 0)) is False
            assert await client.sync_time(datetime(2026, 12, 18, 11, 0, 0)) is True
            assert await client.read_time() == datetime(2026, 12, 18, 11, 0, 0)
            await asyncio.sleep(0)
            assert holding_updates == []

        assert client.connected is False


async def test_client_default_model_and_generic_poll() -> None:
    async with FakeInverterServer() as srv:
        client = LuxPowerClient("127.0.0.1", DATALOG, SERIAL, port=srv.port)
        assert isinstance(client.model, GenericLXPModel)
        await client.connect()
        data = await client.poll_inputs()
        assert data.v_gen == 0.0
        await client.disconnect()

    async with FakeInverterServer() as srv:
        explicit = LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            model=LXP6KHybridModel(),
        )
        assert isinstance(explicit.model, LXP6KHybridModel)


async def test_client_heartbeats_push_and_hold() -> None:
    pushed: list[InputData] = []
    pushed_holdings: list[dict[int, int]] = []
    hb_echoed = asyncio.Event()

    async def server_flow(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        # Send heartbeat to client
        writer.write(build_frame(HeartbeatPacket(datalog=DATALOG)))
        # Push ReadInputAll (254B) and a ReadHold update
        writer.write(
            make_inverter_td_reply(DeviceFunction.READ_INPUT, 0, b"\x00" * 254)
        )
        writer.write(make_inverter_td_reply(DeviceFunction.READ_HOLD, 50, b"\x01\x00"))
        await writer.drain()

        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if isinstance(pkt, HeartbeatPacket):
                    hb_echoed.set()
                elif isinstance(pkt, TranslatedDataPacket):
                    # Send an interleaved heartbeat while a command is pending
                    writer.write(build_frame(HeartbeatPacket(datalog=DATALOG)))
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD, pkt.register, b"\x02\x00"
                        )
                    )
                    await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(server_flow) as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            heartbeats=True,
            on_input_data=pushed.append,
            on_holding_update=pushed_holdings.append,
        ) as client,
    ):
        await asyncio.wait_for(hb_echoed.wait(), timeout=2.0)
        assert len(pushed) == 1
        assert client.holdings.get(50) == 1
        assert pushed_holdings == [{50: 1}]
        assert await client.read_holding(51) == {51: 2}
        await asyncio.sleep(0)
        assert client.holdings.get(51) == 2
        assert pushed_holdings == [{50: 1}]

    # With heartbeats=False, client must NOT echo heartbeat back
    echoed_unexpectedly = False

    async def server_no_echo(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        nonlocal echoed_unexpectedly
        writer.write(build_frame(HeartbeatPacket(datalog=DATALOG)))
        await writer.drain()
        try:
            data = await asyncio.wait_for(reader.read(1024), timeout=0.1)
            if data:
                echoed_unexpectedly = True
        except TimeoutError:
            pass
        writer.close()

    async with (
        FakeInverterServer(server_no_echo) as srv,
        LuxPowerClient("127.0.0.1", DATALOG, SERIAL, port=srv.port, heartbeats=False),
    ):
        await asyncio.sleep(0.15)
        assert echoed_unexpectedly is False


async def test_client_errors_timeouts_and_disconnects() -> None:
    # 1. Connect error and disconnected command error
    client_bad = LuxPowerClient("127.0.0.1", DATALOG, SERIAL, port=1)
    with pytest.raises(LuxPowerConnectionError):
        await client_bad.connect()
    with pytest.raises(LuxPowerConnectionError):
        await client_bad.read_holding(21)

    # 2. Device error reply (134) keeps connection alive
    async def error_then_ok(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        decoder = PacketDecoder()
        first = True
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if isinstance(pkt, TranslatedDataPacket):
                    if first:
                        first = False
                        writer.write(make_inverter_error_reply(134, pkt.register))
                    else:
                        writer.write(
                            make_inverter_td_reply(
                                DeviceFunction.READ_HOLD, pkt.register, b"\x2a\x00"
                            )
                        )
                    await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(error_then_ok) as srv,
        LuxPowerClient("127.0.0.1", DATALOG, SERIAL, port=srv.port) as client,
    ):
        with pytest.raises(LuxPowerCommandError, match="WRITE_SINGLE_ERROR"):
            await client.write_holding(21, 1)
        assert client.connected is True
        assert await client.read_holding(21) == {21: 42}

    # 3. Command timeout
    async def silent_server(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await reader.read(4096)
        await asyncio.sleep(0.3)
        writer.close()

    async with (
        FakeInverterServer(silent_server) as srv,
        LuxPowerClient(
            "127.0.0.1", DATALOG, SERIAL, port=srv.port, command_timeout=0.05
        ) as client,
    ):
        with pytest.raises(LuxPowerTimeoutError, match="Timed out"):
            await client.read_holding(21)

    # 4. Read inactivity timeout triggers on_disconnect
    disc_events: list[Exception | None] = []
    disc_done = asyncio.Event()

    def on_disc(exc: Exception | None) -> None:
        disc_events.append(exc)
        disc_done.set()

    async with FakeInverterServer(silent_server) as srv:
        client = LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0.05,
            on_disconnect=on_disc,
        )
        await client.connect()
        await asyncio.wait_for(disc_done.wait(), timeout=1.0)
        assert isinstance(disc_events[0], LuxPowerTimeoutError)
        await client.disconnect()

    # 5. Mid-command EOF fails pending future and triggers on_disconnect
    disc_events.clear()
    disc_done.clear()

    async def drop_on_cmd(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await reader.read(4096)
        writer.close()

    async with FakeInverterServer(drop_on_cmd) as srv:
        client = LuxPowerClient(
            "127.0.0.1", DATALOG, SERIAL, port=srv.port, on_disconnect=on_disc
        )
        await client.connect()
        with pytest.raises(LuxPowerConnectionError):
            await client.read_holding(21)
        await asyncio.wait_for(disc_done.wait(), timeout=1.0)
        assert isinstance(disc_events[0], LuxPowerConnectionError)
        await client.disconnect()

    # 6. Malformed frame triggers LuxPowerProtocolError on_disconnect
    disc_events.clear()
    disc_done.clear()

    async def send_garbage(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        writer.write(b"\x00\x00\x00\x00\x00\x00")
        await writer.drain()
        await asyncio.sleep(0.1)
        writer.close()

    async with FakeInverterServer(send_garbage) as srv:
        client = LuxPowerClient(
            "127.0.0.1", DATALOG, SERIAL, port=srv.port, on_disconnect=on_disc
        )
        await client.connect()
        await asyncio.wait_for(disc_done.wait(), timeout=1.0)
        assert isinstance(disc_events[0], LuxPowerProtocolError)
        await client.disconnect()


async def test_client_concurrent_compound_commands() -> None:
    """Compound commands execute atomically without interleaving."""
    async with (
        FakeInverterServer() as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
        ) as client,
    ):
        # 1. Concurrent bitmask read-modify-write on register 21 must not lose updates
        await asyncio.gather(client.set_ac_charge(True), client.set_eps(True))
        assert srv.holdings[21] == 0x0081
        bit_ops = [
            pkt.device_function
            for pkt in srv.received_packets
            if isinstance(pkt, TranslatedDataPacket)
        ]
        assert bit_ops == [
            DeviceFunction.READ_HOLD,
            DeviceFunction.WRITE_SINGLE,
            DeviceFunction.READ_HOLD,
            DeviceFunction.WRITE_SINGLE,
        ]

        # 2. Concurrent set_time_slot calls must not interleave start/end writes
        srv.received_packets.clear()
        slot_a = TimeSlot(1, 0, 5, 0)
        slot_b = TimeSlot(14, 30, 18, 45)
        await asyncio.gather(
            client.set_time_slot(TimeSlotType.AC_CHARGE, 1, slot_a),
            client.set_time_slot(TimeSlotType.AC_CHARGE, 1, slot_b),
        )
        write_regs = [
            pkt.register
            for pkt in srv.received_packets
            if isinstance(pkt, TranslatedDataPacket)
        ]
        assert write_regs == [68, 69, 68, 69]
        assert await client.read_time_slot(TimeSlotType.AC_CHARGE, 1) in {
            slot_a,
            slot_b,
        }

        # 3. Concurrent sync_time calls perform exactly one WRITE_MULTI
        srv.received_packets.clear()
        target = datetime(2026, 12, 18, 12, 0, 0)
        results = await asyncio.gather(
            client.sync_time(target),
            client.sync_time(target),
        )
        assert sorted(results) == [False, True]
        assert await client.read_time() == target

        # 4. Direct write_holding_multi keeps full public API coverage
        await client.write_holding_multi(100, struct.pack("<HH", 111, 222))
        assert srv.holdings[100] == 111
        assert srv.holdings[101] == 222


async def test_client_async_callbacks_decoupled_and_isolated() -> None:
    """Async callbacks can invoke client commands and exceptions stay isolated."""
    callback_done = asyncio.Event()
    order: list[str] = []
    holding_from_cb: dict[int, int] = {}
    should_fail = True

    def _spontaneous_input(soc: int) -> bytes:
        buf = bytearray(254)
        struct.pack_into("<B", buf, 10, soc)
        return make_inverter_td_reply(DeviceFunction.READ_INPUT, 0, bytes(buf))

    async def server_with_spontaneous(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        # Push two spontaneous input packets and one spontaneous holding packet
        writer.write(_spontaneous_input(70))
        writer.write(_spontaneous_input(75))
        writer.write(
            make_inverter_td_reply(
                DeviceFunction.READ_HOLD, 99, struct.pack("<H", 0x1234)
            )
        )
        await writer.drain()

        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if (
                    isinstance(pkt, TranslatedDataPacket)
                    and pkt.device_function == DeviceFunction.READ_HOLD
                ):
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD,
                            pkt.register,
                            struct.pack("<H", 0x0081),
                        )
                    )
                    await writer.drain()
        writer.close()

    async with FakeInverterServer(server_with_spontaneous) as srv:

        async def on_input(data: InputData) -> None:
            nonlocal should_fail
            if should_fail:
                should_fail = False
                order.append("input_error")
                raise RuntimeError("boom in user callback")
            order.append(f"input_ok:{data.soc}")
            holding_from_cb.update(await client.read_holding(21))
            callback_done.set()

        def on_holding(updates: dict[int, int]) -> None:
            order.append(f"holding:{sorted(updates.keys())}")

        async with LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            model="lxp_6k_hybrid",
            read_timeout=0,
            on_input_data=on_input,
            on_holding_update=on_holding,
        ) as client:
            await asyncio.wait_for(callback_done.wait(), timeout=2.0)
            await asyncio.sleep(0)

            assert client.connected is True
            assert holding_from_cb == {21: 0x0081}
            assert order == ["input_error", "input_ok:75", "holding:[99]"]


async def test_client_reply_correlation_and_identity_filtering() -> None:
    """Ignore packets for other devices and match expected reply payload sizes."""
    holding_updates: list[dict[int, int]] = []

    async def noisy_server(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if not isinstance(pkt, TranslatedDataPacket):
                    continue
                if pkt.device_function == DeviceFunction.READ_HOLD:
                    # 1. Wrong datalogger (must be ignored completely)
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD,
                            pkt.register,
                            struct.pack("<HH", 999, 999),
                            datalog="9999999999",
                        )
                    )
                    # 2. Wrong inverter serial (must be ignored completely)
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD,
                            pkt.register,
                            struct.pack("<HH", 888, 888),
                            serial="8888888888",
                        )
                    )
                    # 3. Unrelated register for same device (updates cache, not reply)
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD,
                            99,
                            struct.pack("<H", 777),
                        )
                    )
                    # 4. Short reply (1 reg instead of 2; must not match)
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD,
                            pkt.register,
                            struct.pack("<H", 111),
                        )
                    )
                    # 5. Exact 2-register reply (satisfies pending request)
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_HOLD,
                            pkt.register,
                            struct.pack("<HH", 10, 20),
                        )
                    )
                elif pkt.device_function == DeviceFunction.READ_INPUT:
                    # Interleaved ReadInputAll (254B) must not satisfy 40-reg bank read
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_INPUT, 0, b"\x00" * 254
                        )
                    )
                    # Exact 40-register (80B) bank reply
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_INPUT, 0, b"\x00" * 80
                        )
                    )
                await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(noisy_server) as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
            on_holding_update=holding_updates.append,
        ) as client,
    ):
        regs = await client.read_holding(68, 2)
        assert regs == {68: 10, 69: 20}
        assert client.holdings.get(68) == 10
        assert client.holdings.get(69) == 20
        assert client.holdings.get(99) == 777
        # Active reply {68: 10, 69: 20} is not pushed; unmatched frames are
        await asyncio.sleep(0)
        assert holding_updates == [{99: 777}, {68: 111}]
        # Foreign device values (888, 999) were never cached or emitted
        assert all(
            999 not in u.values() and 888 not in u.values() for u in holding_updates
        )

        bank1_reply = await client.read_input_bank(0, 40)
        assert len(bank1_reply.values) == 80


async def test_client_write_holding_multi_ack_and_cache() -> None:
    """write_holding_multi validates register count and updates holdings cache."""
    holding_updates: list[dict[int, int]] = []

    async with (
        FakeInverterServer() as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
            on_holding_update=holding_updates.append,
        ) as client,
    ):
        # Empty or odd-length payload raises ValueError
        with pytest.raises(ValueError, match="non-empty even number of bytes"):
            await client.write_holding_multi(100, b"")
        with pytest.raises(ValueError, match="non-empty even number of bytes"):
            await client.write_holding_multi(100, b"\x01\x02\x03")

        # Partial/mismatched ack raises LuxPowerCommandError and invalidates registers
        await client.read_time()
        assert client.holdings.get(HoldRegister.TIME_YEAR_MONTH) is not None
        assert client.holdings.get(HoldRegister.TIME_DAY_HOUR) is not None
        assert client.holdings.get(HoldRegister.TIME_MINUTE_SECOND) is not None
        srv.write_multi_count_override = 1
        with pytest.raises(LuxPowerCommandError, match="inverter confirmed 1"):
            await client.sync_time(datetime(2026, 12, 18, 11, 0, 0))
        assert client.holdings.get(HoldRegister.TIME_YEAR_MONTH) is None
        assert client.holdings.get(HoldRegister.TIME_DAY_HOUR) is None
        assert client.holdings.get(HoldRegister.TIME_MINUTE_SECOND) is None

        # Successful write_holding_multi updates holdings cache without push callback
        srv.write_multi_count_override = None
        holding_updates.clear()
        await client.write_holding_multi(100, struct.pack("<HH", 333, 444))
        await asyncio.sleep(0)
        assert client.holdings.get(100) == 333
        assert client.holdings.get(101) == 444
        assert holding_updates == []

        # Partial READ_INPUT keeps connection alive and returns the raw packet
        partial = await client.read_input_bank(5, 1)
        assert partial.register == 5
        assert len(partial.values) == 2
        assert client.connected is True
        assert client.inputs is None


async def test_client_connect_timeout_concurrent_connect_and_write_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify connect timeout, serialized concurrent connect, and uint16 validation."""

    # 1. Connect timeout raises LuxPowerTimeoutError
    async def hanging_open_connection(*_args: object, **_kwargs: object) -> object:
        await asyncio.sleep(1.0)
        raise AssertionError("unreachable")  # pragma: no cover

    monkeypatch.setattr(asyncio, "open_connection", hanging_open_connection)
    slow_client = LuxPowerClient(
        "127.0.0.1", DATALOG, SERIAL, port=8000, connect_timeout=0.02
    )
    with pytest.raises(LuxPowerTimeoutError, match="Timed out connecting"):
        await slow_client.connect()

    monkeypatch.undo()

    # 2. Concurrent connect() calls open only one TCP connection
    connections = 0

    async def counting_handler(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        nonlocal connections
        connections += 1
        while await reader.read(4096):
            pass
        writer.close()

    async with FakeInverterServer(counting_handler) as srv:
        client = LuxPowerClient(
            "127.0.0.1", DATALOG, SERIAL, port=srv.port, read_timeout=0
        )
        await asyncio.gather(client.connect(), client.connect())
        await asyncio.sleep(0.05)
        assert client.connected is True
        assert connections == 1

        # 3. Out-of-range uint16 register/value raises ValueError
        with pytest.raises(ValueError, match=r"register must be in 0\.\.65535"):
            await client.write_holding(-1, 1)
        with pytest.raises(ValueError, match=r"value must be in 0\.\.65535"):
            await client.write_holding(21, 0x10000)
        with pytest.raises(ValueError, match=r"register must be in 0\.\.65535"):
            await client.write_holding_multi(0x10000, b"\x00\x01")
        with pytest.raises(ValueError, match=r"value must be in 0\.\.65535"):
            await client.write_param(0, -5)

        await client.disconnect()


async def test_client_poll_isolated_from_spontaneous_read_input_all() -> None:
    """Spontaneous ReadInputAll or unknown ReadInput pushes never desync polling."""
    callbacks: list[tuple[int, float, float]] = []
    cycle = 0

    def _bank_payload(register: int, marker: int) -> bytes:
        buf = bytearray(80)
        if register == 0:
            struct.pack_into("<B", buf, 10, marker)  # soc
        elif register == 40:
            struct.pack_into("<I", buf, 0, marker * 10)  # e_pv_all_1 (kWh)
        elif register == 80:
            struct.pack_into("<H", buf, 2, marker * 10)  # max_chg_curr (A)
        return bytes(buf)

    async def server_with_push(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        nonlocal cycle
        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if (
                    isinstance(pkt, TranslatedDataPacket)
                    and pkt.device_function == DeviceFunction.READ_INPUT
                ):
                    if pkt.register == 0:
                        cycle += 1
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.READ_INPUT,
                            pkt.register,
                            _bank_payload(pkt.register, cycle),
                        )
                    )
                    if cycle == 1 and pkt.register == 0:
                        # Unsolicited non-bank ReadInput (must be skipped safely)
                        writer.write(
                            make_inverter_td_reply(
                                DeviceFunction.READ_INPUT, 160, b"\x00\x00"
                            )
                        )
                        # Interleaved spontaneous ReadInputAll(0, 0, 0) mid-poll
                        writer.write(
                            make_inverter_td_reply(
                                DeviceFunction.READ_INPUT, 0, b"\x00" * 254
                            )
                        )
                    await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(server_with_push) as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            model="lxp_6k_hybrid",
            read_timeout=0,
            on_input_data=lambda d: callbacks.append(
                (d.soc, d.e_pv_all_1, d.max_chg_curr)
            ),
        ) as client,
    ):
        for expected in (1, 2, 3):
            snap = await client.poll_inputs()
            assert (snap.soc, snap.e_pv_all_1, snap.max_chg_curr) == (
                expected,
                float(expected),
                float(expected),
            )

        await asyncio.sleep(0)
        assert callbacks == [(0, 0.0, 0.0)]


async def test_client_connect_resets_session_cache() -> None:
    """Reconnecting clears cached inputs and holdings from the previous session."""
    async with FakeInverterServer() as srv:
        client = LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            model="lxp_6k_hybrid",
            read_timeout=0,
        )
        await client.connect()
        await client.poll_inputs()
        await client.read_all_holdings()
        assert client.inputs is not None
        assert client.holdings.get(21) == 0

        await client.disconnect()
        await client.connect()
        assert client.inputs is None
        assert client.holdings.registers == {}
        await client.disconnect()


async def test_client_read_all_holdings_optional_and_transient_errors() -> None:
    """Only unconfirmed optional banks are skipped after consecutive rejections."""
    requested_banks: list[int] = []
    rejected_banks: set[int] = {200}
    holding_values: dict[int, int] = {21: 128}

    async def server_rejecting_banks(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if (
                    isinstance(pkt, TranslatedDataPacket)
                    and pkt.device_function == DeviceFunction.READ_HOLD
                ):
                    requested_banks.append(pkt.register)
                    if pkt.register in rejected_banks:
                        writer.write(make_inverter_error_reply(131, pkt.register))
                    else:
                        count = pkt.first_u16()
                        payload = b"".join(
                            struct.pack("<H", holding_values.get(pkt.register + i, 0))
                            for i in range(count)
                        )
                        writer.write(
                            make_inverter_td_reply(
                                DeviceFunction.READ_HOLD,
                                pkt.register,
                                payload,
                            )
                        )
                    await writer.drain()
        writer.close()

    async with FakeInverterServer(server_rejecting_banks) as srv:
        client = LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            model="lxp_6k_hybrid",
            read_timeout=0,
        )
        # 1. Optional bank 200 requires 2 consecutive failures before being skipped
        await client.connect()
        holdings = await client.read_all_holdings()
        assert client.connected is True
        assert holdings.get(21) == 128
        assert holdings.get(200) is None
        assert requested_banks == [0, 40, 80, 120, 160, 200]
        assert client._optional_bank_failures == {200: 1}
        assert client.unsupported_holding_banks == frozenset()

        # Second consecutive rejection marks bank 200 unsupported for the session
        requested_banks.clear()
        await client.read_all_holdings()
        assert requested_banks == [0, 40, 80, 120, 160, 200]
        assert client.unsupported_holding_banks == frozenset({200})

        # Third poll skips bank 200
        requested_banks.clear()
        await client.read_all_holdings()
        assert requested_banks == [0, 40, 80, 120, 160]

        # Reconnect clears tracking so bank 200 is probed again
        await client.disconnect()
        await client.connect()
        requested_banks.clear()
        await client.read_all_holdings()
        assert requested_banks == [0, 40, 80, 120, 160, 200]
        assert client._optional_bank_failures == {200: 1}

        # 2. Optional bank 200 recovers after 1 transient failure, then is protected
        rejected_banks.clear()
        requested_banks.clear()
        await client.read_all_holdings()
        assert requested_banks == [0, 40, 80, 120, 160, 200]
        assert 200 in client._supported_holding_banks
        assert client._optional_bank_failures == {}

        rejected_banks.add(200)
        requested_banks.clear()
        with pytest.raises(LuxPowerCommandError, match="READ_HOLD_ERROR"):
            await client.read_all_holdings()
        assert 200 not in client.unsupported_holding_banks

        # 3. P1-01 regression: transient rejection on required bank 0 after success
        # must raise instead of keeping stale cached register 21 silently
        await client.disconnect()
        rejected_banks.clear()
        holding_values[21] = 128
        await client.connect()
        holdings = await client.read_all_holdings()
        assert holdings.get(21) == 128

        holding_values[21] = 0
        rejected_banks.add(0)
        requested_banks.clear()
        with pytest.raises(LuxPowerCommandError, match="READ_HOLD_ERROR"):
            await client.read_all_holdings()
        assert requested_banks == [0]
        assert 0 not in client.unsupported_holding_banks

        rejected_banks.clear()
        requested_banks.clear()
        holdings = await client.read_all_holdings()
        assert requested_banks == [0, 40, 80, 120, 160, 200]
        assert holdings.get(21) == 0

        # 4. Required bank failing on the very first poll raises immediately
        await client.disconnect()
        rejected_banks.add(0)
        await client.connect()
        requested_banks.clear()
        with pytest.raises(LuxPowerCommandError, match="READ_HOLD_ERROR"):
            await client.read_all_holdings()
        assert requested_banks == [0]
        assert client.unsupported_holding_banks == frozenset()
        await client.disconnect()


async def test_client_ignores_unmatched_device_errors_in_same_chunk() -> None:
    """Device errors for other inverters/functions/registers never fail requests."""
    other_serial = "9999999999"

    async def server_with_interleaved_errors(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if (
                    isinstance(pkt, TranslatedDataPacket)
                    and pkt.device_function == DeviceFunction.READ_HOLD
                ):
                    count = pkt.first_u16()
                    if count == 1 and pkt.register == 21:
                        # Send 3 unmatched errors + the valid reply in ONE TCP chunk
                        combined = (
                            make_inverter_error_reply(134, 66, serial=other_serial)
                            + make_inverter_error_reply(134, 66, serial=SERIAL)
                            + make_inverter_error_reply(131, 200, serial=SERIAL)
                            + make_inverter_td_reply(
                                DeviceFunction.READ_HOLD, 21, struct.pack("<H", 42)
                            )
                        )
                        writer.write(combined)
                    else:
                        # Interleave foreign WRITE_SINGLE_ERROR before each bank reply
                        writer.write(
                            make_inverter_error_reply(134, 66, serial=other_serial)
                            + make_inverter_td_reply(
                                DeviceFunction.READ_HOLD,
                                pkt.register,
                                b"\x00\x00" * count,
                            )
                        )
                    await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(server_with_interleaved_errors) as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            model="lxp_6k_hybrid",
            read_timeout=0,
        ) as client,
    ):
        assert await client.read_holding(21) == {21: 42}
        assert client.connected is True

        # Foreign errors interleaved during read_all_holdings never skip bank 200
        holdings = await client.read_all_holdings()
        assert holdings.get(200) == 0
        assert client.unsupported_holding_banks == frozenset()


async def test_client_wraps_tcp_oserror_in_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OSError from writer.drain() or reader.read() becomes LuxPowerConnectionError."""
    # 1. writer.drain() raising ConnectionResetError
    async with (
        FakeInverterServer() as srv,
        LuxPowerClient("127.0.0.1", DATALOG, SERIAL, port=srv.port) as client,
    ):
        assert client._writer is not None

        async def _reset_drain() -> None:
            raise ConnectionResetError("peer reset")

        monkeypatch.setattr(client._writer, "drain", _reset_drain)
        with pytest.raises(LuxPowerConnectionError, match="peer reset") as exc_info:
            await client.read_holding(21)
        assert isinstance(exc_info.value.__cause__, ConnectionResetError)

    # 2. reader.read() raising ConnectionResetError fails pending cmd & on_disconnect
    disconnects: list[Exception | None] = []
    disconnected = asyncio.Event()

    def _on_disconnect(exc: Exception | None) -> None:
        disconnects.append(exc)
        disconnected.set()

    async def _silent_server(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await reader.read(4096)
        await disconnected.wait()
        writer.close()

    async with FakeInverterServer(_silent_server) as srv:
        client = LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
            on_disconnect=_on_disconnect,
        )
        await client.connect()
        assert client._reader is not None

        read_ready = asyncio.Event()

        async def _failing_read(_n: int = -1) -> bytes:
            await read_ready.wait()
            raise ConnectionResetError("socket reset")

        # Cancel initial reader loop and swap reader.read so error fires mid-command
        assert client._reader_task is not None
        client._closing = True
        client._reader_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await client._reader_task
        client._closing = False
        monkeypatch.setattr(client._reader, "read", _failing_read)
        client._reader_task = asyncio.create_task(client._reader_loop())

        async def _trigger_reset() -> None:
            await asyncio.sleep(0)
            read_ready.set()

        trigger_task = asyncio.create_task(_trigger_reset())
        with pytest.raises(LuxPowerConnectionError, match="socket reset") as exc_info:
            await client.read_holding(21)
        await trigger_task
        assert isinstance(exc_info.value.__cause__, ConnectionResetError)

        await asyncio.wait_for(disconnected.wait(), timeout=1.0)
        assert len(disconnects) == 1
        assert isinstance(disconnects[0], LuxPowerConnectionError)
        assert isinstance(disconnects[0].__cause__, ConnectionResetError)
        await client.disconnect()


async def test_client_callback_disconnect_terminates_worker_task() -> None:
    """Calling disconnect() from an async callback exits the callback worker cleanly."""
    received: list[dict[int, int]] = []

    async def push_two_holdings(
        _reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        first = make_inverter_td_reply(
            DeviceFunction.READ_HOLD, 21, struct.pack("<H", 128)
        )
        second = make_inverter_td_reply(
            DeviceFunction.READ_HOLD, 21, struct.pack("<H", 256)
        )
        writer.write(first + second)
        await writer.drain()
        await asyncio.sleep(0.2)
        writer.close()

    async with FakeInverterServer(push_two_holdings) as srv:

        async def _on_holding(updates: dict[int, int]) -> None:
            received.append(updates)
            await client.disconnect()

        client = LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
            on_holding_update=_on_holding,
        )
        await client.connect()
        cb_task = client._callback_task
        assert cb_task is not None

        await asyncio.wait_for(cb_task, timeout=1.0)
        assert cb_task.done() is True
        assert client.connected is False
        assert client._callback_task is None
        assert received == [{21: 128}]


async def test_client_invalid_rtc_time_raises_protocol_error_and_sync_recovers() -> (
    None
):
    """Invalid RTC values raise LuxPowerProtocolError and sync_time repairs them."""
    async with FakeInverterServer() as srv:
        # Month 0 in holding register 12 (little-endian: year_offset=26, month=0)
        srv.holdings[HoldRegister.TIME_YEAR_MONTH] = (0 << 8) | 26
        async with LuxPowerClient(
            "127.0.0.1", DATALOG, SERIAL, port=srv.port, read_timeout=0
        ) as client:
            with pytest.raises(LuxPowerProtocolError) as exc_info:
                await client.read_time()
            assert isinstance(exc_info.value.__cause__, ValueError)

            target = datetime(2026, 12, 31, 1, 0, 0)
            assert await client.sync_time(target) is True
            assert await client.read_time() == target


async def test_client_reply_followed_by_push_in_same_chunk_preserves_push() -> None:
    """Spontaneous holding push in the same TCP chunk beats the preceding reply."""
    updates: list[dict[int, int]] = []
    step = 0

    async def server_reply_plus_push(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        nonlocal step
        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if not isinstance(pkt, TranslatedDataPacket):
                    continue
                step += 1
                if step == 1:
                    reply = make_inverter_td_reply(
                        DeviceFunction.READ_HOLD, 21, struct.pack("<H", 100)
                    )
                    push = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 21, struct.pack("<H", 200)
                    )
                elif step == 2:
                    reply = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 21, struct.pack("<H", 150)
                    )
                    push = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 21, struct.pack("<H", 300)
                    )
                elif step == 3:
                    reply = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 21, struct.pack("<H", 999)
                    )
                    push = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 21, struct.pack("<H", 400)
                    )
                elif step == 4:
                    reply = make_inverter_td_reply(
                        DeviceFunction.WRITE_MULTI, 68, struct.pack("<H", 2)
                    )
                    push = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 68, struct.pack("<H", 500)
                    )
                else:
                    reply = make_inverter_td_reply(
                        DeviceFunction.WRITE_MULTI, 68, struct.pack("<H", 1)
                    )
                    push = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 68, struct.pack("<H", 600)
                    )
                writer.write(reply + push)
                await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(server_reply_plus_push) as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
            on_holding_update=updates.append,
        ) as client,
    ):
        # 1. READ_HOLD reply (100) followed by spontaneous push (200)
        assert await client.read_holding(21) == {21: 100}
        assert client.holdings.get(21) == 200

        # 2. Valid WRITE_SINGLE echo (150) followed by spontaneous push (300)
        assert await client.write_holding(21, 150) == 150
        assert client.holdings.get(21) == 300

        # 3. Mismatched WRITE_SINGLE echo (999) followed by push (400)
        with pytest.raises(LuxPowerCommandError, match="got 999, expected 150"):
            await client.write_holding(21, 150)
        assert client.holdings.get(21) == 400

        # 4. Valid WRITE_MULTI count (2) followed by push on reg 68 (500)
        await client.write_holding_multi(68, struct.pack("<HH", 10, 20))
        assert client.holdings.get(68) == 500
        assert client.holdings.get(69) == 20

        # 5. Mismatched WRITE_MULTI count (1) followed by push on reg 68 (600)
        with pytest.raises(LuxPowerCommandError, match="confirmed 1"):
            await client.write_holding_multi(68, struct.pack("<HH", 10, 20))
        assert client.holdings.get(68) == 600
        assert client.holdings.get(69) is None

        await asyncio.sleep(0.01)
        assert updates == [
            {21: 200},
            {21: 300},
            {21: 400},
            {68: 500},
            {68: 600},
        ]


async def test_client_callback_worker_with_eager_task_factory() -> None:
    """Callback worker stays alive and exits cleanly under eager_task_factory."""
    loop = asyncio.get_running_loop()
    previous_factory = loop.get_task_factory()
    loop.set_task_factory(asyncio.eager_task_factory)
    try:
        # 1. Spontaneous holding push and disconnect are delivered normally
        received: list[dict[int, int]] = []
        disconnects: list[Exception | None] = []
        disconnected = asyncio.Event()

        async def push_and_close(
            _reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            writer.write(
                make_inverter_td_reply(
                    DeviceFunction.READ_HOLD, 21, struct.pack("<H", 128)
                )
            )
            await writer.drain()
            writer.close()

        def _on_disconnect(exc: Exception | None) -> None:
            disconnects.append(exc)
            disconnected.set()

        async with FakeInverterServer(push_and_close) as srv:
            client = LuxPowerClient(
                "127.0.0.1",
                DATALOG,
                SERIAL,
                port=srv.port,
                read_timeout=0,
                on_holding_update=received.append,
                on_disconnect=_on_disconnect,
            )
            await client.connect()
            cb_task = client._callback_task
            assert cb_task is not None and not cb_task.done()

            await asyncio.wait_for(disconnected.wait(), timeout=1.0)
            await asyncio.wait_for(cb_task, timeout=1.0)
            assert received == [{21: 128}]
            assert len(disconnects) == 1
            assert isinstance(disconnects[0], LuxPowerConnectionError)
            await client.disconnect()

        # 2. Re-entrant disconnect() from async callback stops queued stale updates
        reentrant_updates: list[dict[int, int]] = []

        async def push_two_holdings(
            _reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            first = make_inverter_td_reply(
                DeviceFunction.READ_HOLD, 21, struct.pack("<H", 128)
            )
            second = make_inverter_td_reply(
                DeviceFunction.READ_HOLD, 21, struct.pack("<H", 256)
            )
            writer.write(first + second)
            await writer.drain()
            await asyncio.sleep(0.2)
            writer.close()

        async with FakeInverterServer(push_two_holdings) as srv:

            async def _on_holding(updates: dict[int, int]) -> None:
                reentrant_updates.append(updates)
                await client.disconnect()

            client = LuxPowerClient(
                "127.0.0.1",
                DATALOG,
                SERIAL,
                port=srv.port,
                read_timeout=0,
                on_holding_update=_on_holding,
            )
            await client.connect()
            cb_task = client._callback_task
            assert cb_task is not None and not cb_task.done()

            await asyncio.wait_for(cb_task, timeout=1.0)
            assert cb_task.done() is True
            assert client.connected is False
            assert reentrant_updates == [{21: 128}]
    finally:
        loop.set_task_factory(previous_factory)


async def test_client_update_holding_bit_preserves_interleaved_push() -> None:
    """Read-modify-write uses the fresher cache value when a push arrives mid-call."""
    written_values: list[int] = []

    async def server_with_eps_push(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        decoder = PacketDecoder()
        while chunk := await reader.read(4096):
            for pkt in decoder.feed(chunk):
                if not isinstance(pkt, TranslatedDataPacket):
                    continue
                if pkt.device_function == DeviceFunction.READ_HOLD:
                    reply = make_inverter_td_reply(
                        DeviceFunction.READ_HOLD, 21, struct.pack("<H", 0)
                    )
                    push = make_inverter_td_reply(
                        DeviceFunction.WRITE_SINGLE, 21, struct.pack("<H", 1)
                    )
                    writer.write(reply + push)
                elif pkt.device_function == DeviceFunction.WRITE_SINGLE:
                    val = pkt.first_u16()
                    written_values.append(val)
                    writer.write(
                        make_inverter_td_reply(
                            DeviceFunction.WRITE_SINGLE,
                            pkt.register,
                            struct.pack("<H", val),
                        )
                    )
                await writer.drain()
        writer.close()

    async with (
        FakeInverterServer(server_with_eps_push) as srv,
        LuxPowerClient(
            "127.0.0.1",
            DATALOG,
            SERIAL,
            port=srv.port,
            read_timeout=0,
        ) as client,
    ):
        result = await client.set_ac_charge(True)
        assert written_values == [129]
        assert result == 129
        assert client.holdings.get(21) == 129
