import sys

from pathlib import Path

from PyQt6.QtCore import QIODevice
from PyQt6.QtGui import QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication

from source.main_dialog import MediaWorkshopDialog


APP_ID = "com.cheapstr.media-workshop"


def app_icon_path() -> Path:
    return Path(__file__).resolve().parent.parent / "resources" / "icons" / "app-media-workshop.svg"


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Media Workshop")
    app.setOrganizationName("cheapstr")

    icon_path = app_icon_path()
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # Single-instance guard.  If an instance is already listening, exit instead
    # of opening a second window.
    socket = QLocalSocket()
    socket.connectToServer(APP_ID, QIODevice.OpenModeFlag.WriteOnly)
    if socket.waitForConnected(150):
        socket.write(b"raise")
        socket.flush()
        socket.waitForBytesWritten(150)
        socket.disconnectFromServer()
        return 0

    # Clean up a stale socket left behind by a crashed process, then listen.
    QLocalServer.removeServer(APP_ID)
    server = QLocalServer()
    if not server.listen(APP_ID):
        return 1

    dialog = MediaWorkshopDialog()
    if icon_path.exists():
        dialog.setWindowIcon(QIcon(str(icon_path)))

    def activate_existing_window():
        while server.hasPendingConnections():
            pending = server.nextPendingConnection()
            if pending is not None:
                pending.close()
        dialog.showNormal()
        dialog.raise_()
        dialog.activateWindow()

    server.newConnection.connect(activate_existing_window)
    dialog.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
