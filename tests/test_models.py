"""Tests for inverter model profiles and capability mapping."""

import pytest

from pyluxpower.const import DeviceFunction
from pyluxpower.exceptions import LuxPowerProtocolError
from pyluxpower.models import (
    GenericLXPModel,
    InverterCapabilities,
    LXP6KHybridModel,
    get_inverter_model,
)
from pyluxpower.packets import TranslatedDataPacket
from pyluxpower.registers import (
    InputBank1,
    InputBank2,
    InputBank3,
    InputBank4,
    InputData,
)


def test_model_registry_and_capabilities() -> None:
    lxp6k = get_inverter_model("lxp_6k_hybrid")
    assert isinstance(lxp6k, LXP6KHybridModel)
    assert lxp6k.capabilities.pv_strings == 2
    assert lxp6k.capabilities.phases == 1
    assert lxp6k.capabilities.has_generator is False
    assert lxp6k.input_bank_ranges() == [(0, 40), (40, 40), (80, 40)]
    assert lxp6k.holding_bank_ranges() == [
        (0, 40),
        (40, 40),
        (80, 40),
        (120, 40),
        (160, 40),
        (200, 40),
    ]

    generic = get_inverter_model("generic")
    assert isinstance(generic, GenericLXPModel)
    assert generic.input_bank_ranges() == [(0, 40), (40, 40), (80, 40), (120, 40)]

    with pytest.raises(ValueError, match="Unknown inverter model"):
        get_inverter_model("unknown_model")


def test_inverter_capabilities_positional_backward_compat() -> None:
    caps = InverterCapabilities(
        2, 1, True, False, False, 6000, (1, 2, 3), (0, 40), 10.0
    )
    assert caps.current_scale == 10.0
    assert caps.optional_holding_banks == ()


def test_decode_input_packet_dispatch() -> None:
    model = LXP6KHybridModel()

    p1 = TranslatedDataPacket(
        "2222222222", DeviceFunction.READ_INPUT, "5555555555", 0, b"\x00" * 80
    )
    p2 = TranslatedDataPacket(
        "2222222222", DeviceFunction.READ_INPUT, "5555555555", 40, b"\x00" * 80
    )
    p3 = TranslatedDataPacket(
        "2222222222", DeviceFunction.READ_INPUT, "5555555555", 80, b"\x00" * 80
    )
    p4 = TranslatedDataPacket(
        "2222222222", DeviceFunction.READ_INPUT, "5555555555", 120, b"\x00" * 80
    )
    p_all = TranslatedDataPacket(
        "2222222222", DeviceFunction.READ_INPUT, "5555555555", 0, b"\x00" * 254
    )

    assert isinstance(model.decode_input_packet(p1), InputBank1)
    assert isinstance(model.decode_input_packet(p2), InputBank2)
    assert isinstance(model.decode_input_packet(p3), InputBank3)
    assert isinstance(model.decode_input_packet(p4), InputBank4)
    assert isinstance(model.decode_input_packet(p_all), InputData)

    with pytest.raises(LuxPowerProtocolError, match="Expected READ_INPUT"):
        model.decode_input_packet(
            TranslatedDataPacket(
                "2222222222", DeviceFunction.READ_HOLD, "5555555555", 0, b"\x00\x01"
            )
        )

    with pytest.raises(LuxPowerProtocolError, match="Unhandled ReadInput packet"):
        model.decode_input_packet(
            TranslatedDataPacket(
                "2222222222", DeviceFunction.READ_INPUT, "5555555555", 127, b"\x00" * 10
            )
        )
