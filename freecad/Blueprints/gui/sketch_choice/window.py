from typing import TYPE_CHECKING

from ...helper.settings import Settings
from ..qt import Buttons, QtWidgets, SearchBar, SyncedCheckbox
from .entry import DataItem
from .list_view import ListView

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch


class Window(QtWidgets.QDialog):
    def __init__(self, choices: list[DataItem]):
        super().__init__()

        self.setWindowTitle('Select item')
        self.resize(*Settings.get_win_size('SketchChoice', (650, 450)))

        # Search
        search_bar = SearchBar(self, 'Search ...')
        chk = SyncedCheckbox('incl. desc', pref='searchSketchDescription')

        # List
        list_view = ListView(choices)
        self.list_view = list_view

        # Buttons
        buttons = Buttons(self)
        btn_ok = buttons.add_ok()
        buttons.add_abort()

        search = QtWidgets.QHBoxLayout()
        search.addWidget(search_bar)
        search.addWidget(chk)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(search)
        layout.addWidget(list_view)
        layout.addWidget(buttons)

        # interconnections
        search_bar.textChanged.connect(list_view.filter.set_query)
        search_bar.on_up_down.connect(self.on_up_down)
        chk.on_change.connect(lambda x: list_view.filter.set_options(desc=x))
        list_view.doubleClicked.connect(self.accept)
        list_view.validated.connect(btn_ok.setEnabled)
        self.finished.connect(self.save_settings)

        # initial state
        list_view.filter.set_options(desc=chk.isChecked())

    def save_settings(self, _: int) -> None:
        '''Persist window size in settings.'''
        Settings.set_win_size('SketchChoice', self)

    def on_up_down(self, up: bool) -> None:  # noqa: FBT001
        '''React to up-down arrow keys.'''
        idx = self.list_view.currentIndex()
        model = self.list_view.model()
        idx = model.index(idx.row() + (-1 if up else 1), idx.column())
        if idx.isValid():
            self.list_view.setCurrentIndex(idx)
            self.list_view.scrollTo(idx)

    def get_selected(self) -> 'DataItem|None':
        '''Return selection (if any).'''
        return self.list_view.get_selected()


def open_sketch_chooser(sketches: 'list[Sketch]') -> 'Sketch|None':
    if not sketches:
        return None

    dialog = Window(list(map(DataItem, enumerate(sketches))))

    if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        if selected := dialog.get_selected():
            dialog.deleteLater()
            return sketches[selected.index]
    dialog.deleteLater()
    return None
