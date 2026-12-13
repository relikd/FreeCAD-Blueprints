'''
Code related to the workflow of inserting a sketch (key-, mouse-events, etc.).
'''
from typing import TYPE_CHECKING

import FreeCADGui

import FreeCAD

from .blueprint_loader import (
    close_and_cleanup,
    get_orig_path,
    is_temp,
    reload_sketch,
)
from .events.action_listener import ActionListener
from .events.doc_observer import DocObserver
from .events.esc_listener import EscListener
from .events.hotkey_listener import HotkeyListener
from .events.mouse_click_listener import MouseClickListener, UserSelection
from .events.mouse_cursor_listener import MouseCursorListener
from .gui.sketcher_tool import BlueprintSketcherTool
from .logic.detector import DetectedStats
from .logic.sketcher.georef import GeoRef
from .logic.sketcher.preview import SketchPreview

if TYPE_CHECKING:
    from FreeCADGui import _View3DInventor
    from Sketcher import SketchObject as Sketch

    from .blueprint_duplicator import NamedEquals


_SESSIONS: list['BlueprintInserter'] = []


class BlueprintInserter:
    @staticmethod
    def kill_previous(where_current: 'Sketch') -> None:
        '''Kill previous session(s).'''
        for prev in _SESSIONS:
            if prev.current == where_current:
                prev.close()

    def __init__(self, current: 'Sketch', blueprint: 'Sketch'):
        '''
        Make sure you never call this with an actual user file.
        `blueprint` shall always point to a temporary file.

        Raises
        ------
        RuntimeError: If FreeCADGui is not loaded.
        FileExistsError: If `blueprint` is a real file and not a temporary.
        ValueError: If sketch cannot `solve()` upon load.
        '''
        doc = FreeCADGui.ActiveDocument
        if not doc:
            msg = 'No active document'
            raise RuntimeError(msg)
        view: _View3DInventor = doc.ActiveView
        if not view:
            msg = 'No active view'
            raise RuntimeError(msg)

        # Technically not necessary, since this is private API, but for good
        # measure, check whether the blueprint is indeed a temporary file.
        if not is_temp(blueprint):
            msg = 'Never call this method on a non-temp file!'
            raise FileExistsError(msg)

        # Required for `.DoF` access in `sketcher_tool` later.
        # Not necessary for `.FullyConstrained` (if performance need arises).
        # ... but also nice to enforce properly defined blueprints.
        if (err := blueprint.solve()) != 0:
            msg = (
                f'Sketch solver error: {err}. '
                'This is an issue with the blueprint template file.')
            raise ValueError(msg)

        # before any other because it may raise Exception
        self.detected = DetectedStats(blueprint)

        _SESSIONS.append(self)

        self.og_path = get_orig_path(blueprint)
        self.doc = doc
        self.current = current
        self.blueprint = blueprint
        self.prev_state: NamedEquals = {}

        # indicate insertion mode by showing cursor icon
        self.cursor_monitor = MouseCursorListener(view)
        # listen for mouse click events
        self.click_monitor = MouseClickListener(view, current, self.did_click)
        # exit if user performs another action (e.g. other geometry tool)
        self.action_monitor = ActionListener(self.on_other_action)
        # user pressed esc to exit insertion mode
        self.esc_monitor = EscListener(doc, self.on_esc)
        # self-close on exiting Sketcher Edit Mode
        self.doc_monitor = DocObserver(doc, on_edit_end=self.on_end_editing)
        # add option buttons to sketcher task panel
        self.sketcher_tool = BlueprintSketcherTool(self)
        # allow user to toggle sketcher tool options with single-key hotkeys
        self.hotkeyd = HotkeyListener(view, self.sketcher_tool.on_hotkey)
        # show live preview when inserting sketch
        self.preview = SketchPreview(view, self.current)
        self.rerender_preview()

    def reload_from_disk(self) -> None:
        if updated_sketch := reload_sketch(self.blueprint, original=True):
            # overwrite selected components instead of rebuilding everything
            self.detected = DetectedStats(updated_sketch)
            self.blueprint = updated_sketch
            self.prev_state: NamedEquals = {}
            # Sketcher tool needs rebuild. Update dependents.
            # We could replace only parts of the tool, but
            # that is more complex than rebuilding it from scratch.
            self.sketcher_tool.close()
            self.sketcher_tool = BlueprintSketcherTool(self)
            self.hotkeyd.callback = self.sketcher_tool.on_hotkey
            self.rerender_preview()

    def close(self, *, postpone_cursor_cleanup: bool = False) -> None:
        _SESSIONS.remove(self)
        self.cursor_monitor.stop(cleanup_later=postpone_cursor_cleanup)
        self.click_monitor.stop()
        self.action_monitor.stop()
        self.esc_monitor.stop()
        self.doc_monitor.stop()
        self.hotkeyd.stop()
        self.sketcher_tool.stop()
        self.preview.stop()
        del self.cursor_monitor
        del self.click_monitor
        del self.action_monitor
        del self.esc_monitor
        del self.doc_monitor
        del self.hotkeyd
        del self.sketcher_tool
        del self.preview
        close_and_cleanup(self.blueprint)
        del self.blueprint
        del self.current

    def on_other_action(self) -> None:
        # keep cursor icon because by now, the new tool is already loaded
        if self.doc == FreeCADGui.ActiveDocument:
            self.close(postpone_cursor_cleanup=True)

    def on_esc(self) -> bool:
        '''Dialog exited by pressing ESC key.'''
        self.close()
        return True

    def on_end_editing(self) -> None:
        '''Sketch editing ended via close dialog.'''
        self.close(postpone_cursor_cleanup=True)

    def did_click(self, sel: UserSelection) -> None:
        from .blueprint_duplicator import BlueprintDuplicator  # noqa: PLC0415
        options = self.sketcher_tool.get_state()
        if not options.equal_named:
            # If we dont want `namedEquals`, clear the state before each run.
            # `prev_state` will always keep the values of the first-copy run.
            # Toggling multiple times, will reference the most-recent copy.
            self.prev_state.clear()
        duplicator = BlueprintDuplicator(
            sel.vec, sel.geo,
            allow_rotate=options.rotation,
            should_equals=options.equal_named,
            named_equals=self.prev_state,
            external_expressions=options.repl_expr,
            detected=self.detected,
        )
        this_doc = self.current.Document
        this_doc.openTransaction('Insert Blueprint (Sketch)')
        try:
            duplicator.copy_to(self.current, src=self.blueprint)
            this_doc.commitTransaction()
        except Exception:
            this_doc.abortTransaction()
            self.close()
            raise

        FreeCADGui.Selection.clearSelection()
        # TODO: Try to get rid of this. See note in definition.
        self.blueprint = reload_sketch(self.blueprint)

    def rerender_preview(self) -> None:
        '''Create temporary document and paste blueprint for rendering.'''
        from .blueprint_duplicator import BlueprintDuplicator  # noqa: PLC0415
        options = self.sketcher_tool.get_preview_state()
        duplicator = BlueprintDuplicator(
            FreeCAD.Vector(), GeoRef.origin(),
            allow_rotate=False,
            should_equals=False,
            named_equals={},
            external_expressions=options.repl_expr,
            detected=self.detected,
        )

        doc = FreeCAD.newDocument('_BlueprintPreview', hidden=True, temp=True)
        preview = doc.addObject('Sketcher::SketchObject', 'Preview')
        preview.Placement = self.current.Placement

        duplicator.copy_to(preview, src=self.blueprint)

        self.preview.render(preview)
        FreeCAD.closeDocument(doc.Name)
        # same as above, or else the first copy of multi-copy will loose expr
        self.blueprint = reload_sketch(self.blueprint)
