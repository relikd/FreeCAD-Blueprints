'''
Create form fields for user overwrites of existing expression variables.
'''
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import FreeCADGui

import FreeCAD

from ...gui.qt import QtWidgets
from .widgets import (
    FieldOrValue,
    bind_finish_edit,
    focus_and_select,
    property_to_widget,
    widget_to_value,
)

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch

    from ..detector.expressions import DetectedExpr


PRFX = '__ext_expr_'


@dataclass
class UserExprField:
    key: str
    type_id: str
    bind_key: str
    field_or_value: FieldOrValue
    on_change: Callable[[], None] | None

    def __init__(self, expref: 'DetectedExpr', index: int):
        self.key = expref.key
        self.type_id = expref.type_id
        self.bind_key = PRFX + str(index)
        self.field_or_value = property_to_widget(expref.obj, expref.prop)
        if field := self.field_or_value[0]:
            if bind_finish_edit(field, self.did_change):
                field.setProperty('_lastValue', widget_to_value(field))

    def did_change(self) -> None:
        if self.on_change and (field := self.field_or_value[0]):
            current = widget_to_value(field)
            if current == field.property('_lastValue'):
                return
            field.setProperty('_lastValue', current)
            focused = QtWidgets.QApplication.focusWidget()
            self.on_change()
            if focused:
                # only for v26.3, not needed in v1.1 (issue #34722)
                focus_and_select(focused)

    def meta_tooltip(self) -> str:
        return f'type: {self.type_id}\nkey: {self.key}'

    def install_binding(self, dst: 'Sketch') -> None:
        '''
        Bind form field via `ExpressionBinding` to (transient) sketch property.
        The binding needs to be on the sketch itself, or else, we wont be
        able to reference constraints and VarSets from this document.
        '''
        field = self.field_or_value[0]
        if not field or not _can_bind(field):
            return
        dst.addProperty(
            self.type_id, self.bind_key, group='_BlueprintsTransientProps',
            doc=self.meta_tooltip(),
            attr=FreeCAD.PropertyType.Prop_Transient,
            hidden=True)
        # TODO: remove type-ignore once types include ExpressionBinding
        FreeCADGui.ExpressionBinding(field).bind(dst, self.bind_key)  # type: ignore[attr-defined]

    def cleanup(self, dst: 'Sketch') -> None:
        '''Remove all transient properties from sketch.'''
        # FreeCAD will crash if property is removed while ExpressionBinding
        # is still active. (happens if the widget is present in some view)
        # Thus we first try to remove all form fields with ExpressionBinding.
        try:
            if field := self.field_or_value[0]:
                field.setParent(None)
        except RuntimeError:
            # ignore Qt object already deleted (Cmd+Q while editing sketch)
            pass
        dst.removeProperty(self.bind_key)  # does not need to exist


def make_form_fields(detected_expr: 'list[DetectedExpr]', dst: 'Sketch') \
        -> tuple[QtWidgets.QFormLayout, list[UserExprField]]:
    '''Create form fields and internal field mapping.'''
    rv = []
    form = QtWidgets.QFormLayout()
    for i, expref in enumerate(detected_expr, _prev_idx(dst) + 1):
        item = UserExprField(expref, i)
        rv.append(item)

        if field := item.field_or_value[0]:
            # label
            lbl = QtWidgets.QLabel(expref.display_name)
            lbl.setToolTip(
                f'{item.meta_tooltip()}\n\n{field.toolTip()}'.rstrip())
            form.addRow(lbl, field)
            item.install_binding(dst)  # adds (fx) button
    return form, rv


#################################################
# Helper methods
#################################################

def _prev_idx(dst: 'Sketch') -> int:
    '''If there are any previously bound fields, get current max index.'''
    # NOTE: if other properties with the same prefix appear, this will break
    return max((int(x.removeprefix(PRFX)) for x in dst.PropertiesList
            if x.startswith(PRFX)), default=0)


def _can_bind(widget: QtWidgets.QWidget) -> bool:
    '''Whether the form field can be bound to expression engine.'''
    cls = str(widget.metaObject().className())
    return cls.startswith('Gui::') and cls != 'Gui::FileChooser'
