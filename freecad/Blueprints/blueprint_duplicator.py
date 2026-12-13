'''
Code related to copying geometry from one Sketch to another.
'''
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from .helper.notify import Notify
from .logic.sketcher.constraints import Constr
from .logic.sketcher.geodraw import Draw, move_to
from .logic.sketcher.georef import GeoId, GeoRef, PointPos

if TYPE_CHECKING:
    from Part import Geometry
    from Sketcher import SketchObject as Sketch

    from FreeCAD import Vector

    from .logic.detector import DetectedStats, ReferencedAxis
    from .logic.expressions import ExprReplacer

    NamedEquals = dict[str, str]


@dataclass
class BlueprintDuplicator:
    '''
    placement:
        Place blueprint at these coordinates (instead of origin).
    constrain_to:
        If user has selected an Edge or Vertex prior to loading the blueprint,
        add an `PointOnObject` / `Coincident` constraint (respectively).
    allow_rotate:
        After import, run `removeAxesAlignment` to allow blueprint rotation.
        This depends heavily on the quality of the source sketch.
        Please avoid `DistanceX` and `DistanceY` constraints.
    should_equals:
        Whether or not future copies should bind to this instance.
    named_equals:
        Dictionary with `{original-name: first-copy-name}` (or empty).
        If provided, subsequent copies will create equals-constraints on the
        first copy (named constraints only). Parameter is populated with new
        entries during processing. Store and reuse the result after `copy_to`.
    '''

    placement: 'Vector|None'
    constrain_to: 'GeoRef|None'
    allow_rotate: bool
    should_equals: bool
    named_equals: 'NamedEquals'  # use empty dict to ignore
    external_expressions: 'ExprReplacer'
    detected: 'DetectedStats'

    def copy_to(self, dst: 'Sketch', *, src: 'Sketch') -> None:
        '''Copy a sketch from one document to another.'''
        is_preview = self.external_expressions.preview

        # where newly created geo ids start
        # used to group everything which was created by this process
        geoid_0, _cid_0 = dst.GeometryCount, dst.ConstraintCount

        # check if sketch contains references on any of the axes
        # override original axis (if necessary) to allow translation
        if self.constrain_to is not None and self.constrain_to.is_origin():
            axis = None
        else:
            axis = _artificial_axis(dst, self.placement, self.detected.axis)

        # after (potential) artificial axis but before copying geometry!
        shifter = IdShifter(dst, axis, self.named_equals, self.should_equals)
        _copy_geometry(src, dst, self.placement)
        _copy_constraints(src, dst, shifter)
        _copy_expressions(src, dst, shifter, self.external_expressions)

        if axis and self.placement:
            if is_preview:
                dst.recompute()
            else:
                dst.solve()
            dst.moveGeometry(axis.origin, 1, self.placement, False)

        if self.allow_rotate:
            # this changes existing constraints, be careful with cid references
            # `_constrain_origin` is unaffected but `name_to_id` may invalidate
            dst.removeAxesAlignment(list(range(geoid_0, dst.GeometryCount)))

        if axis and self.constrain_to:
            _constrain_origin(dst, GeoRef.S(axis.origin), self.constrain_to)

        # solve at the end should be sufficient as we dont manipulate geometry
        if is_preview:
            dst.recompute()
        else:
            dst.solve()


#################################################
# Artificial axis creation
#################################################

class ArtificialAxis(NamedTuple):
    v: int
    h: int
    origin: int


