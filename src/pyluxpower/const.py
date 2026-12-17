"""Protocol constants, enums, and status/fault/warning lookup tables."""

from enum import IntEnum, IntFlag, StrEnum

FRAME_PREFIX = b"\xa1\x1a"
DEFAULT_PORT = 8000
DEFAULT_COMMAND_TIMEOUT = 10.0
DEFAULT_READ_TIMEOUT = 900.0
SERIAL_LENGTH = 10


class TcpFunction(IntEnum):
    """Top-level TCP frame function codes."""

    HEARTBEAT = 193
    TRANSLATED_DATA = 194
    READ_PARAM = 195
    WRITE_PARAM = 196


class DeviceFunction(IntEnum):
    """Inner Modbus-like device function codes carried in TranslatedData."""

    READ_HOLD = 3
    READ_INPUT = 4
    WRITE_SINGLE = 6
    WRITE_MULTI = 16


class DeviceErrorFunction(IntEnum):
    """Error function codes returned by the inverter when a command fails."""

    READ_HOLD_ERROR = 131
    READ_INPUT_ERROR = 132
    WRITE_SINGLE_ERROR = 134
    WRITE_MULTI_ERROR = 144


class HoldRegister(IntEnum):
    """Known holding register addresses."""

    TIME_YEAR_MONTH = 12
    TIME_DAY_HOUR = 13
    TIME_MINUTE_SECOND = 14
    FUNC_ENABLE_1 = 21
    CHARGE_POWER_PERCENT_CMD = 64
    DISCHG_POWER_PERCENT_CMD = 65
    AC_CHARGE_POWER_CMD = 66
    AC_CHARGE_SOC_LIMIT = 67
    CHARGE_PRIORITY_POWER_CMD = 74
    CHARGE_PRIORITY_SOC_LIMIT = 75
    FORCED_DISCHG_POWER_CMD = 82
    FORCED_DISCHG_SOC_LIMIT = 83
    DISCHG_CUT_OFF_SOC_EOD = 105
    FUNC_ENABLE_2 = 110
    EPS_DISCHG_CUTOFF_SOC_EOD = 125
    AC_CHARGE_START_SOC_LIMIT = 160
    AC_CHARGE_END_SOC_LIMIT = 161


class Register21Bit(IntFlag):
    """Bitmask flags for holding register 21."""

    EPS_EN = 1 << 0
    OVF_LOAD_DERATE_EN = 1 << 1
    DRMS_EN = 1 << 2
    LVRT_EN = 1 << 3
    ANTI_ISLAND_EN = 1 << 4
    NEUTRAL_DETECT_EN = 1 << 5
    GRID_ON_POWER_SS_EN = 1 << 6
    AC_CHARGE_EN = 1 << 7
    SW_SEAMLESS_EN = 1 << 8
    SET_TO_STANDBY = 1 << 9
    FORCED_DISCHARGE_EN = 1 << 10
    CHARGE_PRIORITY_EN = 1 << 11
    ISO_EN = 1 << 12
    GFCI_EN = 1 << 13
    DCI_EN = 1 << 14
    FEED_IN_GRID_EN = 1 << 15


class Register110Bit(IntFlag):
    """Bitmask flags for holding register 110."""

    UB_PV_GRID_OFF_EN = 1 << 0
    UB_RUN_WITHOUT_GRID = 1 << 1
    UB_MICRO_GRID_EN = 1 << 2


class TimeSlotType(StrEnum):
    """Supported inverter schedule time-slot categories."""

    AC_CHARGE = "ac_charge"
    AC_FIRST = "ac_first"
    CHARGE_PRIORITY = "charge_priority"
    FORCED_DISCHARGE = "forced_discharge"


TIME_SLOT_REGISTERS: dict[tuple[TimeSlotType, int], int] = {
    (TimeSlotType.AC_CHARGE, 1): 68,
    (TimeSlotType.AC_CHARGE, 2): 70,
    (TimeSlotType.AC_CHARGE, 3): 72,
    (TimeSlotType.CHARGE_PRIORITY, 1): 76,
    (TimeSlotType.CHARGE_PRIORITY, 2): 78,
    (TimeSlotType.CHARGE_PRIORITY, 3): 80,
    (TimeSlotType.FORCED_DISCHARGE, 1): 84,
    (TimeSlotType.FORCED_DISCHARGE, 2): 86,
    (TimeSlotType.FORCED_DISCHARGE, 3): 88,
    (TimeSlotType.AC_FIRST, 1): 152,
    (TimeSlotType.AC_FIRST, 2): 154,
    (TimeSlotType.AC_FIRST, 3): 156,
}

