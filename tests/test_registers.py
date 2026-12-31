"""Tests for input/holding register decoding, bitfields, and time slots."""

import struct

import pytest

from pyluxpower.const import (
    HoldRegister,
    TimeSlotType,
    decode_active_faults,
    decode_active_warnings,
    decode_fault_code,
    decode_status,
    decode_warning_code,
)
from pyluxpower.exceptions import LuxPowerProtocolError
from pyluxpower.packets import TranslatedDataPacket, parse_frame
from pyluxpower.registers import (
    HoldingState,
    InputAccumulator,
    InputBank1,
    InputBank2,
    InputBank3,
    InputBank4,
    InputData,
    Register21Flags,
    Register110Flags,
    TimeSlot,
    parse_input_all,
)

# Real fixtures captured from lxp-bridge integration_tests/fixtures/
READ_INPUTS_0_TO_39_PACKET = bytes(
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
        16,
        0,
        0,
        0,
        0,
        0,
        2,
        0,
        16,
        2,
        83,
        0,
        0,
        47,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        2,
        37,
        9,
        1,
        1,
        4,
        0,
        140,
        19,
        246,
        1,
        0,
        0,
        231,
        0,
        232,
        3,
        37,
        9,
        0,
        0,
        64,
        0,
        140,
        19,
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
        22,
        0,
        22,
        0,
        21,
        0,
        22,
        0,
        0,
        0,
        0,
        0,
        222,
        0,
        66,
        14,
        129,
        12,
        36,
        144,
    ]
)

READ_INPUTS_40_TO_79_PACKET = bytes(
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
        40,
        0,
        80,
        174,
        164,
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
        242,
        193,
        0,
        0,
        79,
        232,
        0,
        0,
        206,
        248,
        0,
        0,
        233,
        235,
        0,
        0,
        0,
        0,
        0,
        0,
        74,
        39,
        0,
        0,
        194,
        140,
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
        28,
        0,
        27,
        0,
        27,
        0,
        0,
        0,
        0,
        0,
        84,
        206,
        236,
        4,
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
        55,
        53,
    ]
)

READ_INPUTS_80_TO_119_PACKET = bytes(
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
        80,
        0,
        80,
        17,
        0,
        200,
        25,
        200,
        25,
        23,
        2,
        144,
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
        15,
        2,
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
        57,
        50,
        57,
        50,
        48,
        48,
        54,
        48,
        54,
        51,
        237,
        73,
    ]
)


