'''
Code related to triggering ESC hotkey.
'''
from typing import TYPE_CHECKING

import FreeCADGui

from ..gui.qt import QtCore, QtGui, QtWidgets

if TYPE_CHECKING:
    from collections.abc import Callable

    from FreeCADGui import Document


# the correct way would be to use:
#   ViewProviderSketch::activateHandler + ViewProviderSketch::keyPressed
# but that isnt exposed to python
# see https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/Sketcher/Gui/ViewProviderSketch.cpp


class EscListener(QtCore.QObject):
    '''
    Intercept ESC key and forward to `on_esc` callback.
    Return `True` to stop event propagation (aka. prevent other ESC triggers).
    '''

    def __init__(self, gui_doc: 'Document', on_esc: 'Callable[[], bool]'):
        super().__init__()
        app = QtWidgets.QApplication.instance()
        if not app:
            msg = 'Missing Qt application.'
            raise RuntimeError(msg)
        self.doc = gui_doc
        self.app = app
        self.callback = on_esc
        app.installEventFilter(self)

    def stop(self) -> None:
        '''Single use! Cleanup event listener.'''
        self.app.removeEventFilter(self)
        del self.callback
        del self.app

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if (
            isinstance(event, QtGui.QKeyEvent)
            # Dialogs react to KeyPress, sketcher tools react to KeyRelease.
            # We cannot fix both. Escaping a dialog will exit sketcher tool.
            and event.type() == QtCore.QEvent.Type.KeyPress
            and event.key() == QtCore.Qt.Key.Key_Escape
        ):
            # ignore other editing sessions (initial document must match)
            if self.doc != FreeCADGui.ActiveDocument:
                return False

            # ignore ESC on dialogs and settings window
            if obj != FreeCADGui.getMainWindow().windowHandle():
                return False

            if self.callback():
                event.accept()
                return True
        return False
