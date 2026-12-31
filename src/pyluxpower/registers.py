"""Register decoding models, input accumulator, and holding state helpers."""

from dataclasses import dataclass, field
import struct

from pyluxpower.const import (
    BANK4_FULL_MIN_BYTES,
    BANK4_MIN_BYTES,
    BANK_BYTE_LEN,
    DEFAULT_CURRENT_SCALE,
    INPUT_ALL_MIN_BYTES,
    INPUT_ALL_WITH_GEN_BYTES,
    INPUT_BANK_1_START,
    INPUT_BANK_2_START,
    INPUT_BANK_3_START,
    INPUT_BANK_4_START,
    MAX_HOUR,
    MAX_MINUTE,
    MIN_HOUR,
    MIN_MINUTE,
    REGISTER_BYTE_LEN,
    SCALE_HUNDREDTH,
    SCALE_TENTH,
    SCALE_THOUSANDTH,
    TIME_SLOT_BYTE_LEN,
    TIME_SLOT_REGISTERS,
    HoldRegister,
    InputRegister,
    Register21Bit,
    Register110Bit,
    TimeSlotType,
    decode_active_faults,
    decode_active_warnings,
    decode_fault_code,
    decode_status,
    decode_warning_code,
)
from pyluxpower.exceptions import LuxPowerProtocolError


def _reg_offset(register: InputRegister, base: int) -> int:
    return (int(register) - base) * REGISTER_BYTE_LEN


def _reg_u16(data: bytes, register: InputRegister, base: int) -> int:
    return int(struct.unpack_from("<H", data, _reg_offset(register, base))[0])


def _reg_u32(data: bytes, register: InputRegister, base: int) -> int:
    return int(struct.unpack_from("<I", data, _reg_offset(register, base))[0])


def _reg_i8_pair(data: bytes, register: InputRegister, base: int) -> tuple[int, int]:
    low, high = struct.unpack_from("<bb", data, _reg_offset(register, base))
    return (int(low), int(high))


