from dataclasses import dataclass
from pathlib import Path
from core.env_registry import discover_environments

SUPPORTED_TASKS = ("relax", "md", "vib", "rdf", "msd", "eos")
SUPPORTED_DEVICES = ("cpu", "cuda")

@dataclass(frozen=True)
class RunSpec:
    env_name: str
    device: str
    task: str
    structure_path: str | None = None

    def python_executable(self, envs: dict[str, Path] | None = None) -> Path | None:
        registry = envs if envs is not None else discover_environments()
        return registry.get(self.env_name)

    def validate(self, envs: dict[str, Path] | None = None) -> list[str]:
        errors: list[str] = []
        registry = envs if envs is not None else discover_environments()
        if self.env_name not in registry:
            errors.append(f"Environment not found: {self.env_name}")
        if self.device not in SUPPORTED_DEVICES:
            errors.append(f"Unsupported device: {self.device}")
        if self.task not in SUPPORTED_TASKS:
            errors.append(f"Unsupported task: {self.task}")
        if self.structure_path and not Path(self.structure_path).exists():
            errors.append(f"Structure file missing: {self.structure_path}")
        return errors
