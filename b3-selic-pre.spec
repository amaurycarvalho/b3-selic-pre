# -*- mode: python ; coding: utf-8 -*-
import sys
import os

sys.path.insert(0, os.path.join(SPECPATH, 'src'))
from b3_selic_pre import __version__

if sys.platform == 'win32':
    icon_file = 'src/b3_selic_pre/icons/b3_selic_pre.ico'
elif sys.platform == 'darwin':
    icon_file = 'src/b3_selic_pre/icons/b3_selic_pre.icns'
else:
    icon_file = None

upx_enabled = sys.platform != 'darwin'
console_enabled = sys.platform != 'darwin'

a = Analysis(
    ['src/b3_selic_pre/__main__.py'],
    pathex=[],
    binaries=[],
    datas=[('src/b3_selic_pre/icons', '.')],
    hiddenimports=[
        'tkinter',
        'PIL',
        'PIL._tkinter_finder',
        'matplotlib',
        'matplotlib.figure',
        'matplotlib.backends.backend_tkagg',
        'mpl_toolkits',
        'mpl_toolkits.mplot3d',
        'ctypes',
        'pyxclip',
        'tkcalendar',
        'tkcalendar.entry',
        'tkcalendar.calendar_',
        'tkcalendar.tooltip',
        'b3_selic_pre.presentation.mcp',
        'b3_selic_pre.presentation.mcp.command',
        'b3_selic_pre.presentation.mcp.server',
        'b3_selic_pre.presentation.mcp.dispatch',
        'b3_selic_pre.presentation.mcp.tools',
        'b3_selic_pre.presentation.mcp.tool_handlers',
        'b3_selic_pre.presentation.mcp.tool_inputs',
        'b3_selic_pre.presentation.mcp.catalog',
        'b3_selic_pre.presentation.mcp.context',
        'b3_selic_pre.presentation.mcp.protocol',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='b3-selic-pre',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=upx_enabled,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=console_enabled,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_file,
)

if sys.platform == 'darwin':
    app = BUNDLE(
        exe,
        name='b3-selic-pre.app',
        icon=icon_file,
        bundle_identifier='com.github.amaurycarvalho.b3-selic-pre',
        info_plist={
            'CFBundleShortVersionString': __version__,
            'CFBundleVersion': __version__,
            'NSHighResolutionCapable': True,
        },
    )
