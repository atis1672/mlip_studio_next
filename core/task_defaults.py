TASK_DEFAULTS: dict[str, dict[str, float | int]] = {
    "relax": {"fmax": 0.02, "max_steps": 200},
    "md": {"dt_fs": 1.0, "temp_k": 300.0, "steps": 500},
    "vib": {"delta_a": 0.01, "n_images": 2},
    "rdf": {"rmax_a": 8.0, "nbins": 100},
    "msd": {"dt_fs": 1.0, "max_lag_steps": 200},
    "eos": {"scale_min": 0.94, "scale_max": 1.06, "n_points": 7},
}

def get_task_defaults(task: str) -> dict[str, float | int]:
    key = (task or "").strip().lower()
    return dict(TASK_DEFAULTS.get(key, {}))
