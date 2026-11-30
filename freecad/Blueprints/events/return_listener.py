'''
Code related to prevent Return key from closing the sketcher tool.
'''
from ..gui.qt import QtCore, QtGui, QtWidgets


class AcceptWithReturn(QtCore.QObject):
    @staticmethod
    def intercept(widget: QtWidgets.QWidget) -> None:
        widget.installEventFilter(AcceptWithReturn(widget))

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() == QtCore.QEvent.Type.KeyPress \
            and isinstance(event, QtGui.QKeyEvent) \
            and event.key() in (
                QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter,
        ):
            if isinstance(obj, QtWidgets.QWidget):
                while obj.parentWidget() is not None and not obj.isWindow():
                    obj = obj.parentWidget()
                obj.focusNextChild()

            event.accept()
            return True
        return False
