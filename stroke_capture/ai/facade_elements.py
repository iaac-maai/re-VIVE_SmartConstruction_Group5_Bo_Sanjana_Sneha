#!/usr/bin/env python3
"""
facade_elements.py - step 3 of the AI plan: from a PHOTO OF A FACADE to strokes per element.

Sanjana's model (branch cmp-facade-segmentation, model_a_cmp/train_cmp.py: DeepLabV3 fine-tuned
on the CMP Facade Database) labels every pixel of a facade photo: window, door, cornice, sill,
molding, deco, balcony, pillar, ...  This script turns that into work for the drawing pipeline:

  1. label map     from Sanjana's model (--model runs/cmp_v1) or from a label PNG (--mask)
  2. elements      each connected region of a chosen class = one element (a window, a cornice ...)
  3. line drawing  the photo of that element -> its edges (Canny) = the lines a restorer would draw
  4. strokes       edges traced into strokes (pipeline/photo_to_strokes.py), scaled to fit the
                   board, ordered by the learned order model if given (ai/order_model.py)
  -> elements.json (one stroke file per element, ready for predict.py / export_robot.py)
     elements.png  (the photo with the elements boxed, and the strokes found in each)

    python ai/facade_elements.py facade.jpg --mask facade_labels.png --classes cornice window
    python ai/facade_elements.py facade.jpg --model ../model_a_cmp/runs/cmp_v1 --classes cornice
    python ai/facade_elements.py --demo          # synthetic facade + label map, tests the plumbing

CMP label ids (PNG pixel value): 1 background, 2 facade, 3 window, 4 door, 5 cornice, 6 sill,
7 balcony, 8 blind, 9 deco, 10 molding, 11 pillar, 12 shop.
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy import ndimage
from skimage import feature, morphology

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import common as c               # noqa: E402
import photo_to_strokes as P     # noqa: E402

CMP = {1: "background", 2: "facade", 3: "window", 4: "door", 5: "cornice", 6: "sill", 7: "balcony",
       8: "blind", 9: "deco", 10: "molding", 11: "pillar", 12: "shop"}
BOARD_MM = 170.0


def labels_from_model(photo_rgb, run_dir, size=512):
    """Sanjana's DeepLabV3 -> label map with CMP ids. Needs torch + torchvision + best.pt."""
    import torch
    import torch.nn as nn
    from torchvision.models.segmentation import deeplabv3_resnet50
    res = json.load(open(os.path.join(run_dir, "results.json")))
    names = list(res["per_class_iou"].keys())                       # class index -> name
    model = deeplabv3_resnet50(weights=None, weights_backbone=None, aux_loss=False)
    model.classifier[4] = nn.Conv2d(256, len(names), 1)
    model.load_state_dict(torch.load(os.path.join(run_dir, "best.pt"), map_location="cpu"), strict=False)
    model.eval()
    from PIL import Image
    im = Image.fromarray(photo_rgb).resize((size, size))
    x = torch.tensor(np.asarray(im, np.float32) / 255.0).permute(2, 0, 1)
    x = (x - torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)) / torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
    with torch.no_grad():
        idx = model(x[None])["out"][0].argmax(0).numpy()
    by_name = {v: k for k, v in CMP.items()}
    ids = np.array([by_name.get(n, 0) for n in names])[idx]
    return np.asarray(Image.fromarray(ids.astype(np.uint8)).resize(photo_rgb.shape[1::-1], Image.NEAREST))


def element_regions(lab, cls_id, min_frac=0.0005, pad=0.08):
    m = lab == cls_id
    m = morphology.remove_small_objects(m, max_size=int(min_frac * lab.size))
    comp, n = ndimage.label(m)
    out = []
    for sl in ndimage.find_objects(comp):
        r0, r1, c0, c1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        pr, pc = int((r1 - r0) * pad) + 2, int((c1 - c0) * pad) + 2
        out.append((max(0, r0 - pr), min(lab.shape[0], r1 + pr), max(0, c0 - pc), min(lab.shape[1], c1 + pc)))
    return out


def element_strokes(gray, box, order_model=None, sigma=2.0, min_len_mm=6.0):
    """Photo crop -> edges -> strokes in mm, the element scaled to fit BOARD_MM on the board."""
    r0, r1, c0, c1 = box
    crop = gray[r0:r1, c0:c1]
    edges = feature.canny(crop, sigma=sigma)
    edges = ndimage.binary_dilation(edges, structure=morphology.disk(1))
    lines = np.where(edges, 0.0, 1.0)                                # dark lines on white, like a drawing
    s = BOARD_MM / max(crop.shape)                                   # mm per px
    extent = [0.0, crop.shape[1] * s, 0.0, crop.shape[0] * s]
    strokes, _, _ = P.photo_to_strokes(lines, extent, min_len_mm=min_len_mm)
    if order_model is not None and strokes:
        import order_model as OM
        strokes = OM.apply(strokes, order_model)
    return strokes, extent