@dataclass(frozen=True)
class InputBank1:
    """Decoded input registers 0-39 (80 bytes)."""

    status: int
    v_pv_1: float
    v_pv_2: float
    v_pv_3: float
    v_bat: float
    soc: int
    soh: int
    internal_fault: int
    p_pv: int
    p_pv_1: int
    p_pv_2: int
    p_pv_3: int
    p_battery: int
    p_charge: int
    p_discharge: int
    v_ac_r: float
    v_ac_s: float
    v_ac_t: float
    f_ac: float
    p_inv: int
    p_rec: int
    pf: float
    v_eps_r: float
    v_eps_s: float
    v_eps_t: float
    f_eps: float
    p_eps: int
    s_eps: int
    p_grid: int
    p_to_grid: int
    p_to_user: int
    e_pv_day: float
    e_pv_day_1: float
    e_pv_day_2: float
    e_pv_day_3: float
    e_inv_day: float
    e_rec_day: float
    e_chg_day: float
    e_dischg_day: float
    e_eps_day: float
    e_to_grid_day: float
    e_to_user_day: float
    v_bus_1: float
    v_bus_2: float

    @classmethod
    def from_bytes(cls, data: bytes) -> "InputBank1":
        """Parse 80 raw bytes of input registers 0-39."""
        if len(data) != BANK_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"InputBank1 requires {BANK_BYTE_LEN} bytes, got {len(data)}"
            )

        base = INPUT_BANK_1_START
        soc, soh = _reg_i8_pair(data, InputRegister.SOC_SOH, base)
        p_pv_1 = _reg_u16(data, InputRegister.P_PV_1, base)
        p_pv_2 = _reg_u16(data, InputRegister.P_PV_2, base)
        p_pv_3 = _reg_u16(data, InputRegister.P_PV_3, base)
        p_charge = _reg_u16(data, InputRegister.P_CHARGE, base)
        p_discharge = _reg_u16(data, InputRegister.P_DISCHARGE, base)
        p_to_grid = _reg_u16(data, InputRegister.P_TO_GRID, base)
        p_to_user = _reg_u16(data, InputRegister.P_TO_USER, base)
        e_pv_day_1 = _reg_u16(data, InputRegister.E_PV_DAY_1, base) / SCALE_TENTH
        e_pv_day_2 = _reg_u16(data, InputRegister.E_PV_DAY_2, base) / SCALE_TENTH
        e_pv_day_3 = _reg_u16(data, InputRegister.E_PV_DAY_3, base) / SCALE_TENTH

        return cls(
            status=_reg_u16(data, InputRegister.STATUS, base),
            v_pv_1=_reg_u16(data, InputRegister.V_PV_1, base) / SCALE_TENTH,
            v_pv_2=_reg_u16(data, InputRegister.V_PV_2, base) / SCALE_TENTH,
            v_pv_3=_reg_u16(data, InputRegister.V_PV_3, base) / SCALE_TENTH,
            v_bat=_reg_u16(data, InputRegister.V_BAT, base) / SCALE_TENTH,
            soc=soc,
            soh=soh,
            internal_fault=_reg_u16(data, InputRegister.INTERNAL_FAULT, base),
            p_pv=p_pv_1 + p_pv_2 + p_pv_3,
            p_pv_1=p_pv_1,
            p_pv_2=p_pv_2,
            p_pv_3=p_pv_3,
            p_battery=p_charge - p_discharge,
            p_charge=p_charge,
            p_discharge=p_discharge,
            v_ac_r=_reg_u16(data, InputRegister.V_AC_R, base) / SCALE_TENTH,
            v_ac_s=_reg_u16(data, InputRegister.V_AC_S, base) / SCALE_TENTH,
            v_ac_t=_reg_u16(data, InputRegister.V_AC_T, base) / SCALE_TENTH,
            f_ac=_reg_u16(data, InputRegister.F_AC, base) / SCALE_HUNDREDTH,
            p_inv=_reg_u16(data, InputRegister.P_INV, base),
            p_rec=_reg_u16(data, InputRegister.P_REC, base),
            pf=_reg_u16(data, InputRegister.PF, base) / SCALE_THOUSANDTH,
            v_eps_r=_reg_u16(data, InputRegister.V_EPS_R, base) / SCALE_TENTH,
            v_eps_s=_reg_u16(data, InputRegister.V_EPS_S, base) / SCALE_TENTH,
            v_eps_t=_reg_u16(data, InputRegister.V_EPS_T, base) / SCALE_TENTH,
            f_eps=_reg_u16(data, InputRegister.F_EPS, base) / SCALE_HUNDREDTH,
            p_eps=_reg_u16(data, InputRegister.P_EPS, base),
            s_eps=_reg_u16(data, InputRegister.S_EPS, base),
            p_grid=p_to_user - p_to_grid,
            p_to_grid=p_to_grid,
            p_to_user=p_to_user,
            e_pv_day=round(e_pv_day_1 + e_pv_day_2 + e_pv_day_3, 1),
            e_pv_day_1=e_pv_day_1,
            e_pv_day_2=e_pv_day_2,
            e_pv_day_3=e_pv_day_3,
            e_inv_day=_reg_u16(data, InputRegister.E_INV_DAY, base) / SCALE_TENTH,
            e_rec_day=_reg_u16(data, InputRegister.E_REC_DAY, base) / SCALE_TENTH,
            e_chg_day=_reg_u16(data, InputRegister.E_CHG_DAY, base) / SCALE_TENTH,
            e_dischg_day=_reg_u16(data, InputRegister.E_DISCHG_DAY, base) / SCALE_TENTH,
            e_eps_day=_reg_u16(data, InputRegister.E_EPS_DAY, base) / SCALE_TENTH,
            e_to_grid_day=(
                _reg_u16(data, InputRegister.E_TO_GRID_DAY, base) / SCALE_TENTH
            ),
            e_to_user_day=(
                _reg_u16(data, InputRegister.E_TO_USER_DAY, base) / SCALE_TENTH
            ),
            v_bus_1=_reg_u16(data, InputRegister.V_BUS_1, base) / SCALE_TENTH,
            v_bus_2=_reg_u16(data, InputRegister.V_BUS_2, base) / SCALE_TENTH,
        )


