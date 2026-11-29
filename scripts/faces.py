"""Optional step: sort photos by the people in them.  python scripts/faces.py --people "<examples folder>"

The examples folder has one subfolder per person or group, with a few photos in each:
    WhatsApp Images (people)/Mom/          a few photos of Mom
    WhatsApp Images (people)/College/      group photos of college friends
A subfolder can be one person or a group: the faces that show up in at least two of its
photos are what it is matched on (one-off strangers in the background are ignored).

Every scanned photo (dashboard/data/inventory.json, so run scan.py first) is checked for faces.
A photo goes to every subfolder whose people are in it; apply.py then copies it into
<sorted>/People/<subfolder>/. Faces that match no one but keep showing up are saved to
work/faces/unknown/Person N/: rename such a folder, move it into the examples folder, and the
next run knows them too.

Runs entirely on this computer with OpenCV's free YuNet (MIT) and SFace (Apache-2.0) models,
downloaded once into models/. Face data stays in work/ and dashboard/data/, never in git.
Your photos are only read.
"""
import argparse, hashlib, os, shutil, sys, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, IMG, ROOT, WORK, load, save

try:
    import cv2
except ImportError:
    sys.exit("The face step needs OpenCV. Run: .venv/bin/pip install opencv-python-headless "
             "(Windows: .venv\\Scripts\\pip install opencv-python-headless)")

try:
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)  # hide OpenCV's chatty warnings
except AttributeError:
    pass

MODELS = os.path.join(ROOT, "models")
ZOO = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
DETECTOR = ("face_detection_yunet_2023mar.onnx", "face_detection_yunet/",
            "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4")
RECOGNIZER = ("face_recognition_sface_2021dec.onnx", "face_recognition_sface/",
              "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")
FACES = os.path.join(WORK, "faces")
CACHE = os.path.join(FACES, "cache.npz")
UNKNOWN = os.path.join(FACES, "unknown")
SETTINGS = os.path.join(WORK, "people_folder.json")

MAX_SIDE = 1280      # photos are shrunk to this before looking for faces
MIN_FACE = 40        # px (after shrinking): smaller faces are too blurry to recognise
SCORE = 0.85         # how sure the detector must be that it is a face
CLUSTER = 0.45       # how alike unknown faces must be to be grouped as one person

ap = argparse.ArgumentParser()
ap.add_argument("--people", help="folder with one subfolder of example photos per person or group "
                                 "(remembered for next time)")
ap.add_argument("--threshold", type=float, default=0.40,
                help="how alike two faces must be to count as the same person (0-1, higher = stricter; default 0.40)")
args = ap.parse_args()

people_dir = os.path.expanduser(args.people or load(SETTINGS, {}).get("people", ""))
if not people_dir:
    sys.exit('Tell me where the example photos are: python scripts/faces.py --people "<folder>"')
if not os.path.isdir(people_dir):
    sys.exit(f"Folder not found: {people_dir}")
save(SETTINGS, {"people": people_dir})
recs = load(os.path.join(DATA, "inventory.json"))
if not recs:
    sys.exit("Scan your photos first (scripts/scan.py).")


def model(spec):
    name, sub, digest = spec
    path = os.path.join(MODELS, name)
    if os.path.exists(path) and hashlib.sha256(open(path, "rb").read()).hexdigest() == digest:
        return path
    os.makedirs(MODELS, exist_ok=True)
    print(f"Downloading the face model {name} (once)...", flush=True)
    data = urllib.request.urlopen(ZOO + sub + name, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"The download of {name} looks damaged. Check your internet connection and try again.")
    with open(path, "wb") as f:
        f.write(data)
    return path


DET_PATH, REC_PATH = model(DETECTOR), model(RECOGNIZER)
local = threading.local()


def nets():
    if not hasattr(local, "det"):  # OpenCV's face models are not thread-safe: one copy per thread
        local.det = cv2.FaceDetectorYN.create(DET_PATH, "", (320, 320), SCORE, 0.3, 5000)
        local.rec = cv2.FaceRecognizerSF.create(REC_PATH, "")
    return local.det, local.rec


