"""Async TCP client for local communication with LuxPower inverters."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
import inspect
import logging
import socket
import struct
from typing import Any

from pyluxpower.const import (
    BANK_REGISTER_COUNT,
    DEFAULT_COMMAND_TIMEOUT,
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_PORT,
    DEFAULT_READ_TIMEOUT,
    DEFAULT_TIME_DRIFT_SECONDS,
    READ_CHUNK_SIZE,
    TIME_REGISTER_COUNT,
    TIME_SLOT_REGISTER_COUNT,
    TIME_SLOT_REGISTERS,
    TIME_YEAR_EPOCH,
    UNSUPPORTED_BANK_FAILURE_THRESHOLD,
    DeviceErrorFunction,
    DeviceFunction,
    HoldRegister,
    Register21Bit,
    Register110Bit,
    TimeSlotType,
)
from pyluxpower.exceptions import (
    LuxPowerCommandError,
    LuxPowerConnectionError,
    LuxPowerProtocolError,
    LuxPowerTimeoutError,
)
from pyluxpower.models import BaseInverterModel, GenericLXPModel, get_inverter_model
from pyluxpower.packets import (
    HeartbeatPacket,
    Packet,
    PacketDecoder,
    ReadParamPacket,
    TranslatedDataErrorPacket,
    TranslatedDataPacket,
    WriteParamPacket,
    build_frame,
    validate_serial,
)
from pyluxpower.registers import HoldingState, InputAccumulator, InputData, TimeSlot

type _Callback[T] = Callable[[T], Any]

_LOGGER = logging.getLogger(__name__)

_ERROR_FUNCTION_TO_DEVICE_FUNCTION: dict[DeviceErrorFunction, DeviceFunction] = {
    DeviceErrorFunction.READ_HOLD_ERROR: DeviceFunction.READ_HOLD,
    DeviceErrorFunction.READ_INPUT_ERROR: DeviceFunction.READ_INPUT,
    DeviceErrorFunction.WRITE_SINGLE_ERROR: DeviceFunction.WRITE_SINGLE,
    DeviceErrorFunction.WRITE_MULTI_ERROR: DeviceFunction.WRITE_MULTI,
}


def _validate_u16(value: int, name: str) -> None:
    if not 0 <= value <= 0xFFFF:
        raise ValueError(f"{name} must be in 0..65535, got {value}")


async def _invoke_callback[T](callback: _Callback[T], arg: T) -> None:
    result = callback(arg)
    if inspect.isawaitable(result):
        await result


def _matches_reply(request: Packet, reply: Packet) -> bool:
    if isinstance(request, TranslatedDataPacket) and isinstance(
        reply, TranslatedDataErrorPacket
    ):
        return (
            request.datalog == reply.datalog
            and request.inverter == reply.inverter
            and _ERROR_FUNCTION_TO_DEVICE_FUNCTION[reply.error_function]
            == request.device_function
            and request.register == reply.register
        )
    if type(request) is not type(reply) or request.datalog != reply.datalog:
        return False
    if isinstance(request, TranslatedDataPacket):
        assert isinstance(reply, TranslatedDataPacket)
        if (
            request.inverter != reply.inverter
            or request.device_function != reply.device_function
            or request.register != reply.register
        ):
            return False
        if request.device_function in (
            DeviceFunction.READ_HOLD,
            DeviceFunction.READ_INPUT,
        ):
            return len(reply.values) == request.first_u16() * 2
        return True
    assert isinstance(request, (ReadParamPacket, WriteParamPacket))
    assert isinstance(reply, (ReadParamPacket, WriteParamPacket))
    return request.register == reply.register


class LuxPowerClient:
    """Async TCP client supporting push telemetry, active polling, and commands."""

    def __init__(
        self,
        host: str,
        datalog: str,
        serial: str,
        *,
        port: int = DEFAULT_PORT,
        model: BaseInverterModel | str | None = None,
        heartbeats: bool = False,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        command_timeout: float = DEFAULT_COMMAND_TIMEOUT,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
        on_input_data: _Callback[InputData] | None = None,
        on_holding_update: _Callback[dict[int, int]] | None = None,
        on_disconnect: _Callback[Exception | None] | None = None,
    ) -> None:
        validate_serial(datalog)
        validate_serial(serial)

        self._host = host
        self._port = port
        self._datalog = datalog
        self._serial = serial
        if model is None:
            self._model: BaseInverterModel = GenericLXPModel()
        elif isinstance(model, str):
            self._model = get_inverter_model(model)
        else:
            self._model = model

        self._heartbeats = heartbeats
        self._connect_timeout = connect_timeout
        self._command_timeout = command_timeout
        self._read_timeout = read_timeout
        self._on_input_data = on_input_data
        self._on_holding_update = on_holding_update
        self._on_disconnect = on_disconnect

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._callback_queue: asyncio.Queue[tuple[_Callback[Any], Any] | None] = (
            asyncio.Queue()
        )
        self._callback_task: asyncio.Task[None] | None = None
        self._decoder = PacketDecoder()
        self._accumulator = InputAccumulator(
            required_banks=self._model.capabilities.input_banks
        )
        self._inputs: InputData | None = None
        self._holdings = HoldingState()
        self._supported_holding_banks: set[int] = set()
        self._optional_bank_failures: dict[int, int] = {}
        self._unsupported_holding_banks: set[int] = set()
        self._lifecycle_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._pending: tuple[Packet, asyncio.Future[Packet]] | None = None
        self._closing = False

    @property
    def connected(self) -> bool:
        """Return ``True`` if the TCP connection and reader task are active."""
        return (
            self._writer is not None
            and not self._writer.is_closing()
            and self._reader_task is not None
            and not self._reader_task.done()
        )

    @property
    def model(self) -> BaseInverterModel:
        """Return the configured inverter model profile."""
        return self._model

    @property
    def inputs(self) -> InputData | None:
        """Return the latest complete merged telemetry snapshot."""
        return self._inputs

    @property
    def holdings(self) -> HoldingState:
        """Return the in-memory holding register cache."""
        return self._holdings

    @property
    def unsupported_holding_banks(self) -> frozenset[int]:
        """Return holding bank start registers skipped as unsupported this session."""
        return frozenset(self._unsupported_holding_banks)

    async def __aenter__(self) -> "LuxPowerClient":
        await self.connect()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.disconnect()

    async def connect(self) -> None:
        """Open TCP connection to the inverter datalogger and start reader loop."""
        async with self._lifecycle_lock:
            if self.connected:
                return

            self._closing = False
            self._decoder.clear()
            self._accumulator.reset()
            self._inputs = None
            self._holdings = HoldingState()
            self._supported_holding_banks.clear()
            self._optional_bank_failures.clear()
            self._unsupported_holding_banks.clear()
            timeout = self._connect_timeout if self._connect_timeout > 0 else None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self._host, self._port),
                    timeout=timeout,
                )
            except TimeoutError as err:
                raise LuxPowerTimeoutError(
                    f"Timed out connecting to {self._host}:{self._port} "
                    f"after {self._connect_timeout}s"
                ) from err
            except OSError as err:
                raise LuxPowerConnectionError(
                    f"Failed to connect to {self._host}:{self._port}: {err}"
                ) from err

            sock = writer.get_extra_info("socket")
            if sock is not None:
                with suppress(OSError):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)

            self._reader = reader
            self._writer = writer
            self._callback_queue = asyncio.Queue()
            self._callback_task = asyncio.create_task(
                self._callback_loop(self._callback_queue)
            )
            self._reader_task = asyncio.create_task(self._reader_loop())
            _LOGGER.debug(
                "Connected to LuxPower datalogger %s at %s:%s",
                self._datalog,
                self._host,
                self._port,
            )

    async def disconnect(self) -> None:
        """Close the TCP connection and stop background reader tasks."""
        async with self._lifecycle_lock:
            self._closing = True
            task = self._reader_task
            self._reader_task = None
            if task is not None and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

            cb_queue = self._callback_queue
            self._callback_queue = asyncio.Queue()
            cb_task = self._callback_task
            self._callback_task = None
            if (
                cb_task is not None
                and not cb_task.done()
                and cb_task is not asyncio.current_task()
            ):
                cb_task.cancel()
                with suppress(asyncio.CancelledError):
                    await cb_task
            else:
                cb_queue.put_nowait(None)

            await self._close_transport()
            self._fail_pending(LuxPowerConnectionError("Disconnected"))
            _LOGGER.debug(
                "Disconnected from LuxPower datalogger %s at %s:%s",
                self._datalog,
                self._host,
                self._port,
            )

    def _enqueue_callback[T](self, callback: _Callback[T] | None, arg: T) -> None:
        if callback is not None:
            self._callback_queue.put_nowait((callback, arg))

    async def _callback_loop(
        self, queue: asyncio.Queue[tuple[_Callback[Any], Any] | None]
    ) -> None:
        while self._callback_queue is queue:
            item = await queue.get()
            if item is None:
                return
            callback, arg = item
            try:
                await _invoke_callback(callback, arg)
            except Exception:
                _LOGGER.exception("Unhandled exception in LuxPowerClient callback")

    async def _close_transport(self) -> None:
        writer = self._writer
        self._writer = None
        self._reader = None
        if writer is not None:
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    def _fail_pending(self, exc: Exception) -> None:
        if self._pending is not None:
            _, future = self._pending
            if not future.done():
                future.set_exception(exc)

    async def _reader_loop(self) -> None:
        disconnect_error: Exception | None = None
        try:
            while True:
                assert self._reader is not None
                try:
                    if self._read_timeout > 0:
                        try:
                            chunk = await asyncio.wait_for(
                                self._reader.read(READ_CHUNK_SIZE),
                                timeout=self._read_timeout,
                            )
                        except TimeoutError as err:
                            raise LuxPowerTimeoutError(
                                f"No data received for {self._read_timeout} seconds"
                            ) from err
                    else:
                        chunk = await self._reader.read(READ_CHUNK_SIZE)
                except OSError as err:
                    raise LuxPowerConnectionError(
                        f"TCP read failed from {self._host}:{self._port}: {err}"
                    ) from err

                if not chunk:
                    raise LuxPowerConnectionError("Connection closed by inverter")

                packets = self._decoder.feed(chunk)

                for packet in packets:
                    await self._handle_packet(packet)
        except asyncio.CancelledError:
            if not self._closing:  # pragma: no cover
                raise
            return
        except Exception as err:
            disconnect_error = err
            self._fail_pending(err)
            await self._close_transport()

        if not self._closing:
            self._enqueue_callback(self._on_disconnect, disconnect_error)
            self._callback_queue.put_nowait(None)

    def _complete_pending_translated_reply(
        self,
        expected_req: TranslatedDataPacket,
        packet: TranslatedDataPacket,
        pending_future: asyncio.Future[Packet],
    ) -> None:
        if packet.device_function == DeviceFunction.READ_HOLD:
            self._holdings.update(dict(packet.pairs()))
        elif packet.device_function == DeviceFunction.WRITE_SINGLE:
            expected_value = expected_req.first_u16()
            echoed = packet.first_u16()
            if echoed != expected_value:
                self._holdings.registers.pop(expected_req.register, None)
                pending_future.set_exception(
                    LuxPowerCommandError(
                        f"Failed to set holding register {expected_req.register}: "
                        f"got {echoed}, expected {expected_value}"
                    )
                )
                return
            self._holdings.update({expected_req.register: echoed})
        elif packet.device_function == DeviceFunction.WRITE_MULTI:
            expected_count = len(expected_req.values) // 2
            written = packet.first_u16()
            if written != expected_count:
                for reg in range(
                    expected_req.register, expected_req.register + expected_count
                ):
                    self._holdings.registers.pop(reg, None)
                pending_future.set_exception(
                    LuxPowerCommandError(
                        f"Failed to write {expected_count} holding registers at "
                        f"{expected_req.register}: inverter confirmed {written}"
                    )
                )
                return
            self._holdings.update(dict(expected_req.pairs()))
        pending_future.set_result(packet)

    async def _handle_packet(self, packet: Packet) -> None:
        if packet.datalog != self._datalog:
            _LOGGER.debug(
                "Ignoring packet for datalog %s (expected %s)",
                packet.datalog,
                self._datalog,
            )
            return

        expected_req: Packet | None = None
        pending_future: asyncio.Future[Packet] | None = None
        if self._pending is not None:
            candidate_req, future = self._pending
            if not future.done() and _matches_reply(candidate_req, packet):
                expected_req = candidate_req
                pending_future = future

        if isinstance(packet, HeartbeatPacket):
            if self._heartbeats and self._writer is not None:
                await self._write_frame(packet)
        elif isinstance(packet, TranslatedDataErrorPacket):
            if packet.inverter != self._serial:
                _LOGGER.debug(
                    "Ignoring error packet for inverter %s (expected %s)",
                    packet.inverter,
                    self._serial,
                )
                return
            if pending_future is not None:
                pending_future.set_exception(
                    LuxPowerCommandError(
                        f"Inverter {packet.inverter} returned error function "
                        f"{packet.error_function.name} ({int(packet.error_function)}) "
                        f"for register {packet.register} (code {packet.error_code})"
                    )
                )
            else:
                _LOGGER.debug(
                    "Ignoring unmatched error packet %s for register %d (code %d)",
                    packet.error_function.name,
                    packet.register,
                    packet.error_code,
                )
            return
        elif isinstance(packet, TranslatedDataPacket):
            if packet.inverter != self._serial:
                _LOGGER.debug(
                    "Ignoring packet for inverter %s (expected %s)",
                    packet.inverter,
                    self._serial,
                )
                return
            if pending_future is not None:
                assert isinstance(expected_req, TranslatedDataPacket)
                self._complete_pending_translated_reply(
                    expected_req, packet, pending_future
                )
                return
            if packet.device_function == DeviceFunction.READ_INPUT:
                try:
                    decoded = self._model.decode_input_packet(packet)
                except LuxPowerProtocolError as err:
                    _LOGGER.debug("Skipping non-bank ReadInput packet: %s", err)
                else:
                    merged = self._accumulator.update(decoded)
                    if merged is not None:
                        self._inputs = merged
                        self._enqueue_callback(self._on_input_data, merged)
            elif packet.device_function in (
                DeviceFunction.READ_HOLD,
                DeviceFunction.WRITE_SINGLE,
            ):
                pairs = dict(packet.pairs())
                self._holdings.update(pairs)
                self._enqueue_callback(self._on_holding_update, pairs)
            return

        if pending_future is not None:
            pending_future.set_result(packet)

    async def _write_frame(self, packet: Packet) -> None:
        assert self._writer is not None
        try:
            self._writer.write(build_frame(packet))
            await self._writer.drain()
        except OSError as err:
            raise LuxPowerConnectionError(
                f"Failed to send {type(packet).__name__} to "
                f"{self._host}:{self._port}: {err}"
            ) from err

    async def _send_and_wait_unlocked(self, packet: Packet) -> Packet:
        if not self.connected or self._writer is None:
            raise LuxPowerConnectionError("Client is not connected")

        loop = asyncio.get_running_loop()
        future: asyncio.Future[Packet] = loop.create_future()
        self._pending = (packet, future)
        try:
            await self._write_frame(packet)
            try:
                return await asyncio.wait_for(future, timeout=self._command_timeout)
            except TimeoutError as err:
                raise LuxPowerTimeoutError(
                    f"Timed out waiting for reply to {type(packet).__name__}"
                ) from err
        finally:
            self._pending = None

    async def _send_and_wait(self, packet: Packet) -> Packet:
        async with self._command_lock:
            return await self._send_and_wait_unlocked(packet)

    async def read_input_bank(
        self, register: int, count: int = BANK_REGISTER_COUNT
    ) -> TranslatedDataPacket:
        """Request a block of input registers and return the raw reply packet."""
        packet = TranslatedDataPacket(
            datalog=self._datalog,
            device_function=DeviceFunction.READ_INPUT,
            inverter=self._serial,
            register=register,
            values=struct.pack("<H", count),
        )
        reply = await self._send_and_wait(packet)
        assert isinstance(reply, TranslatedDataPacket)
        return reply

    async def poll_inputs(self) -> InputData:
        """Actively poll all input banks supported by the configured model."""
        accumulator = InputAccumulator(
            required_banks=self._model.capabilities.input_banks
        )
        snapshot: InputData | None = None
        for start_reg, count in self._model.input_bank_ranges():
            reply = await self.read_input_bank(start_reg, count)
            decoded = self._model.decode_input_packet(reply)
            snapshot = accumulator.update(decoded)
        assert snapshot is not None
        self._inputs = snapshot
        return snapshot

    async def _read_holding_unlocked(
        self, register: int, count: int = 1
    ) -> dict[int, int]:
        packet = TranslatedDataPacket(
            datalog=self._datalog,
            device_function=DeviceFunction.READ_HOLD,
            inverter=self._serial,
            register=register,
            values=struct.pack("<H", count),
        )
        reply = await self._send_and_wait_unlocked(packet)
        assert isinstance(reply, TranslatedDataPacket)
        return dict(reply.pairs())

    async def read_holding(
        self, register: int | HoldRegister, count: int = 1
    ) -> dict[int, int]:
        """Read ``count`` holding registers starting at ``register``."""
        async with self._command_lock:
            return await self._read_holding_unlocked(int(register), count)

    async def read_all_holdings(self) -> HoldingState:
        """Read all holding register banks for the configured model."""
        optional_banks = self._model.capabilities.optional_holding_banks
        for start_reg, count in self._model.holding_bank_ranges():
            if start_reg in self._unsupported_holding_banks:
                continue
            try:
                await self.read_holding(start_reg, count)
            except LuxPowerCommandError as err:
                if (
                    start_reg not in optional_banks
                    or start_reg in self._supported_holding_banks
                ):
                    raise
                failures = self._optional_bank_failures.get(start_reg, 0) + 1
                self._optional_bank_failures[start_reg] = failures
                if failures >= UNSUPPORTED_BANK_FAILURE_THRESHOLD:
                    self._unsupported_holding_banks.add(start_reg)
                _LOGGER.debug(
                    "Optional holding bank %d..%d rejected for inverter %s "
                    "(attempt %d/%d): %s",
                    start_reg,
                    start_reg + count - 1,
                    self._serial,
                    failures,
                    UNSUPPORTED_BANK_FAILURE_THRESHOLD,
                    err,
                )
            else:
                self._supported_holding_banks.add(start_reg)
                self._optional_bank_failures.pop(start_reg, None)

        return self._holdings

    async def _write_holding_unlocked(self, register: int, value: int) -> int:
        _validate_u16(register, "register")
        _validate_u16(value, "value")
        packet = TranslatedDataPacket(
            datalog=self._datalog,
            device_function=DeviceFunction.WRITE_SINGLE,
            inverter=self._serial,
            register=register,
            values=struct.pack("<H", value),
        )
        reply = await self._send_and_wait_unlocked(packet)
        assert isinstance(reply, TranslatedDataPacket)
        return reply.first_u16()

    async def write_holding(self, register: int | HoldRegister, value: int) -> int:
        """Write a single holding register and verify the echoed value."""
        async with self._command_lock:
            return await self._write_holding_unlocked(int(register), value)

    async def _write_holding_multi_unlocked(self, register: int, values: bytes) -> None:
        _validate_u16(register, "register")
        if not values or len(values) % 2 != 0:
            raise ValueError("values must be a non-empty even number of bytes")
        packet = TranslatedDataPacket(
            datalog=self._datalog,
            device_function=DeviceFunction.WRITE_MULTI,
            inverter=self._serial,
            register=register,
            values=values,
        )
        await self._send_and_wait_unlocked(packet)

    async def write_holding_multi(
        self, register: int | HoldRegister, values: bytes
    ) -> None:
        """Write multiple consecutive holding registers via ``WRITE_MULTI``."""
        async with self._command_lock:
            await self._write_holding_multi_unlocked(int(register), values)

    async def update_holding_bit(
        self, register: int | HoldRegister, bit: int, enable: bool
    ) -> int:
        """Read-modify-write a single bit in a holding bitmask register."""
        reg = int(register)
        async with self._command_lock:
            current_map = await self._read_holding_unlocked(reg, 1)
            current = self._holdings.registers.get(reg, current_map[reg])
            new_value = (current | bit) if enable else (current & ~bit)
            return await self._write_holding_unlocked(reg, new_value)

    async def set_ac_charge(self, enable: bool) -> int:
        """Enable or disable AC Charge in holding register 21."""
        return await self.update_holding_bit(
            HoldRegister.FUNC_ENABLE_1, int(Register21Bit.AC_CHARGE_EN), enable
        )

    async def set_charge_priority(self, enable: bool) -> int:
        """Enable or disable Charge Priority in holding register 21."""
        return await self.update_holding_bit(
            HoldRegister.FUNC_ENABLE_1, int(Register21Bit.CHARGE_PRIORITY_EN), enable
        )

    async def set_forced_discharge(self, enable: bool) -> int:
        """Enable or disable Forced Discharge in holding register 21."""
        return await self.update_holding_bit(
            HoldRegister.FUNC_ENABLE_1, int(Register21Bit.FORCED_DISCHARGE_EN), enable
        )

    async def set_eps(self, enable: bool) -> int:
        """Enable or disable EPS (off-network) in holding register 21."""
        return await self.update_holding_bit(
            HoldRegister.FUNC_ENABLE_1, int(Register21Bit.EPS_EN), enable
        )

    async def set_feed_in_grid(self, enable: bool) -> int:
        """Enable or disable Feed-in Grid in holding register 21."""
        return await self.update_holding_bit(
            HoldRegister.FUNC_ENABLE_1, int(Register21Bit.FEED_IN_GRID_EN), enable
        )

    async def set_fast_zero_export(self, enable: bool) -> int:
        """Enable or disable Fast Zero Export in holding register 110."""
        return await self.update_holding_bit(
            HoldRegister.FUNC_ENABLE_2, int(Register110Bit.UB_RUN_WITHOUT_GRID), enable
        )

    async def read_time_slot(self, slot_type: TimeSlotType, slot: int) -> TimeSlot:
        """Read a schedule time slot (1..3) directly from the inverter."""
        key = (slot_type, slot)
        if key not in TIME_SLOT_REGISTERS:
            raise ValueError(f"Invalid time slot {slot} for {slot_type}")
        base_reg = TIME_SLOT_REGISTERS[key]
        regs = await self.read_holding(base_reg, TIME_SLOT_REGISTER_COUNT)
        return TimeSlot.from_registers(regs[base_reg], regs[base_reg + 1])

    async def set_time_slot(
        self, slot_type: TimeSlotType, slot: int, time_slot: TimeSlot
    ) -> TimeSlot:
        """Write a schedule time slot (1..3) to its start/end holding registers."""
        key = (slot_type, slot)
        if key not in TIME_SLOT_REGISTERS:
            raise ValueError(f"Invalid time slot {slot} for {slot_type}")
        base_reg = TIME_SLOT_REGISTERS[key]
        start_val, end_val = time_slot.to_registers()
        async with self._command_lock:
            await self._write_holding_unlocked(base_reg, start_val)
            await self._write_holding_unlocked(base_reg + 1, end_val)
        return time_slot

    async def read_param(self, register: int) -> dict[int, int]:
        """Read a datalogger parameter register."""
        packet = ReadParamPacket(datalog=self._datalog, register=register)
        reply = await self._send_and_wait(packet)
        assert isinstance(reply, ReadParamPacket)
        return dict(reply.pairs())

    async def write_param(self, register: int, value: int) -> None:
        """Write a datalogger parameter register and verify a zero reply code."""
        _validate_u16(register, "register")
        _validate_u16(value, "value")
        packet = WriteParamPacket(
            datalog=self._datalog,
            register=register,
            values=struct.pack("<H", value),
        )
        reply = await self._send_and_wait(packet)
        assert isinstance(reply, WriteParamPacket)
        if reply.first_u16() != 0:
            raise LuxPowerCommandError(
                f"Failed to set param register {register}: reply={reply.first_u16()}"
            )

    async def _read_time_unlocked(self) -> datetime:
        regs = await self._read_holding_unlocked(
            int(HoldRegister.TIME_YEAR_MONTH), TIME_REGISTER_COUNT
        )
        raw = struct.pack(
            "<HHH",
            regs[HoldRegister.TIME_YEAR_MONTH],
            regs[HoldRegister.TIME_DAY_HOUR],
            regs[HoldRegister.TIME_MINUTE_SECOND],
        )
        try:
            return datetime(
                year=TIME_YEAR_EPOCH + raw[0],
                month=raw[1],
                day=raw[2],
                hour=raw[3],
                minute=raw[4],
                second=raw[5],
            )
        except ValueError as err:
            raise LuxPowerProtocolError(
                f"Invalid inverter RTC registers {raw.hex()}: {err}"
            ) from err

    async def read_time(self) -> datetime:
        """Read the inverter RTC clock from holding registers 12..14."""
        async with self._command_lock:
            return await self._read_time_unlocked()

    async def sync_time(
        self,
        now: datetime | None = None,
        *,
        drift_threshold_seconds: int = DEFAULT_TIME_DRIFT_SECONDS,
    ) -> bool:
        """Synchronize inverter clock if drift exceeds ``drift_threshold_seconds``."""
        target = (now if now is not None else datetime.now()).replace(tzinfo=None)
        async with self._command_lock:
            try:
                inverter_dt = await self._read_time_unlocked()
            except LuxPowerProtocolError as err:
                _LOGGER.warning(
                    "Inverter %s reported invalid RTC time (%s); forcing time sync",
                    self._serial,
                    err,
                )
            else:
                if (
                    abs((inverter_dt - target).total_seconds())
                    <= drift_threshold_seconds
                ):
                    return False

            payload = bytes(
                (
                    target.year - TIME_YEAR_EPOCH,
                    target.month,
                    target.day,
                    target.hour,
                    target.minute,
                    target.second,
                )
            )
            await self._write_holding_multi_unlocked(
                int(HoldRegister.TIME_YEAR_MONTH), payload
            )
            return True
