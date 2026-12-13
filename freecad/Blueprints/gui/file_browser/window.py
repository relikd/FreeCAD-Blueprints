from pathlib import Path

from ...helper.settings import Settings
from ...helper.utils import install_examples
from ..qt import Buttons, OpenFileLocationAction, QtCore, QtWidgets, SearchBar
from .tree_view import TreeView


class FileBrowser(QtWidgets.QDialog):
    def __init__(self, root_dir: Path):
        super().__init__()

        self.custom_opened: Path | None = None

        self.setWindowTitle('Choose Blueprint')
        self.resize(*Settings.get_win_size('FileBrowser', (400, 550)))

        # Search bar
        search_bar = SearchBar(self, 'Search ...')

        # Tree
        tree = TreeView(root_dir)
        self.tree = tree

        # Right-click context menu
        tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.ActionsContextMenu)
        OpenFileLocationAction(self.on_open_fm).add_to(tree)

        # Buttons
        buttons = Buttons(self)
        buttons.add_cancel()
        btn_ok = buttons.add_ok()
        btn_open = buttons.add_action('Open ...')
        btn_open.setShortcut('Ctrl+O')  # TODO: allow trigger from search_bar

        # Layout
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(search_bar)
        layout.addWidget(tree)
        layout.addWidget(buttons)

        # interconnections
        search_bar.textChanged.connect(tree.apply_filter)
        search_bar.on_up_down.connect(self.on_up_down)
        tree.doubleClicked.connect(self.accept)
        tree.validated.connect(btn_ok.setEnabled)
        btn_open.clicked.connect(self.on_file_open)
        self.finished.connect(self.save_settings)

        # apply initial expanded state + hide empty dirs
        # triggers `on_selection_changed`, thus `btn_ok` must exist
        tree.apply_filter('')

    def save_settings(self, _: int) -> None:
        '''Persist window size in settings.'''
        Settings.set_win_size('FileBrowser', self)

    def on_up_down(self, up: bool) -> None:  # noqa: FBT001
        '''React to up-down arrow keys.'''
        idx = self.tree.currentIndex()
        idx = self.tree.indexAbove(idx) if up else self.tree.indexBelow(idx)
        if idx.isValid():
            self.tree.setCurrentIndex(idx)
            self.tree.scrollTo(idx)

    def on_open_fm(self) -> 'Path|None':
        '''Get path for "Open in file manager".'''
        return self.tree.get_selected(allow_dir=True)

    def on_file_open(self) -> None:
        '''User manually selected a FreeCAD file via `Open ...` menu.'''
        ans, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, 'Open Blueprint', dir=Settings.General.save_path(),
            filter='FreeCAD document (*.FCStd)')
        if ans:
            self.custom_opened = Path(ans)
            super().accept()

    def accept(self) -> None:
        '''Ensure double-click has a valid target.'''
        if self.tree.get_selected():
            super().accept()

    def get_selected(self) -> 'Path|None':
        '''Return selection if Node is a file item.'''
        return self.custom_opened or self.tree.get_selected()


def open_blueprint_browser() -> 'Path|None':
    root = Settings.database_dir()
    if not root.exists():
        # copy bundled examples
        install_examples(root)

    dialog = FileBrowser(root)

    if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        if path := dialog.get_selected():
            dialog.deleteLater()
            return path
    dialog.deleteLater()
    return None
