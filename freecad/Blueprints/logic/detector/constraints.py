'''
Detect usage of constraints.
'''
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..sketcher.constraints import Constr
from ..sketcher.georef import GeoId

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch


def _validate(sketch: 'Sketch') -> None:
    '''
    Ensure sketch is well-structured to avoid common mistakes.

    Raises
    ------
    ValueError: on prohibited constraints
    '''
    if Constr.any(sketch.Constraints, GeoId.is_ext):
        msg = 'Blueprints cannot have references on external geometry.'
        raise ValueError(msg)


@dataclass
class DetectedConstraints:
    has_named: bool
    has_expr: bool


def detect_constraints(sketch: 'Sketch') -> DetectedConstraints:
    _validate(sketch)
    return DetectedConstraints(
        has_named=any(x.Name and x.Driving for x in sketch.Constraints),
        has_expr=bool(sketch.ExpressionEngine),
    )
