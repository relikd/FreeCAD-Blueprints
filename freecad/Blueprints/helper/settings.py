'''
Code related to accessing and persisting user settings.
'''
from pathlib import Path
from typing import TYPE_CHECKING

from .utils import default_database_dir

if TYPE_CHECKING:
    from FreeCAD import ParameterGrp

    from ..gui.qt import QtWidgets
    Color = tuple[int, int, int, int]


class Settings:
    @staticmethod
    def database_dir() -> Path:
        '''User configured `UserCollectionDir` or fallback to default dir.'''
        if custom := Settings.get_string('UserCollectionDir'):
            return Path(custom)
        return default_database_dir()

    #################################################

    @staticmethod
    def get_bool(key: str) -> bool:
        return _cfg().GetBool(key, False)

    @staticmethod
    def set_bool(key: str, flag: bool) -> None:  # noqa: FBT001
        return _cfg().SetBool(key, flag)

    @staticmethod
    def get_string(key: str) -> str:
        return _cfg().GetString(key, '')

    @staticmethod
    def set_string(key: str, value: str) -> None:
        return _cfg().SetString(key, value)

    @staticmethod
    def get_win_size(name: str, fallback: tuple[int, int]) -> tuple[int, int]:
        '''Min size: `(100, 100)`.'''
        parts = _cfg().GetString('winSize_' + name, '').split('x')
        if len(parts) == 2:  # noqa: PLR2004
            try:
                w, h = [max(int(x), 100) for x in parts]
            except ValueError:
                pass
            else:
                return w, h
        return fallback

    @staticmethod
    def set_win_size(name: str, win: 'QtWidgets.QDialog') -> None:
        _cfg().SetString('winSize_' + name, f'{win.width()}x{win.height()}')

    class General:
        @staticmethod
        def save_path() -> str:
            return _cfg('General').GetString('FileOpenSavePath')

    class View:
        @staticmethod
        def background_color() -> 'Color':
            '''Background color of 3D view.'''
            return as_color(_cfg('View').GetUnsigned('BackgroundColor'))

        @staticmethod
        def cursor_crosshair_color() -> 'Color':
            '''Color of the crosshair (e.g. Sketcher insert geometry).'''
            return as_color(_cfg('View').GetUnsigned('CursorCrosshairColor'))

        @staticmethod
        def line_color() -> 'Color':
            '''Color of normal geometry line.'''
            # CreateLineColor: when drawing new geometry
            # EditedEdgeColor: while in edit mode
            # SketchEdgeColor: outside of edit mode
            return as_color(_cfg('View').GetUnsigned('CreateLineColor'))

    class Units:
        @staticmethod
        def decimals() -> int:
            '''Decimals count for numbers (default: 2).'''
            return _cfg('Units').GetInt('Decimals', 2)

    class Sketcher:
        @staticmethod
        def edge_width() -> int:
            return _cfg('Mod/Sketcher/View').GetInt('EdgeWidth', 2)

        @staticmethod
        def edge_pattern() -> int:
            return _cfg('Mod/Sketcher/View').GetInt('EdgePattern', 0xFFFF)


#################################################
# Helper
#################################################

def _cfg(name: str = 'Mod/Blueprints') -> 'ParameterGrp':
    import FreeCAD  # noqa: PLC0415
    return FreeCAD.ParamGet('User parameter:BaseApp/Preferences/' + name)


def as_color(val: int) -> 'Color':
    '''Convert `Unsigned` to 4-tuple color value `(r, g, b, a)`.'''
    r = (val >> 24) & 0xff
    g = (val >> 16) & 0xff
    b = (val >> 8) & 0xff
    a = val & 0xff
    return r, g, b, a


def as_hex3(val: 'Color') -> str:
    '''Return CSS hex color "#AABBCC" (ignores transparency).'''
    return '#{:02X}{:02X}{:02X}'.format(*val)  # ignores transparency
