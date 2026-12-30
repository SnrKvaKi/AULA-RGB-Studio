# -*- mode: python ; coding: utf-8 -*-
import sys
from PyInstaller.utils.hooks import collect_all, copy_metadata

name = 'AULA-RGB-Studio'
datas = [('assets', 'assets')]
binaries, imports = [], []
if sys.platform == 'win32':
    data, libs, modules = collect_all('pyaudiowpatch')
    datas.extend(data)
    binaries.extend(libs)
    imports.extend(modules)
for module in ['PySide6_Essentials','shiboken6','numpy','hidapi','pillow','psutil','open-aula-f75-api']:
    datas.extend(copy_metadata(module))
a = Analysis(['main.py'], pathex=[], binaries=binaries, datas=datas,
    hiddenimports=imports, excludes=['tkinter','matplotlib','IPython','pytest','PySide6.QtQml','PySide6.QtQuick'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, icon='assets/studio.png',
    console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
