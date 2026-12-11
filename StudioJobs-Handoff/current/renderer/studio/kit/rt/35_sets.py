# ================================================================== sets: reusable environments (metres, z up, camera mostly at -y looking +y)
# Every set: floor at z 0, a free play area around the origin, named SPOTS (x, y) the planner can use.
def floor_z(x, y): return 0.0
def ground_z(x, y, t=0.0): return 0.0
def terrain_h(x, y): return 0.0
def lawn_mat(name="Lawn"):
    """mown grass: greens broken by large and small noise, fine bump"""
    t = NT(name); co = t.tc().outputs["Object"]
    n1 = t.noise(co, 0.25, 3, 0.5); n2 = t.noise(co, 3.0, 4, 0.6)
    col = t.mixc(n1.outputs["Fac"], srgb(70, 124, 44), srgb(118, 160, 62))
    col = t.mixc(t.math("MULTIPLY", n2.outputs["Fac"], 0.3), col, srgb(146, 170, 80))
    b = t.bump(n2.outputs["Fac"], 0.15, 0.02)
    t.bsdf(col, 0.9, b, spec=0.2); return t.m
def ph_bbox(root):
    """world bounding box (min, max) of everything under a Poly Haven root"""
    bpy.context.view_layer.update(); lo = Vector((1e9, 1e9, 1e9)); hi = -lo
    for o in [root] + list(root.children_recursive):
        if o.type != "MESH": continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c); lo = Vector(map(min, lo, w)); hi = Vector(map(max, hi, w))
    return lo, hi
def ph_place(name, x, y, yaw=0.0, scale=1.0, z=0.0, fit_h=None):
    """a Poly Haven model standing on z (or scaled to height fit_h), centred on (x, y)"""
    r = ph(name, (0, 0, 0), yaw, scale); lo, hi = ph_bbox(r)
    if fit_h: k = fit_h / max(hi.z - lo.z, 1e-3); r.scale = (scale * k,) * 3; lo, hi = ph_bbox(r)
    c = (lo + hi) / 2; r.location = (x - c.x, y - c.y, z - lo.z); return r
SPOTS = {}; SET_INFO = {}
def build_backyard():
    plane("Lawn", -40, 40, -40, 40, 0.0, lawn_mat())
    m_fence = pbr("FenceWood", "rough_pine_door", "1k", tint=(214, 178, 140)); m_post = pbr("FencePost", "rough_pine_door", "1k", tint=(170, 132, 96))
    x = -9.0
    while x < 9.0:                                                     # back fence: vertical boards with gaps, rails behind
        o = box(f"Board{x:.2f}", x, x + 0.14, 6.0, 6.025, 0.0, 1.85 + 0.03 * math.sin(x * 7.1), m_fence); uv_box(o, 1.0, rot=True); x += 0.155
    for y_r in (0.35, 1.45): o = box(f"Rail{y_r}", -9, 9, 6.03, 6.08, y_r, y_r + 0.09, m_post); uv_box(o)
    for xp in range(-9, 10, 2): o = box(f"Post{xp}", xp - 0.05, xp + 0.05, 6.03, 6.13, 0.0, 1.95, m_post); uv_box(o)
    m_clad = pbr("Cladding", "exterior_wall_cladding", "1k", tint=(232, 226, 214)); m_trim = flat("Trim", (240, 238, 232), 0.5)
    m_glass = flat("Glass", (40, 52, 64), 0.05, spec=0.9); m_door = pbr("BackDoor", "white_oak_veneer", "1k", tint=(150, 104, 70))
    wall_with_holes("House", "x", -5.6, -5.4, -4.0, 6.0, 0.0, 3.2, [(0.6, 1.6, 0.0, 2.1), (2.6, 4.2, 1.0, 2.2)], m_clad, 0.8)
    box("BackDoor", -5.45, -5.4, 0.6, 1.6, 0.0, 2.1, m_door); box("Window", -5.5, -5.45, 2.6, 4.2, 1.0, 2.2, m_glass)
    for (y0, y1, z0, z1) in ((0.55, 1.65, 2.1, 2.18), (2.55, 4.25, 2.2, 2.28), (2.55, 4.25, 0.94, 1.0)): box(f"Trim{y0}{z0}", -5.4, -5.33, y0, y1, z0, z1, m_trim)
    box("Step", -5.4, -4.95, 0.45, 1.75, 0.0, 0.16, pbr("StepConc", "concrete_pavement", "1k"))
    patio = pbr("Patio", "concrete_pavement", "1k", tint=(226, 220, 210)); o = box("Patio", -5.4, -2.6, -3.5, 5.0, -0.02, 0.012, patio); uv_box(o, 0.5)
    for i, (xs, sc, kind) in enumerate([(-7.5, 1.6, "shrub_02"), (-3.6, 1.3, "shrub_03"), (3.0, 1.5, "shrub_02"), (6.8, 1.7, "shrub_03"), (-0.4, 1.2, "shrub_03")]):
        ph_place(kind, xs, 5.45, yaw=i * 1.3, fit_h=sc)
    ph_place("potted_plant_02", -4.9, 2.2, fit_h=0.9)
    SPOTS.update(center=(0.0, 1.5), fence=(0.0, 5.3), porch=(-4.6, 1.1), left=(-2.0, 1.5), right=(2.5, 1.5), front=(0.0, -0.8))
    SET_INFO.update(bounds=(-5.3, 9.0, -9.0, 5.85), back_y=6.0, kind="outdoor")
