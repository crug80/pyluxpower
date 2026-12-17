"""Inverter model definitions and capability profiles."""

from dataclasses import dataclass

from pyluxpower.const import DeviceFunction
from pyluxpower.exceptions import LuxPowerProtocolError
from pyluxpower.packets import TranslatedDataPacket
from pyluxpower.registers import (
    InputBank1,
    InputBank2,
    InputBank3,
    InputBank4,
    InputData,
    parse_input_all,
)

_INPUT_BANK_RANGES: dict[int, tuple[int, int]] = {
    1: (0, 40),
    2: (40, 40),
    3: (80, 40),
    4: (120, 40),
}


@dataclass(frozen=True)
class InverterCapabilities:
    """Hardware and protocol capabilities for a LuxPower inverter model."""

    pv_strings: int
    phases: int
    has_eps: bool
    has_split_phase_eps: bool
    has_generator: bool
    max_power_w: int | None
    input_banks: tuple[int, ...]
    holding_banks: tuple[int, ...]
    current_scale: float = 100.0


class BaseInverterModel:
    """Base inverter profile providing shared register decoding and bank mapping."""

    model_id: str = "base"
    display_name: str = "Base LuxPower"
    capabilities: InverterCapabilities

    def input_bank_ranges(self) -> list[tuple[int, int]]:
        """Return ``(start_register, count)`` tuples for input banks to poll."""
        return [_INPUT_BANK_RANGES[bank] for bank in self.capabilities.input_banks]

    def holding_bank_ranges(self) -> list[tuple[int, int]]:
        """Return ``(start_register, count)`` tuples for holding register banks."""
        return [(start_reg, 40) for start_reg in self.capabilities.holding_banks]

    def decode_input_packet(
        self, packet: TranslatedDataPacket
    ) -> InputBank1 | InputBank2 | InputBank3 | InputBank4 | InputData:
        """Decode an incoming ``READ_INPUT`` packet according to model capabilities."""
        if packet.device_function != DeviceFunction.READ_INPUT:
            raise LuxPowerProtocolError(
                f"Expected READ_INPUT packet, got {packet.device_function}"
            )

        scale = self.capabilities.current_scale
        length = len(packet.values)
        if packet.register == 0 and length >= 240:
            return parse_input_all(packet.values, current_scale=scale)
        if packet.register == 0 and length == 80:
            return InputBank1.from_bytes(packet.values)
        if packet.register == 40 and length == 80:
            return InputBank2.from_bytes(packet.values)
        if packet.register == 80 and length == 80:
            return InputBank3.from_bytes(packet.values, current_scale=scale)
        if packet.register == 120 and length == 80:
            return InputBank4.from_bytes(packet.values)

        raise LuxPowerProtocolError(
            f"Unhandled ReadInput packet: register={packet.register}, len={length}"
        )


class LXP6KHybridModel(BaseInverterModel):
    """Profile for the LuxPower LXP 6K Hybrid single-phase inverter."""

    model_id = "lxp_6k_hybrid"
    display_name = "LXP 6K Hybrid"
    capabilities = InverterCapabilities(
        pv_strings=2,
        phases=1,
        has_eps=True,
        has_split_phase_eps=False,
        has_generator=False,
        max_power_w=6000,
        input_banks=(1, 2, 3),
        holding_banks=(0, 40, 80, 120, 160, 200),
        current_scale=100.0,
    )


class GenericLXPModel(BaseInverterModel):
    """Fallback superset profile covering 3-phase, split-phase EPS, and generator."""

    model_id = "generic"
    display_name = "Generic LuxPower"
    capabilities = InverterCapabilities(
        pv_strings=3,
        phases=3,
        has_eps=True,
        has_split_phase_eps=True,
        has_generator=True,
        max_power_w=None,
        input_banks=(1, 2, 3, 4),
        holding_banks=(0, 40, 80, 120, 160, 200),
        current_scale=100.0,
    )


INVERTER_MODELS: dict[str, type[BaseInverterModel]] = {
    LXP6KHybridModel.model_id: LXP6KHybridModel,
    GenericLXPModel.model_id: GenericLXPModel,
}


def get_inverter_model(model_id: str) -> BaseInverterModel:
    """Instantiate an inverter model profile from its ``model_id``."""
    model_cls = INVERTER_MODELS.get(model_id)
    if model_cls is None:
        raise ValueError(f"Unknown inverter model: {model_id!r}")
    return model_cls()
