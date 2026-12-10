"""Names and file-format constants of MLIP Active Learning Studio."""
APP_NAME = "MLIP Active Learning Studio"
SHORT_NAME = "MLIP-AL"
SCHEMA_VERSION = 1  # project.json format; bump when the layout changes

# Keys used in the labelled .extxyz files; they are the defaults of mace_run_train.
KEY_ENERGY = "REF_energy"
KEY_FORCES = "REF_forces"
KEY_STRESS = "REF_stress"

ROLE_TRAIN = "train"
ROLE_VALID = "valid"

# Pool item states
ST_POOL = "pool"
ST_SELECTED = "selected"
ST_LABELED = "labeled"
ST_REJECTED = "rejected"