@dataclass(frozen=True)
class InputBank2:
    """Decoded input registers 40-79 (80 bytes)."""

    e_pv_all: float
    e_pv_all_1: float
    e_pv_all_2: float
    e_pv_all_3: float
    e_inv_all: float
    e_rec_all: float
    e_chg_all: float
    e_dischg_all: float
    e_eps_all: float
    e_to_grid_all: float
    e_to_user_all: float
    fault_code: int
    warning_code: int
    t_inner: int
    t_rad_1: int
    t_rad_2: int
    t_bat: int
    runtime: int

    @classmethod
    def from_bytes(cls, data: bytes) -> "InputBank2":
        """Parse 80 raw bytes of input registers 40-79."""
        if len(data) != BANK_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"InputBank2 requires {BANK_BYTE_LEN} bytes, got {len(data)}"
            )

        base = INPUT_BANK_2_START
        e_pv_all_1 = _reg_u32(data, InputRegister.E_PV_ALL_1, base) / SCALE_TENTH
        e_pv_all_2 = _reg_u32(data, InputRegister.E_PV_ALL_2, base) / SCALE_TENTH
        e_pv_all_3 = _reg_u32(data, InputRegister.E_PV_ALL_3, base) / SCALE_TENTH

        return cls(
            e_pv_all=round(e_pv_all_1 + e_pv_all_2 + e_pv_all_3, 1),
            e_pv_all_1=e_pv_all_1,
            e_pv_all_2=e_pv_all_2,
            e_pv_all_3=e_pv_all_3,
            e_inv_all=_reg_u32(data, InputRegister.E_INV_ALL, base) / SCALE_TENTH,
            e_rec_all=_reg_u32(data, InputRegister.E_REC_ALL, base) / SCALE_TENTH,
            e_chg_all=_reg_u32(data, InputRegister.E_CHG_ALL, base) / SCALE_TENTH,
            e_dischg_all=_reg_u32(data, InputRegister.E_DISCHG_ALL, base) / SCALE_TENTH,
            e_eps_all=_reg_u32(data, InputRegister.E_EPS_ALL, base) / SCALE_TENTH,
            e_to_grid_all=(
                _reg_u32(data, InputRegister.E_TO_GRID_ALL, base) / SCALE_TENTH
            ),
            e_to_user_all=(
                _reg_u32(data, InputRegister.E_TO_USER_ALL, base) / SCALE_TENTH
            ),
            fault_code=_reg_u32(data, InputRegister.FAULT_CODE, base),
            warning_code=_reg_u32(data, InputRegister.WARNING_CODE, base),
            t_inner=_reg_u16(data, InputRegister.T_INNER, base),
            t_rad_1=_reg_u16(data, InputRegister.T_RAD_1, base),
            t_rad_2=_reg_u16(data, InputRegister.T_RAD_2, base),
            t_bat=_reg_u16(data, InputRegister.T_BAT, base),
            runtime=_reg_u32(data, InputRegister.RUNTIME, base),
        )


@dataclass(frozen=True)
class InputBank3:
    """Decoded input registers 80-119 (80 bytes)."""

    max_chg_curr: float
    max_dischg_curr: float
    charge_volt_ref: float
    dischg_cut_volt: float
    bat_status_0: int
    bat_status_1: int
    bat_status_2: int
    bat_status_3: int
    bat_status_4: int
    bat_status_5: int
    bat_status_6: int
    bat_status_7: int
    bat_status_8: int
    bat_status_9: int
    bat_status_inv: int
    bat_count: int
    bat_capacity: int
    bat_current: float
    bms_event_1: int
    bms_event_2: int
    max_cell_voltage: float
    min_cell_voltage: float
    max_cell_temp: float
    min_cell_temp: float
    bms_fw_update_state: int
    cycle_count: int
    vbat_inv: float

    @classmethod
    def from_bytes(
        cls, data: bytes, *, current_scale: float = DEFAULT_CURRENT_SCALE
    ) -> "InputBank3":
        """Parse 80 raw bytes of input registers 80-119."""
        if len(data) != BANK_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"InputBank3 requires {BANK_BYTE_LEN} bytes, got {len(data)}"
            )

        base = INPUT_BANK_3_START
        return cls(
            max_chg_curr=_reg_u16(data, InputRegister.MAX_CHG_CURR, base)
            / current_scale,
            max_dischg_curr=_reg_u16(data, InputRegister.MAX_DISCHG_CURR, base)
            / current_scale,
            charge_volt_ref=_reg_u16(data, InputRegister.CHARGE_VOLT_REF, base)
            / SCALE_TENTH,
            dischg_cut_volt=_reg_u16(data, InputRegister.DISCHG_CUT_VOLT, base)
            / SCALE_TENTH,
            bat_status_0=_reg_u16(data, InputRegister.BAT_STATUS_0, base),
            bat_status_1=_reg_u16(data, InputRegister.BAT_STATUS_1, base),
            bat_status_2=_reg_u16(data, InputRegister.BAT_STATUS_2, base),
            bat_status_3=_reg_u16(data, InputRegister.BAT_STATUS_3, base),
            bat_status_4=_reg_u16(data, InputRegister.BAT_STATUS_4, base),
            bat_status_5=_reg_u16(data, InputRegister.BAT_STATUS_5, base),
            bat_status_6=_reg_u16(data, InputRegister.BAT_STATUS_6, base),
            bat_status_7=_reg_u16(data, InputRegister.BAT_STATUS_7, base),
            bat_status_8=_reg_u16(data, InputRegister.BAT_STATUS_8, base),
            bat_status_9=_reg_u16(data, InputRegister.BAT_STATUS_9, base),
            bat_status_inv=_reg_u16(data, InputRegister.BAT_STATUS_INV, base),
            bat_count=_reg_u16(data, InputRegister.BAT_COUNT, base),
            bat_capacity=_reg_u16(data, InputRegister.BAT_CAPACITY, base),
            bat_current=_reg_u16(data, InputRegister.BAT_CURRENT, base)
            / SCALE_HUNDREDTH,
            bms_event_1=_reg_u16(data, InputRegister.BMS_EVENT_1, base),
            bms_event_2=_reg_u16(data, InputRegister.BMS_EVENT_2, base),
            max_cell_voltage=_reg_u16(data, InputRegister.MAX_CELL_VOLTAGE, base)
            / SCALE_THOUSANDTH,
            min_cell_voltage=_reg_u16(data, InputRegister.MIN_CELL_VOLTAGE, base)
            / SCALE_THOUSANDTH,
            max_cell_temp=_reg_u16(data, InputRegister.MAX_CELL_TEMP, base)
            / SCALE_TENTH,
            min_cell_temp=_reg_u16(data, InputRegister.MIN_CELL_TEMP, base)
            / SCALE_TENTH,
            bms_fw_update_state=_reg_u16(data, InputRegister.BMS_FW_UPDATE_STATE, base),
            cycle_count=_reg_u16(data, InputRegister.CYCLE_COUNT, base),
            vbat_inv=_reg_u16(data, InputRegister.VBAT_INV, base) / SCALE_TENTH,
        )


