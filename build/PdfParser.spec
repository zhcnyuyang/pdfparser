# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import copy_metadata

datas = [('H:/pdfparser/assets/icon.svg', 'assets'), ('H:/pdfparser/frontpage', 'frontpage')]
datas += collect_data_files('docvortex')
datas += collect_data_files('mineru')
datas += collect_data_files('latex2mathml')
datas += collect_data_files('ziamath')
datas += collect_data_files('ziafont')
datas += collect_data_files('reportlab')
datas += collect_data_files('magika')
datas += copy_metadata('sqlite-utils')
datas += copy_metadata('latex2mathml')
datas += copy_metadata('magika')
datas += copy_metadata('mineru-llama-cpp')


a = Analysis(
    ['H:/pdfparser/mainframe.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['docvortex._native', 'pystray._win32', 'webview.platforms.winforms', 'webview.platforms.edgechromium'],
    hookspath=['H:/pdfparser/pyinstaller_hooks'],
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
    name='PdfParser',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='H:/pdfparser/build/PdfParser.version.txt',
    icon=['H:/pdfparser/build/PdfParser.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PdfParser',
)