def test_decode_real_bank_fixtures() -> None:
    pkt1 = parse_frame(READ_INPUTS_0_TO_39_PACKET)
    pkt2 = parse_frame(READ_INPUTS_40_TO_79_PACKET)
    pkt3 = parse_frame(READ_INPUTS_80_TO_119_PACKET)
    assert isinstance(pkt1, TranslatedDataPacket)
    assert isinstance(pkt2, TranslatedDataPacket)
    assert isinstance(pkt3, TranslatedDataPacket)

    b1 = InputBank1.from_bytes(pkt1.values)
    assert b1.status == 16
    assert b1.v_pv_1 == 0.0
    assert b1.v_pv_2 == 0.0
    assert b1.v_pv_3 == 0.2
    assert b1.v_bat == 52.8
    assert b1.soc == 83
    assert b1.soh == 0
    assert b1.p_pv == 0
    assert b1.p_charge == 0
    assert b1.p_discharge == 512
    assert b1.p_battery == -512
    assert b1.v_ac_r == 234.1
    assert b1.v_ac_s == 25.7
    assert b1.v_ac_t == 0.4
    assert b1.f_ac == 50.04
    assert b1.p_inv == 502
    assert b1.p_rec == 0
    assert b1.pf == 1.0
    assert b1.v_eps_r == 234.1
    assert b1.v_eps_s == 0.0
    assert b1.v_eps_t == 6.4
    assert b1.f_eps == 50.04
    assert b1.p_eps == 0
    assert b1.s_eps == 0
    assert b1.p_to_grid == 0
    assert b1.p_to_user == 0
    assert b1.p_grid == 0
    assert b1.e_pv_day == 0.0
    assert b1.e_inv_day == 2.2
    assert b1.e_rec_day == 2.2
    assert b1.e_chg_day == 2.1
    assert b1.e_dischg_day == 2.2
    assert b1.e_eps_day == 0.0
    assert b1.e_to_grid_day == 0.0
    assert b1.e_to_user_day == 22.2
    assert b1.v_bus_1 == 365.0
    assert b1.v_bus_2 == 320.1

    b2 = InputBank2.from_bytes(pkt2.values)
    assert b2.e_pv_all == 4215.8
    assert b2.e_pv_all_1 == 4215.8
    assert b2.e_pv_all_2 == 0.0
    assert b2.e_pv_all_3 == 0.0
    assert b2.e_inv_all == 4965.0
    assert b2.e_rec_all == 5947.1
    assert b2.e_chg_all == 6369.4
    assert b2.e_dischg_all == 6039.3
    assert b2.e_eps_all == 0.0
    assert b2.e_to_grid_all == 1005.8
    assert b2.e_to_user_all == 10157.0
    assert b2.t_inner == 28
    assert b2.t_rad_1 == 27
    assert b2.t_rad_2 == 27
    assert b2.t_bat == 0
    assert b2.runtime == 82628180

    b3 = InputBank3.from_bytes(pkt3.values)
    assert b3.max_chg_curr == 660.0
    assert b3.max_dischg_curr == 660.0
    assert b3.charge_volt_ref == 53.5
    assert b3.dischg_cut_volt == 40.0
    assert b3.vbat_inv == 52.7

    b3_legacy = InputBank3.from_bytes(pkt3.values, current_scale=100.0)
    assert b3_legacy.max_chg_curr == 66.0
    assert b3_legacy.max_dischg_curr == 66.0

    # Raw 1500 -> 150.0 A verified against LXP 6K Hybrid BMS screenshot
    raw_150a = bytearray(80)
    struct.pack_into("<HH", raw_150a, 2, 1500, 1500)
    b3_150a = InputBank3.from_bytes(bytes(raw_150a))
    assert b3_150a.max_chg_curr == 150.0
    assert b3_150a.max_dischg_curr == 150.0


def test_parse_input_all_254_bytes() -> None:
    pkt1 = parse_frame(READ_INPUTS_0_TO_39_PACKET)
    pkt2 = parse_frame(READ_INPUTS_40_TO_79_PACKET)
    pkt3 = parse_frame(READ_INPUTS_80_TO_119_PACKET)
    assert isinstance(pkt1, TranslatedDataPacket)
    assert isinstance(pkt2, TranslatedDataPacket)
    assert isinstance(pkt3, TranslatedDataPacket)

    bank4_partial = struct.pack("<HHHHHI", 0, 2300, 5000, 1200, 35, 1234)
    combined = pkt1.values + pkt2.values + pkt3.values + bank4_partial
    assert len(combined) == 254

    data = parse_input_all(combined)
    assert data.status == 16
    assert data.status_text == "Battery On-grid"
    assert data.fault_text == "OK"
    assert data.warning_text == "OK"
    assert data.active_faults == []
    assert data.active_warnings == []
    assert data.e_pv_all == 4215.8
    assert data.max_chg_curr == 660.0
    assert data.v_gen == 230.0
    assert data.f_gen == 50.0
    assert data.p_gen == 1200
    assert data.e_gen_day == 3.5
    assert data.e_gen_all == 123.4
    assert data.v_eps_l1 is None


