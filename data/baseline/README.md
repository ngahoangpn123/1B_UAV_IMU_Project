# Baseline data

Datasets written by `python3 -m src.data_generator.generate --config configs/traj/<file>.yaml`.
Each run writes `<name>_input.npz` (measured data) and `<name>_truth.npz` (ground truth). Format: [docs/interface.md](../../docs/interface.md).

`.npz` files are not committed (see `.gitignore`): they can be regenerated from the trajectory file and seed.