def build_living_room():
    m_floor = pbr("Floor", "wood_floor", "1k", tint=(236, 214, 190)); o = box("Floor", -4.5, 4.5, -2.0, 5.0, -0.05, 0.0, m_floor); uv_box(o, 0.45)
    plane("OutsideGround", -40, 40, -40, 40, -0.06, flat("Ground", (110, 104, 96), 0.9))
    m_wall = pbr("Wall", "painted_plaster_wall", "1k", tint=(240, 226, 206)); m_wall2 = pbr("Wall2", "painted_plaster_wall", "1k", tint=(196, 214, 226))
    wall_with_holes("BackWall", "y", 5.0, 5.12, -4.62, 4.62, 0.0, 3.1, [(1.6, 3.4, 0.9, 2.2)], m_wall, 0.6)
    wall_with_holes("LeftWall", "x", -4.62, -4.5, -2.0, 5.12, 0.0, 3.1, [(0.8, 2.4, 0.9, 2.2)], m_wall2, 0.6)
    wall_with_holes("RightWall", "x", 4.5, 4.62, -2.0, 5.12, 0.0, 3.1, [(-0.2, 0.8, 0.0, 2.1)], m_wall2, 0.6)
    box("Ceiling", -4.62, 4.62, -2.0, 5.12, 3.1, 3.18, flat("CeilingPaint", (240, 236, 228), 0.9))
    m_glass = flat("Glass", (150, 180, 205), 0.05, spec=0.9)
    box("WinBack", 1.6, 3.4, 5.07, 5.09, 0.9, 2.2, m_glass); box("WinLeft", -4.57, -4.55, 0.8, 2.4, 0.9, 2.2, m_glass)
    m_base = flat("Skirting", (244, 242, 236), 0.5); box("SkirtB", -4.5, 4.5, 4.97, 5.0, 0.0, 0.1, m_base); box("SkirtL", -4.5, -4.47, -2.0, 5.0, 0.0, 0.1, m_base)
    ph_place("sofa_02", -0.6, 4.35, yaw=0.0, fit_h=0.85)
    ph_place("modern_coffee_table_01", -0.6, 3.0, fit_h=0.42)
    ph_place("drawer_cabinet", -4.15, 2.8, yaw=-math.pi / 2, fit_h=0.75); ph_place("Television_01", -4.1, 2.8, yaw=-math.pi / 2, z=0.75, fit_h=0.62)
    ph_place("ArmChair_01", 2.7, 3.3, yaw=0.6, fit_h=0.9); ph_place("potted_plant_02", 3.9, 4.5, fit_h=1.0)
    ph_place("side_table_01", 1.2, 4.4, fit_h=0.55); ph_place("desk_lamp_arm_01", 1.2, 4.4, z=0.55, fit_h=0.45)
    fr = ph("hanging_picture_frame_02", (-0.6, 4.98, 1.75), 0.0); fr.rotation_euler = (math.pi / 2, 0, 0)
    for i, (x, y) in enumerate([(-2.0, 1.5), (1.8, 1.0), (0.0, 3.6)]):
        L = point_light(f"Room{i}", (x, y, 2.9), energy=260.0, color=(1.0, 0.86, 0.7), radius=0.6)
    SPOTS.update(center=(0.0, 1.6), sofa=(-0.6, 3.9), tv=(-3.3, 2.8), window=(2.5, 4.4), door=(3.5, 0.5), front=(0.0, -0.6))
    SET_INFO.update(bounds=(-4.3, 4.3, -1.9, 4.8), back_y=5.0, kind="indoor")
SETS = {"backyard": build_backyard, "living_room": build_living_room}
def build_set(name):
    SETS.get(name, build_backyard)(); print("set", name, SPOTS)
