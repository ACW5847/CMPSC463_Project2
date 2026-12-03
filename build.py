import shutil
from pathlib import Path

import PyInstaller.__main__

from process_data import DATA_DIR

ROOT = Path(__file__).resolve().parent
APP_NAME = "PA Healthcare Finder"
DATA_FILES = ("nodes.parquet", "edges", "graph_metadata.json", "facilities.csv")


def copy_data(app_dir: Path):
    target = app_dir / "data" / DATA_DIR.name
    target.mkdir(parents=True, exist_ok=True)
    for name in DATA_FILES:
        source = DATA_DIR / name
        if source.is_dir():
            shutil.copytree(source, target / name, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target / name)


def main():
    PyInstaller.__main__.run([
        str(ROOT / "app.py"),
        "--name", APP_NAME,
        "--windowed",
        "--noconfirm",
        "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        "--paths", str(ROOT),
        "--collect-data", "customtkinter",
        "--collect-all", "pyproj",
        "--collect-all", "pyogrio",
        "--collect-all", "shapely",
        "--copy-metadata", "osmnx",
        "--exclude-module", "pyrosm",
        "--exclude-module", "matplotlib",
    ])
    app_dir = ROOT / "dist" / APP_NAME
    copy_data(app_dir)
    print(f"Built {app_dir / (APP_NAME + '.exe')}")


if __name__ == "__main__":
    main()
