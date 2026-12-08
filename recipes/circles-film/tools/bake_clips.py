"""bake_clips.py -- read the Rocketbox motion clips (FBX, 3ds Max Biped) once and write clips.npz for film.py.
  blender -b --factory-startup -P tools/bake_clips.py
Per clip and frame (30 fps): every bone's WORLD orientation with the root motion taken out (the character faces -Y),
the pelvis position relative to the root, the root motion itself (x, y, yaw of the clip's MotionExtractionHelper),
and the heads of foot and toe bones (for contact detection). film.py puts these on any Rocketbox avatar by copying
world orientations down the hierarchy, so the avatar keeps its own proportions and the clip keeps its foot contacts.
"""
import bpy, os, math, glob
import numpy as np
from mathutils import Matrix, Quaternion, Vector
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.abspath(os.path.join(HERE, "..", "assets", "rocketbox", "Animations"))
out = {}
for path in sorted(glob.glob(A + "/*/*.max.fbx")):
    name = os.path.basename(path).replace(".max.fbx", "")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=path)
    sc = bpy.context.scene
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    helper = bpy.data.objects.get("MotionExtractionHelper")
    a0, a1 = [int(round(x)) for x in arm.animation_data.action.frame_range]
    names = [b.name for b in arm.data.bones]
    Q = np.zeros((a1 - a0 + 1, len(names), 4), np.float32); P = np.zeros((a1 - a0 + 1, 3), np.float32)
    R = np.zeros((a1 - a0 + 1, 3), np.float32); FT = np.zeros((a1 - a0 + 1, 4, 3), np.float32)
    yaw0 = None
    for i, f in enumerate(range(a0, a1 + 1)):
        sc.frame_set(f); bpy.context.view_layer.update()
        if helper is not None:
            hl = helper.matrix_world.translation.copy(); yaw = helper.matrix_world.to_euler("XYZ").z
        else:
            hl = Vector((0, 0, 0)); yaw = 0.0
        if yaw0 is None: yaw0 = yaw; h0 = hl.copy()
        dyaw = (yaw - yaw0 + math.pi) % (2 * math.pi) - math.pi
        Hinv = (Matrix.Translation((hl.x, hl.y, 0.0)) @ Matrix.Rotation(dyaw, 4, "Z")).inverted()
        R[i] = (hl.x - h0.x, hl.y - h0.y, dyaw)
        for k, n in enumerate(names):
            W = Hinv @ arm.matrix_world @ arm.pose.bones[n].matrix
            q = W.to_quaternion(); Q[i, k] = (q.w, q.x, q.y, q.z)
            if n == "Bip01 Pelvis": P[i] = W.translation
        for k, n in enumerate(("Bip01 L Foot", "Bip01 L Toe0", "Bip01 R Foot", "Bip01 R Toe0")):
            FT[i, k] = (Hinv @ arm.matrix_world @ arm.pose.bones[n].matrix).translation
    out[name + "|q"] = Q; out[name + "|pel"] = P; out[name + "|root"] = R; out[name + "|feet"] = FT
    out[name + "|names"] = np.array(names)
    print("BAKED %-32s frames %3d  root end (%.3f, %.3f, yaw %.1f deg)  pelvis z %.3f  bones %d" % (name, a1 - a0 + 1, R[-1, 0], R[-1, 1], math.degrees(R[-1, 2]), P[0, 2], len(names)), flush=True)
np.savez_compressed(os.path.join(HERE, "clips.npz"), **out)
print("WROTE clips.npz", flush=True)
