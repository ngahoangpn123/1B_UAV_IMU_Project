# Data model

All values in this document come from [configs/common.yaml](../configs/common.yaml).

## 1. Processing chain

```
reference trajectory ─► flight controller ─► 4 motors ─► 6-DOF dynamics ─► clean IMU ─► + motor vibration + white noise ─► measured IMU
```

1. **Reference trajectory**: written by the user in YAML. Segments are joined continuously up to acceleration (C2), so there are no unphysical jerks. Trajectories requiring more than 85 % of the maximum thrust or more than 60° of tilt are rejected.
2. **Cascaded flight controller** (an autopilot): position → attitude → body rate → motor commands. It uses the true state, so the data do not depend on any team's filter.
3. **6-DOF rigid-body dynamics** (body frame FLU, world frame z up), integrated with RK4 at a step of 1/fs = 0.5 ms:

```
m·v̇ = R·[0, 0, ΣT_i] − m·g·e_z − c_d·v           Newton: translation (3 DOF)
J·ω̇ = τ − ω × Jω                                  Euler: rotation (3 DOF)
q̇   = ½ q ⊗ [0, ω]                                 attitude (unit quaternion)
T_i = k_f ω_i²,  Q_i = k_m ω_i²,  ω̇_i = (ω_cmd,i − ω_i)/τ_m      motor i = 1..4
```

4. **Clean IMU signals (ground truth):**
   - `gyro_true = ω` (body angular rate)
   - `acc_true = Rᵀ(a − g)`, the specific force: [0, 0, +9.81] at rest, 0 in free fall.

5. **Measured IMU = clean IMU + 2 noise types**, added at every sample n of the flight:

```
meas[n] = true[n] + vib[n] + white[n]

vib[n]   = Σ_{motor i=1..4} Σ_{k=1..3} h_k · A · (ω_i[n]/ω_hover)² · sin(k·φ_i[n] + θ_ik) · g_axis
φ_i[n]   = Σ_{m≤n} ω_i[m] / fs                          (rotor angle of motor i)
white[n] ~ N(0, σ²),   σ = noise_density · √(fs/2)
```

| Symbol | Meaning | Value |
|---|---|---|
| h_k | relative amplitude of harmonic k (`harmonics`) | 1; 0.5; 0.25 |
| A | per-motor amplitude, 1st harmonic, at hover (`gyro_amp`, `acc_amp`) | 0.12 rad/s; 1.5 m/s² |
| g_axis | per-axis gain x, y, z | gyroscope [1; 1; 0.5]; accelerometer [0.7; 0.7; 1] |
| θ_ik | random initial phase, drawn once per file from the seed | 0–2π |
| σ | white-noise standard deviation | gyroscope ≈ 0.0044 rad/s; accelerometer ≈ 0.05 m/s² |

## 2. The two noise types

**Noise 1: motor vibration.** Propellers and rotors are never perfectly balanced, so every revolution shakes the frame once, with a force proportional to the square of the rotor speed.
- k = 1 (rotor frequency): mass imbalance, the strongest component.
- k = 2: blade-pass frequency of a 2-blade propeller, medium.
- k = 3: weaker.

At hover the vibration lines sit at **150, 300 and 450 Hz**. When the vehicle manoeuvres, the rotor speeds change and the vibration frequencies move with them. The level corresponds to roughly ±1 g on the accelerometer, typical of a small multirotor with a hard-mounted flight controller.

**Noise 2: sensor white noise.** Random electronic noise of the IMU chip, with the same power at all frequencies and an independent value at every sample. The level follows a common MEMS IMU (BMI270: about 0.008 °/s/√Hz and 160 µg/√Hz). Check the datasheet before quoting these figures.

## 3. Vehicle parameters

| Parameter (`drone`) | Value | Meaning |
|---|---|---|
| `mass_kg` | 0.8 kg | total mass (250 mm-class quadrotor) |
| `arm_m` | 0.12 m | centre to motor distance, X configuration |
| `inertia_kg_m2` | diag(4, 4, 7)·10⁻³ | principal moments of inertia about x, y, z |
| `hover_rotor_hz` | 150 rev/s | rotor speed at hover (9000 RPM) = fundamental vibration frequency |
| `thrust_to_weight` | 2.5 | maximum total thrust is 2.5 × weight |
| `idle_thrust_frac` | 5 % | motors never stop in flight |
| `motor_time_const_s` | 20 ms | motors need time to change speed |
| `torque_to_thrust_m` | 0.015 m | propeller drag torque per unit thrust, produces the yaw moment |
| `drag_N_per_m_s` | 0.1 | linear aerodynamic drag |
| `motor_spin` | [+1, −1, +1, −1] | diagonal motor pairs spin in opposite directions |

Propeller diameter and pitch, motor KV and battery voltage are not declared separately. Their effect on the data is captured by the *hover rotor speed*, the *maximum thrust* and the *motor time constant*. The thrust coefficient k_f follows from the condition "at 150 rev/s the total thrust equals the weight".

## 4. References

- Quadrotor model and controller: Mellinger & Kumar (ICRA 2011); Lee, Leok & McClamroch (CDC 2010).

## 5. Model limitations

- Vibration amplitudes and harmonic ratios are **assumptions**, not calibrated against a real sensor.
- At hover the 4 motors spin at exactly the same speed.
- The vibration does not feed back into the vehicle motion.
