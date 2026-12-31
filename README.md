# pyluxpower

Async Python library for local TCP communication with LuxPower inverters.

## Installation

```bash
pip install pyluxpower
```

## Quick Start

```python
import asyncio
from pyluxpower import LXP6KHybridModel, LuxPowerClient


async def main() -> None:
    async with (
        LuxPowerClient(
            host="192.168.1.100",
            datalog="2222222222",
            serial="5555555555",
            model=LXP6KHybridModel(),
            heartbeats=True,  # Set True if disconnected from LuxPower cloud; False if cloud is active
        ) as client
    ):
        data = await client.poll_inputs()
        print(f"Status: {data.status_text}, SoC: {data.soc}%, PV: {data.p_pv}W")


asyncio.run(main())
```

## Heartbeat Configuration (`heartbeats`)

- **`heartbeats=True`**: Required when the inverter is **disconnected from the manufacturer's cloud**. Without heartbeat replies, the inverter stops streaming telemetry packets.
- **`heartbeats=False`**: Use when the inverter **remains connected to the LuxPower cloud** so the cloud server handles heartbeats and duplicate commands are avoided.

## Connection Lifecycle & Reconnection

`LuxPowerClient` does **not** run an internal auto-reconnect loop: reconnection strategy and backoff are intentionally left to the caller (for example, via the `on_disconnect` callback or a Home Assistant `DataUpdateCoordinator`). Timeouts are configurable via `connect_timeout` (default `10.0s`), `command_timeout` (default `10.0s`), and `read_timeout` (default `900.0s`, set `0` to disable).

The `on_input_data` and `on_holding_update` callbacks are invoked **only** for spontaneous inverter packets, not for replies to active `poll_inputs()`, `read_*()`, or `write_*()` requests (which return results directly and still update `client.inputs` / `client.holdings`). Calling `connect()` resets both in-memory caches so stale values from a previous TCP session are never retained.

In `read_all_holdings()`, required holding register banks (`0..199`) and any bank that has previously succeeded in the active TCP session always propagate `LuxPowerCommandError` immediately so transient rejections never leave cached values silently stale. Only unconfirmed optional banks declared in `model.capabilities.optional_holding_banks` (currently bank `200..239`) are tolerated: after 2 consecutive rejections (`UNSUPPORTED_BANK_FAILURE_THRESHOLD`), the bank is marked unsupported for the remainder of the session, exposed via the read-only `client.unsupported_holding_banks` property, and reset on the next `connect()`. Transport and timeout errors (`LuxPowerConnectionError`, `LuxPowerTimeoutError`) are always propagated.

## Development

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
```

## License

MIT

## Credits
The library is based on the work done by Chris Elsworth and his https://github.com/celsworth/lxp-bridge 
