# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['Paoletta.py'],
    pathex=[],
    binaries=[],
    datas=[('characters.json', '.'), ('settings.json', '.'), ('prompts', 'prompts'), ('images', 'images')],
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
    [],
    exclude_binaries=True,
    name='Paoletta',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    icon='images\\icona.ico',
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Paoletta',
)
