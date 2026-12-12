'''
Code related to observing a document for changes (edit mode enter / exit).
Convenience wrapper for `FreeCADGui.addDocumentObserver`.
'''
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import FreeCADGui

if TYPE_CHECKING:
    from FreeCADGui import Document
    from PartDesignGui import ViewProvider


# see https://github.com/FreeCAD/FreeCAD/blob/e7ee55e0264d80ec002c3e72ba78a22f53a944c9/src/Gui/DocumentModel.h#L61-L72
@dataclass
class DocObserver:
    '''
    Listen for document changes (`FreeCADGui.addDocumentObserver`).
    Currently constrained on sketch objects.
    '''

    doc: 'Document|None' = None
    on_edit_start: Callable[[], None] | None = None
    on_edit_end: Callable[[], None] | None = None

    def __post_init__(self) -> None:
        FreeCADGui.addDocumentObserver(self)

    def stop(self) -> None:
        FreeCADGui.removeDocumentObserver(self)

    def slotInEdit(self, vp: 'ViewProvider') -> None:
        '''On editing session started.'''
        if self.on_edit_start:
            if self.doc is None or self.doc == vp.Document:
                if_sketch(vp, self.on_edit_start)

    def slotResetEdit(self, vp: 'ViewProvider') -> None:
        '''On editing session has ended.'''
        if self.on_edit_end:
            if self.doc is None or self.doc == vp.Document:
                if_sketch(vp, self.on_edit_end)


def if_sketch(vp: 'ViewProvider', callback: Callable[[], None]) -> None:
    if vp.Object.isDerivedFrom('Sketcher::SketchObject'):
        callback()
