from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import FreeCADGui

import FreeCAD

from ...blueprint_loader import PROP_NAME_ORIGINAL_PATH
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
        self.path = Path(getattr(src.Document, PROP_NAME_ORIGINAL_PATH))

        # blueprint source file info
        if src.Name != src.Label:
            shortname = f'{src.Label} ({self.path.name})'
        else:
            shortname = self.path.name
        file_combo = ElidedButton(shortname)
        file_combo.setToolTip(str(self.path))
        file_combo_menu = QtWidgets.QMenu(file_combo)
        OpenFileLocationAction(self.path).addTo(file_combo_menu)
        file_combo_menu.addAction('Edit in FreeCAD', self.on_edit_sketch)
        file_combo.setMenu(file_combo_menu)

        fileinfo = QtWidgets.QHBoxLayout()
        fileinfo.addWidget(QtWidgets.QLabel(f'Source ({src.DoF} DoF):'))
        fileinfo.addWidget(file_combo, 1)  # use full width

        # insert options
        rotation = QtWidgets.QCheckBox('Remove Axes Alignment (U)')
        rotation.setToolTip(
            'Allow rotation of object after insert.\n'
            'This may not always behave as expected.\n'
            '(performs the same action as the original Sketcher Tool).')
        rotation.setIcon(
            Icon.freecad('tools/Sketcher_RemoveAxesAlignment.svg'))
        self.rotation = rotation
        rotation.setEnabled(src.GeometryCount > 0)

        equal_named = QtWidgets.QCheckBox('Create equal-constraints (J)')
        equal_named.setToolTip(
            'Treat all named constraints as equal.\n'
            'Newly inserted copies will depend on the previous copy.')
        # Icon.freecad('constraints/Constraint_EqualLength.svg'))
        equal_named.setIcon(Icon.res('tool-equal-named.svg'))
        self.equal_named = equal_named
        if not inserter.detected.constraints.has_named:
            equal_named.setEnabled(False)
            equal_named.setToolTip(
                'Disabled: Blueprint does not contain any named constraints.')

        eval_expr = QtWidgets.QCheckBox('Evaluate expressions (M)')
        eval_expr.setToolTip(
            'Replace all expressions with static values.\n'
            'User-provided expressions are not affected.\n'
            'This improves performance (less computations) but reduces '
            'editability.')
        eval_expr.setIcon(Icon.freecad('bound-expression-unset.svg'))
        self.eval_expr = eval_expr
        if not inserter.detected.constraints.has_expr:
            eval_expr.setEnabled(False)
            eval_expr.setToolTip(
                'Disabled: Blueprint does not contain any expressions.')

        form, self.expr_fields = make_form_fields(inserter.detected.expr, dst)
        # update preview on field change
        for row in self.expr_fields:
            row.on_change = inserter.rerender_preview

        layout = QtWidgets.QVBoxLayout(self)
        if not src.GeometryCount:
            # we could also prevent the loading altogether, but this way, users
            # can still "Reveal in Finder" and "Edit in FreeCAD"
            lbl = QtWidgets.QLabel('Blueprint does not contain any geometry.')
            lbl.setStyleSheet('color: #F80; font-weight: bold;')
            layout.addWidget(lbl)
        if form.rowCount() > 0:
            layout.addLayout(form)
            layout.addSpacerItem(QtWidgets.QSpacerItem(0, 12))
        layout.addWidget(eval_expr)
        layout.addWidget(equal_named)
        layout.addWidget(rotation)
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
        # TODO: Keep open while editing the original template file.
        #       But that requires support for running multiple instances.
        self.inserter.close()
        doc = FreeCAD.openDocument(str(self.path))
        if sketch := doc.getObject(sketch_name):
            if doc := FreeCADGui.ActiveDocument:
                doc.setEdit(sketch)
                FreeCADGui.runCommand('Std_ViewFitAll')
