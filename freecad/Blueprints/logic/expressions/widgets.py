'''
Map property field to user-facing widget input field.
'''
from ...events.return_listener import AcceptWithReturn
from ...helper.notify import Notify
from ...helper.settings import Settings
from ...gui.qt import QtCore, QtWidgets, FCWidget

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from FreeCAD import DocumentObject as DocObj

_QUANTITY_TYPES = {
    'App::PropertyQuantity',
    'App::PropertyQuantityConstraint',
    'App::PropertyLength',
    'App::PropertyDistance',
    'App::PropertyAngle',
    'App::PropertyArea',
    'App::PropertyVolume',
    'App::PropertySpeed',
    'App::PropertyAcceleration',
    'App::PropertyForce',
    'App::PropertyPressure',
    'App::PropertyMass',
    'App::PropertyTime',
    'App::PropertyFrequency',
    'App::PropertyPower',
    'App::PropertyEnergy',
    'App::PropertyVoltage',
    'App::PropertyCurrent',
    'App::PropertyTemperature',
}

FieldOrValue = tuple[QtWidgets.QWidget, None] | tuple[None, list[float]]


# see https://github.com/FreeCAD/FreeCAD/blob/088f49373da7309845471e5286b2f6deb69ec8d7/src/Mod/BIM/ArchComponent.py#L2844-L2853
def property_to_widget(obj: 'DocObj', prop: str) -> FieldOrValue:
    ''' Convert single property field to form field. '''
    type_id = obj.getTypeIdOfProperty(prop)

    if type_id in ('App::PropertyIntegerList', 'App::PropertyFloatList'):
        return None, getattr(obj, prop)

    w: QtWidgets.QWidget

    if type_id == 'App::PropertyBool':
        w = QtWidgets.QCheckBox()
        w.setChecked(getattr(obj, prop))

    elif type_id == 'App::PropertyString':
        w = FCWidget('Gui::ExpLineEdit')
        w.setText(getattr(obj, prop))

    elif type_id in ('App::PropertyInteger', 'App::PropertyPercent'):
        w = FCWidget('Gui::IntSpinBox')
        w.setValue(getattr(obj, prop))
        if type_id == 'App::PropertyPercent':
            w.setMinimum(0)
            w.setMaximum(100)
        else:
            w.setMinimum(-0x80000000)
            w.setMaximum(0x7FFFFFFF)

    elif type_id == 'App::PropertyFloat':
        w = FCWidget('Gui::DoubleSpinBox')
        w.setDecimals(Settings.Units.decimals())
        w.setRange(-(2**31), 2**31)
        w.setValue(getattr(obj, prop))

    elif type_id == 'App::PropertyEnumeration':
        w = QtWidgets.QComboBox()
        w.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        w.addItems(obj.getEnumerationsOfProperty(prop) or [])
        w.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        w.setMinimumContentsLength(20)
        idx = w.findText(getattr(obj, prop))
        if idx >= 0:
            w.setCurrentIndex(idx)

    elif type_id == 'App::PropertyFile':
        # App::PropertyPath is harder because we cant set mode via setProperty
        w = FCWidget('Gui::FileChooser')
        w.setProperty('fileName', getattr(obj, prop))

    elif type_id in _QUANTITY_TYPES:
        w = FCWidget('Gui::QuantitySpinBox')
        # qty: Quantity = getattr(obj, prop)
        # w.setProperty('unit', qty.getUserPreferred()[2])
        # w.setProperty('rawValue', qty.Value)
        w.setProperty('value', getattr(obj, prop))

    else:
        w = QtWidgets.QLabel('--unsupported--')
        w.setToolTip(
            f'No editor support for type: {type_id}. If you have a use-case '
            'for this type, make a feature request on GitHub.')
        return w, None

    # copy tooltip from property
    w.setToolTip(obj.getDocumentationOfProperty(prop).strip())
    AcceptWithReturn.intercept(w)
    return w, None


#################################################
# Map input field back to property (str)
#################################################

def widget_to_value(field: QtWidgets.QWidget) -> 'str|None':
    ''' Read string value from form field. '''
    if isinstance(field, QtWidgets.QCheckBox):
        return '1' if field.isChecked() else '0'
    if isinstance(field, QtWidgets.QComboBox):
        return str(field.currentIndex())
    if isinstance(field, QtWidgets.QLineEdit):
        return _escape_fc_string(field.text())
    if isinstance(field, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
        return str(field.value())
    cls = str(field.metaObject().className())
    if cls == 'Gui::QuantitySpinBox':
        return str(field.property('value'))
    if cls == 'Gui::FileChooser':
        return _escape_fc_string(field.property('fileName'))
    return None


def _escape_fc_string(txt: str) -> str:
    ''' Escape string sequence for inserting into expression engine. '''
    # TODO: Cannot reliably escape string.
    # String is either truncated, or expression engine silently removes ">".
    # But at least, FreeCAD wont crash if someone uses a ">".
    # There are probably other chars that need escaping too ...
    return '<<' + str(txt).replace('>', '\\>') + '>>'


#################################################
# Register on-change listener
#################################################

def bind_finish_edit(field: QtWidgets.QWidget, callback: Callable[[], None]) \
        -> bool:
    '''Install event callback to notify after form field value has changed.'''
    if isinstance(field, QtWidgets.QLabel):
        return False

    if isinstance(field, QtWidgets.QComboBox):
        field.activated.connect(callback)
        return True

    if isinstance(field, QtWidgets.QCheckBox):
        field.stateChanged.connect(callback)
        return True

    if isinstance(field, (
        QtWidgets.QLineEdit,
        QtWidgets.QSpinBox,
        QtWidgets.QDoubleSpinBox,
        QtWidgets.QAbstractSpinBox,
    )):
        field.editingFinished.connect(callback)
        return True

    cls = str(field.metaObject().className())
    if cls == 'Gui::FileChooser':
        field.fileNameSelected.connect(callback)  # type: ignore[attr-defined]
        return True

    Notify.Log.err(f'Could not bind on-change event for form field {cls}')
    return False


def focus_and_select(widget: QtWidgets.QWidget) -> None:
    '''
    After opening and closing a document, the current field looses focus.
    This will reset the focus and select all text in the input field.
    '''
    widget.setFocus()

    if isinstance(widget, QtWidgets.QCheckBox):
        return
    if isinstance(widget, (
        QtWidgets.QComboBox,
        QtWidgets.QSpinBox,
        QtWidgets.QDoubleSpinBox,
        QtWidgets.QAbstractSpinBox,
    )):
        widget = widget.lineEdit()
    if isinstance(widget, QtWidgets.QLineEdit):  # also Gui::FileChooser
        widget.selectAll()
