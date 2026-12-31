"""Domain knowledge: artifact kinds, recovery recipes and hazard patterns."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    id: str
    label: str
    group: str
    base_minutes: float
    mb_per_minute: float
    harm: float


KINDS = {
    "node_modules": Kind("node_modules", "Node packages", "dependency", 1.0, 200, 30),
    "venv": Kind("venv", "Python environment", "dependency", 2.0, 150, 30),
    "pycache": Kind("pycache", "Python bytecode", "cache", 0.1, 5000, 10),
    "tool_cache": Kind("tool_cache", "Tool cache", "cache", 0.1, 2000, 10),
    "build": Kind("build", "Build output", "generated", 2.0, 100, 40),
    "log": Kind("log", "Old log file", "log", 0.1, 100000, 25),
    "duplicate": Kind("duplicate", "Duplicate copy", "duplicate", 0.1, 100000, 30),
}

DIR_NAMES = {
    "node_modules": "node_modules",
    ".venv": "venv",
    "venv": "venv",
    "env": "venv",
    "__pycache__": "pycache",
    ".pytest_cache": "tool_cache",
    ".mypy_cache": "tool_cache",
    ".ruff_cache": "tool_cache",
    ".next": "build",
    "build": "build",
    "dist": "build",
    "out": "build",
    "target": "build",
}

GENERIC_NAMES = {"build", "dist", "out", "target", "env"}

RECIPES = {
    "node_modules": [
        ("package-lock.json", "npm ci"),
        ("yarn.lock", "yarn install --frozen-lockfile"),
        ("pnpm-lock.yaml", "pnpm install --frozen-lockfile"),
        ("package.json", "npm install"),
    ],
    "venv": [
        ("requirements.txt", "python -m venv {name} && pip install -r requirements.txt"),
        ("pyproject.toml", "python -m venv {name} && pip install -e ."),
    ],
    "build": [
        ("package.json", "npm run build"),
        ("CMakeLists.txt", "cmake -B {name} && cmake --build {name}"),
        ("Cargo.toml", "cargo build"),
        ("pom.xml", "mvn package"),
        ("build.gradle", "gradle build"),
        ("pyproject.toml", "python -m build"),
        ("setup.py", "python -m build"),
    ],
}

AUTO_RECIPES = {
    "pycache": "recreated automatically by Python",
    "tool_cache": "recreated automatically by the tool",
    "log": "not rebuilt; the application writes new logs",
    "duplicate": "not rebuilt; an identical copy is kept",
}

PROJECT_MARKERS = {
    "package.json", "requirements.txt", "pyproject.toml", "setup.py",
    "CMakeLists.txt", "Cargo.toml", "pom.xml", "build.gradle", ".git",
}

BUILD_OUTPUT_SUFFIXES = {
    ".map", ".o", ".obj", ".class", ".jar", ".whl", ".pyc", ".so", ".dll", ".exe", ".a", ".lib",
}
BUILD_OUTPUT_ENDINGS = (".min.js", ".min.css", ".bundle.js", ".tar.gz")

USER_SUFFIXES = {
    ".docx", ".doc", ".xlsx", ".pptx", ".psd", ".ipynb", ".csv", ".tex", ".odt",
    ".pt", ".pth", ".ckpt", ".h5", ".onnx", ".safetensors", ".db", ".sqlite", ".blend",
}
SOURCE_SUFFIXES = {".py", ".js", ".ts", ".java", ".c", ".cpp", ".md", ".txt", ".sql"}

SECRET_NAMES = {
    ".env", ".env.local", ".env.production", "id_rsa", "id_ed25519",
    "credentials.json", "secrets.json", "service-account.json",
}
SECRET_SUFFIXES = {".kdbx", ".pfx", ".p12"}

PIN_FILE = ".safesweepkeep"
STATE_DIR = ".safesweep"

DUPLICATE_MIN_BYTES = 100 * 1024
LOG_MIN_BYTES = 20 * 1024
LOG_STALE_DAYS = 30
ACTIVE_DAYS = 7