@dataclass(frozen=True)
class InputBank4:
    """Decoded input registers 120-159 (full 80B) or 120-126 (partial 14B)."""

    v_gen: float
    f_gen: float
    p_gen: int
    e_gen_day: float
    e_gen_all: float
    v_eps_l1: float | None = None
    v_eps_l2: float | None = None
    p_eps_l1: int | None = None
    p_eps_l2: int | None = None
    s_eps_l1: int | None = None
    s_eps_l2: int | None = None
    e_eps_l1_day: float | None = None
    e_eps_l2_day: float | None = None
    e_eps_l1_all: float | None = None
    e_eps_l2_all: float | None = None

    @classmethod
    def from_bytes(cls, data: bytes) -> "InputBank4":
        """Parse 14-byte partial or >=38-byte full input registers 120-159."""
        if len(data) < BANK4_MIN_BYTES:
            raise LuxPowerProtocolError(
                f"InputBank4 requires at least {BANK4_MIN_BYTES} bytes, got {len(data)}"
            )

        base = INPUT_BANK_4_START
        v_gen = _reg_u16(data, InputRegister.V_GEN, base) / SCALE_TENTH
        f_gen = _reg_u16(data, InputRegister.F_GEN, base) / SCALE_HUNDREDTH
        p_gen = _reg_u16(data, InputRegister.P_GEN, base)
        e_gen_day = _reg_u16(data, InputRegister.E_GEN_DAY, base) / SCALE_TENTH
        e_gen_all = _reg_u32(data, InputRegister.E_GEN_ALL, base) / SCALE_TENTH

        if len(data) < BANK4_FULL_MIN_BYTES:
            return cls(
                v_gen=v_gen,
                f_gen=f_gen,
                p_gen=p_gen,
                e_gen_day=e_gen_day,
                e_gen_all=e_gen_all,
            )

        return cls(
            v_gen=v_gen,
            f_gen=f_gen,
            p_gen=p_gen,
            e_gen_day=e_gen_day,
            e_gen_all=e_gen_all,
            v_eps_l1=_reg_u16(data, InputRegister.V_EPS_L1, base) / SCALE_TENTH,
            v_eps_l2=_reg_u16(data, InputRegister.V_EPS_L2, base) / SCALE_TENTH,
            p_eps_l1=_reg_u16(data, InputRegister.P_EPS_L1, base),
            p_eps_l2=_reg_u16(data, InputRegister.P_EPS_L2, base),
            s_eps_l1=_reg_u16(data, InputRegister.S_EPS_L1, base),
            s_eps_l2=_reg_u16(data, InputRegister.S_EPS_L2, base),
            e_eps_l1_day=_reg_u16(data, InputRegister.E_EPS_L1_DAY, base) / SCALE_TENTH,
            e_eps_l2_day=_reg_u16(data, InputRegister.E_EPS_L2_DAY, base) / SCALE_TENTH,
            e_eps_l1_all=_reg_u32(data, InputRegister.E_EPS_L1_ALL, base) / SCALE_TENTH,
            e_eps_l2_all=_reg_u32(data, InputRegister.E_EPS_L2_ALL, base) / SCALE_TENTH,
        )