def load_bgr(path):
    with Image.open(path) as im:
        im.draft("RGB", (MAX_SIDE, MAX_SIDE))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        return np.ascontiguousarray(np.asarray(im)[:, :, ::-1])


def find_faces(path):
    """All usable faces in one photo: list of (embedding (128,), box [x, y, w, h])."""
    try:
        img = load_bgr(path)
    except Exception:
        return []
    det, rec = nets()
    det.setInputSize((img.shape[1], img.shape[0]))
    _, found = det.detect(img)
    out = []
    for f in (found if found is not None else []):
        if min(f[2], f[3]) < MIN_FACE:
            continue
        e = rec.feature(rec.alignCrop(img, f)).flatten().astype(np.float32)
        out.append((e / (np.linalg.norm(e) + 1e-9), [int(v) for v in f[:4]]))
    return out


# Faces are remembered per file (by content hash for scanned photos), so re-runs only look at new photos.
cache = {}
if os.path.exists(CACHE):
    with np.load(CACHE, allow_pickle=False) as z:
        keys, counts, embs, boxes = z["keys"], z["counts"], z["embs"], z["boxes"]
    i = 0
    for k, n in zip(keys, counts):
        cache[str(k)] = [(embs[j], boxes[j].tolist()) for j in range(i, i + n)]
        i += n


def faces_for(items, label):
    """items: list of (cache key, path). Returns {key: faces}, using the cache where possible."""
    todo = [(k, p) for k, p in items if k not in cache]
    if todo:
        print(f"Looking for faces in {len(todo)} {label}...", flush=True)
    with ThreadPoolExecutor(4) as ex:
        for n, (k, faces) in enumerate(zip([k for k, _ in todo], ex.map(find_faces, [p for _, p in todo])), 1):
            cache[k] = faces
            if n % 10 == 0 or n == len(todo):
                print(f"PROGRESS {n} {len(todo)}", flush=True)
    return {k: cache[k] for k, _ in items}


def save_cache():
    keys = list(cache)
    flat = [f for k in keys for f in cache[k]]
    os.makedirs(FACES, exist_ok=True)
    tmp = CACHE + ".tmp.npz"
    np.savez_compressed(tmp, keys=np.array(keys, dtype=str), counts=np.array([len(cache[k]) for k in keys], dtype=np.int32),
                        embs=np.array([e for e, _ in flat], dtype=np.float32).reshape(-1, 128),
                        boxes=np.array([b for _, b in flat], dtype=np.int32).reshape(-1, 4))
    os.replace(tmp, CACHE)


# 1. Learn each example folder.
groups = sorted(d for d in os.listdir(people_dir) if os.path.isdir(os.path.join(people_dir, d)) and not d.startswith("."))
if not groups:
    sys.exit("The examples folder needs one subfolder per person or group, with a few photos in each.")
ref_items = {}
for g in groups:
    for dp, _, fs in os.walk(os.path.join(people_dir, g)):
        for f in sorted(fs):
            if os.path.splitext(f)[1].lower() in IMG and not f.startswith("._"):
                p = os.path.join(dp, f)
                st = os.stat(p)
                ref_items.setdefault(g, []).append((f"ref:{p}:{st.st_size}:{int(st.st_mtime)}", p))
ref_faces = faces_for([it for g in groups for it in ref_items.get(g, [])], "example photos")

ref_embs, ref_group, learned = [], [], {}
T = args.threshold
for g in groups:
    photos = [ref_faces[k] for k, _ in ref_items.get(g, [])]
    photos = [fs for fs in photos if fs]
    keep = []
    if len(photos) >= 3:  # keep faces that show up in 2+ photos of this folder: the people it is about
        for i, fs in enumerate(photos):
            others = [e for j, o in enumerate(photos) if j != i for e, _ in o]
            if not others:
                continue
            O = np.stack(others)
            keep += [e for e, _ in fs if float((O @ e).max()) >= T]
    if not keep:  # few photos, or nothing in common: use the biggest face in each photo
        keep = [max(fs, key=lambda f: f[1][2] * f[1][3])[0] for fs in photos]
    learned[g] = (len(ref_items.get(g, [])), len(photos), len(keep))
    ref_embs += keep
    ref_group += [g] * len(keep)

