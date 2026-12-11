# Stylised swimmer mannequin: capsule body parts on a joint hierarchy, posed procedurally.
import math
from mathutils import Matrix, Vector, Euler
from common import *

def frame_rot(local_z, local_negy):
    """rotation whose local +z -> local_z (head dir) and local -y (front) -> local_negy"""
    z = Vector(local_z).normalized(); fy = -Vector(local_negy).normalized()
    x = fy.cross(z).normalized(); y = z.cross(x).normalized()
    m = Matrix((x, y, z)).transposed()
    return m.to_euler()

class Person:
    def __init__(self, name, skin=(238, 190, 158), trunks=(222, 62, 56), hair=(66, 44, 30),
                 shirt=None, pants=None, shoes=None, sleeves="long", hat=None, hat_rgb=(60, 96, 60), pack=None, scale_body=1.0):
        """swimmer by default; pass shirt/pants/shoes colours for a clothed villager. hat: None | alpine | beanie | straw | scarf.
        pack: backpack colour or None."""
        self.name = name
        MS = flat(name + "Skin", skin, 0.5, spec=0.3)
        MT = flat(name + "Trunks", trunks, 0.6)
        MSH = flat(name + "Shirt", shirt, 0.8) if shirt else MS
        MPA = flat(name + "Pants", pants, 0.85) if pants else None
        MSO = flat(name + "Shoes", shoes, 0.6) if shoes else MS
        MFA = MSH if (shirt and sleeves == "long") else MS
        MH = flat(name + "Hair", hair, 0.7)
        ME = flat(name + "Eye", (18, 18, 22), 0.25, spec=0.6)
        self.root = empty(name + "Root")
        j = self.j = {}
        def J(n, parent, loc):
            e = empty(f"{name}_{n}", loc, j[parent] if parent in j else parent); j[n] = e; return e
        J("pel", self.root, (0, 0, 0)); J("spine", "pel", (0, 0, 0.04)); J("chest", "spine", (0, 0, 0.25))
        J("neck", "chest", (0, 0, 0.2)); J("head", "neck", (0, 0, 0.07))
        for s, sx in (("L", -1), ("R", 1)):
            J("sh" + s, "chest", (sx * 0.205, 0, 0.13)); J("el" + s, "sh" + s, (0, 0, -0.285)); J("ha" + s, "el" + s, (0, 0, -0.26))
            J("hi" + s, "pel", (sx * 0.095, 0, -0.03)); J("kn" + s, "hi" + s, (0, 0, -0.43)); J("an" + s, "kn" + s, (0, 0, -0.42))
        P = lambda n: j[n]
        # torso
        sphere(name + "Hips", 0.15, (0, 0, -0.02), MPA or MT, 3, (1.16, 0.8, 0.8), P("pel"))
        capsule(name + "Belly", 0.135, 0.16, MSH, P("spine"), down=False, scale=(1.12, 0.78, 1.0), loc=(0, 0, 0.02))
        sphere(name + "Chest", 0.16, (0, 0, 0.07), MSH, 3, (1.22, 0.76, 0.92), P("chest"))
        capsule(name + "Neck", 0.05, 0.07, MS, P("neck"), down=False)
        h = P("head")
        sphere(name + "Head", 0.115, (0, 0, 0.1), MS, 3, (0.93, 1.0, 1.1), h)
        sphere(name + "Hair", 0.121, (0, 0.018, 0.13), MH, 3, (0.97, 1.02, 0.93), h)
        for sx in (-1, 1):
            sphere(name + f"Eye{sx}", 0.016, (sx * 0.042, -0.104, 0.112), ME, 2, parent=h)
            sphere(name + f"Ear{sx}", 0.026, (sx * 0.106, 0.0, 0.1), MS, 2, (0.5, 0.9, 1.2), h)
        sphere(name + "Nose", 0.02, (0, -0.117, 0.085), MS, 2, (1, 1, 1.2), h)
        for s in ("L", "R"):
            capsule(name + "UArm" + s, 0.05 if not shirt else 0.056, 0.2, MSH, P("sh" + s))
            capsule(name + "FArm" + s, 0.042 if MFA is MS else 0.048, 0.19, MFA, P("el" + s))
            sphere(name + "Hand" + s, 0.05, (0, 0, -0.055), MS, 2, (0.75, 0.45, 1.15), P("ha" + s))
            capsule(name + "Thigh" + s, 0.077 if not MPA else 0.084, 0.32, MPA or MS, P("hi" + s))
            capsule(name + "Leg" + s, 0.082 if not MPA else 0.088, 0.1, MPA or MT, P("hi" + s))
            capsule(name + "Shin" + s, 0.056 if not MPA else 0.066, 0.33, MPA or MS, P("kn" + s))
            sphere(name + "Foot" + s, 0.055 if not shoes else 0.062, (0, -0.06, -0.045), MSO, 2, (0.85, 2.0, 0.6), P("an" + s))
        if hat:
            MHT = flat(name + "Hat", hat_rgb, 0.8)
            if hat == "alpine":
                cyl(name + "HatCrown", 0.088, 0.1, (0, 0.006, 0.245), MHT, 20, parent=h, r2=0.07)
                cyl(name + "HatBrim", 0.165, 0.014, (0, 0.006, 0.196), MHT, 24, parent=h)
                cyl(name + "HatBand", 0.09, 0.022, (0, 0.006, 0.21), flat(name + "HatBand", (150, 40, 34), 0.7), 20, parent=h)
                sphere(name + "Feather", 0.03, (0.07, 0.03, 0.27), flat(name + "Feather", (226, 70, 50), 0.7), 2, (0.35, 0.5, 1.8), h)
            elif hat == "beanie":
                sphere(name + "Beanie", 0.128, (0, 0.012, 0.14), MHT, 3, (0.98, 1.02, 0.85), h)
                sphere(name + "Pompom", 0.035, (0, 0.01, 0.255), flat(name + "Pom", (240, 236, 226), 0.9), 2, parent=h)
            elif hat == "straw":
                cyl(name + "HatBrim", 0.235, 0.012, (0, 0.006, 0.2), MHT, 28, parent=h)
                cyl(name + "HatCrown", 0.1, 0.08, (0, 0.006, 0.245), MHT, 20, parent=h, r2=0.085)
            elif hat == "scarf":
                sphere(name + "Scarf", 0.13, (0, 0.022, 0.125), MHT, 3, (1.0, 1.05, 0.98), h)
        if pack:
            MPK = flat(name + "Pack", pack, 0.8)
            cbox(name + "Pack", (0.27, 0.15, 0.33), (0, 0.17, 0.02), MPK, parent=P("chest"), bevel=0.04)
            cyl(name + "Bedroll", 0.06, 0.32, (0, 0.17, 0.22), flat(name + "Roll", (150, 60, 50), 0.8), 14, rot=(0, math.pi / 2, 0), parent=P("chest"))
        self.parts = [o for o in bpy.data.objects if o.name.startswith(name) and o.type == "MESH"]
        for o in self.parts:
            o.visible_shadow = True
        self.shown = True

    # ---------------------------------------------------------------- pose API
    def reset(self):
        for e in self.j.values(): e.rotation_euler = (0, 0, 0)
    def r(self, n, x=0.0, y=0.0, z=0.0): self.j[n].rotation_euler = (x, y, z)
    def place(self, loc, rot_euler, scale=1.0):
        self.root.location = loc; self.root.rotation_euler = rot_euler; self.root.scale = (scale,) * 3
    def hide(self):
        self.root.location = (0, 0, -60); self.root.scale = (1e-3,) * 3

    def stand(self, t, arms_out=0.12):
        self.reset(); b = math.sin(t * 2.4) * 0.02
        self.r("shL", 0.05, arms_out + b, 0); self.r("shR", 0.05, -arms_out - b, 0)
        self.r("elL", -0.15); self.r("elR", -0.15); self.r("head", 0.05 * math.sin(t * 0.9), 0, 0.15 * math.sin(t * 0.6))

    def walk(self, t, speed=1.0):
        self.reset(); w = t * 6.0 * speed
        for s, ph in (("L", 0.0), ("R", math.pi)):
            a = math.sin(w + ph)
            self.r("hi" + s, -0.42 * a)
            self.r("kn" + s, 0.55 * max(0.0, math.sin(w + ph + 1.6)) + 0.08)
            self.r("an" + s, 0.15 * a)
            self.r("sh" + s, 0.35 * a, (0.1 if s == "L" else -0.1), 0)
            self.r("el" + s, -0.35)
        self.r("spine", 0.05)

    def hop_foot(self, t):
        """hopping on the left leg, holding the scraped right foot up"""
        self.reset(); b = abs(math.sin(t * 9.0))
        self.r("hiL", -0.1 - 0.15 * b); self.r("knL", 0.25 + 0.3 * b)
        self.r("hiR", -0.9); self.r("knR", 2.1); self.r("anR", 0.3)
        self.r("shR", -0.55, -0.35, 0); self.r("elR", -0.6)
        self.r("shL", -0.2, 1.3 + 0.25 * math.sin(t * 14), 0); self.r("elL", -0.7)
        self.r("spine", 0.25); self.r("head", 0.25, 0, 0.2 * math.sin(t * 10))
        return 0.08 * b   # vertical hop offset

    def crawl(self, t, speed=1.0):
        """front crawl: call with body oriented horizontally"""
        self.reset(); w = t * 5.2 * speed
        self.r("shL", -w % math.tau, 0.18, 0); self.r("shR", -(w + math.pi) % math.tau, -0.18, 0)
        self.r("elL", -0.5 * max(0, math.sin(w))); self.r("elR", -0.5 * max(0, math.sin(w + math.pi)))
        k = math.sin(w * 2.0)
        self.r("hiL", 0.25 * k); self.r("hiR", -0.25 * k); self.r("knL", 0.25 + 0.2 * k); self.r("knR", 0.25 - 0.2 * k)
        self.r("anL", 0.5); self.r("anR", 0.5)
        self.r("head", 0.0, 0.0, 0.25 * math.sin(w))
        self.r("spine", 0, 0.12 * math.sin(w), 0)

    def struggle(self, t, amp=1.0):
        self.reset()
        self.r("shL", -1.6 + 0.9 * amp * math.sin(t * 11.0), 0.6 + 0.5 * amp * math.sin(t * 7.3), 0)
        self.r("shR", -1.6 + 0.9 * amp * math.sin(t * 9.7 + 1.0), -0.6 - 0.5 * amp * math.sin(t * 8.1), 0)
        self.r("elL", -0.6 - 0.4 * math.sin(t * 13)); self.r("elR", -0.6 - 0.4 * math.sin(t * 12 + 2))
        self.r("hiL", 0.45 * amp * math.sin(t * 10.0)); self.r("hiR", -0.45 * amp * math.sin(t * 10.0))
        self.r("knL", 0.5 + 0.4 * math.sin(t * 10 + 1)); self.r("knR", 0.5 + 0.4 * math.sin(t * 10 + 2.5))
        self.r("head", -0.3 + 0.2 * math.sin(t * 6.0), 0, 0.3 * math.sin(t * 8.0))

    def tread(self, t):
        """treading water upright: sculling arms, eggbeater legs"""
        self.reset(); w = t * 4.0
        self.r("shL", -0.2, 1.05 + 0.18 * math.sin(w), 0.35 * math.sin(w)); self.r("shR", -0.2, -1.05 - 0.18 * math.sin(w), -0.35 * math.sin(w))
        self.r("elL", -0.4, 0, 0); self.r("elR", -0.4, 0, 0)
        self.r("hiL", -0.55 + 0.2 * math.sin(w), 0.2, 0); self.r("hiR", -0.55 - 0.2 * math.sin(w), -0.2, 0)
        self.r("knL", 1.2 + 0.25 * math.sin(w + 1)); self.r("knR", 1.2 + 0.25 * math.sin(w + 2.5))
        self.r("head", 0.08 * math.sin(t * 1.3), 0, 0.2 * math.sin(t * 0.8))

    def backfloat(self, t):
        self.reset(); b = math.sin(t * 1.6)
        self.r("shL", 0.1, 1.45 + 0.08 * b, 0); self.r("shR", 0.1, -1.45 - 0.08 * b, 0)
        self.r("elL", -0.25); self.r("elR", -0.25)
        self.r("hiL", -0.05, 0.12, 0); self.r("hiR", -0.05, -0.12, 0); self.r("knL", 0.12); self.r("knR", 0.12)
        self.r("head", -0.25, 0, 0)

    def jump(self, u):
        """tucked jump pose, u 0..1 through the arc"""
        self.reset(); k = math.sin(math.pi * u)
        self.r("hiL", -1.0 * k); self.r("hiR", -1.0 * k); self.r("knL", 1.5 * k); self.r("knR", 1.5 * k)
        self.r("shL", -2.6 * k, 0.3, 0); self.r("shR", -2.6 * k, -0.3, 0)

    # ================================================================ igloo-episode poses
    def kneel_dig(self, t, speed=1.0):
        """kneeling on the right knee, both arms scooping forward/down alternately (body upright)"""
        self.reset(); w = t * 9.0 * speed
        a, b = math.sin(w), math.sin(w + math.pi)
        self.r("hiL", -1.45); self.r("knL", 1.55); self.r("anL", -0.1)          # left foot planted
        self.r("hiR", -0.15); self.r("knR", 1.55); self.r("anR", 0.6)           # right knee on the ground
        self.r("spine", 0.55 + 0.1 * a); self.r("chest", 0.15)
        self.r("shL", -1.2 - 0.6 * a, 0.25, 0); self.r("elL", -0.5 - 0.4 * max(0, b))
        self.r("shR", -1.2 - 0.6 * b, -0.25, 0); self.r("elR", -0.5 - 0.4 * max(0, a))
        self.r("head", 0.1, 0, 0.1 * math.sin(t * 3))

    def hunch(self, t, amp=1.0):
        """standing hunched against the wind, arms hugging the chest, shivering"""
        self.reset(); s = amp * math.sin(t * 47.0) * 0.035
        self.r("spine", 0.28 + s); self.r("chest", 0.12)
        self.r("shL", -0.55, -0.35, 0.5 + s); self.r("elL", -2.0)
        self.r("shR", -0.55, 0.35, -0.5 - s); self.r("elR", -2.0)
        self.r("hiL", -0.05, 0.03, 0); self.r("hiR", -0.05, -0.03, 0)
        self.r("knL", 0.12 + s); self.r("knR", 0.12 - s)
        self.r("head", 0.3 + s, 0, 0.05 * math.sin(t * 2.0))

    def sit(self, t, arms="knees", shiver=0.0, floor=False):
        """sitting on a ledge: thighs forward, shins down (floor=True: legs out in front). arms: knees | hug | back"""
        self.reset(); s = shiver * math.sin(t * 47.0) * 0.04; b = math.sin(t * 1.7) * 0.015
        self.r("hiL", -1.5, 0.08, 0); self.r("hiR", -1.5, -0.08, 0)
        kn = 0.55 if floor else 1.45
        self.r("knL", kn + s); self.r("knR", kn - s); self.r("anL", -0.1); self.r("anR", -0.1)
        self.r("spine", 0.08 + b + s * 1.5)
        if arms == "hug":
            self.r("spine", 0.3 + s * 1.5); self.r("chest", 0.1)
            self.r("shL", -0.6, -0.35, 0.55 + s); self.r("elL", -2.05); self.r("shR", -0.6, 0.35, -0.55 - s); self.r("elR", -2.05)
            self.r("head", 0.25 + s, 0, 0.04 * math.sin(t * 3.0))
        elif arms == "back":
            self.r("spine", -0.12 + b); self.r("shL", 0.5, 0.25, 0); self.r("elL", -0.1); self.r("shR", 0.5, -0.25, 0); self.r("elR", -0.1)
            self.r("head", -0.1, 0, 0.12 * math.sin(t * 0.7))
        else:
            self.r("shL", -0.45, 0.15, 0); self.r("elL", -0.9); self.r("shR", -0.45, -0.15, 0); self.r("elR", -0.9)
            self.r("head", 0.05, 0, 0.15 * math.sin(t * 0.6))

    def lie(self, t, flinch=0.0):
        """lying on the back (orient with frame_rot(head_dir, (0,0,1))); flinch 0..1 scrunches face/arms up"""
        self.reset(); b = math.sin(t * 1.4) * 0.03
        self.r("shL", 0.05, 0.25 + b, 0); self.r("shR", 0.05, -0.25 - b, 0); self.r("elL", -0.25); self.r("elR", -0.25)
        self.r("hiL", -0.15, 0.06, 0); self.r("hiR", -0.08, -0.06, 0); self.r("knL", 0.35); self.r("knR", 0.15)
        self.r("head", -0.15, 0, 0.1 * math.sin(t * 0.5))
        if flinch > 0:
            f = flinch
            self.r("shL", -1.9 * f, 0.25, 0); self.r("elL", -1.9 * f); self.r("shR", -1.7 * f, -0.25, 0); self.r("elR", -2.0 * f)
            self.r("head", -0.15 + 0.35 * f, 0, 0.5 * f * math.sin(t * 30))
            self.r("knL", 0.35 + 0.6 * f); self.r("hiL", -0.15 - 0.5 * f, 0.06, 0)

    def quad(self, t, speed=1.0):
        """hands-and-knees crawl. orient with frame_rot(travel_dir, (0,0,-1)) (chest facing the ground)"""
        self.reset(); w = t * 6.5 * speed
        a = math.sin(w)
        self.r("hiL", -1.45 - 0.22 * a, 0.06, 0); self.r("hiR", -1.45 + 0.22 * a, -0.06, 0)
        self.r("knL", 1.5 + 0.15 * a); self.r("knR", 1.5 - 0.15 * a); self.r("anL", 0.45); self.r("anR", 0.45)
        self.r("shL", -1.45 + 0.25 * a, 0.12, 0); self.r("shR", -1.45 - 0.25 * a, -0.12, 0)
        self.r("elL", -0.15 * max(0, -a)); self.r("elR", -0.15 * max(0, a))
        self.r("spine", -0.1); self.r("head", -0.75, 0, 0.12 * math.sin(w * 0.5))

    def reach_up(self, t, lift=1.0, turn=0.0):
        """standing, arms raised overhead (placing a block)"""
        self.reset(); b = math.sin(t * 5.0) * 0.06
        self.r("shL", -2.75 * lift + b, 0.3, 0); self.r("shR", -2.75 * lift - b, -0.3, 0)
        self.r("elL", -0.35 * lift); self.r("elR", -0.35 * lift)
        self.r("spine", -0.12 * lift, 0, turn * 0.3); self.r("head", -0.45 * lift, 0, turn * 0.2)
        self.r("knL", 0.06); self.r("knR", 0.06)

    def carry(self, t, walk=0.0):
        """holding a block in front with both hands (optionally walking)"""
        if walk > 0: self.walk(t, walk)
        else: self.reset()
        self.r("shL", -1.05, 0.12, 0); self.r("shR", -1.05, -0.12, 0); self.r("elL", -0.75); self.r("elR", -0.75)
        self.r("spine", -0.05)

    def cut(self, t):
        """bent over a snow bank sawing with a long knife in the right hand"""
        self.reset(); w = t * 10.0; a = math.sin(w)
        self.r("hiL", -0.55); self.r("knL", 0.7); self.r("hiR", -0.2); self.r("knR", 0.45)
        self.r("spine", 0.75); self.r("chest", 0.15)
        self.r("shR", -0.9 - 0.35 * a, -0.15, 0); self.r("elR", -0.35 + 0.25 * a)
        self.r("shL", -0.5, 0.45, 0); self.r("elL", -0.9)
        self.r("head", 0.15, 0, 0)

    def cower(self, t):
        """ducking with both arms over the head"""
        self.reset(); s = math.sin(t * 30) * 0.03
        self.r("hiL", -1.1); self.r("hiR", -1.1); self.r("knL", 1.9); self.r("knR", 1.9); self.r("anL", -0.6); self.r("anR", -0.6)
        self.r("spine", 0.75 + s); self.r("chest", 0.2)
        self.r("shL", -2.6, 0.5, 0); self.r("elL", -1.9); self.r("shR", -2.6, -0.5, 0); self.r("elR", -1.9)
        self.r("head", 0.6)

    def poke(self, t, u):
        """standing, right arm thrusting a stick upward; u 0..1 the thrust"""
        self.reset(); k = math.sin(math.pi * clamp(u)) if u < 0.5 else 1.0
        self.r("shR", -2.2 - 0.75 * k, -0.15, 0); self.r("elR", -1.2 * (1 - k))
        self.r("shL", -0.4, 0.3, 0); self.r("elL", -0.9)
        self.r("spine", -0.15); self.r("head", -0.55, 0, 0)
        self.r("knL", 0.15 * (1 - k)); self.r("knR", 0.15 * (1 - k))

    def kick_buried(self, t):
        """upside-down legs sticking out of a snow heap, kicking (orient head down)"""
        self.reset(); w = t * 13.0
        self.r("hiL", 0.25 * math.sin(w), 0.15, 0); self.r("hiR", 0.25 * math.sin(w + 2.0), -0.15, 0)
        self.r("knL", 0.6 + 0.5 * max(0, math.sin(w + 1))); self.r("knR", 0.6 + 0.5 * max(0, math.sin(w + 3)))
        self.r("anL", 0.4 * math.sin(w)); self.r("anR", 0.4 * math.sin(w + 1.5))

    def climb_out(self, t, u):
        """rising out of a floor hole: arms braced on the rim, then pushing up"""
        self.reset(); k = clamp(u)
        self.r("shL", -0.35 - 0.6 * (1 - k), 0.85 - 0.4 * k, 0); self.r("elL", -0.9 * (1 - k))
        self.r("shR", -0.35 - 0.6 * (1 - k), -0.85 + 0.4 * k, 0); self.r("elR", -0.9 * (1 - k))
        self.r("hiL", -0.3 * (1 - k)); self.r("hiR", -0.6 * (1 - k)); self.r("knL", 0.6 * (1 - k)); self.r("knR", 1.0 * (1 - k))
        self.r("head", -0.2 + 0.25 * k, 0, 0.2 * math.sin(t * 2))

    def point(self, t, side="R"):
        self.stand(t)
        if side == "R": self.r("shR", -1.45, -0.55, 0); self.r("elR", -0.05)
        else: self.r("shL", -1.45, 0.55, 0); self.r("elL", -0.05)
        self.r("head", 0.05, 0, 0.35 if side == "R" else -0.35)

    def wave(self, t):
        self.stand(t)
        self.r("shR", -0.25, -2.65 + 0.3 * math.sin(t * 9.0), 0); self.r("elR", -0.25, 0, 0)
        self.r("head", 0.0, 0, 0.1)

    def cough(self, t, u=1.0):
        """sitting, hand to mouth, shoulders jerking"""
        self.sit(t)
        j = abs(math.sin(t * 11.0)) * u
        self.r("shR", -1.9, -0.25, -0.4); self.r("elR", -2.2); self.r("spine", 0.25 + 0.15 * j); self.r("head", 0.25 + 0.15 * j, 0, 0)