def _artificial_axis(
    sketch: 'Sketch', to_pos: 'Vector|None', axis: 'ReferencedAxis',
) -> 'ArtificialAxis|None':
    '''
    Create artificial axis to allow translation.
    Returns `None`, if default axis should be used (no axis reference found).
    '''
    if not any(axis):
        return None

    def fn(geo: 'Geometry') -> int:
        # all are created as construction geometry ("True")
        return sketch.addGeometry(move_to(to_pos, geo), True)

    if not axis.h and not axis.v:
        return ArtificialAxis(GeoId.VAxis, GeoId.HAxis, fn(Draw.point(0, 0)))

    axis_len = 1
    v = fn(Draw.line(0, 0, 0, axis_len)) if axis.v else GeoId.VAxis
    h = fn(Draw.line(0, 0, axis_len, 0)) if axis.h else GeoId.HAxis

    # add constraints
    cons = []
    if axis.h:
        cons.extend([
            Constr.Distance.Line(h, length=axis_len),
            Constr.Horizontal.Line(h),
        ])
    if axis.v:
        cons.append(Constr.Distance.Line(v, length=axis_len))
        if axis.h:
            # if rotation is enabled, this will reduce one constraint
            cons.append(Constr.Perpendicular.Lines(v, h))
        else:
            cons.append(Constr.Vertical.Line(v))
    if axis.h and axis.v:
        cons.append(Constr.Coincident(GeoRef.S(h), GeoRef.S(v)))

    sketch.setVirtualSpace(sketch.addConstraint(cons), True)  # hide from user
    # solve() is done at the end
    return ArtificialAxis(v, h, origin=h if axis.h else v)


#################################################
# Offset indices for geometry and constraints
#################################################

@dataclass
class IdShifter:
    '''
    - Offset all geo-ids for newly added constraints.
    - Replace original axis with artificial axis (if any).
    - Rename named constraints to avoid duplicates.
    - Reindex all referenced ids in expressions.
    '''

    geoid_start: int
    cid_start: int
    is_first_copy: bool  # whether or not a `prev_state` was provided
    name_to_name: dict[str, str]  # `{original-name: new-name}`
    name_to_id: dict[str, int]  # `{original-name: absolute constraint-id}`

    def __init__(
        self,
        target: 'Sketch',
        axis: ArtificialAxis | None,
        equals: 'NamedEquals',
        should_equals: bool,  # noqa: FBT001
    ):
        self.geoid_start = target.GeometryCount
        self.cid_start = target.ConstraintCount
        self.should_equals = should_equals
        self._existing_names = {x.Name for x in target.Constraints} - {''}
        self.name_to_name = {}
        self.name_to_id = {}

        # validate if (potetially shifted) names still exist.
        if set(equals.values()) - {con.Name for con in target.Constraints}:
            # We COULD keep valid refs but it's safer to destroy whole state
            equals.clear()  # use `clear` to update `prev_state` of caller

        self.named_equals = equals
        self.is_first_copy = not equals

        if axis:
            def fn(geoid: int, _pos: int) -> int:
                if geoid >= 0:  # normal geometry
                    return self.geoid_start + geoid
                if geoid == GeoId.HAxis:
                    return axis.origin if _pos == PointPos.start else axis.h
                if geoid == GeoId.VAxis:
                    return axis.v
                return geoid
        else:  # use original axis
            def fn(geoid: int, _pos: int) -> int:
                if geoid >= 0:  # normal geometry
                    return self.geoid_start + geoid
                return geoid
        self.shift_index = fn

    def _next_name(self, name: str) -> str:
        '''Map "name" to "name_2", etc. Does nothing if `name` empty.'''
        if name in self._existing_names:
            for suffix in range(2, 999):
                new_name = f'{name}_{suffix}'
                if new_name not in self._existing_names:
                    self.name_to_name[name] = new_name
                    self._existing_names.add(new_name)
                    return new_name
        return name

    def shift_name(self, index: int, name: str, *, is_driving: bool) -> str:
        '''Auto-increment constraint name and update `prev_state`.'''
        if name:
            if not self.should_equals:
                # remove all named constraints
                self.name_to_id[name] = self.cid_start + index
                return ''
            if self.is_first_copy or not is_driving:
                new_name = self._next_name(name)
                self.named_equals[name] = new_name
                return new_name
            # subsequent copies:
            if prev_name := self.named_equals.get(name):
                self.name_to_name[name] = prev_name
                self.name_to_id[name] = self.cid_start + index
                # Named equals are replaced with indexed constraints.
                # A new calculated "equals" expression is created afterwards.
                return ''
        return name

    def reindex(self, exp: str) -> str:
        '''Shift indices for indexed- and named- constraints.'''
        return rx_expr.sub(self._reindex_both, exp)

    def _reindex_both(self, match: re.Match) -> str:
        '''input: `Constraints[<000>]` or `.Constraints.<Name>`.'''
        cid, name = match.groups()  # matches either, not both
        if cid:  # a string, so even "0" is not False
            return f'Constraints[{self.cid_start + int(cid)}]'
        if name:
            # all subsequent copies are indexed
            if (indexed := self.name_to_id.get(name)) is not None:
                return f'Constraints[{indexed}]'
            # first copy is only renamed
            if new_name := self.name_to_name.get(name):
                return '.Constraints.' + new_name
        return match.group(0)  # type: ignore[no-any-return]  # fallback to original string