def test_input_bank4_full_and_errors() -> None:
    full_bank4 = (
        struct.pack(
            "<HHHHHIHHHHHHHHII",
            0,
            2400,
            6000,
            500,
            12,
            345,
            1201,
            1202,
            100,
            200,
            110,
            220,
            15,
            25,
            400,
            500,
        )
        + b"\x00" * 42
    )
    b4 = InputBank4.from_bytes(full_bank4)
    assert b4.v_gen == 240.0
    assert b4.f_gen == 60.0
    assert b4.v_eps_l1 == 120.1
    assert b4.v_eps_l2 == 120.2
    assert b4.p_eps_l1 == 100
    assert b4.p_eps_l2 == 200
    assert b4.s_eps_l1 == 110
    assert b4.s_eps_l2 == 220
    assert b4.e_eps_l1_day == 1.5
    assert b4.e_eps_l2_day == 2.5
    assert b4.e_eps_l1_all == 40.0
    assert b4.e_eps_l2_all == 50.0

    with pytest.raises(LuxPowerProtocolError):
        InputBank1.from_bytes(b"\x00" * 79)
    with pytest.raises(LuxPowerProtocolError):
        InputBank2.from_bytes(b"\x00" * 79)
    with pytest.raises(LuxPowerProtocolError):
        InputBank3.from_bytes(b"\x00" * 79)
    with pytest.raises(LuxPowerProtocolError):
        InputBank4.from_bytes(b"\x00" * 13)
    with pytest.raises(LuxPowerProtocolError):
        parse_input_all(b"\x00" * 239)


def test_input_accumulator_3_and_4_banks() -> None:
    pkt1 = parse_frame(READ_INPUTS_0_TO_39_PACKET)
    pkt2 = parse_frame(READ_INPUTS_40_TO_79_PACKET)
    pkt3 = parse_frame(READ_INPUTS_80_TO_119_PACKET)
    assert isinstance(pkt1, TranslatedDataPacket)
    assert isinstance(pkt2, TranslatedDataPacket)
    assert isinstance(pkt3, TranslatedDataPacket)

    b1 = InputBank1.from_bytes(pkt1.values)
    b2 = InputBank2.from_bytes(pkt2.values)
    b3 = InputBank3.from_bytes(pkt3.values)
    b4 = InputBank4.from_bytes(b"\x00" * 14)

    acc3 = InputAccumulator(required_banks=(1, 2, 3))
    assert acc3.update(b1) is None
    assert acc3.update(b2) is None
    merged = acc3.update(b3)
    assert isinstance(merged, InputData)
    assert merged.v_gen is None

    # Second cycle with distinct values must not emit partial/mixed snapshots
    raw_b1_c2 = bytearray(80)
    struct.pack_into("<H", raw_b1_c2, 0, 0x05)
    struct.pack_into("<B", raw_b1_c2, 10, 42)
    b1_c2 = InputBank1.from_bytes(bytes(raw_b1_c2))

    raw_b2_c2 = bytearray(80)
    struct.pack_into("<I", raw_b2_c2, 0, 999)
    b2_c2 = InputBank2.from_bytes(bytes(raw_b2_c2))

    raw_b3_c2 = bytearray(80)
    struct.pack_into("<H", raw_b3_c2, 2, 500)
    b3_c2 = InputBank3.from_bytes(bytes(raw_b3_c2))

    assert acc3.update(b1_c2) is None
    assert acc3.update(b2_c2) is None
    merged_c2 = acc3.update(b3_c2)
    assert merged_c2 is not None
    assert merged_c2.status == 0x05
    assert merged_c2.soc == 42
    assert merged_c2.e_pv_all_1 == 99.9
    assert merged_c2.max_chg_curr == 50.0
    assert merged_c2.v_gen is None

    # Optional bank 4 in one cycle must not leak into the next cycle
    assert acc3.update(b4) is None
    assert acc3.update(b1) is None
    assert acc3.update(b2) is None
    merged_with_opt4 = acc3.update(b3)
    assert merged_with_opt4 is not None
    assert merged_with_opt4.v_gen == 0.0
    assert acc3.update(b1_c2) is None
    assert acc3.update(b2_c2) is None
    merged_next = acc3.update(b3_c2)
    assert merged_next is not None
    assert merged_next.v_gen is None

    # ReadInputAll (InputData) clears any pending partial banks
    assert acc3.update(b1) is None
    assert acc3.update(merged) == merged
    assert acc3.update(b2_c2) is None
    assert acc3.update(b3_c2) is None

    acc4 = InputAccumulator(required_banks=(1, 2, 3, 4))
    assert acc4.update(b1) is None
    assert acc4.update(b2) is None
    assert acc4.update(b3) is None
    merged4 = acc4.update(b4)
    assert merged4 is not None
    assert merged4.v_gen == 0.0
    assert acc4.update(b1_c2) is None
    assert acc4.update(b2_c2) is None
    assert acc4.update(b3_c2) is None
    assert acc4.update(b4) is not None


