"""Build a Colab ZIP with only the REAL_FINAL runtime and six public inputs."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "REAL_FINAL_RUN.zip"
FILES = [ROOT / name for name in (
    "run_real_final_colab.py", "run_realtime_280.py", "retime_replaced.py",
    "skip_collision_layers.py", "README_COLAB.md",
)]
FILES += sorted((ROOT / "src").glob("*.py"))
FILES += [ROOT / "WAAM_Validator" / name for name in
          ("pyproject.toml", "README.md", "LICENSE", "NOTICE")]
FILES += [path for path in (ROOT / "WAAM_Validator" / "src" / "waam_validator").rglob("*")
          if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"]
for number in range(1, 7):
    case = ROOT / "data" / f"case_{number:02d}"
    FILES += [case / "config.yaml", case / "target.stl"]
assert all(path.is_file() for path in FILES)
manifest = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in FILES}
with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as archive:
    for path in FILES:
        archive.write(path, "REAL_FINAL_RUN/" + path.relative_to(ROOT).as_posix())
    archive.writestr("REAL_FINAL_RUN/SHA256SUMS.json", json.dumps(manifest, indent=2))
print(OUTPUT, "files", len(FILES), "bytes", OUTPUT.stat().st_size)
