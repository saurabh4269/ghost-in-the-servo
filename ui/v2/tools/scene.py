"""SO-101 bench scene for the v2 renders (MuJoCo, offscreen). Model: ../sleeper-agent/third_party/so101 (MJCF from
the SO-ARM100 repo, Apache-2.0). Only the look is changed here (materials, floor, lights, camera); the kinematics
are the upstream model's."""
import os
import mujoco
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SO101 = os.path.normpath(os.path.join(HERE, "../../../../sleeper-agent/third_party/so101/so101_new_calib.xml"))

PLASTIC = [0.86, 0.835, 0.79, 1]   # warm ivory print
MOTOR = [0.075, 0.075, 0.08, 1]   # graphite servo cases


def build(width=1200, height=900, block=None):
    spec = mujoco.MjSpec.from_file(SO101)
    for m in spec.materials:
        if "sts3215" in m.name:
            m.rgba = MOTOR
            m.specular, m.shininess, m.reflectance = 0.6, 0.6, 0.0
        else:
            m.rgba = PLASTIC
            m.specular, m.shininess = 0.25, 0.35
    spec.visual.global_.offwidth = width
    spec.visual.global_.offheight = height
    spec.visual.quality.shadowsize = 4096
    spec.visual.headlight.ambient = [0.10, 0.10, 0.10]
    spec.visual.headlight.diffuse = [0.30, 0.30, 0.30]
    spec.visual.headlight.specular = [0.0, 0.0, 0.0]
    spec.add_material(name="motor_hot", rgba=MOTOR, specular=0.6, shininess=0.6)
    # background: a soft warm-graphite gradient so the render sits in the page's surface colour
    spec.add_texture(name="sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
                     rgb1=[0.085, 0.082, 0.079], rgb2=[0.085, 0.082, 0.079], width=512, height=3072)
    spec.visual.map.fogstart = 1.2
    spec.visual.map.fogend = 3.2
    spec.visual.rgba.fog = [0.085, 0.082, 0.079, 1]
    spec.visual.rgba.haze = [0.11, 0.105, 0.10, 1]
    wb = spec.worldbody
    spec.add_material(name="bench", rgba=[0.12, 0.115, 0.11, 1], reflectance=0.012, specular=0.08)
    wb.add_geom(name="bench", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, 0.05], material="bench")
    key = wb.add_light(name="key", pos=[0.6, -0.6, 1.0], dir=[-0.55, 0.55, -0.9], castshadow=True,
                       diffuse=[0.75, 0.72, 0.68], specular=[0.3, 0.3, 0.3], cutoff=45, exponent=6)
    fill = wb.add_light(name="fill", pos=[-0.7, -0.3, 0.6], dir=[0.7, 0.3, -0.5], castshadow=False,
                        diffuse=[0.22, 0.24, 0.28], specular=[0, 0, 0])
    rim = wb.add_light(name="rim", pos=[-0.2, 0.8, 0.7], dir=[0.2, -0.8, -0.6], castshadow=False,
                       diffuse=[0.35, 0.33, 0.30], specular=[0.4, 0.4, 0.4])
    if block is not None:  # render-only obstacle (the jam in the #5372 scenarios)
        spec.add_material(name="block", rgba=[0.46, 0.43, 0.39, 1], specular=0.25)
        wb.add_geom(name="block", type=mujoco.mjtGeom.mjGEOM_BOX, size=block["size"], pos=block["pos"],
                    material="block", contype=0, conaffinity=0)
    model = spec.compile()
    return model


def camera(lookat=(0.10, 0.0, 0.13), distance=0.56, azimuth=-112, elevation=-30):
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = lookat
    cam.distance, cam.azimuth, cam.elevation = distance, azimuth, elevation
    return cam


JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