@dataclass(frozen=True)
class InputData:
    """Merged telemetry snapshot across all available input register banks."""

    status: int
    v_pv_1: float
    v_pv_2: float
    v_pv_3: float
    v_bat: float
    soc: int
    soh: int
    internal_fault: int
    p_pv: int
    p_pv_1: int
    p_pv_2: int
    p_pv_3: int
    p_battery: int
    p_charge: int
    p_discharge: int
    v_ac_r: float
    v_ac_s: float
    v_ac_t: float
    f_ac: float
    p_inv: int
    p_rec: int
    pf: float
    v_eps_r: float
    v_eps_s: float
    v_eps_t: float
    f_eps: float
    p_eps: int
    s_eps: int
    p_grid: int
    p_to_grid: int
    p_to_user: int
    e_pv_day: float
    e_pv_day_1: float
    e_pv_day_2: float
    e_pv_day_3: float
    e_inv_day: float
    e_rec_day: float
    e_chg_day: float
    e_dischg_day: float
    e_eps_day: float
    e_to_grid_day: float
    e_to_user_day: float
    v_bus_1: float
    v_bus_2: float

    e_pv_all: float
    e_pv_all_1: float
    e_pv_all_2: float
    e_pv_all_3: float
    e_inv_all: float
    e_rec_all: float
    e_chg_all: float
    e_dischg_all: float
    e_eps_all: float
    e_to_grid_all: float
    e_to_user_all: float
    fault_code: int
    warning_code: int
    t_inner: int
    t_rad_1: int
    t_rad_2: int
    t_bat: int
    runtime: int

    max_chg_curr: float
    max_dischg_curr: float
    charge_volt_ref: float
    dischg_cut_volt: float
    bat_status_0: int
    bat_status_1: int
    bat_status_2: int
    bat_status_3: int
    bat_status_4: int
    bat_status_5: int
    bat_status_6: int
    bat_status_7: int
    bat_status_8: int
    bat_status_9: int
    bat_status_inv: int
    bat_count: int
    bat_capacity: int
    bat_current: float
    bms_event_1: int
    bms_event_2: int
    max_cell_voltage: float
    min_cell_voltage: float
    max_cell_temp: float
    min_cell_temp: float
    bms_fw_update_state: int
    cycle_count: int
    vbat_inv: float

    v_gen: float | None = None
    f_gen: float | None = None
    p_gen: int | None = None
    e_gen_day: float | None = None
    e_gen_all: float | None = None
    v_eps_l1: float | None = None
    v_eps_l2: float | None = None
    p_eps_l1: int | None = None
    p_eps_l2: int | None = None
    s_eps_l1: int | None = None
    s_eps_l2: int | None = None
    e_eps_l1_day: float | None = None
    e_eps_l2_day: float | None = None
    e_eps_l1_all: float | None = None
    e_eps_l2_all: float | None = None

    @property
    def status_text(self) -> str:
        """Return human-readable operating status."""
        return decode_status(self.status)

    @property
    def fault_text(self) -> str:
        """Return primary fault text or ``'OK'``."""
        return decode_fault_code(self.fault_code)

    @property
    def warning_text(self) -> str:
        """Return primary warning text or ``'OK'``."""
        return decode_warning_code(self.warning_code)

    @property
    def active_faults(self) -> list[str]:
        """Return all active fault descriptions."""
        return decode_active_faults(self.fault_code)

    @property
    def active_warnings(self) -> list[str]:
        """Return all active warning descriptions."""
        return decode_active_warnings(self.warning_code)

    @classmethod
    def from_banks(
        cls,
        bank1: InputBank1,
        bank2: InputBank2,
        bank3: InputBank3,
        bank4: InputBank4 | None = None,
    ) -> "InputData":
        """Combine individual register banks into a unified ``InputData`` object."""
        return cls(
            status=bank1.status,
            v_pv_1=bank1.v_pv_1,
            v_pv_2=bank1.v_pv_2,
            v_pv_3=bank1.v_pv_3,
            v_bat=bank1.v_bat,
            soc=bank1.soc,
            soh=bank1.soh,
            internal_fault=bank1.internal_fault,
            p_pv=bank1.p_pv,
            p_pv_1=bank1.p_pv_1,
            p_pv_2=bank1.p_pv_2,
            p_pv_3=bank1.p_pv_3,
            p_battery=bank1.p_battery,
            p_charge=bank1.p_charge,
            p_discharge=bank1.p_discharge,
            v_ac_r=bank1.v_ac_r,
            v_ac_s=bank1.v_ac_s,
            v_ac_t=bank1.v_ac_t,
            f_ac=bank1.f_ac,
            p_inv=bank1.p_inv,
            p_rec=bank1.p_rec,
            pf=bank1.pf,
            v_eps_r=bank1.v_eps_r,
            v_eps_s=bank1.v_eps_s,
            v_eps_t=bank1.v_eps_t,
            f_eps=bank1.f_eps,
            p_eps=bank1.p_eps,
            s_eps=bank1.s_eps,
            p_grid=bank1.p_grid,
            p_to_grid=bank1.p_to_grid,
            p_to_user=bank1.p_to_user,
            e_pv_day=bank1.e_pv_day,
            e_pv_day_1=bank1.e_pv_day_1,
            e_pv_day_2=bank1.e_pv_day_2,
            e_pv_day_3=bank1.e_pv_day_3,
            e_inv_day=bank1.e_inv_day,
            e_rec_day=bank1.e_rec_day,
            e_chg_day=bank1.e_chg_day,
            e_dischg_day=bank1.e_dischg_day,
            e_eps_day=bank1.e_eps_day,
            e_to_grid_day=bank1.e_to_grid_day,
            e_to_user_day=bank1.e_to_user_day,
            v_bus_1=bank1.v_bus_1,
            v_bus_2=bank1.v_bus_2,
            e_pv_all=bank2.e_pv_all,
            e_pv_all_1=bank2.e_pv_all_1,
            e_pv_all_2=bank2.e_pv_all_2,
            e_pv_all_3=bank2.e_pv_all_3,
            e_inv_all=bank2.e_inv_all,
            e_rec_all=bank2.e_rec_all,
            e_chg_all=bank2.e_chg_all,
            e_dischg_all=bank2.e_dischg_all,
            e_eps_all=bank2.e_eps_all,
            e_to_grid_all=bank2.e_to_grid_all,
            e_to_user_all=bank2.e_to_user_all,
            fault_code=bank2.fault_code,
            warning_code=bank2.warning_code,
            t_inner=bank2.t_inner,
            t_rad_1=bank2.t_rad_1,
            t_rad_2=bank2.t_rad_2,
            t_bat=bank2.t_bat,
            runtime=bank2.runtime,
            max_chg_curr=bank3.max_chg_curr,
            max_dischg_curr=bank3.max_dischg_curr,
            charge_volt_ref=bank3.charge_volt_ref,
            dischg_cut_volt=bank3.dischg_cut_volt,
            bat_status_0=bank3.bat_status_0,
            bat_status_1=bank3.bat_status_1,
            bat_status_2=bank3.bat_status_2,
            bat_status_3=bank3.bat_status_3,
            bat_status_4=bank3.bat_status_4,
            bat_status_5=bank3.bat_status_5,
            bat_status_6=bank3.bat_status_6,
            bat_status_7=bank3.bat_status_7,
            bat_status_8=bank3.bat_status_8,
            bat_status_9=bank3.bat_status_9,
            bat_status_inv=bank3.bat_status_inv,
            bat_count=bank3.bat_count,
            bat_capacity=bank3.bat_capacity,
            bat_current=bank3.bat_current,
            bms_event_1=bank3.bms_event_1,
            bms_event_2=bank3.bms_event_2,
            max_cell_voltage=bank3.max_cell_voltage,
            min_cell_voltage=bank3.min_cell_voltage,
            max_cell_temp=bank3.max_cell_temp,
            min_cell_temp=bank3.min_cell_temp,
            bms_fw_update_state=bank3.bms_fw_update_state,
            cycle_count=bank3.cycle_count,
            vbat_inv=bank3.vbat_inv,
            v_gen=bank4.v_gen if bank4 else None,
            f_gen=bank4.f_gen if bank4 else None,
            p_gen=bank4.p_gen if bank4 else None,
            e_gen_day=bank4.e_gen_day if bank4 else None,
            e_gen_all=bank4.e_gen_all if bank4 else None,
            v_eps_l1=bank4.v_eps_l1 if bank4 else None,
            v_eps_l2=bank4.v_eps_l2 if bank4 else None,
            p_eps_l1=bank4.p_eps_l1 if bank4 else None,
            p_eps_l2=bank4.p_eps_l2 if bank4 else None,
            s_eps_l1=bank4.s_eps_l1 if bank4 else None,
            s_eps_l2=bank4.s_eps_l2 if bank4 else None,
            e_eps_l1_day=bank4.e_eps_l1_day if bank4 else None,
            e_eps_l2_day=bank4.e_eps_l2_day if bank4 else None,
            e_eps_l1_all=bank4.e_eps_l1_all if bank4 else None,
            e_eps_l2_all=bank4.e_eps_l2_all if bank4 else None,
        )


