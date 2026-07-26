from pathlib import Path
from typing import Callable, List

from PyQt6.QtCore import QObject, QEvent, Qt


class MediaDropHandler(QObject):
    """Accept file/folder drops from Dolphin and forward local paths."""

    def __init__(self, on_paths_dropped: Callable[[List[str]], None], parent=None):
        super().__init__(parent)
        self._on_paths_dropped = on_paths_dropped

    def eventFilter(self, watched, event):
        event_type = event.type()

        if event_type in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if self._has_local_urls(event):
                event.acceptProposedAction()
                return True

        if event_type == QEvent.Type.Drop:
            paths = self._paths_from_event(event)
            if paths:
                self._on_paths_dropped(paths)
                event.acceptProposedAction()
                return True

        return super().eventFilter(watched, event)

    @staticmethod
    def _has_local_urls(event) -> bool:
        mime_data = event.mimeData()
        return mime_data.hasUrls() and any(url.isLocalFile() for url in mime_data.urls())

    @staticmethod
    def _paths_from_event(event) -> List[str]:
        return [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
