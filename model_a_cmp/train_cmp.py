"""Fine-tune a pretrained DeepLabV3 on the CMP Facade Database (base set).

Usage (on a machine with internet + ideally a GPU):
    pip install torch torchvision pillow numpy
    wget http://cmp.felk.cvut.cz/~tylecr1/facade/CMP_facade_DB_base.zip
    unzip CMP_facade_DB_base.zip -d data
    python train_cmp.py --data data --out runs/cmp_v1

Expects, anywhere under --data: *.jpg images with same-named *.png label maps,
and optionally label_names.txt ("[id] [name]" per line).
Untested here (the authoring sandbox had no torch, GPU or CMP files): run a
1-epoch smoke test first (--epochs 1).
"""
import argparse, json, os, random, glob
import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F
from PIL import Image
from torch.utils.data import Dataset, DataLoader
from torchvision.models.segmentation import deeplabv3_resnet50, DeepLabV3_ResNet50_Weights


def find_pairs(root):
    jpgs = {os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(os.path.join(root, "**", "*.jpg"), recursive=True)}
    pairs = []
    for p in glob.glob(os.path.join(root, "**", "*.png"), recursive=True):
        k = os.path.splitext(os.path.basename(p))[0]
        if k in jpgs:
            pairs.append((jpgs[k], p))
    return sorted(pairs)


def read_names(root, ids):
    names = {}
    for p in glob.glob(os.path.join(root, "**", "label_names.txt"), recursive=True):
        for line in open(p, encoding="utf-8", errors="ignore"):
            parts = line.split()  # "<id> <name> <extra number>": the id is the PNG pixel value
            if len(parts) >= 2 and parts[0].isdigit():
                names[int(parts[0])] = parts[1]
        break
    return [names.get(i, "class_%d" % i) for i in ids]


class CMP(Dataset):
    def __init__(self, pairs, id2idx, size, train):
        self.pairs, self.id2idx, self.size, self.train = pairs, id2idx, size, train
        self.mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
        self.std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
        self.lut = np.full(256, 255, np.uint8)
        for k, v in id2idx.items():
            self.lut[k] = v

    def __len__(self): return len(self.pairs)

    def __getitem__(self, i):
        ip, lp = self.pairs[i]
        img = Image.open(ip).convert("RGB")
        lab = Image.fromarray(self.lut[np.array(Image.open(lp))])
        s = self.size
        if self.train:
            sc = random.uniform(0.7, 1.3)
            w, h = img.size
            nw, nh = int(s * sc), int(s * sc)
            img, lab = img.resize((nw, nh), Image.BILINEAR), lab.resize((nw, nh), Image.NEAREST)
            if nw < s or nh < s:  # pad
                pi = Image.new("RGB", (max(nw, s), max(nh, s))); pi.paste(img); img = pi
                pl = Image.new("L", (max(nw, s), max(nh, s)), 255); pl.paste(lab); lab = pl
            x, y = random.randint(0, img.size[0] - s), random.randint(0, img.size[1] - s)
            img, lab = img.crop((x, y, x + s, y + s)), lab.crop((x, y, x + s, y + s))
            if random.random() < 0.5:  # horizontal flip: facades are mostly symmetric
                img, lab = img.transpose(Image.FLIP_LEFT_RIGHT), lab.transpose(Image.FLIP_LEFT_RIGHT)
        else:
            img, lab = img.resize((s, s), Image.BILINEAR), lab.resize((s, s), Image.NEAREST)
        x = torch.from_numpy(np.array(img)).permute(2, 0, 1).float() / 255
        if self.train:
            x = (x * random.uniform(0.8, 1.2) + random.uniform(-0.08, 0.08)).clamp(0, 1)
        return (x - self.mean) / self.std, torch.from_numpy(np.array(lab)).long()


def confusion(pred, gt, k):
    m = gt != 255
    return torch.bincount(gt[m] * k + pred[m], minlength=k * k).view(k, k)


@torch.no_grad()
def evaluate(model, dl, k, dev):
    model.eval(); cm = torch.zeros(k, k, dtype=torch.long)
    for x, y in dl:
        p = model(x.to(dev))["out"].argmax(1).cpu()
        cm += confusion(p, y, k)
    iou = cm.diag().float() / (cm.sum(0) + cm.sum(1) - cm.diag()).clamp(min=1).float()
    present = (cm.sum(1) > 0)
    return iou, float(iou[present].mean()), float(cm.diag().sum() / cm.sum().clamp(min=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", default="runs/cmp_v1")
    ap.add_argument("--epochs", type=int, default=40); ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--bs", type=int, default=8); ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    os.makedirs(a.out, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")

    pairs = find_pairs(a.data)
    assert pairs, "no jpg/png pairs found under %s" % a.data
    ids = sorted({int(v) for _, lp in pairs[:60] for v in np.unique(np.array(Image.open(lp)))})
    id2idx = {v: i for i, v in enumerate(ids)}; k = len(ids)
    names = read_names(a.data, ids)
    print("device", dev, "| pairs", len(pairs), "| classes", list(zip(ids, names)))

    rng = random.Random(a.seed); rng.shuffle(pairs)  # TODO: split by building/source if known
    n = len(pairs); nv, nt = max(1, n // 10), max(1, n // 10)
    test, val, train = pairs[:nt], pairs[nt:nt + nv], pairs[nt + nv:]
    json.dump({"train": train, "val": val, "test": test}, open(os.path.join(a.out, "split.json"), "w"))
    dl = lambda p, tr: DataLoader(CMP(p, id2idx, a.size, tr), batch_size=a.bs, shuffle=tr, num_workers=2, drop_last=tr)
    dtr, dva, dte = dl(train, True), dl(val, False), dl(test, False)

    model = deeplabv3_resnet50(weights=DeepLabV3_ResNet50_Weights.DEFAULT)
    model.classifier[4] = nn.Conv2d(256, k, 1); model.aux_classifier = None
    model.to(dev)
    opt = torch.optim.AdamW([{"params": model.backbone.parameters(), "lr": 1e-4},
                             {"params": model.classifier.parameters(), "lr": 1e-3}], weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
    best, log = -1, []
    for ep in range(a.epochs):
        model.train(); tot = 0
        for x, y in dtr:
            x, y = x.to(dev), y.to(dev)
            loss = F.cross_entropy(model(x)["out"], y, ignore_index=255)
            opt.zero_grad(); loss.backward(); opt.step(); tot += loss.item()
        sched.step()
        iou, miou, pacc = evaluate(model, dva, k, dev)
        log.append({"epoch": ep + 1, "loss": tot / max(1, len(dtr)), "val_miou": miou, "val_pixacc": pacc})
        print(log[-1])
        if miou > best:
            best = miou; torch.save(model.state_dict(), os.path.join(a.out, "best.pt"))
    model.load_state_dict(torch.load(os.path.join(a.out, "best.pt"), map_location=dev))
    iou, miou, pacc = evaluate(model, dte, k, dev)
    res = {"test_miou": miou, "test_pixacc": pacc, "per_class_iou": dict(zip(names, [float(v) for v in iou])),
           "n_train": len(train), "n_val": len(val), "n_test": len(test), "log": log}
    json.dump(res, open(os.path.join(a.out, "results.json"), "w"), indent=2)
    print("TEST mIoU %.3f | pixel acc %.3f" % (miou, pacc))
    for nme, v in zip(names, iou): print("  %-12s IoU %.3f" % (nme, v))


if __name__ == "__main__":
    main()
