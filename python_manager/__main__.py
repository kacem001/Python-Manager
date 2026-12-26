from __future__ import annotations

import ctypes
import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication

    from python_manager.core.store import Store
    from python_manager.ui.theme import theme
    from python_manager.ui.window import Window
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PythonManager.App")
        if getattr(sys, "frozen", False):
            ctypes.windll.kernel32.SetDllDirectoryW(None)    # programs we start must not load our DLLs
    app = QApplication(sys.argv)
    app.setApplicationName("Python Manager")
    app.setStyle("Fusion")
    store = Store()
    theme.start(store["theme"])
    window = Window(store)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
