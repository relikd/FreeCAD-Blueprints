# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project does adhere to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).


## [1.2.0] - 2026-12-13
Added:
- Multi-document sessions (v26.3).
  Insert different templates at different documents simultaneously.
- Reload blueprint from disk.
  Edit the template in a new tab, then switch back to the first document and try out the changes immediately.
- Blueprints are loaded as copy.
  The original template file is left untouched, therefore you can edit it while having the template open.
  You can even insert the template into itself.

Fixed:
- Sketch preview is initialized with current cursor position (instead of origin).
- Show warning if loaded template has no geometry.
- Pressing ESC in app settings won't stop the blueprint inserter anymore.
- Prevent solve error on very small geometry (e.g., 2µm).
- In v26.3, when multiple editing session are active, the inserter was added to the wrong session.
- Numerous other fixes regarding multi-document editing feature (v26.3).

Changed:
- If template is inserted at the origin, no artificial axis is created.
- "Edit in FreeCAD" no longer runs `Std_ViewFitAll` (thus keeps whatever perspective is saved in the file).


## [1.1.1] - 2026-12-04
Fixed:
- Don't auto-delete backup files on template open.


## [1.1.0] - 2026-11-30
Added:
- Live preview (follows mouse cursor)

Changed:
- Removed thumbnail preview from sketcher tool (side panel)

Fixed:
- Open in file manager (Linux)
- Improved blueprint placement (when not constrained to geometry)
- Crash on reloading blueprint (only v26.3)
- `Int`-field range (previously 0-99, not full integer range)
- Combo box can be selected via keyboad (tab to focus)
- Prevent form submit on return key (while form field has focus)


## [1.0.0] - 2026-11-12
- Initial release - the actual


## [0.9.0] - 2026-09-27
- Initial release - first prototype


[1.2.0]: https://github.com/relikd/FreeCAD-Blueprints/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/relikd/FreeCAD-Blueprints/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/relikd/FreeCAD-Blueprints/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/relikd/FreeCAD-Blueprints/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/relikd/FreeCAD-Blueprints/tree/v0.9.0
