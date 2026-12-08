# route 3 recipe: doodle history

`film.py` + `draw.py` + `notes.md` + `sheet.jpg`: inked 2D cut-outs over painted layers with a multiplane camera,
ported unchanged from the cine3d skill (same author, MIT). `draw.py` paints the layers with Pillow in a normal Python
(Blender's Python has no Pillow); set `CINE3D_PYTHON=/path/to/python3` if the one on PATH lacks Pillow. Painting takes
about 25 s once; frames about 1.1 s. Use it when the style needs hand-painted textures; the kit's film.py builds
flat painted layers without any image files.
