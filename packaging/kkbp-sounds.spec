# PyInstaller spec: one folder with two programs that share it, `kkbp-sounds` (the window, no
# console) and `kkbp-sounds-cli` (the command line), plus the tools in bin/. On macOS the window is
# also wrapped as kkbp-sounds.app. Run through tools/build_app.py, which sets KKBP_SOUNDS_TOOLS.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

REPO = Path(SPECPATH).parent
TOOLS = Path(os.environ["KKBP_SOUNDS_TOOLS"])

datas = collect_data_files("UnityPy")
datas += [(str(p), str(Path("bin") / p.relative_to(TOOLS).parent)) for p in TOOLS.rglob("*") if p.is_file()]
datas += [(str(REPO / name), ".") for name in ("LICENSE", "NOTICE")]
hidden = collect_submodules("UnityPy")
# UnityPy's texture and FMOD codecs: reading AudioClips never loads them (checked by blocking them).
excludes = ["tkinter", "unittest", "pydoc", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
            "astc_encoder", "texture2ddecoder", "etcpak", "fmod_toolkit", "pyfmodex", "archspec"]

a = Analysis([str(REPO / "packaging" / "gui_main.py"), str(REPO / "packaging" / "cli_main.py")],
             pathex=[str(REPO / "src")], datas=datas, hiddenimports=hidden, excludes=excludes)
pyz = PYZ(a.pure)

gui = EXE(pyz, [s for s in a.scripts if s[0] == "gui_main"], exclude_binaries=True, name="kkbp-sounds",
          console=False, upx=False)
cli = EXE(pyz, [s for s in a.scripts if s[0] == "cli_main"], exclude_binaries=True, name="kkbp-sounds-cli",
          console=True, upx=False)
coll = COLLECT(gui, cli, a.binaries, a.datas, name="kkbp-sounds", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(coll, name="kkbp-sounds.app", bundle_identifier="dev.kkbp.sounds",
                 info_plist={"NSHighResolutionCapable": True})
