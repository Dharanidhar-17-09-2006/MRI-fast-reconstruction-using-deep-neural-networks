# ===== Cell 1: get the fastMRI data (run at the start of every Kaggle / Colab session) =====
# Needs a notebook secret named FASTMRI_LINKS that holds the 3 curl lines from links.txt.
# Kaggle: Add-ons -> Secrets.   Colab: key icon on the left.   Kaggle also needs Internet ON.
# Downloads straight from Amazon S3 into the session's local disk (fast in the cloud),
# unpacking while it downloads. The links are never printed.
import os, re, shutil, subprocess, time

LIMIT_GB = {                               # how much of each archive to fetch (None = whole file)
    "knee_singlecoil_val": None,           # 16 GB: val + test split, as in the paper
    "knee_singlecoil_train": 22,           # of 78 GB: training subset
    "brain_multicoil_val_batch_0": 20,     # of 100 GB: knee -> brain test
}

try:                                       # Kaggle
    from kaggle_secrets import UserSecretsClient
    secret, ROOT = UserSecretsClient().get_secret("FASTMRI_LINKS"), "/kaggle/temp/fastmri"
except ImportError:                        # Colab
    from google.colab import userdata
    secret, ROOT = userdata.get("FASTMRI_LINKS"), "/content/fastmri"

links = {}
for name in LIMIT_GB:
    m = re.search(r'https://\S*/' + name + r'\.tar\.xz[^"\s]*', secret)
    if not m:
        raise ValueError(f"No link for {name} in the FASTMRI_LINKS secret")
    links[name] = m.group(0)

os.makedirs(ROOT, exist_ok=True)
free = shutil.disk_usage(ROOT).free / 1e9
partial = sum(v for v in LIMIT_GB.values() if v)
print(f"Free disk: {free:.0f} GB, planned download: ~{16.5 + partial:.0f} GB")
if 16.5 + partial > free - 5:              # not enough room: shrink the partial sets to fit
    k = max(0.1, (free - 5 - 16.5) / partial)
    LIMIT_GB = {n: (v * k if v else v) for n, v in LIMIT_GB.items()}
    print("Not enough disk, shrinking to:", {n: (round(v, 1) if v else "all") for n, v in LIMIT_GB.items()})

t0, procs = time.time(), {}
for name, url in links.items():
    out = f"{ROOT}/{name}"
    if os.path.exists(f"{out}/.done"):
        print(f"{name}: already here"); continue
    os.makedirs(out, exist_ok=True)
    rng = f"-r 0-{int(LIMIT_GB[name] * 1e9)}" if LIMIT_GB[name] else ""
    cmd = (f'curl -sS --fail {rng} "$URL" | tar -xJvf - -C "{out}" > "{out}.files" 2> "{out}.err"; '
           f'echo ${{PIPESTATUS[0]}} ${{PIPESTATUS[1]}} > "{out}.rc"')
    procs[name] = subprocess.Popen(["bash", "-c", cmd], env={**os.environ, "URL": url})  # link passed via env

def size_gb(p):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(p) for f in fs) / 1e9

while any(p.poll() is None for p in procs.values()):
    time.sleep(30)
    print(f"{(time.time() - t0) / 60:4.1f} min  " +
          "  ".join(f"{n}: {size_gb(f'{ROOT}/{n}'):.1f} GB" for n in procs), flush=True)

DATA = {}
for name in LIMIT_GB:
    out = f"{ROOT}/{name}"
    if name in procs:
        curl_rc, tar_rc = open(f"{out}.rc").read().split()
        if curl_rc != "0" or (LIMIT_GB[name] is None and tar_rc != "0"):
            print(f"!! {name} FAILED (curl {curl_rc}, tar {tar_rc}). Last errors:\n{open(out + '.err').read()[-500:]}")
            continue
        if LIMIT_GB[name]:                 # cut-off archive: the last file is incomplete, remove it
            files = [l.strip() for l in open(f"{out}.files") if l.strip() and not l.strip().endswith("/")]
            if files and os.path.exists(f"{out}/{files[-1]}"):
                os.remove(f"{out}/{files[-1]}")
        open(f"{out}/.done", "w").close()
    h5 = [os.path.join(d, f) for d, _, fs in os.walk(out) for f in fs if f.endswith(".h5")]
    DATA[name] = os.path.dirname(h5[0]) if h5 else None
    print(f"{name}: {len(h5)} files, {size_gb(out):.1f} GB -> {DATA[name]}")

if not os.path.exists(f"{ROOT}/fastmri-plus"):  # pathology boxes (public)
    subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/microsoft/fastmri-plus", f"{ROOT}/fastmri-plus"])
print(f"Done in {(time.time() - t0) / 60:.1f} min. Data folders are in DATA[...]")
