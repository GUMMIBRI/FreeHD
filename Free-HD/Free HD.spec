# -*- mode: python ; coding: utf-8 -*-


import os
from pathlib import Path

sharc = os.environ.get("FREEHD_NAM_ROOT")
paths = [SPECPATH, '../DT-Studio']
extra = []
if sharc:
    root = Path(sharc).resolve()
    paths.append(str(root / 'tools/sharc'))
    extra = [(str(root / 'src/sharc/nam_a2.asm'), '.'),
             (str(root / 'LICENSE'), 'notices/hx-stomp-nam')]

a = Analysis(
    ['HD Builder.pyw'],
    pathex=paths,
    binaries=[('nam_slot/build/probe.dll','.')],
    datas=[('dt_references.json', '.'), ('prox_routes.json', '.'), ('stock_catalog.csv', '.'),
           ('../DT-Studio/references.json','.'),('../DT-Studio/recipes.json','.'),
           ('../DT-Studio/notices','notices')]+extra,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Free HD',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
