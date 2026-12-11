"""Build the AYON server upload ZIP and its nested client payload."""

import argparse
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import package


def create_package(output_dir):
    root = Path(__file__).resolve().parent
    client_root = root / "client"
    client_payload = BytesIO()
    with ZipFile(client_payload, "w", ZIP_DEFLATED) as client_zip:
        for path in sorted((client_root / package.client_dir).rglob("*.py")):
            relative = path.relative_to(client_root).as_posix()
            if relative == f"{package.client_dir}/version.py":
                client_zip.writestr(relative, f"__version__ = {package.version!r}\n")
            else:
                client_zip.write(path, relative)

    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / f"{package.name}-{package.version}.zip"
    with ZipFile(destination, "w", ZIP_DEFLATED) as addon_zip:
        addon_zip.write(root / "package.py", "package.py")
        for path in sorted((root / "server").rglob("*.py")):
            addon_zip.write(path, path.relative_to(root).as_posix())
        addon_zip.writestr("private/client.zip", client_payload.getvalue())
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    print(create_package(args.output))
