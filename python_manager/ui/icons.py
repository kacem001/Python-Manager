"""One outline icon set on a 24px grid, drawn in any colour."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "layers": "M12 3 L21 8 L12 13 L3 8 Z M3 12.5 L12 17.5 L21 12.5 M3 17 L12 22 L21 17",
    "folder": "M3 6 a2 2 0 0 1 2-2 h4 l2 3 h8 a2 2 0 0 1 2 2 v9 a2 2 0 0 1-2 2 H5 a2 2 0 0 1-2-2 Z",
    "folderPlus": "M3 6 a2 2 0 0 1 2-2 h4 l2 3 h8 a2 2 0 0 1 2 2 v9 a2 2 0 0 1-2 2 H5 a2 2 0 0 1-2-2 Z M12 10.5 v6 M9 13.5 h6",
    "pulse": "M3 12 h4 l3 -8 l4 16 l3 -8 h4",
    "archive": "M3 4 h18 v5 H3 Z M5 9 v11 h14 V9 M10 13 h4",
    "plus": "M12 5 v14 M5 12 h14",
    "refresh": "M20 12 a8 8 0 1 1 -2.4 -5.7 L20 8.5 M20 3.5 v5 h-5",
    "trash": "M4 7 h16 M9 7 V4 h6 v3 M6 7 l1 13 h10 l1 -13 M10 11 v5 M14 11 v5",
    "search": "M11 4 a7 7 0 1 0 0 14 a7 7 0 1 0 0 -14 M16 16 l5 5",
    "star": "M12 3 l2.8 5.8 6.2 .8 -4.5 4.3 1.1 6.3 -5.6 -3.1 -5.6 3.1 1.1 -6.3 L3 9.6 l6.2 -.8 Z",
    "shield": "M12 3 l8 3 v6 c0 5 -3.5 8 -8 9.5 C7.5 20 4 17 4 12 V6 Z M8.5 12 l2.5 2.5 4.5 -5",
    "wrench": "M14.5 6.5 a4.5 4.5 0 0 1 6 -1 l-3 3 1.5 2 2.5 -2 a4.5 4.5 0 0 1 -6.5 4 L8 20.5 a2.1 2.1 0 0 1 -3.5 -3.5 L12 10 a4.5 4.5 0 0 1 2.5 -3.5",
    "right": "M9 5 l7 7 -7 7",
    "x": "M6 6 l12 12 M18 6 L6 18",
    "check": "M4 12.5 l5 5 L20 6.5",
    "undo": "M9 5 L4 10 l5 5 M4 10 h10 a6 6 0 0 1 0 12 h-3",
    "box": "M12 2.5 l8.5 4.7 v9.6 L12 21.5 l-8.5 -4.7 V7.2 Z M3.5 7.2 L12 12 l8.5 -4.8 M12 12 v9.5",
    "sun": "M12 8 a4 4 0 1 0 0 8 a4 4 0 1 0 0 -8 M12 2 v2 M12 20 v2 M2 12 h2 M20 12 h2 M5 5 l1.4 1.4 M17.6 17.6 L19 19 M19 5 l-1.4 1.4 M6.4 17.6 L5 19",
    "moon": "M20 14.5 A8.5 8.5 0 1 1 9.5 4 a7 7 0 0 0 10.500 10.500 Z",
    "alert": "M12 3 L22 20 H2 Z M12 9.500 v5 M12 17.300 v.2",
    "down": "M12 3 v12 M7 10.500 l5 5 5 -5 M4 20 h16",
    "code": "M8 7 l-5 5 5 5 M16 7 l5 5 -5 5 M13.500 5 l-3 14",
    "term": "M3 4 h18 v16 H3 Z M7 9 l3 3 -3 3 M12.500 15 h4.500",
    "shell": "M4 6 l6 6 -6 6 M12 18 h8",
    "grid": "M4 4 h16 v16 H4 Z M4 9.300 h16 M4 14.700 h16 M9.300 4 v16 M14.700 4 v16",
    "table": "M3 5 h18 v14 H3 Z M3 10 h18 M9 10 v9",
    "wave": "M3 12 c3 -10 6 -10 9 0 s6 10 9 0",
    "chart": "M4 4 v16 h16 M8 16 v-4 M12.500 16 V8 M17 16 v-6",
    "image": "M3 5 h18 v14 H3 Z M3 16 l5 -5 4 4 3 -3 6 6 M15.500 9 v.2",
    "globe": "M12 3 a9 9 0 1 0 0 18 a9 9 0 1 0 0 -18 M3 12 h18 M12 3 c-5 5 -5 13 0 18 M12 3 c5 5 5 13 0 18",
    "flask": "M9 3 h6 M10 3 v6 L4.500 19 a1.500 1.500 0 0 0 1.300 2 h12.400 a1.500 1.500 0 0 0 1.300 -2 L14 9 V3 M7.500 15 h9",
    "brain": "M12 5 a3 3 0 1 0 0 .1 M5 15 a2.500 2.500 0 1 0 0 .1 M19 15 a2.500 2.500 0 1 0 0 .1 M10.500 7.500 L6.500 12.700 M13.500 7.500 l4 5.200 M7.500 15 h9",
    "book": "M5 3 h14 v18 H5 Z M9 3 v18 M12.500 8 h3",
    "chat": "M4 4 h16 v12 H11 l-5 5 v-5 H4 Z",
    "link": "M9 15 l6 -6 M11 6 l2 -2 a4 4 0 0 1 6 6 l-2 2 M13 18 l-2 2 a4 4 0 0 1 -6 -6 l2 -2",
    "copy": "M9 9 h11 v11 H9 Z M5 15 H4 V4 h11 v1",
    "up": "M12 20 V7 M6 12 l6 -6 6 6 M4 3 h16",
    "list": "M8 6 h12 M8 12 h12 M8 18 h12 M4 6 v.1 M4 12 v.1 M4 18 v.1",
    "tiles": "M4 4 h9 v16 H4 Z M16 4 h4 v7 h-4 Z M16 14 h4 v6 h-4 Z",
    "gear": "M12 9 a3 3 0 1 0 0 6 a3 3 0 1 0 0 -6 M12 2.500 v3 M12 18.500 v3 M2.500 12 h3 M18.500 12 h3 M5.300 5.300 l2.100 2.100 M16.600 16.600 l2.100 2.100 M18.700 5.300 l-2.100 2.100 M7.400 16.600 l-2.100 2.100",
    "help": "M12 3 a9 9 0 1 0 0 18 a9 9 0 1 0 0 -18 M9.500 9.500 a2.500 2.500 0 1 1 3.500 2.300 c-.8 .4 -1 .9 -1 1.700 M12 17 v.1",
    "lock": "M5 11 h14 v10 H5 Z M8 11 V7 a4 4 0 0 1 8 0 v4",
    "eye": "M2 12 c4 -8 16 -8 20 0 c-4 8 -16 8 -20 0 M12 9 a3 3 0 1 0 0 6 a3 3 0 1 0 0 -6",
    "game": "M7 8 h10 a5 5 0 0 1 0 10 c-2 0 -2.500 -2 -5 -2 s-3 2 -5 2 a5 5 0 0 1 0 -10 M8 11 v4 M6 13 h4 M16 12 v.1 M18 14 v.1",
    "window": "M3 4 h18 v16 H3 Z M3 9 h18 M6 6.500 v.1 M9 6.500 v.1",
    "left": "M15 5 l-7 7 7 7",
    "file": "M6 3 h8 l5 5 v13 H6 Z M14 3 v5 h5",
}

# Which icon stands for which package. Anything else gets the box.
PACKAGE = {
    "brain": "torch tensorflow keras transformers scikit-learn jax jaxlib onnxruntime accelerate xgboost lightgbm nltk spacy ultralytics timm",
    "grid": "numpy numba llvmlite pyarrow h5py", "wave": "scipy sympy librosa soundfile pydub", "table": "pandas polars openpyxl xlsxwriter polars-runtime-32 tabulate duckdb",
    "chart": "matplotlib seaborn plotly bokeh altair pyqtgraph streamlit gradio", "image": "pillow opencv-python opencv-contrib-python opencv-python-headless imageio scikit-image moviepy imageio-ffmpeg",
    "globe": "requests httpx urllib3 django selenium beautifulsoup4 httpcore scrapy playwright lxml", "flask": "flask fastapi starlette uvicorn werkzeug",
    "chat": "discord-py python-telegram-bot aiogram telethon slack-sdk", "link": "aiohttp websockets anyio idna yarl multidict certifi",
    "book": "jupyter notebook jupyterlab ipython ipykernel nbconvert sphinx", "game": "pygame pyglet arcade ursina",
    "window": "pyside6 pyqt5 pyqt6 pyside6-essentials pyside6-addons shiboken6 customtkinter wxpython pyinstaller kivy",
    "lock": "cryptography bcrypt pyopenssl cffi", "code": "jinja2 black ruff mypy pygments pytest pylint isort markupsafe", "file": "python-docx reportlab pypdf pymupdf pyyaml",
    "term": "click rich typer colorama tqdm psutil",
}
BY_NAME = {name: icon for icon, names in PACKAGE.items() for name in names.split()}
_cache: dict[tuple, QPixmap] = {}


def for_package(key: str) -> str:
    return BY_NAME.get(key, "box")


def pixmap(name: str, color: str, size: int = 20, ratio: float = 2.0) -> QPixmap:
    key = (name, color, size, ratio)
    if key not in _cache:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" fill="none" '
               f'stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
        px = QPixmap(round(size * ratio), round(size * ratio))
        px.fill(Qt.GlobalColor.transparent)
        painter = QPainter(px)
        QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(px.rect()))
        painter.end()
        px.setDevicePixelRatio(ratio)
        _cache[key] = px
    return _cache[key]


def icon(name: str, color: str, size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))


def paint(painter: QPainter, name: str, color: str, x: float, y: float, size: int) -> None:
    painter.drawPixmap(QRectF(x, y, size, size), pixmap(name, color, size), QRectF(0, 0, size * 2, size * 2))
