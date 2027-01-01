# Third-party software in Pacecrest

Pacecrest is built with the software below. Each part belongs to its authors and stays under its own license.

## Qt and Qt for Python (PySide6, Shiboken6) 6.12.1

Pacecrest uses Qt and Qt for Python under the GNU Lesser General Public License, version 3. Copyright (C) The Qt Company Ltd. and other contributors. Pacecrest does not change them.

- License texts: `licenses/LGPL-3.0.txt` and `licenses/GPL-3.0.txt`
- Qt for Python source: https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/
- Qt source: https://download.qt.io/official_releases/qt/6.12/6.12.1/
- Parts that Qt itself includes: https://doc.qt.io/qt-6/licenses-used-in-qt.html

You may replace the Qt and PySide6 libraries with your own compatible builds. They are separate DLL and PYD files in the `_internal\PySide6` folder where Pacecrest is installed.

## FFmpeg (used by Qt Multimedia)

The Qt Multimedia module includes FFmpeg libraries under the GNU Lesser General Public License, version 2.1 or later (`licenses/LGPL-2.1.txt`). Source and details: https://ffmpeg.org/ and https://doc.qt.io/qt-6/qtmultimedia-index.html

## whisper.cpp (writes down speech on this PC)

`_internal\voice\whisper-cli.exe` is built from whisper.cpp 1.9.2 with ggml, copyright The ggml authors, under the MIT License (`licenses/whisper.cpp-MIT.txt`). Source: https://github.com/ggml-org/whisper.cpp

`_internal\llm` holds llama-server from llama.cpp b12939 with ggml, copyright The ggml authors, under the MIT License (`licenses/llama.cpp-MIT.txt`), with the libraries of its release. Source: https://github.com/ggml-org/llama.cpp

The Qwen3.5 models are not part of the installer. A person may download them from Hugging Face (GGUF files by Unsloth). Qwen3.5 is by the Qwen team of Alibaba, under the Apache License 2.0.

The speech model is not part of Pacecrest. When you choose to download it, it comes from https://huggingface.co/ggerganov/whisper.cpp. It is OpenAI's Whisper "base" model in the format of whisper.cpp, under the MIT License.

## GeoNames (the list of cities)

`assets/cities.json.gz` holds places with 15,000 people and more from GeoNames, https://www.geonames.org, under the Creative Commons Attribution 4.0 License, https://creativecommons.org/licenses/by/4.0/. It was made from the package geonamescache 3.0.2 (MIT). Pacecrest keeps the names, regions, coordinates, time zones and numbers of people, and leaves out the rest.

## Python packages

| Package | License | Source |
| --- | --- | --- |
| recurring-ical-events | LGPL-3.0-or-later | https://pypi.org/project/recurring-ical-events/3.10.3/ |
| x-wr-timezone | LGPL-3.0-or-later | https://pypi.org/project/x-wr-timezone/ |
| icalendar | BSD-2-Clause | https://pypi.org/project/icalendar/7.3.3/ |
| python-dateutil | BSD-3-Clause | https://pypi.org/project/python-dateutil/ |
| pypdf | BSD-3-Clause | https://pypi.org/project/pypdf/6.21.4/ |
| segno | BSD-3-Clause | https://pypi.org/project/segno/1.6.6/ |
| zxing-cpp (reads QR codes) | Apache-2.0 | https://pypi.org/project/zxing-cpp/3.2.3/ |
| zint, compiled into zxing-cpp | BSD-3-Clause, text in `licenses/zint-BSD-3.txt` | https://github.com/zint/zint |
| pypdfium2, with PDFium | BSD-3-Clause and Apache-2.0, and the licenses of the parts PDFium includes | https://pypi.org/project/pypdfium2/5.16.1/ |
| cryptography, with OpenSSL | Apache-2.0 or BSD-3-Clause | https://pypi.org/project/cryptography/51.0.1/ |
| cffi | MIT-0 | https://pypi.org/project/cffi/ |
| pycparser | BSD-3-Clause | https://pypi.org/project/pycparser/ |
| tzdata | Apache-2.0 | https://pypi.org/project/tzdata/2026.6/ |
| winrt (PyWinRT) | MIT | https://github.com/pywinrt/pywinrt |

The installed `licenses` folder holds the license file of each package.

## Python and PyInstaller

- Python is under the Python Software Foundation License. Its text, which also covers the libraries shipped with Python, is in `licenses/Python.txt` in the installed app.
- The program launcher comes from PyInstaller, under GPL-2.0-or-later with an exception that allows distributing built programs: https://pyinstaller.org/en/stable/license.html