def test_status_fault_warning_decoders() -> None:
    assert decode_status(0x00) == "Standby"
    assert decode_status(0xFF) == "Unknown"

    assert decode_warning_code(0) == "OK"
    assert decode_warning_code(1 << 16) == "W016: Grid power outage"
    assert decode_active_warnings((1 << 0) | (1 << 9)) == [
        "W000: Battery communication failure",
        "W009: Fan stuck",
    ]

    assert decode_fault_code(0) == "OK"
    assert decode_fault_code(1 << 2) == "E002: BatOnMosFail"
    assert decode_active_faults((1 << 1) | (1 << 3)) == [
        "E001: Model fault",
        "E003: CT Fail",
    ]


def test_bitflags_timeslot_and_holding_state() -> None:
    f21 = Register21Flags.from_u16((1 << 7) | (1 << 10) | (1 << 11))
    assert f21.ac_charge_en is True
    assert f21.forced_discharge_en is True
    assert f21.charge_priority_en is True
    assert f21.eps_en is False

    f110 = Register110Flags.from_u16(0b101)
    assert f110.ub_pv_grid_off_en is True
    assert f110.ub_run_without_grid is False
    assert f110.fast_zero_export_en is False
    assert f110.ub_micro_grid_en is True
    assert Register110Flags.from_u16(0b010).fast_zero_export_en is True

    assert int(HoldRegister.FEED_IN_GRID_POWER_PERCENT) == 103
    assert int(HoldRegister.AC_CHARGE_START_BATTERY_VOLTAGE) == 158
    assert int(HoldRegister.AC_CHARGE_END_BATTERY_VOLTAGE) == 159

    slot = TimeSlot.from_str("01:30-05:45")
    assert slot.format() == "01:30-05:45"
    r1, r2 = slot.to_registers()
    assert TimeSlot.from_registers(r1, r2) == slot

    for bad_slot in ("24:00-01:00", "00:60-01:00", "invalid", "12:00-bad"):
        with pytest.raises(ValueError):
            TimeSlot.from_str(bad_slot)

    with pytest.raises(LuxPowerProtocolError):
        TimeSlot.from_bytes(b"\x00\x01")

    with pytest.raises(LuxPowerProtocolError) as exc_info:
        TimeSlot.from_registers(0xFFFF, 0xFFFF)
    assert isinstance(exc_info.value.__cause__, ValueError)

    invalid_slot_state = HoldingState({68: 0xFFFF, 69: 0xFFFF})
    with pytest.raises(LuxPowerProtocolError) as exc_info:
        invalid_slot_state.get_time_slot(TimeSlotType.AC_CHARGE, 1)
    assert isinstance(exc_info.value.__cause__, ValueError)

    state = HoldingState()
    assert state.get(21) is None
    assert state.register_21_flags() is None
    assert state.register_110_flags() is None
    assert state.get_time_slot(TimeSlotType.AC_CHARGE, 1) is None

    state.update({21: 1 << 7, 110: 1 << 1, 68: r1, 69: r2})
    assert state.get(21) == 1 << 7
    assert state.register_21_flags() is not None
    assert state.register_110_flags() is not None
    assert state.get_time_slot(TimeSlotType.AC_CHARGE, 1) == slot

    with pytest.raises(ValueError, match="Invalid time slot"):
        state.get_time_slot(TimeSlotType.AC_CHARGE, 4)
