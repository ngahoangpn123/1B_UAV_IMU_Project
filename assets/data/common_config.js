window.COMMON_CONFIG={
 "version": "1.0.0",
 "sampling": {
  "fs_hz": 2000
 },
 "drone": {
  "mass_kg": 0.8,
  "gravity_m_s2": 9.81,
  "arm_m": 0.12,
  "inertia_kg_m2": [
   0.004,
   0.004,
   0.007
  ],
  "hover_rotor_hz": 150,
  "thrust_to_weight": 2.5,
  "idle_thrust_frac": 0.05,
  "motor_time_const_s": 0.02,
  "torque_to_thrust_m": 0.015,
  "drag_N_per_m_s": 0.1,
  "motor_spin": [
   1,
   -1,
   1,
   -1
  ]
 },
 "controller": {
  "kp_position": [
   4.0,
   4.0,
   6.0
  ],
  "kd_velocity": [
   3.6,
   3.6,
   4.5
  ],
  "k_attitude": [
   9.0,
   9.0,
   5.0
  ],
  "k_rate": [
   28.0,
   28.0,
   15.0
  ]
 },
 "limits": {
  "tilt_max_deg": 60,
  "thrust_margin": 0.85
 },
 "vibration": {
  "harmonics": [
   1.0,
   0.5,
   0.25
  ],
  "gyro_amp": 0.12,
  "acc_amp": 1.5,
  "gyro_axis_gain": [
   1.0,
   1.0,
   0.5
  ],
  "acc_axis_gain": [
   0.7,
   0.7,
   1.0
  ]
 },
 "sensor_noise": {
  "gyro_density": 0.00014,
  "acc_density": 0.0016
 }
};