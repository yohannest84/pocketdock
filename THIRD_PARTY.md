# Third-party notices

- The relative pan/tilt frame format follows [OM Research](https://github.com/alkersan/om-research/tree/b27c9230166346300af24cda95e487de69fddf5a). Its MIT license and attribution are in NOTICE.txt.
- [scrcpy 5.1](https://github.com/Genymobile/scrcpy/releases/tag/v5.1) and the associated Android tools are downloaded separately by the launcher with confirmation. See the upstream distribution for licenses.
- The portable application uses unmodified, dynamically loaded [Qt](https://download.qt.io/archive/qt/6.12/6.12.1/) and [Qt for Python, including PySide6 and Shiboken](https://code.qt.io/cgit/pyside/pyside-setup.git/?h=v6.12.1) 6.12.1 under the GNU Lesser General Public License version 3. The license texts are in licenses/. Corresponding upstream sources are linked above. You may replace the shared libraries in _internal with compatible versions and reverse engineer for debugging modifications to the libraries.
- CPython, Bleak, PyWin32, PyWinRT, typing-extensions and PyInstaller notices are collected in the portable archive's licenses/ folder. Exact runtime dependency versions appear in requirements.txt.