def parse_input_all(
    values: bytes, *, current_scale: float = DEFAULT_CURRENT_SCALE
) -> InputData:
    """Parse a combined ReadInputAll payload (>=240 bytes, e.g. 254B protocol 5)."""
    if len(values) < INPUT_ALL_MIN_BYTES:
        raise LuxPowerProtocolError(
            f"ReadInputAll requires at least {INPUT_ALL_MIN_BYTES} bytes, "
            f"got {len(values)}"
        )

    bank1_end = BANK_BYTE_LEN
    bank2_end = 2 * BANK_BYTE_LEN
    bank3_end = 3 * BANK_BYTE_LEN
    bank1 = InputBank1.from_bytes(values[0:bank1_end])
    bank2 = InputBank2.from_bytes(values[bank1_end:bank2_end])
    bank3 = InputBank3.from_bytes(
        values[bank2_end:bank3_end], current_scale=current_scale
    )
    bank4 = (
        InputBank4.from_bytes(values[bank3_end:])
        if len(values) >= INPUT_ALL_WITH_GEN_BYTES
        else None
    )
    return InputData.from_banks(bank1, bank2, bank3, bank4)


class InputAccumulator:
    """Collect individual input register banks and emit merged ``InputData``."""

    def __init__(self, required_banks: tuple[int, ...] = (1, 2, 3)) -> None:
        self._required_banks = required_banks
        self._bank1: InputBank1 | None = None
        self._bank2: InputBank2 | None = None
        self._bank3: InputBank3 | None = None
        self._bank4: InputBank4 | None = None

    def reset(self) -> None:
        """Clear partial bank state for the current collection cycle."""
        self._bank1 = None
        self._bank2 = None
        self._bank3 = None
        self._bank4 = None

    def update(
        self, chunk: InputBank1 | InputBank2 | InputBank3 | InputBank4 | InputData
    ) -> InputData | None:
        """Store a decoded bank/snapshot and return ``InputData`` once complete."""
        if isinstance(chunk, InputData):
            self.reset()
            return chunk
        if isinstance(chunk, InputBank1):
            self._bank1 = chunk
        elif isinstance(chunk, InputBank2):
            self._bank2 = chunk
        elif isinstance(chunk, InputBank3):
            self._bank3 = chunk
        else:
            self._bank4 = chunk

        snapshot = self.build()
        if snapshot is not None:
            self.reset()
        return snapshot

    def build(self) -> InputData | None:
        """Return merged ``InputData`` if all required banks are populated."""
        if self._bank1 is None or self._bank2 is None or self._bank3 is None:
            return None
        if 4 in self._required_banks and self._bank4 is None:
            return None
        return InputData.from_banks(self._bank1, self._bank2, self._bank3, self._bank4)


