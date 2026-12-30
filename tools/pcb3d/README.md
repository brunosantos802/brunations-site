# pcb3d: detailed 3D models for Altium boards

Altium's STEP export never contains copper or silkscreen, so a STEP-only GLB is a plain board.
These scripts put the Gerber artwork onto the board and make the poster. They were used for
`site/assets/pcb/vacu/` (30 Dec 2026). Nothing here is deployed (only `site/` is served).

Keep the source files (STEP, Gerber zip) out of `site/`: everything there is public.

```sh
python3 -m venv /tmp/pcb3d && /tmp/pcb3d/bin/pip install -r tools/pcb3d/requirements.txt
PY=/tmp/pcb3d/bin/python

# 0. STEP -> GLB, compressed (done on Bruno's machine):
#    npx @gltf-transform/cli optimize board.glb board.glb --compress draco --texture-compress false
# 1. Gerbers -> top/bottom textures (unzip the Altium Gerber + NC Drill output first)
$PY tools/pcb3d/gerber_texture.py gerber/ top    top.png    --base PCB_VACU_10 --mask green
$PY tools/pcb3d/gerber_texture.py gerber/ bottom bottom.png --base PCB_VACU_10 --mask green
# 2. add them to the GLB as thin textured surfaces on the board faces (board 150 x 120 mm, 1.6 mm)
$PY tools/pcb3d/add_pcb_skin.py board.glb top.png bottom.png skinned.glb --w 150 --h 120 --zbot -0.0016065
# 3. tone down glaring whites, give material-less parts a grey material
$PY tools/pcb3d/tone_parts.py skinned.glb skinned-toned.glb 170
# 4. poster (renders the Z-up file), then centre it in 1568x1176
$PY tools/pcb3d/render_glb.py skinned-toned.glb raw.webp --ss 2 --w 1800 --h 1350 --margin 0 --el 45
$PY tools/pcb3d/recenter.py raw.webp board.webp
# 5. Altium GLBs are Z-up; model-viewer wants Y-up
$PY tools/pcb3d/zup_to_yup.py skinned-toned.glb board-vN.glb
```

Notes
- Layers used: GTL/GTS/GTO (top), GBL/GBS/GBO (bottom), GM1 (board outline), `NC Drill/*.TXT`.
  Gerber coordinates match the STEP's, origin at the board's corner.
- `tone_parts.py` edits `PaletteMaterial001`, the name glTF-Transform gave the parts' material;
  check the name if the GLB is re-optimised.
- `render_glb.py` is a CPU renderer and uses ~2-3 GB at these sizes: on the 4 GB VPS run it
  under `ulimit -v 3000000`, and not at a larger size.
- Give a changed model a new name (`board-v4.glb`, ...): `/assets/*` is cached for a week.
