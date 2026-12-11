# Bull Charge v2 fix - patch render job for the Studio worker's pod.
# The pod's render.py runs:  python <job>/scene.py -- <out dir> <frames, comma list> <res pct> <samples>
# This shim runs the real scene (packaged unchanged from Philip's Mac: ch2/episodes/bull/scene.py, md5 fcdd1e6bfd09fd0afd083036a713e256)
# with the same arguments. The scene itself sets v1's renderer and settings (EEVEE, Khronos PBR Neutral, motion blur 0.5 x 2 steps, JPEG q95).
import os, runpy
H = os.path.dirname(os.path.abspath(__file__))
runpy.run_path(os.path.join(H, "ch2", "episodes", "bull", "scene.py"), run_name="__main__")