@dataclass(frozen=True)
class Register21Flags:
    """Decoded boolean flags for holding register 21."""

    eps_en: bool
    ovf_load_derate_en: bool
    drms_en: bool
    lvrt_en: bool
    anti_island_en: bool
    neutral_detect_en: bool
    grid_on_power_ss_en: bool
    ac_charge_en: bool
    sw_seamless_en: bool
    set_to_standby: bool
    forced_discharge_en: bool
    charge_priority_en: bool
    iso_en: bool
    gfci_en: bool
    dci_en: bool
    feed_in_grid_en: bool

    @classmethod
    def from_u16(cls, value: int) -> "Register21Flags":
        """Decode bitmask flags from raw holding register 21 value."""
        return cls(
            eps_en=bool(value & Register21Bit.EPS_EN),
            ovf_load_derate_en=bool(value & Register21Bit.OVF_LOAD_DERATE_EN),
            drms_en=bool(value & Register21Bit.DRMS_EN),
            lvrt_en=bool(value & Register21Bit.LVRT_EN),
            anti_island_en=bool(value & Register21Bit.ANTI_ISLAND_EN),
            neutral_detect_en=bool(value & Register21Bit.NEUTRAL_DETECT_EN),
            grid_on_power_ss_en=bool(value & Register21Bit.GRID_ON_POWER_SS_EN),
            ac_charge_en=bool(value & Register21Bit.AC_CHARGE_EN),
            sw_seamless_en=bool(value & Register21Bit.SW_SEAMLESS_EN),
            set_to_standby=bool(value & Register21Bit.SET_TO_STANDBY),
            forced_discharge_en=bool(value & Register21Bit.FORCED_DISCHARGE_EN),
            charge_priority_en=bool(value & Register21Bit.CHARGE_PRIORITY_EN),
            iso_en=bool(value & Register21Bit.ISO_EN),
            gfci_en=bool(value & Register21Bit.GFCI_EN),
            dci_en=bool(value & Register21Bit.DCI_EN),
            feed_in_grid_en=bool(value & Register21Bit.FEED_IN_GRID_EN),
        )


@dataclass(frozen=True)
class Register110Flags:
    """Decoded boolean flags for holding register 110."""

    ub_pv_grid_off_en: bool
    ub_run_without_grid: bool
    ub_micro_grid_en: bool

    @property
    def fast_zero_export_en(self) -> bool:
        """Return whether Fast Zero Export (register 110 bit 1) is enabled."""
        return self.ub_run_without_grid

    @classmethod
    def from_u16(cls, value: int) -> "Register110Flags":
        """Decode bitmask flags from raw holding register 110 value."""
        return cls(
            ub_pv_grid_off_en=bool(value & Register110Bit.UB_PV_GRID_OFF_EN),
            ub_run_without_grid=bool(value & Register110Bit.UB_RUN_WITHOUT_GRID),
            ub_micro_grid_en=bool(value & Register110Bit.UB_MICRO_GRID_EN),
        )


