# Tests for phase_calibrate.py: corrections around a calibration run.
import os
import sys
from unittest.mock import Mock

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from extras import phase_calibrate  # noqa: E402


class FakePhaseStepping:
    def __init__(self, corrections):
        self.corrections = dict(corrections)
        self.uploaded = []

    def get_harmonic(self, direction, harmonic):
        return self.corrections.get((direction, harmonic), 0j)

    def set_harmonic(self, direction, harmonic, value):
        self.corrections[(direction, harmonic)] = value

    def apply_corrections(self):
        self.uploaded.append(dict(self.corrections))


EARLIER = {
    ("forward", 2): 0.01 + 0.02j,
    ("backward", 2): -0.01j,
    ("forward", 4): 0.005,
    ("backward", 1): 0.003j,
}


def _uncorrected(ps, harmonics):
    return phase_calibrate.PhaseCalibrate._uncorrected(None, ps, harmonics)


def test_calibration_starts_without_correction():
    ps = FakePhaseStepping(EARLIER)
    with _uncorrected(ps, [2, 4]):
        assert ps.uploaded[-1][("forward", 2)] == 0j
        assert ps.uploaded[-1][("backward", 2)] == 0j
        assert ps.uploaded[-1][("forward", 4)] == 0j
        assert ps.uploaded[-1][("backward", 1)] == 0.003j
        ps.set_harmonic("forward", 2, 0.04j)
    assert ps.corrections[("forward", 2)] == 0.04j
    assert ps.corrections[("backward", 2)] == 0j


def test_failed_calibration_restores_earlier_corrections():
    ps = FakePhaseStepping(EARLIER)
    with pytest.raises(RuntimeError):
        with _uncorrected(ps, [2, 4]):
            ps.set_harmonic("forward", 2, 0.04j)
            raise RuntimeError("accelerometer lost")
    assert ps.uploaded[-1] == {
        **EARLIER,
        ("backward", 4): 0j,
    }


@pytest.mark.parametrize("phase_sign", [1, -1])
def test_coherent_measurements_follow_electrical_phase(phase_sign):
    speed, period = 45.0, 0.8
    omega = 2 * np.pi * speed / period
    t = np.arange(800) / 1600.0
    # Distinct complex displacements also verify the travel direction labels.
    displacement = {1: 0.001 + 0.002j, -1: -0.003 + 0.001j}
    signals = []
    windows = []
    for direction, start in ((1, 0.0), (-1, 1.0)):
        angle = phase_sign * direction * omega * t
        signals.append(omega**2 * (displacement[direction] * np.exp(1j * angle)).real)
        windows.append((speed, direction, start, start + 0.5))

    calibration = object.__new__(phase_calibrate.PhaseCalibrate)
    calibration._run_test = Mock(return_value=(
        np.concatenate([t, 1.0 + t]), np.concatenate(signals), windows
    ))
    test = {"period": period, "plan": [(speed, None, None)]}
    result = calibration._measure_coherent(None, test, [speed], 1, 1, phase_sign)
    for direction in displacement:
        assert result[direction][speed] == pytest.approx(
            displacement[direction], rel=1e-4
        )
