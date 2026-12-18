
import numpy as np


class DynamicNotchBiquad:
    """
    Second-order IIR notch filter with time-varying center frequency.

    Direct Form II Transposed implementation.
    Numerator is normalized to obtain unity gain at DC.
    """

    def __init__(self, fs, q=20.0):
        if fs <= 0:
            raise ValueError("Sampling frequency must be positive.")

        if q <= 0:
            raise ValueError("Q must be positive.")

        self.fs = float(fs)
        self.q = float(q)

        self.b0 = 1.0
        self.b1 = 0.0
        self.b2 = 0.0

        self.a1 = 0.0
        self.a2 = 0.0

        # Direct Form II Transposed states
        self.z1 = 0.0
        self.z2 = 0.0

        self.f0 = None

    def reset(self):
        """Reset internal filter states."""
        self.z1 = 0.0
        self.z2 = 0.0

    def update_frequency(self, f0):
        """
        Update notch center frequency.

        Parameters
        ----------
        f0 : float
            Notch center frequency in Hz.
        """

        f0 = float(f0)

        if not np.isfinite(f0):
            raise ValueError("Notch frequency must be finite.")

        if f0 <= 0.0 or f0 >= self.fs / 2.0:
            raise ValueError(
                f"Notch frequency must be between 0 and Nyquist. Got {f0} Hz."
            )

        omega = 2.0 * np.pi * f0 / self.fs
        cos_omega = np.cos(omega)

        # Pole radius controls notch bandwidth.
        r = np.exp(
            -np.pi * f0 / (self.q * self.fs)
        )

        # Denominator coefficients.
        self.a1 = -2.0 * r * cos_omega
        self.a2 = r * r

        # Numerator normalization:
        # Make the DC gain equal to 1.
        denominator_at_dc = (
            1.0 - 2.0 * r * cos_omega + r * r
        )

        numerator_at_dc = (
            2.0 - 2.0 * cos_omega
        )

        gain = denominator_at_dc / numerator_at_dc

        self.b0 = gain
        self.b1 = -2.0 * gain * cos_omega
        self.b2 = gain

        self.f0 = f0

    def process_sample(self, x):
        """
        Process one input sample.
        """

        x = float(x)

        y = self.b0 * x + self.z1

        self.z1 = (
            self.b1 * x
            - self.a1 * y
            + self.z2
        )

        self.z2 = (
            self.b2 * x
            - self.a2 * y
        )

        return y

    def process(self, x, f0):
        """
        Process a signal using either a fixed or time-varying frequency.

        Parameters
        ----------
        x : array_like
            Input signal.

        f0 : float or array_like
            Fixed notch frequency or one frequency per sample.

        Returns
        -------
        y : ndarray
            Filtered signal.
        """

        x = np.asarray(x, dtype=float)

        if x.ndim != 1:
            raise ValueError("Input signal must be one-dimensional.")

        if np.isscalar(f0):
            frequencies = np.full(len(x), float(f0))
        else:
            frequencies = np.asarray(f0, dtype=float)

            if frequencies.shape != x.shape:
                raise ValueError(
                    "Frequency array must have the same shape as input."
                )

        y = np.zeros_like(x)

        for n in range(len(x)):
            self.update_frequency(frequencies[n])
            y[n] = self.process_sample(x[n])

        return y


class DynamicHarmonicNotch:
    """
    Dynamic harmonic notch filter.

    Architecture:
        3 axes x 4 motors x 3 harmonics = 36 biquad filters.

    Each axis has an independent cascade of 12 notch filters.

    Input:
        gyro_meas: (N, 3), rad/s
        motor_speed: (N, 4), rad/s

    Output:
        gyro_filt: (N, 3), rad/s
    """

    def __init__(
        self,
        fs,
        q=20.0,
        num_motors=4,
        num_harmonics=3
    ):
        self.fs = float(fs)
        self.q = float(q)

        self.num_motors = int(num_motors)
        self.num_harmonics = int(num_harmonics)

        if self.fs <= 0:
            raise ValueError("Sampling frequency must be positive.")

        if self.num_motors <= 0:
            raise ValueError("Number of motors must be positive.")

        if self.num_harmonics <= 0:
            raise ValueError("Number of harmonics must be positive.")

        # Independent filters for each axis, motor and harmonic.
        self.filters = [
            [
                [
                    DynamicNotchBiquad(self.fs, self.q)
                    for _ in range(self.num_harmonics)
                ]
                for _ in range(self.num_motors)
            ]
            for _ in range(3)
        ]

    def reset(self):
        """Reset all filter states."""

        for axis in range(3):
            for motor in range(self.num_motors):
                for harmonic in range(self.num_harmonics):
                    self.filters[axis][motor][harmonic].reset()

    def process(self, gyro_meas, motor_speed):
        """
        Apply dynamic harmonic notch filtering.

        Parameters
        ----------
        gyro_meas : ndarray, shape (N, 3)
            Measured gyroscope data in rad/s.

        motor_speed : ndarray, shape (N, 4)
            Individual motor angular velocities in rad/s.

        Returns
        -------
        gyro_filt : ndarray, shape (N, 3)
            Filtered gyroscope data.
        """

        gyro_meas = np.asarray(gyro_meas, dtype=float)
        motor_speed = np.asarray(motor_speed, dtype=float)

        if gyro_meas.ndim != 2 or gyro_meas.shape[1] != 3:
            raise ValueError(
                "gyro_meas must have shape (N, 3)."
            )

        if motor_speed.shape != (
            len(gyro_meas),
            self.num_motors
        ):
            raise ValueError(
                f"motor_speed must have shape "
                f"(N, {self.num_motors})."
            )

        if not np.all(np.isfinite(gyro_meas)):
            raise ValueError("gyro_meas contains NaN or Inf.")

        if not np.all(np.isfinite(motor_speed)):
            raise ValueError("motor_speed contains NaN or Inf.")

        n_samples = len(gyro_meas)

        gyro_filt = np.zeros_like(gyro_meas)

        nyquist = self.fs / 2.0

        for n in range(n_samples):

            for axis in range(3):

                value = gyro_meas[n, axis]

                # Cascade all motor harmonics.
                for motor in range(self.num_motors):

                    motor_omega = motor_speed[n, motor]

                    for harmonic in range(
                        1,
                        self.num_harmonics + 1
                    ):

                        f0 = (
                            harmonic
                            * abs(motor_omega)
                            / (2.0 * np.pi)
                        )

                        # Skip frequencies outside valid range.
                        if not np.isfinite(f0):
                            continue

                        if f0 <= 0.0 or f0 >= nyquist:
                            continue

                        notch = self.filters[
                            axis
                        ][
                            motor
                        ][
                            harmonic - 1
                        ]

                        notch.update_frequency(f0)

                        value = notch.process_sample(value)

                gyro_filt[n, axis] = value

        return gyro_filt
