'''
Code related to loading a Sketch document from disk (with user interaction).
'''
import shutil
from pathlib import Path
from tempfile import mkdtemp
from typing import TYPE_CHECKING

import FreeCAD

from .gui.file_browser import open_blueprint_browser
from .gui.sketch_choice import open_sketch_chooser
from .helper.notify import Notify

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch

    from FreeCAD import Document


PROP_NAME_ORIGINAL_PATH = '_blueprint_path'


def choose_blueprint() -> 'Sketch|None':
    '''
    Open file browser to let user choose which Sketch to load.
    This copies the selected document to a temporary folder so you can do
    whatever you want with it. Therefore, `doc.FileName` points to temp file.

    If a sketch is returned, you are responsible for closing the document.
    e.g., `FreeCAD.closeDocument(sketch.Document.Name)`
    '''
    if path := open_blueprint_browser():
        temp_dir = Path(mkdtemp(prefix='freecad_blueprint_'))
        # There is an issue if you try to re-open the same blueprint twice.
        # Apparently, FreeCAD somehow / somewhere caches opened documents and
        # this is triggered on identical filenames. The second open throws
        # an exception that the property below is "already defined".
        # Even though we use randomly generated temp paths.
        # Interestingly enough, there CAN be other docs with the same name.
        # As a workaround, lets ensure each filename is unique to begin with.
        unique_name = f'{temp_dir.name}-{path.name}'
        temp_file = shutil.copy(path, Path(temp_dir) / unique_name)
        if sketch := _load_sketch_at_path(str(temp_file)):
            # persist original document path, so we can open/edit from action
            doc = sketch.Document
            doc.addProperty('App::PropertyFile', PROP_NAME_ORIGINAL_PATH)
            setattr(doc, PROP_NAME_ORIGINAL_PATH, str(path))
            doc.save()
            return sketch
        shutil.rmtree(temp_dir)
    return None


def _load_sketch_at_path(path: str) -> 'Sketch|None':
    '''
    Identical to `_load_sketch_from_doc()` but opens Document first.

    If a sketch is returned, you are responsible for closing the document.
    e.g., `FreeCAD.closeDocument(sketch.Document.Name)`
    '''
    cur_doc = FreeCAD.ActiveDocument
    if not cur_doc:
        Notify.err('No active document', 'Cannot switch to active document.')
        return None
    if path == cur_doc.FileName:
        Notify.err('Same document', 'The selected blueprint is the same file'
                   ' as the currently open document.')
        return None

    cur_doc_name = cur_doc.Name
    # may raise exception and quit
    # hide in open documents tab-bar (hidden) and in model tree (temporary)
    doc = FreeCAD.openDocument(path, hidden=True, temporary=True)
    # revert focus to original document (prevents a nasty crash in Sketcher)
    FreeCAD.setActiveDocument(cur_doc_name)
    if sk := _load_sketch_from_doc(doc):
        return sk
    # if no sketch found, close doc immediatelly
    FreeCAD.closeDocument(doc.Name)
    return None


def _load_sketch_from_doc(doc: 'Document') -> 'Sketch|None':
    '''Filter document by Sketch-type and ask user which one to load.'''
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
# is added - or the sketch is closed. Restoring the document fixes this issue.
#
# What didn't work:
# - copy geo+constr+expr without modifying the source sketch in any way
# - insert constraints in various ways (also by deleting prev and reinserting)
# - delete and rebuild constr+expr on SOURCE sketch (before & after copying)
# - adding geo+constr as list & individually
# - abortTransaction() and/or commitTransaction() + undo()
# - recompute() and solve() at various points and for both, source & dest
# - reference map for geo+constr ids instead of start_index + offset
#
# The root cause is likely some modified document state or a FreeCAD bug.
# Hopefully this reload can be omitted at some point.
def reload_sketch(sketch: 'Sketch') -> 'Sketch':
    '''Reload sketch from disk. If `hidden`, reset focus to current doc.'''
    active_doc = FreeCAD.ActiveDocument
    sketch_name = sketch.Name
    path = sketch.Document.FileName
    FreeCAD.closeDocument(sketch.Document.Name)
    doc = FreeCAD.openDocument(path, hidden=True, temporary=True)
    if active_doc:
        FreeCAD.setActiveDocument(active_doc.Name)  # restore Focus
    return doc.getObject(sketch_name)  # type: ignore[return-value, arg-type]