@dataclass(frozen=True)
class TimeSlot:
    """Inverter start/end time range stored across two consecutive holding registers."""

    start_hour: int
    start_minute: int
    end_hour: int
    end_minute: int

    def __post_init__(self) -> None:
        if not (
            MIN_HOUR <= self.start_hour <= MAX_HOUR
            and MIN_HOUR <= self.end_hour <= MAX_HOUR
        ):
            raise ValueError(f"Hour must be between {MIN_HOUR} and {MAX_HOUR}")
        if not (
            MIN_MINUTE <= self.start_minute <= MAX_MINUTE
            and MIN_MINUTE <= self.end_minute <= MAX_MINUTE
        ):
            raise ValueError(f"Minute must be between {MIN_MINUTE} and {MAX_MINUTE}")

    @classmethod
    def from_bytes(cls, data: bytes) -> "TimeSlot":
        """Decode a 4-byte ``[sh, sm, eh, em]`` payload."""
        if len(data) != TIME_SLOT_BYTE_LEN:
            raise LuxPowerProtocolError(
                f"TimeSlot requires {TIME_SLOT_BYTE_LEN} bytes, got {len(data)}"
            )
        try:
            return cls(
                start_hour=data[0],
                start_minute=data[1],
                end_hour=data[2],
                end_minute=data[3],
            )
        except ValueError as err:
            raise LuxPowerProtocolError(
                f"Invalid TimeSlot wire bytes {data.hex()}: {err}"
            ) from err

    def to_bytes(self) -> bytes:
        """Encode as 4 wire bytes ``[sh, sm, eh, em]``."""
        return bytes(
            (self.start_hour, self.start_minute, self.end_hour, self.end_minute)
        )

    @classmethod
    def from_registers(cls, start_reg: int, end_reg: int) -> "TimeSlot":
        """Decode from two unsigned 16-bit holding register values."""
        return cls.from_bytes(struct.pack("<HH", start_reg, end_reg))

    def to_registers(self) -> tuple[int, int]:
        """Encode as two unsigned 16-bit holding register values."""
        start_reg, end_reg = struct.unpack("<HH", self.to_bytes())
        return (int(start_reg), int(end_reg))

    @classmethod
    def from_str(cls, text: str) -> "TimeSlot":
        """Parse a ``'HH:MM-HH:MM'`` string into a ``TimeSlot``."""
        parts = text.strip().split("-")
        if len(parts) != 2:
            raise ValueError(f"Invalid time slot format: {text!r}")
        start_parts = parts[0].split(":")
        end_parts = parts[1].split(":")
        if len(start_parts) != 2 or len(end_parts) != 2:
            raise ValueError(f"Invalid time slot format: {text!r}")
        return cls(
            start_hour=int(start_parts[0]),
            start_minute=int(start_parts[1]),
            end_hour=int(end_parts[0]),
            end_minute=int(end_parts[1]),
        )

    def format(self) -> str:
        """Format as ``'HH:MM-HH:MM'``."""
        return (
            f"{self.start_hour:02d}:{self.start_minute:02d}-"
            f"{self.end_hour:02d}:{self.end_minute:02d}"
        )


@dataclass
class HoldingState:
    """In-memory cache of inverter holding registers."""

    registers: dict[int, int] = field(default_factory=dict)

    def update(self, pairs: dict[int, int] | list[tuple[int, int]]) -> None:
        """Merge register updates into the cache."""
        self.registers.update(pairs)

    def get(self, register: int) -> int | None:
        """Return cached register value, or ``None`` if not yet read."""
        return self.registers.get(int(register))

    def register_21_flags(self) -> Register21Flags | None:
        """Return decoded flags for holding register 21, if cached."""
        value = self.registers.get(HoldRegister.FUNC_ENABLE_1)
        return Register21Flags.from_u16(value) if value is not None else None

    def register_110_flags(self) -> Register110Flags | None:
        """Return decoded flags for holding register 110, if cached."""
        value = self.registers.get(HoldRegister.FUNC_ENABLE_2)
        return Register110Flags.from_u16(value) if value is not None else None

    def get_time_slot(self, slot_type: TimeSlotType, slot: int) -> TimeSlot | None:
        """Return decoded ``TimeSlot`` from cached holding registers, if available."""
        key = (slot_type, slot)
        if key not in TIME_SLOT_REGISTERS:
            raise ValueError(f"Invalid time slot {slot} for {slot_type}")
        base_reg = TIME_SLOT_REGISTERS[key]
        start_val = self.registers.get(base_reg)
        end_val = self.registers.get(base_reg + 1)
        if start_val is None or end_val is None:
            return None
        return TimeSlot.from_registers(start_val, end_val)
