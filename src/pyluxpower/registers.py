"""Register decoding models, input accumulator, and holding state helpers."""

from dataclasses import dataclass, field
import struct

from pyluxpower.const import (
    TIME_SLOT_REGISTERS,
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


def _u16(data: bytes, offset: int) -> int:
    return int(struct.unpack_from("<H", data, offset)[0])


def _u32(data: bytes, offset: int) -> int:
    return int(struct.unpack_from("<I", data, offset)[0])


def _i8(data: bytes, offset: int) -> int:
    return int(struct.unpack_from("<b", data, offset)[0])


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
        if len(data) != 80:
            raise LuxPowerProtocolError(
                f"InputBank1 requires 80 bytes, got {len(data)}"
            )

        p_pv_1 = _u16(data, 14)
        p_pv_2 = _u16(data, 16)
        p_pv_3 = _u16(data, 18)
        p_charge = _u16(data, 20)
        p_discharge = _u16(data, 22)
        p_to_grid = _u16(data, 52)
        p_to_user = _u16(data, 54)
        e_pv_day_1 = _u16(data, 56) / 10.0
        e_pv_day_2 = _u16(data, 58) / 10.0
        e_pv_day_3 = _u16(data, 60) / 10.0

        return cls(
            status=_u16(data, 0),
            v_pv_1=_u16(data, 2) / 10.0,
            v_pv_2=_u16(data, 4) / 10.0,
            v_pv_3=_u16(data, 6) / 10.0,
            v_bat=_u16(data, 8) / 10.0,
            soc=_i8(data, 10),
            soh=_i8(data, 11),
            internal_fault=_u16(data, 12),
            p_pv=p_pv_1 + p_pv_2 + p_pv_3,
            p_pv_1=p_pv_1,
            p_pv_2=p_pv_2,
            p_pv_3=p_pv_3,
            p_battery=p_charge - p_discharge,
            p_charge=p_charge,
            p_discharge=p_discharge,
            v_ac_r=_u16(data, 24) / 10.0,
            v_ac_s=_u16(data, 26) / 10.0,
            v_ac_t=_u16(data, 28) / 10.0,
            f_ac=_u16(data, 30) / 100.0,
            p_inv=_u16(data, 32),
            p_rec=_u16(data, 34),
            pf=_u16(data, 38) / 1000.0,
            v_eps_r=_u16(data, 40) / 10.0,
            v_eps_s=_u16(data, 42) / 10.0,
            v_eps_t=_u16(data, 44) / 10.0,
            f_eps=_u16(data, 46) / 100.0,
            p_eps=_u16(data, 48),
            s_eps=_u16(data, 50),
            p_grid=p_to_user - p_to_grid,
            p_to_grid=p_to_grid,
            p_to_user=p_to_user,
            e_pv_day=round(e_pv_day_1 + e_pv_day_2 + e_pv_day_3, 1),
            e_pv_day_1=e_pv_day_1,
            e_pv_day_2=e_pv_day_2,
            e_pv_day_3=e_pv_day_3,
            e_inv_day=_u16(data, 62) / 10.0,
            e_rec_day=_u16(data, 64) / 10.0,
            e_chg_day=_u16(data, 66) / 10.0,
            e_dischg_day=_u16(data, 68) / 10.0,
            e_eps_day=_u16(data, 70) / 10.0,
            e_to_grid_day=_u16(data, 72) / 10.0,
            e_to_user_day=_u16(data, 74) / 10.0,
            v_bus_1=_u16(data, 76) / 10.0,
            v_bus_2=_u16(data, 78) / 10.0,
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
        if len(data) != 80:
            raise LuxPowerProtocolError(
                f"InputBank2 requires 80 bytes, got {len(data)}"
            )

        e_pv_all_1 = _u32(data, 0) / 10.0
        e_pv_all_2 = _u32(data, 4) / 10.0
        e_pv_all_3 = _u32(data, 8) / 10.0

        return cls(
            e_pv_all=round(e_pv_all_1 + e_pv_all_2 + e_pv_all_3, 1),
            e_pv_all_1=e_pv_all_1,
            e_pv_all_2=e_pv_all_2,
            e_pv_all_3=e_pv_all_3,
            e_inv_all=_u32(data, 12) / 10.0,
            e_rec_all=_u32(data, 16) / 10.0,
            e_chg_all=_u32(data, 20) / 10.0,
            e_dischg_all=_u32(data, 24) / 10.0,
            e_eps_all=_u32(data, 28) / 10.0,
            e_to_grid_all=_u32(data, 32) / 10.0,
            e_to_user_all=_u32(data, 36) / 10.0,
            fault_code=_u32(data, 40),
            warning_code=_u32(data, 44),
            t_inner=_u16(data, 48),
            t_rad_1=_u16(data, 50),
            t_rad_2=_u16(data, 52),
            t_bat=_u16(data, 54),
            runtime=_u32(data, 58),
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
    def from_bytes(cls, data: bytes, *, current_scale: float = 100.0) -> "InputBank3":
        """Parse 80 raw bytes of input registers 80-119."""
        if len(data) != 80:
            raise LuxPowerProtocolError(
                f"InputBank3 requires 80 bytes, got {len(data)}"
            )

        return cls(
            max_chg_curr=_u16(data, 2) / current_scale,
            max_dischg_curr=_u16(data, 4) / current_scale,
            charge_volt_ref=_u16(data, 6) / 10.0,
            dischg_cut_volt=_u16(data, 8) / 10.0,
            bat_status_0=_u16(data, 10),
            bat_status_1=_u16(data, 12),
            bat_status_2=_u16(data, 14),
            bat_status_3=_u16(data, 16),
            bat_status_4=_u16(data, 18),
            bat_status_5=_u16(data, 20),
            bat_status_6=_u16(data, 22),
            bat_status_7=_u16(data, 24),
            bat_status_8=_u16(data, 26),
            bat_status_9=_u16(data, 28),
            bat_status_inv=_u16(data, 30),
            bat_count=_u16(data, 32),
            bat_capacity=_u16(data, 34),
            bat_current=_u16(data, 36) / 100.0,
            bms_event_1=_u16(data, 38),
            bms_event_2=_u16(data, 40),
            max_cell_voltage=_u16(data, 42) / 1000.0,
            min_cell_voltage=_u16(data, 44) / 1000.0,
            max_cell_temp=_u16(data, 46) / 10.0,
            min_cell_temp=_u16(data, 48) / 10.0,
            bms_fw_update_state=_u16(data, 50),
            cycle_count=_u16(data, 52),
            vbat_inv=_u16(data, 54) / 10.0,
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
        if len(data) < 14:
            raise LuxPowerProtocolError(
                f"InputBank4 requires at least 14 bytes, got {len(data)}"
            )

        v_gen = _u16(data, 2) / 10.0
        f_gen = _u16(data, 4) / 100.0
        p_gen = _u16(data, 6)
        e_gen_day = _u16(data, 8) / 10.0
        e_gen_all = _u32(data, 10) / 10.0

        if len(data) < 38:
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
            v_eps_l1=_u16(data, 14) / 10.0,
            v_eps_l2=_u16(data, 16) / 10.0,
            p_eps_l1=_u16(data, 18),
            p_eps_l2=_u16(data, 20),
            s_eps_l1=_u16(data, 22),
            s_eps_l2=_u16(data, 24),
            e_eps_l1_day=_u16(data, 26) / 10.0,
            e_eps_l2_day=_u16(data, 28) / 10.0,
            e_eps_l1_all=_u32(data, 30) / 10.0,
            e_eps_l2_all=_u32(data, 34) / 10.0,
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


def parse_input_all(values: bytes, *, current_scale: float = 100.0) -> InputData:
    """Parse a combined ReadInputAll payload (>=240 bytes, e.g. 254B protocol 5)."""
    if len(values) < 240:
        raise LuxPowerProtocolError(
            f"ReadInputAll requires at least 240 bytes, got {len(values)}"
        )

    bank1 = InputBank1.from_bytes(values[0:80])
    bank2 = InputBank2.from_bytes(values[80:160])
    bank3 = InputBank3.from_bytes(values[160:240], current_scale=current_scale)
    bank4 = InputBank4.from_bytes(values[240:]) if len(values) >= 254 else None
    return InputData.from_banks(bank1, bank2, bank3, bank4)


class InputAccumulator:
    """Collect individual input register banks and emit merged ``InputData``."""

    def __init__(self, required_banks: tuple[int, ...] = (1, 2, 3)) -> None:
        self._required_banks = required_banks
        self._bank1: InputBank1 | None = None
        self._bank2: InputBank2 | None = None
        self._bank3: InputBank3 | None = None
        self._bank4: InputBank4 | None = None

    def update(
        self, chunk: InputBank1 | InputBank2 | InputBank3 | InputBank4 | InputData
    ) -> InputData | None:
        """Store a decoded bank/snapshot and return ``InputData`` once complete."""
        if isinstance(chunk, InputData):
            return chunk
        if isinstance(chunk, InputBank1):
            self._bank1 = chunk
        elif isinstance(chunk, InputBank2):
            self._bank2 = chunk
        elif isinstance(chunk, InputBank3):
            self._bank3 = chunk
        else:
            self._bank4 = chunk

        return self.build()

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
        if not (0 <= self.start_hour <= 23 and 0 <= self.end_hour <= 23):
            raise ValueError("Hour must be between 0 and 23")
        if not (0 <= self.start_minute <= 59 and 0 <= self.end_minute <= 59):
            raise ValueError("Minute must be between 0 and 59")

    @classmethod
    def from_bytes(cls, data: bytes) -> "TimeSlot":
        """Decode a 4-byte ``[sh, sm, eh, em]`` payload."""
        if len(data) != 4:
            raise LuxPowerProtocolError(f"TimeSlot requires 4 bytes, got {len(data)}")
        return cls(
            start_hour=data[0],
            start_minute=data[1],
            end_hour=data[2],
            end_minute=data[3],
        )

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
        value = self.registers.get(21)
        return Register21Flags.from_u16(value) if value is not None else None

    def register_110_flags(self) -> Register110Flags | None:
        """Return decoded flags for holding register 110, if cached."""
        value = self.registers.get(110)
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
