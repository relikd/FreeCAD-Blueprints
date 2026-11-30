'''
Code related to loading a Sketch document from disk (with user interaction).
'''
import FreeCAD

from .helper.notify import Notify
from .gui.file_browser import open_blueprint_browser
from .gui.sketch_choice import open_sketch_chooser

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch
    from FreeCAD import Document


def chooseBlueprint(prev_doc: 'Document|None') -> 'Sketch|None':
    '''
    Open file browser to let user choose which Sketch to load.

    If a sketch is returned, you are responsible for closing the document.
    e.g., `FreeCAD.closeDocument(sketch.Document.Name)`
    '''
    if path := open_blueprint_browser():
        if sketch := _loadSketchAtPath(str(path), prev_doc):
            # cleanup old backup files (they are created on blueprint editing)
            for bak in path.parent.glob(path.stem + '.*.FCBak'):
                bak.unlink(missing_ok=True)
            return sketch
    return None


def _loadSketchAtPath(path: str, prev_doc: 'Document|None') -> 'Sketch|None':
    '''
    Same as `_loadSketchFromDoc()` but opens Document first.

    If a sketch is returned, you are responsible for closing the document.
    e.g., `FreeCAD.closeDocument(sketch.Document.Name)`
    '''
    curDoc = FreeCAD.ActiveDocument
    if not curDoc:
        Notify.err('No active document', 'Cannot switch to active document.')
        return None
    if path == curDoc.FileName:
        Notify.err('Same document', 'The selected blueprint is the same file'
                   ' as the currently open document.')
        return None

    curDocName = curDoc.Name
    # may raise exception and quit
    # hide in open documents tab-bar (hidden) and in model tree (temporary)
    doc = FreeCAD.openDocument(path, hidden=True, temporary=True)
    # revert focus to original document (prevents a nasty crash in Sketcher)
    FreeCAD.setActiveDocument(curDocName)
    if sk := _loadSketchFromDoc(doc):
        return sk
    # if no sketch found, close doc immediatelly
    if prev_doc != doc:  # never close doc of current session -> error
        FreeCAD.closeDocument(doc.Name)
    return None


def _loadSketchFromDoc(doc: 'Document') -> 'Sketch|None':
    ''' Filter document by Sketch-type and ask user which one to load. '''
    sks: list[Sketch] = [x for x in doc.Objects  # type: ignore[misc]
                         if x.isDerivedFrom('Sketcher::SketchObject')]
    if not sks:
        Notify.info('No sketches found', 'File does not contain any sketches.')
        return None  # document does not contain any sketches
    if len(sks) == 1:
        return sks[0]  # if there is only one, load it right away
    return open_sketch_chooser(sks)


# fixes: Vanishing expressions after multi-copy insert
#
# After the third copy, expressions from the second copy are forgotten.
# Also, the last copy will forget its expressions as soon as a new constraint
# is added – or the sketch is closed. Restoring the document fixes this issue.
#
# What didn't work:
# - copy geo+constr+expr without modifying the source sketch in any way
# - insert constraints in various ways (also by deleting prev and reinserting)
# - delete and rebuild constr+expr on SOURCE sketch (before & after copying)
# - adding geo+constr as list & individually
# - abortTransaction() and commitTransaction() + undo()
# - recompute() and solve() at various points and for both, source & dest
# - reference map for geo+constr ids instead of start_index + offset
#
# The root cause is likely some modified document state or a FreeCAD bug.
# Hopefully this reload can be omitted at some point.
def reloadSketch(sketch: 'Sketch', *, hidden: bool = True) -> 'Sketch':
    ''' Reload sketch from disk. If `hidden`, reset focus to current doc. '''
    activeDoc = FreeCAD.ActiveDocument
    sketch_name = sketch.Name
    path = sketch.Document.FileName
    FreeCAD.closeDocument(sketch.Document.Name)
    if hidden:
        doc = FreeCAD.openDocument(path, hidden=True, temporary=True)
        if activeDoc:
            FreeCAD.setActiveDocument(activeDoc.Name)  # restore Focus
    else:
        doc = FreeCAD.openDocument(path)  # keep focus on new document
    return doc.getObject(sketch_name)  # type: ignore[return-value, arg-type]
