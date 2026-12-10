"""Create an immutable deployment bundle from a clean, committed working tree."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile


FILES = [
    "config/compose/aws.yml", "config/nginx/aws.conf",
    "scripts/deploy/Deploy-App.sh", "scripts/deploy/render_runtime.py",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-image", required=True)
    parser.add_argument("--frontend-image", required=True)
    parser.add_argument("--output-dir", default=".local/releases")
    args = parser.parse_args()
    for value in (args.backend_image, args.frontend_image):
        if not re.fullmatch(r"ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", value):
            parser.error("Both images must use GHCR SHA-256 digests")
    root = Path(__file__).resolve().parents[2]
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=root).strip():
        parser.error("Commit the reviewed changes before packaging")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    output = (root / args.output_dir).resolve() / revision
    if not output.is_relative_to(root / ".local"):
        parser.error("Release outputs must stay in ignored .local/")
    output.mkdir(parents=True, exist_ok=True)
    archive = output / "bundle.tar.gz"
    if archive.exists():
        parser.error("Release already exists; reuse it or create a new reviewed commit")
    manifest = json.dumps({"revision": revision, "backend_image": args.backend_image,
                           "frontend_image": args.frontend_image}, sort_keys=True).encode()
    with archive.open("xb") as destination, tarfile.open(fileobj=destination, mode="w:gz") as bundle:
        for name in FILES:
            content = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=root)
            member = tarfile.TarInfo(name)
            member.size = len(content)
            member.mode = 0o755 if name.endswith(".sh") else 0o644
            bundle.addfile(member, io.BytesIO(content))
        member = tarfile.TarInfo("release.json")
        member.size = len(manifest)
        member.mode = 0o644
        bundle.addfile(member, io.BytesIO(manifest))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    print(json.dumps({"bundle": str(archive), "bundle_key": f"releases/{revision}/bundle.tar.gz",
                      "bundle_sha256": digest}, indent=2))


if __name__ == "__main__":
    main()