rx_expr = re.compile(r'Constraints\[([0-9]+)\]|\.Constraints\.([a-zA-Z_]\w*)')


#################################################
# Duplicator methods
#################################################

def _copy_geometry(src: 'Sketch', dst: 'Sketch', to_pos: 'Vector|None') -> None:
    '''Duplicate geometry. Translate geometry by `to_pos` vector.'''
    if to_pos:
        dst.addGeometry([move_to(to_pos, geo) for geo in src.Geometry])
    else:
        dst.addGeometry(src.Geometry)  # else, copy whole list verbatim


def _copy_constraints(src: 'Sketch', dst: 'Sketch', shiftr: IdShifter) -> None:
    '''Duplicate constraints. Indices shifted according to `IdShifter`.'''
    con_list = []
    for i, con in enumerate(src.Constraints):
        con.First = shiftr.shift_index(con.First, con.FirstPos)
        if con.Second != GeoId.Undef:
            con.Second = shiftr.shift_index(con.Second, con.SecondPos)
        if con.Third != GeoId.Undef:
            con.Third = shiftr.shift_index(con.Third, con.ThirdPos)
        if con.Name:
            con.Name = shiftr.shift_name(i, con.Name, is_driving=con.Driving)
        con_list.append(con)
    dst.addConstraint(con_list)
    # solve() is done at the end


def _copy_expressions(
    src: 'Sketch', dst: 'Sketch', shiftr: IdShifter, repl_expr: 'ExprReplacer',
) -> None:
    '''Duplicate expressions. Indices shifted according to `IdShifter`.'''
    for field, expr_str in src.ExpressionEngine:
        if expr_str is None:
            continue
        if field.startswith(('Constraints[', '.Constraints.')):
            new_name = shiftr.reindex(field)
            # first reindex, then replace external expressions
            resolve, new_expr = repl_expr.apply(shiftr.reindex(expr_str))
            dst.setExpression(new_name, new_expr)
            if resolve and not repl_expr.preview:
                # Even though we reset it immediately after setting it,
                # the computed value is persisted as non-computed value.
                dst.setExpression(new_name, None)
        else:
            Notify.Log.err(f'Unhandled expr variant: "{field}". '
                           'Please report this error on GitHub.')

    # create (or overwrite) expression for all named expressions
    # set "equals" expression on first-copy constraint (by name)
    if shiftr.should_equals:
        for name, idx in shiftr.name_to_id.items():
            dst.setExpression(f'Constraints[{idx}]',  # exists after reindex
                              '.Constraints.' + shiftr.name_to_name[name])


def _constrain_origin(dst: 'Sketch', origin: GeoRef, target: GeoRef) -> None:
    if target.pos == PointPos.none:
        dst.addConstraint(Constr.PointOnObject(origin, target.geoid))
    else:
        dst.addConstraint(Constr.Coincident(target, origin))
