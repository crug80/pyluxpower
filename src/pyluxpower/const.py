"""Protocol constants, enums, and status/fault/warning lookup tables."""

from enum import IntEnum, IntFlag, StrEnum

FRAME_PREFIX = b"\xa1\x1a"
DEFAULT_PORT = 8000
DEFAULT_CONNECT_TIMEOUT = 10.0
DEFAULT_COMMAND_TIMEOUT = 10.0
DEFAULT_READ_TIMEOUT = 900.0
SERIAL_LENGTH = 10

# Wire protocol and framing geometry
PROTOCOL_V1 = 1
PROTOCOL_V2 = 2
FRAME_PREFIX_LEN = 6
FRAME_HEADER_LEN = 18
FRAME_HEADER_BODY_LEN = 12
FRAME_RESERVED_BYTE = 1
CRC_LEN = 2
REGISTER_BYTE_LEN = 2
PACKET_SOURCE_CLIENT = 0
PACKET_SOURCE_INVERTER = 1

HEARTBEAT_FRAME_LEN = 19
HEARTBEAT_BODY = b"\x00"
READ_PARAM_REQ_LEN = 20
READ_PARAM_V1_MIN_LEN = 22
READ_PARAM_V2_MIN_LEN = 24
WRITE_PARAM_REPLY_MIN_LEN = 21
WRITE_PARAM_REQ_MIN_LEN = 24
TRANSLATED_DATA_MIN_LEN = 38
TRANSLATED_DATA_HEADER_OFFSET = 20

# Client & RTC constants
READ_CHUNK_SIZE = 4096
DEFAULT_TIME_DRIFT_SECONDS = 120
TIME_REGISTER_COUNT = 3
TIME_YEAR_EPOCH = 2000
TIME_SLOT_REGISTER_COUNT = 2
TIME_SLOT_BYTE_LEN = 4
MIN_HOUR = 0
MAX_HOUR = 23
MIN_MINUTE = 0
MAX_MINUTE = 59

# Bank geometry and scaling factors
BANK_REGISTER_COUNT = 40
BANK_BYTE_LEN = BANK_REGISTER_COUNT * REGISTER_BYTE_LEN
INPUT_BANK_1_START = 0
INPUT_BANK_2_START = 40
INPUT_BANK_3_START = 80
INPUT_BANK_4_START = 120
INPUT_ALL_MIN_BYTES = 3 * BANK_BYTE_LEN
INPUT_ALL_WITH_GEN_BYTES = 254
BANK4_MIN_BYTES = 14
BANK4_FULL_MIN_BYTES = 38
HOLDING_BANK_STARTS: tuple[int, ...] = (0, 40, 80, 120, 160, 200)
OPTIONAL_HOLDING_BANK_STARTS: tuple[int, ...] = (200,)
UNSUPPORTED_BANK_FAILURE_THRESHOLD = 2

SCALE_TENTH = 10.0
SCALE_HUNDREDTH = 100.0
SCALE_THOUSANDTH = 1000.0
DEFAULT_CURRENT_SCALE = SCALE_TENTH


class InputRegister(IntEnum):
    """Input register addresses across banks 1-4 (registers 0-138)."""

    # Bank 1 (0-39)
    STATUS = 0
    V_PV_1 = 1
    V_PV_2 = 2
    V_PV_3 = 3
    V_BAT = 4
    SOC_SOH = 5
    INTERNAL_FAULT = 6
    P_PV_1 = 7
    P_PV_2 = 8
    P_PV_3 = 9
    P_CHARGE = 10
    P_DISCHARGE = 11
    V_AC_R = 12
    V_AC_S = 13
    V_AC_T = 14
    F_AC = 15
    P_INV = 16
    P_REC = 17
    PF = 19
    V_EPS_R = 20
    V_EPS_S = 21
    V_EPS_T = 22
    F_EPS = 23
    P_EPS = 24
    S_EPS = 25
    P_TO_GRID = 26
    P_TO_USER = 27
    E_PV_DAY_1 = 28
    E_PV_DAY_2 = 29
    E_PV_DAY_3 = 30
    E_INV_DAY = 31
    E_REC_DAY = 32
    E_CHG_DAY = 33
    E_DISCHG_DAY = 34
    E_EPS_DAY = 35
    E_TO_GRID_DAY = 36
    E_TO_USER_DAY = 37
    V_BUS_1 = 38
    V_BUS_2 = 39

    # Bank 2 (40-79)
    E_PV_ALL_1 = 40
    E_PV_ALL_2 = 42
    E_PV_ALL_3 = 44
    E_INV_ALL = 46
    E_REC_ALL = 48
    E_CHG_ALL = 50
    E_DISCHG_ALL = 52
    E_EPS_ALL = 54
    E_TO_GRID_ALL = 56
    E_TO_USER_ALL = 58
    FAULT_CODE = 60
    WARNING_CODE = 62
    T_INNER = 64
    T_RAD_1 = 65
    T_RAD_2 = 66
    T_BAT = 67
    RUNTIME = 69

    # Bank 3 (80-119)
    MAX_CHG_CURR = 81
    MAX_DISCHG_CURR = 82
    CHARGE_VOLT_REF = 83
    DISCHG_CUT_VOLT = 84
    BAT_STATUS_0 = 85
    BAT_STATUS_1 = 86
    BAT_STATUS_2 = 87
    BAT_STATUS_3 = 88
    BAT_STATUS_4 = 89
    BAT_STATUS_5 = 90
    BAT_STATUS_6 = 91
    BAT_STATUS_7 = 92
    BAT_STATUS_8 = 93
    BAT_STATUS_9 = 94
    BAT_STATUS_INV = 95
    BAT_COUNT = 96
    BAT_CAPACITY = 97
    BAT_CURRENT = 98
    BMS_EVENT_1 = 99
    BMS_EVENT_2 = 100
    MAX_CELL_VOLTAGE = 101
    MIN_CELL_VOLTAGE = 102
    MAX_CELL_TEMP = 103
    MIN_CELL_TEMP = 104
    BMS_FW_UPDATE_STATE = 105
    CYCLE_COUNT = 106
    VBAT_INV = 107

    # Bank 4 (120-159)
    V_GEN = 121
    F_GEN = 122
    P_GEN = 123
    E_GEN_DAY = 124
    E_GEN_ALL = 125
    V_EPS_L1 = 127
    V_EPS_L2 = 128
    P_EPS_L1 = 129
    P_EPS_L2 = 130
    S_EPS_L1 = 131
    S_EPS_L2 = 132
    E_EPS_L1_DAY = 133
    E_EPS_L2_DAY = 134
    E_EPS_L1_ALL = 135
    E_EPS_L2_ALL = 137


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
    FEED_IN_GRID_POWER_PERCENT = 103
    FUNC_ENABLE_2 = 110
    EPS_DISCHG_CUTOFF_SOC_EOD = 125
    AC_CHARGE_START_BATTERY_VOLTAGE = 158
    AC_CHARGE_END_BATTERY_VOLTAGE = 159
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