for g in groups:
    n_files, n_with, n_keep = learned[g]
    note = "" if n_keep else "  <- no clear faces found, add a few close-up photos"
    print(f"  {g:28} {n_files} photos, {n_keep} faces learned{note}", flush=True)
if not ref_embs:
    sys.exit("No faces found in the example photos. Use photos where faces are clear and not too small.")
R = np.stack(ref_embs)
G = np.array([groups.index(g) for g in ref_group])

# 2. Look at every scanned photo.
photo_items = [(r["sha256"], r["path"]) for r in recs if r["kind"] == "photo" and "error" not in r]
found = faces_for(photo_items, "photos")
save_cache()

matches, unknown = {}, []  # unknown: (embedding, record, box)
for r in recs:
    if r["kind"] != "photo" or "error" in r:
        continue
    names = set()
    for e, box in found.get(r["sha256"], []):
        sims = R @ e
        best = np.full(len(groups), -1.0)
        np.maximum.at(best, G, sims)
        hit = [groups[i] for i in np.nonzero(best >= T)[0]]
        names.update(hit)
        if not hit and min(box[2], box[3]) >= 60:
            unknown.append((e, r, box))
    if names:
        matches[str(r["id"])] = sorted(names)

# 3. Group faces that match no one, so the person can name them.
clusters = []  # [sum of embeddings, [(record, box)]]
for e, r, box in sorted(unknown, key=lambda u: -u[2][2] * u[2][3]):
    for c in clusters:
        if float(e @ c[0]) / (np.linalg.norm(c[0]) + 1e-9) >= CLUSTER:
            c[0] += e
            c[1].append((r, box))
            break
    else:
        clusters.append([e.copy(), [(r, box)]])
clusters = [c for c in clusters if len({r["id"] for r, _ in c[1]}) >= 3]
clusters.sort(key=lambda c: -len(c[1]))
shutil.rmtree(UNKNOWN, ignore_errors=True)
unknown_out = []
for n, c in enumerate(clusters[:15], 1):
    d = os.path.join(UNKNOWN, f"Person {n}")
    os.makedirs(d)
    seen = set()
    for r, box in c[1]:
        if r["id"] in seen or len(seen) >= 12:
            continue
        seen.add(r["id"])
        try:  # a small copy of the photo, ready to move into the examples folder
            with Image.open(r["path"]) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((MAX_SIDE, MAX_SIDE))
                im.save(os.path.join(d, f"{r['id']}.jpg"), quality=85)
        except Exception:
            pass
    unknown_out.append({"name": f"Person {n}", "photos": len({r["id"] for r, _ in c[1]}), "folder": d})

library = hashlib.sha1("".join(r["sha256"] for r in recs).encode()).hexdigest()  # apply.py checks this still matches
save(os.path.join(DATA, "faces.json"), {"library": library, "people_dir": people_dir, "groups": groups, "matches": matches,
                                        "unknown": unknown_out, "threshold": T})
counts = {g: sum(g in v for v in matches.values()) for g in groups}
n_faces = sum(len(found.get(h, [])) for h, _ in photo_items)
print(f"Done: {n_faces} faces in {len(photo_items)} photos, {len(matches)} photos matched someone you know.")
for g in groups:
    print(f"  People/{g:21} {counts[g]}")
if unknown_out:
    n = len(unknown_out)
    print(f"  {n} {'person shows' if n == 1 else 'people show'} up often but {'is' if n == 1 else 'are'} not in your examples yet: see {UNKNOWN}")
    print("  Rename a 'Person N' folder to their name and move it into your examples folder to teach me who they are.")
