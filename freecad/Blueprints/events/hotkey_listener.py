'''
Code related to single-key (A-Z) hotkey interaction with sketcher tools.
'''
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..gui.qt import QtCore, QtGui, QtWidgets

if TYPE_CHECKING:
    from FreeCADGui import _View3DInventor


class HotkeyListener(QtCore.QObject):
    '''Register single-key (A-Z) hotkey listener for the sketcher tools.'''

    def __init__(self, view: '_View3DInventor', on_key: Callable[[str], bool]):
        '''
        `on_key` is called with a single letter "A" - "Z".
        Return `True` to consume the event.
        '''
        super().__init__()
        self.view: QtWidgets.QGraphicsView = view.graphicsView()
        self.view.installEventFilter(self)
        self.callback = on_key

    def stop(self) -> None:
        '''Single use! Cleanup event listener.'''
        self.view.removeEventFilter(self)
        del self.view
        del self.callback

    def eventFilter(self, _obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() == QtCore.QEvent.Type.KeyPress \
                and isinstance(event, QtGui.QKeyEvent) \
                and not event.isAutoRepeat():
            if 64 < (key := event.key()) < 98:  # A-Z # noqa: PLR2004
                if self.callback(chr(key)):
                    return True
        return False