STATUS_MAP: dict[int, str] = {
    0x00: "Standby",
    0x02: "FW Updating",
    0x04: "PV On-grid",
    0x08: "PV Charge",
    0x0C: "PV Charge On-grid",
    0x10: "Battery On-grid",
    0x11: "Bypass",
    0x14: "PV & Battery On-grid",
    0x19: "PV Charge + Bypass",
    0x20: "AC Charge",
    0x28: "PV & AC Charge",
    0x40: "Battery Off-grid",
    0x80: "PV Off-grid",
    0xC0: "PV & Battery Off-grid",
    0x88: "PV Charge Off-grid",
}

WARNING_BITS: tuple[str, ...] = (
    "W000: Battery communication failure",
    "W001: AFCI communication failure",
    "W002: AFCI high",
    "W003: Meter communication failure",
    "W004: Both charge and discharge forbidden by battery",
    "W005: Auto test failed",
    "W006: Reserved",
    "W007: LCD communication failure",
    "W008: FW version mismatch",
    "W009: Fan stuck",
    "W010: Reserved",
    "W011: Parallel number out of range",
    "W012: Bat On Mos",
    "W013: Overtemperature (NTC reading is too high)",
    "W014: Reserved",
    "W015: Battery reverse connection",
    "W016: Grid power outage",
    "W017: Grid voltage out of range",
    "W018: Grid frequency out of range",
    "W019: Reserved",
    "W020: PV insulation low",
    "W021: Leakage current high",
    "W022: DCI high",
    "W023: PV short",
    "W024: Reserved",
    "W025: Battery voltage high",
    "W026: Battery voltage low",
    "W027: Battery open circuit",
    "W028: EPS overload",
    "W029: EPS voltage high",
    "W030: Meter reverse connection",
    "W031: DCV high",
)

FAULT_BITS: tuple[str, ...] = (
    "E000: Internal communication fault 1",
    "E001: Model fault",
    "E002: BatOnMosFail",
    "E003: CT Fail",
    "E004: Reserved",
    "E005: Reserved",
    "E006: Reserved",
    "E007: Reserved",
    "E008: CAN communication error in parallel system",
    "E009: master lost in parallel system",
    "E010: multiple master units in parallel system",
    "E011: AC input inconsistent in parallel system",
    "E012: UPS short",
    "E013: Reverse current on UPS output",
    "E014: Bus short",
    "E015: Phase error in three phase system",
    "E016: Relay check fault",
    "E017: Internal communication fault 2",
    "E018: Internal communication fault 3",
    "E019: Bus voltage high",
    "E020: EPS connection fault",
    "E021: PV voltage high",
    "E022: Over current protection",
    "E023: Neutral fault",
    "E024: PV short",
    "E025: Radiator temperature over range",
    "E026: Internal fault",
    "E027: Sample inconsistent between Main CPU and redundant CPU",
    "E028: Reserved",
    "E029: Reserved",
    "E030: Reserved",
    "E031: Internal communication fault 4",
)


def decode_status(status: int) -> str:
    """Return human-readable inverter operating status string."""
    return STATUS_MAP.get(status, "Unknown")


def decode_active_warnings(value: int) -> list[str]:
    """Return all active warning descriptions for the 32-bit ``warning_code`` mask."""
    return [desc for idx, desc in enumerate(WARNING_BITS) if value & (1 << idx)]


def decode_warning_code(value: int) -> str:
    """Return ``'OK'`` if ``value == 0`` or the first active warning description."""
    active = decode_active_warnings(value)
    return active[0] if active else "OK"


def decode_active_faults(value: int) -> list[str]:
    """Return all active fault descriptions for the 32-bit ``fault_code`` mask."""
    return [desc for idx, desc in enumerate(FAULT_BITS) if value & (1 << idx)]


def decode_fault_code(value: int) -> str:
    """Return ``'OK'`` if ``value == 0`` or the first active fault description."""
    active = decode_active_faults(value)
    return active[0] if active else "OK"
