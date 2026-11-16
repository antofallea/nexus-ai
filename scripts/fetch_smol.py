"""Install the exact benchmark checkpoint. Does not execute repository code."""

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

REVISION = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
BASE = f"https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/resolve/{REVISION}"
FILES = {
    "config.json": "8eb740e8bbe4cff95ea7b4588d17a2432deb16e8075bc5828ff7ba9be94d982a",
    "generation_config.json": "87b916edaaab66b3899b9d0dd0752727dff6666686da0504d89ae0a6e055a013",
    "model.safetensors": "5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c",
    "special_tokens_map.json": "2b7379f3ae813529281a5c602bc5a11c1d4e0a99107aaa597fe936c1e813ca52",
    "tokenizer.json": "9ca9acddb6525a194ec8ac7a87f24fbba7232a9a15ffa1af0c1224fcd888e47c",
    "tokenizer_config.json": "4ec77d44f62efeb38d7e044a1db318f6a939438425312dfa333b8382dbad98df",
}


def fetch():
    root = Path(os.getenv("NEXUS_MODELS", "models"))
    root.mkdir(exist_ok=True, parents=True)
    target = root / "smol"
    if target.exists():
        for name, digest in FILES.items():
            with (target / name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(f"{name} mismatch, use a fresh NEXUS_MODELS directory")
        print("Verified", target)
        return
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp) / "checkpoint"
        folder.mkdir()
        for name, digest in FILES.items():
            print("Fetching", name)
            value = hashlib.sha256()
            with (
                urlopen(f"{BASE}/{name}", timeout=120) as response,
                (folder / name).open("wb") as file,
            ):
                while block := response.read(1 << 20):
                    value.update(block)
                    file.write(block)
            if value.hexdigest() != digest:
                raise ValueError(f"{name} checksum mismatch")
        folder.rename(target)
    print("Installed", target)


if __name__ == "__main__":
    fetch()
