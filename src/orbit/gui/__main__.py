"""Launch the optional desktop application with ``python -m orbit.gui``."""

import sys


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ModuleNotFoundError as error:
        if error.name != "PySide6":
            raise
        print('ORBIT GUI requires PySide6. Install with: python -m pip install -e ".[gui]"',
              file=sys.stderr)
        return 1

    from orbit.gui.window import MissionWindow

    app = QApplication(sys.argv)
    app.setApplicationName("ORBIT Mission Control")
    app.setOrganizationName("ORBIT")
    window = MissionWindow()
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1600, screen.width() - 40), min(960, screen.height() - 60))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
