'''
Code related to blueprint/sketch previewing (follows mouse movements).
'''
from typing import TYPE_CHECKING

from pivy import coin

import FreeCAD

from ...helper.settings import Settings

if TYPE_CHECKING:
    from FreeCADGui import _View3DEventInfo, _View3DInventor
    from Sketcher import SketchObject as Sketch


class SketchPreview:
    '''Monitor mouse moves and place coin preview accordingly.'''

    def __init__(
        self,
        view: '_View3DInventor',
        sketch: 'Sketch',  # the target sketch (where the preview is drawn)
    ):
        self.view = view
        self.sketch = sketch
        self.pt = FreeCAD.Vector(self.view.getPoint(view.getCursorPos()))
        self._start_render(None)  # before callback
        self.callback_id = self.view.addEventCallback(
            'SoLocation2Event', self.on_mouse_event,
        )

    def stop(self) -> None:
        '''Single use! Stop all events and callbacks. Cleanup attrs.'''
        self.view.removeEventCallback('SoLocation2Event', self.callback_id)
        self._stop_render()
        del self.callback_id
        del self.sketch
        del self.view

    def _start_render(self, preview: 'Sketch|None') -> None:
        self.group, self.translation = _render_sketch(preview)
        self.view.getSceneGraph().addChild(self.group)

    def _stop_render(self) -> None:
        self.view.getSceneGraph().removeChild(self.group)
        del self.translation
        del self.group

    def render(self, preview: 'Sketch|None') -> None:
        self._stop_render()
        self._start_render(preview)
        self.move(self.pt)

    def on_mouse_event(self, info: '_View3DEventInfo') -> None:
        self.pt = self.view.getPoint(info['Position'])
        self.move(self.pt)

    def move(self, pt: 'FreeCAD.Vector') -> None:
        '''Move coin graph to current mouse position.'''
        d = self.view.getCameraOrientation().multVec(FreeCAD.Vector(0, 0, -1))
        pl = self.sketch.Placement
        normal = pl.Rotation.multVec(FreeCAD.Vector(0, 0, 1))
        denom = normal.dot(d)
        if abs(denom) > 1e-9:  # noqa: PLR2004
            t = normal.dot(pl.Base - pt) / denom
            offset = (pt + d * t).sub(pl.Base)
            self.translation.translation.setValue(offset.x, offset.y, offset.z)


def _render_sketch(sketch: 'Sketch|None') \
        -> tuple[coin.SoSeparator, coin.SoTranslation]:
    '''Tesselate and transfer sketch geometry to coin graph.'''
    points = []
    counts = []

    if sketch:
        deviation = vo.Deviation if (vo := sketch.ViewObject) else 0.05  # type: ignore[attr-defined]
        bb = sketch.Shape.BoundBox
        size = (bb.XLength**2 + bb.YLength**2 + bb.ZLength**2) ** 0.5
        deflection = size * deviation / 100.0

        for edge in sketch.Shape.Edges:
            edge_points = edge.discretize(Deflection=deflection)
            if len(edge_points) >= 2:  # noqa: PLR2004
                points.extend([[p.x, p.y, p.z] for p in edge_points])
                counts.append(len(edge_points))

    group = coin.SoSeparator()

    translation = coin.SoTranslation()
    group.addChild(translation)

    if points:
        color = coin.SoBaseColor()
        color.rgb = [x / 255.0 for x in Settings.View.line_color()[:3]]
        group.addChild(color)

        draw_style = coin.SoDrawStyle()
        draw_style.lineWidth = Settings.Sketcher.edge_width()
        draw_style.linePattern = Settings.Sketcher.edge_pattern()
        group.addChild(draw_style)

        coordinates = coin.SoCoordinate3()
        coordinates.point.setValues(0, len(points), points)
        group.addChild(coordinates)

        line_set = coin.SoLineSet()
        line_set.numVertices.setValues(0, len(counts), counts)
        group.addChild(line_set)

    return group, translation
