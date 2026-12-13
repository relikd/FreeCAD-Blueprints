from dataclasses import dataclass
from typing import TYPE_CHECKING

import FreeCADGui

import FreeCAD

from ...logic.expressions import ExprReplacer, make_form_fields
from ..qt import ElidedButton, Icon, OpenFileLocationAction, QtWidgets
from .base import SketcherTool

if TYPE_CHECKING:
    from ...blueprint_inserter import BlueprintInserter


@dataclass
class State:
    rotation: bool
    equal_named: bool
    repl_expr: ExprReplacer


class BlueprintSketcherTool(SketcherTool):
    TITLE = 'Blueprint Parameters'
    ICON = Icon.res('toolbar.svg')

    def __init__(self, inserter: 'BlueprintInserter'):
        super().__init__()
        self.inserter = inserter
        src, dst = inserter.blueprint, inserter.current

        layout = QtWidgets.QVBoxLayout(self)

        # show warning on bad blueprint

        if not src.GeometryCount:
            # we could also prevent the loading altogether, but this way, users
            # can still "Reveal in Finder" and "Edit in FreeCAD"
            lbl = QtWidgets.QLabel('Blueprint does not contain any geometry.')
            lbl.setStyleSheet('color: #F80; font-weight: bold;')
            layout.addWidget(lbl)

        # generate dynamic form fields

        form, self.expr_fields = make_form_fields(inserter.detected.expr, dst)
        for row in self.expr_fields:
            # update preview on field change
            row.on_change = inserter.rerender_preview
        if form.rowCount() > 0:
            layout.addLayout(form)
            layout.addSpacerItem(QtWidgets.QSpacerItem(0, 12))

        # insert options

        detect_cons = inserter.detected.constraints
        self.eval_expr = _ui_chk_evaluate('M', enabled=detect_cons.has_expr)
        self.equal_named = _ui_chk_equalize('J', enabled=detect_cons.has_named)
        self.rotation = _ui_chk_rotatable('U', enabled=src.GeometryCount > 0)

        layout.addWidget(self.eval_expr)
        layout.addWidget(self.equal_named)
        layout.addWidget(self.rotation)

        # blueprint source file info

        fileinfo = self._ui_file_info()
        layout.addLayout(fileinfo)

    def stop(self) -> None:
        for field in self.expr_fields:
            field.cleanup(self.inserter.current)
        super().stop()

    def on_hotkey(self, letter: str) -> bool:
        if letter == 'M':
            if self.inserter.detected.constraints.has_expr:
                self.eval_expr.toggle()
        elif letter == 'J':
            if self.inserter.detected.constraints.has_named:
                self.equal_named.toggle()
        elif letter == 'U':
            self.rotation.toggle()
        else:
            return False
        return True

    def get_state(self) -> State:
        return State(
            rotation=self.rotation.isChecked(),
            equal_named=self.equal_named.isChecked(),
            repl_expr=ExprReplacer(self.expr_fields, self.inserter.current,
                                   resolve=self.eval_expr.isChecked()),
        )

    def get_preview_state(self) -> State:
        return State(
            rotation=False,
            equal_named=False,
            repl_expr=ExprReplacer(self.expr_fields, self.inserter.current,
                                   preview=True),
        )

    def on_edit_sketch(self) -> None:
        '''Open original file in Sketcher edit mode.'''
        sketch_name = self.inserter.blueprint.Name
        if not sketch_name:
            return  # should never happen
        # TODO: reload updated blueprint after editing
        doc = FreeCAD.openDocument(str(self.inserter.og_path))
        if sketch := doc.getObject(sketch_name):
            if doc := FreeCADGui.ActiveDocument:
                doc.setEdit(sketch)

    #################################################
    # File info
    #################################################

    def _ui_file_info(self) -> QtWidgets.QHBoxLayout:
        path = self.inserter.og_path
        src = self.inserter.blueprint
        if src.Name != src.Label:
            shortname = f'{src.Label} ({path.name})'
        else:
            shortname = path.name

        combo_button = ElidedButton(shortname)
        combo_button.setToolTip(str(path))

        menu = QtWidgets.QMenu(combo_button)
        OpenFileLocationAction(path).add_to(menu)
        menu.addAction('Edit in FreeCAD', self.on_edit_sketch)
        # TODO: add "reload file" action
        combo_button.setMenu(menu)

        # wrap in a labeled box
        box = QtWidgets.QHBoxLayout()
        box.addWidget(QtWidgets.QLabel(f'Source ({src.DoF} DoF):'))
        box.addWidget(combo_button, 1)  # use full width
        return box


#################################################
# Checkboxes
#################################################

def _ui_chk_evaluate(hotkey: str, *, enabled: bool) -> QtWidgets.QCheckBox:
    label = 'Evaluate expressions'
    rv = QtWidgets.QCheckBox(f'{label} ({hotkey})' if hotkey else label)
    rv.setToolTip(
        'Replace all expressions with static values.\n'
        'User-provided expressions are not affected.\n'
        'This improves performance (less computations) but reduces '
        'editability.')
    rv.setIcon(Icon.freecad('bound-expression-unset.svg'))
    if not enabled:
        rv.setEnabled(False)
        rv.setToolTip(
            'Disabled: Blueprint does not contain any expressions.')
    return rv


def _ui_chk_equalize(hotkey: str, *, enabled: bool) -> QtWidgets.QCheckBox:
    label = 'Create equal-constraints'
    rv = QtWidgets.QCheckBox(f'{label} ({hotkey})' if hotkey else label)
    rv.setToolTip(
        'Treat all named constraints as equal.\n'
        'Newly inserted copies will depend on the previous copy.')
    # Icon.freecad('constraints/Constraint_EqualLength.svg'))
    rv.setIcon(Icon.res('tool-equal-named.svg'))
    if not enabled:
        rv.setEnabled(False)
        rv.setToolTip(
            'Disabled: Blueprint does not contain any named constraints.')
    return rv


def _ui_chk_rotatable(hotkey: str, *, enabled: bool) -> QtWidgets.QCheckBox:
    label = 'Remove Axes Alignment'
    rv = QtWidgets.QCheckBox(f'{label} ({hotkey})' if hotkey else label)
    rv.setToolTip(
        'Allow rotation of object after insert.\n'
        'This may not always behave as expected.\n'
        '(performs the same action as the original Sketcher Tool).')
    rv.setIcon(Icon.freecad('tools/Sketcher_RemoveAxesAlignment.svg'))
    rv.setEnabled(enabled)
    return rv