def demo_facade(path_img, path_lab):
    """A synthetic facade + its CMP label map (tests the plumbing; not a real photo)."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = 900, 700
    img = Image.new("RGB", (W, H), (205, 190, 165)); lab = Image.new("L", (W, H), 2)
    d, dl = ImageDraw.Draw(img), ImageDraw.Draw(lab)
    d.rectangle([0, 60, W, 120], fill=(185, 170, 145)); dl.rectangle([0, 60, W, 120], fill=5)          # cornice band
    for x in range(20, W - 20, 34):                                                                     # dentils
        d.rectangle([x, 95, x + 18, 118], fill=(160, 145, 120), outline=(110, 95, 75), width=2)
    for k in range(4):
        d.line([0, 64 + 8 * k, W, 64 + 8 * k], fill=(120, 105, 85), width=3)                           # mouldings
    for x0 in (90, 390, 690):
        d.rectangle([x0, 200, x0 + 130, 420], fill=(60, 70, 80), outline=(240, 235, 225), width=10)    # windows
        d.line([x0 + 65, 200, x0 + 65, 420], fill=(240, 235, 225), width=8); d.line([x0, 310, x0 + 130, 310], fill=(240, 235, 225), width=8)
        dl.rectangle([x0, 200, x0 + 130, 420], fill=3)
        d.rectangle([x0 - 15, 425, x0 + 145, 445], fill=(225, 215, 195), outline=(120, 105, 85), width=3)
        dl.rectangle([x0 - 15, 425, x0 + 145, 445], fill=6)                                            # sills
    d.rectangle([390, 520, 520, 700], fill=(90, 60, 40)); d.pieslice([390, 455, 520, 585], 180, 360, fill=(90, 60, 40))
    dl.rectangle([390, 520, 520, 700], fill=4); dl.pieslice([390, 455, 520, 585], 180, 360, fill=4)    # arched door
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    img.save(path_img); lab.save(path_lab)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photo", nargs="?")
    ap.add_argument("--mask", default=None, help="label PNG with CMP ids (pixel value = class)")
    ap.add_argument("--model", default=None, help="Sanjana's run folder (best.pt + results.json)")
    ap.add_argument("--classes", nargs="+", default=["cornice", "window", "door", "sill"])
    ap.add_argument("--order-model", default=os.path.join(HERE, "models", "order_model.json"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    from PIL import Image
    if a.demo:
        out = a.out or os.path.join(HERE, "results", "facade_demo"); os.makedirs(out, exist_ok=True)
        a.photo, a.mask = os.path.join(out, "facade.png"), os.path.join(out, "facade_labels.png")
        demo_facade(a.photo, a.mask)
    if not a.demo:
        out = a.out or os.path.splitext(a.photo)[0] + "_elements"
    os.makedirs(out, exist_ok=True)
    rgb = np.asarray(Image.open(a.photo).convert("RGB"))
    gray = rgb.mean(2) / 255.0
    if a.mask:
        lab = np.asarray(Image.open(a.mask))
    elif a.model:
        lab = labels_from_model(rgb, a.model)
    else:
        raise SystemExit("give --mask, --model or --demo")
    om = None
    if a.order_model and os.path.exists(a.order_model):
        sys.path.insert(0, HERE); import order_model as OM; om = OM.OrderModel.load(a.order_model)
    by_name = {v: k for k, v in CMP.items()}
    elements = []
    for cname in a.classes:
        for j, box in enumerate(element_regions(lab, by_name[cname])):
            strokes, extent = element_strokes(gray, box, om)
            if not strokes:
                continue
            name = f"{cname}_{j + 1}"
            c.save_strokes(os.path.join(out, f"{name}_strokes.json"), strokes,
                           {"source_image": a.photo, "element": cname, "box_px": list(map(int, box)), "extent": extent,
                            "note": "edges of the photo crop; order/direction from the order model" if om else "order/direction: rule"})
            elements.append({"name": name, "class": cname, "box_px": list(map(int, box)), "n_strokes": len(strokes),
                             "strokes_file": f"{name}_strokes.json"})
            print(f"  {name:12s} box {box}  -> {len(strokes)} strokes")
    json.dump({"photo": a.photo, "elements": elements, "ordered_by": "order model" if om else "rule"},
              open(os.path.join(out, "elements.json"), "w"), indent=1)
    overview(os.path.join(out, "elements.png"), rgb, lab, elements, out)
    print(f"{len(elements)} elements -> {out}/elements.json  (next: predict.py <element>_strokes.json, export_robot.py)")


def overview(path, rgb, lab, elements, out):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    n = min(len(elements), 4)
    fig, ax = plt.subplots(1, 1 + n, figsize=(4.2 * (1 + n), 4.2))
    ax = np.atleast_1d(ax)
    ax[0].imshow(rgb); ax[0].set_title("facade photo + elements"); ax[0].axis("off")
    for e in elements:
        r0, r1, c0, c1 = e["box_px"]
        ax[0].add_patch(Rectangle((c0, r0), c1 - c0, r1 - r0, fill=False, lw=1.5, color="#d0344f"))
        ax[0].text(c0, r0 - 4, e["name"], color="#d0344f", fontsize=7)
    for k, e in enumerate(elements[:n]):
        S, meta = c.load_strokes(os.path.join(out, e["strokes_file"]))
        for i, s in enumerate(S):
            p = s["pts"]; ax[k + 1].plot(p[:, 0], p[:, 1], lw=1.4, color=plt.get_cmap("viridis")(i / max(1, len(S) - 1)))
            ax[k + 1].plot(*p[0, :2], "o", ms=2.5, color="k")
        ax[k + 1].set_aspect("equal"); ax[k + 1].set_title(f"{e['name']}: {len(S)} strokes\n(colour = drawing order, dot = start)", fontsize=9)
    fig.tight_layout(); fig.savefig(path, dpi=90); plt.close(fig)


if __name__ == "__main__":
    main()
