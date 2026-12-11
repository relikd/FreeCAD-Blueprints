'''
Initial detector (run once on blueprint load).
'''
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .axis import ReferencedAxis, detect_axis
from .constraints import DetectedConstraints, detect_constraints
from .expressions import DetectedExpr, detect_external

if TYPE_CHECKING:
    from Sketcher import SketchObject as Sketch

__all__ = ['ReferencedAxis']


@dataclass
class DetectedStats:
    axis: ReferencedAxis
    constraints: DetectedConstraints
    expr: list[DetectedExpr]

    def __init__(self, sketch: 'Sketch'):
        self.axis = detect_axis(sketch)
        self.constraints = detect_constraints(sketch)
        self.expr = detect_external(sketch)
