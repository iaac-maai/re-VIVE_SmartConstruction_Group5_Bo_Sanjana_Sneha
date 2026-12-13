"""
gh_player.py - Python 3 Script component that plays the PRC simulation on its own.

Connect a Trigger (Timer, 20 ms) onto this component.
Output a (0..1, loops) -> PRC Core: Simulation Slider, and -> gh_drawn_so_far.py: y
Change STEP to play faster or slower.
"""
import scriptcontext as sc

STEP = 0.002
if "t" not in sc.sticky:
    sc.sticky["t"] = 0.0
sc.sticky["t"] = (sc.sticky["t"] + STEP) % 1.0
a = sc.sticky["t"]
