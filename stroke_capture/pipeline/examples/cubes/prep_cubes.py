"""Clean the notebook photo of the three cubes before photo_to_strokes.py.

The ruled lines in this photo are about as dark as the pencil, but much thinner
(~2 px vs 6-12 px), so they are removed by thickness: an opening with a 3x3 square
deletes anything thinner than 3 px, then the surviving pencil is grown back by 1 px
inside the original ink. Also drops the left page, the table and tiny specks.
Writes cubes_clean.png (white paper, black pencil), cropped to the drawing, and
prints the crop and the ruled-line spacing (8 mm in this notebook) for the scale."""
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
from skimage import morphology

im = Image.open("cubes_photo.webp").convert("L")
g = np.asarray(im, float)
bg = np.asarray(im.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(25)), float)
r = g / np.maximum(bg, 1)
dark = r < 0.6
thick = ndimage.binary_opening(dark, np.ones((3, 3)))
# lighter pencil (lower cubes are in shadow): looser threshold, stricter thickness
soft = r < 0.75
thick |= ndimage.binary_opening(soft, np.ones((5, 5)))
ink = dark | soft
thick = ndimage.binary_opening(thick, np.ones((1, 4))) | ndimage.binary_opening(thick, np.ones((4, 1)))
ink = ndimage.binary_dilation(thick, np.ones((5, 5))) & ink
ink = ndimage.binary_opening(ink, np.ones((3, 3)))   # cut the stubs of ruled lines
ink = ndimage.binary_closing(ink, np.ones((3, 3)))
ink[:, :195] = False                     # left page
ink[:500] = False; ink[1975:] = False
yy, xx = np.mgrid[:ink.shape[0], :ink.shape[1]]
ink[yy > 1915 + (xx - 155) * 0.15] = False   # dark table corner at bottom-left
ink[:, 1400:] = False                         # right edge of the page    # above the drawing / table edge
lab, n = ndimage.label(ink)
sizes = ndimage.sum(ink, lab, range(1, n + 1))
keep = np.zeros(n + 1, bool); keep[1:] = sizes >= 150
ink = keep[lab]
rows, cols = np.where(ink)
r0, r1, c0, c1 = rows.min() - 20, rows.max() + 20, cols.min() - 20, cols.max() + 20
Image.fromarray(np.where(ink, 0, 255).astype(np.uint8)[r0:r1, c0:c1]).save("cubes_clean.png")
print("crop rows", r0, r1, "cols", c0, c1)
