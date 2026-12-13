'''
Code related to loading a Sketch document from disk (with user interaction).
'''
import shutil
from pathlib import Path
from tempfile import gettempdir, mkdtemp
from typing import TYPE_CHECKING

import FreeCAD

from .gui.file_browser import open_blueprint_browser
from .gui.sketch_choice import open_sketch_chooser
from .helper.notify import Notify

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch

    from FreeCAD import Document


def choose_blueprint() -> 'Sketch|None':
    '''
    Open file browser to let user choose which Sketch to load.
    This copies the selected document to a temporary folder so you can do
    whatever you want with it. Therefore, `doc.FileName` points to a temp file.

    If a sketch is returned, you are responsible for closing the document.
    e.g., `close_and_cleanup(sketch)`
    '''
    if path := open_blueprint_browser():
        return _load_as_temp(path)
    return None


def close_and_cleanup(sketch: 'Sketch') -> Path:
    '''
    Close document, delete temp dir, and return original path.

    Raises
    ------
    FileExistsError: If `sketch` is a normal user file and not a temporary.
    '''
    if not is_temp(sketch):  # tripple insurance this won't delete user files
        msg = 'Never call this method on a non-temp file!'
        raise FileExistsError(msg)
    temp_dir = get_temp_path(sketch).parent
    og_path = get_orig_path(sketch)
    FreeCAD.closeDocument(sketch.Document.Name)
    shutil.rmtree(temp_dir, ignore_errors=True)
    return og_path


def is_temp(sketch: 'Sketch') -> bool:
    '''Return `True` if sketch is stored in temp dir.'''
    temp_root = Path(gettempdir()).resolve()
    return Path(sketch.Document.FileName).resolve().is_relative_to(temp_root)


def get_temp_path(sketch: 'Sketch') -> Path:
    '''Path to the temporary file (no sanity checks, just the `FileName`).'''
    return Path(sketch.Document.FileName)


def get_orig_path(sketch: 'Sketch') -> Path:
    '''Path to the original document (from previously stored property).'''
    return Path(getattr(sketch.Document, _PROP_NAME_ORIGINAL_PATH))


#################################################
# Helper methods
#################################################

_PROP_NAME_ORIGINAL_PATH = '_blueprint_path'


def _set_original_path(doc: 'Document', og_path: Path) -> None:
    '''Persist original document path, so we can open/edit from menu action.'''
    doc.addProperty('App::PropertyFile', _PROP_NAME_ORIGINAL_PATH)
    setattr(doc, _PROP_NAME_ORIGINAL_PATH, str(og_path))
    doc.save()  # modify temp files only!


def _copy_to_temp(og_path: Path) -> Path:
    '''Copy an existing sketch file to the temp directory.'''
    temp_dir = Path(mkdtemp(prefix='freecad_blueprint_'))
    # There is an issue if you try to re-open the same blueprint twice.
    # Apparently, FreeCAD somehow / somewhere caches opened documents and
    # this is triggered on identical filenames. The second open throws
    # an exception that the property above is "already defined".
    # Even though we use randomly generated temp paths.
    # Interestingly enough, there CAN be other docs with the same name.
    # As a workaround, lets ensure each filename is unique to begin with.
    temp_file = temp_dir / f'{temp_dir.name}-{og_path.name}'
    shutil.copy(og_path, temp_file)
    return temp_file


def _load_as_temp(og_path: Path, specific: str | None = None) -> 'Sketch|None':
    '''Copy file to temp dir, then open. Auto-cleans temp dir on error.'''
    temp_file = _copy_to_temp(og_path)
    if sketch := _load_directly(str(temp_file), specific):
        _set_original_path(sketch.Document, og_path)
        return sketch
    # e.g., if sketch choice dialog aborted
    shutil.rmtree(temp_file.parent)
    return None


def _load_directly(path: str, specific: str | None = None) -> 'Sketch|None':
    '''
    Open document at `path` and show dialog to let user select a sketch.
    Set `specific` to auto-select an existing sketch without user interaction.
    If a sketch is returned, you are responsible for closing the document.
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
    if specific:
        return doc.getObject(specific)  # type: ignore[return-value]
    if sk := _select_sketch_from_multiple(doc):
        return sk
    # if no sketch found, close doc immediatelly
    FreeCAD.closeDocument(doc.Name)
    return None


def _select_sketch_from_multiple(doc: 'Document') -> 'Sketch|None':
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
def reload_sketch(sketch: 'Sketch', *, original: bool = False) -> 'Sketch':
    '''If `original`, reload original file. Else, reload temporary file.'''
    sketch_name = sketch.Name
    if original:
        og_path = close_and_cleanup(sketch)  # deletes temp dir
        return _load_as_temp(og_path, sketch_name)  # type: ignore[return-value]
    # else, reload temporary file (don't delete temporary file, yet)
    temp_path = str(get_temp_path(sketch))
    FreeCAD.closeDocument(sketch.Document.Name)
    return _load_directly(temp_path, sketch_name)  # type: ignore[return-value]
