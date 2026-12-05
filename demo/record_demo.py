"""Records the CrossCheck demo video from the real web app.

    python demo/record_demo.py record live esc pr bench   # capture scenes (real API calls)
    python demo/record_demo.py build                      # captions + title cards -> demo/crosscheck_demo.mp4

Chrome runs headless and is driven over the DevTools protocol; a visible cursor is
injected so viewers can follow the clicks. Waiting for models is sped up, and the
video says so on screen.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo"
FRAMES = OUT / "frames"
W, H = 1920, 1080
PORT, DEBUG_PORT = 8766, 9333
CHROME = next((p for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
               if os.path.exists(p)), None)


# ======================================================================= CDP
class CDP:
    def __init__(self, ws_url: str):
        import websocket
        self.ws = websocket.create_connection(ws_url, max_size=None, suppress_origin=True)
        self.lock = threading.Lock()
        self.n = 0

    def call(self, method: str, **params):
        with self.lock:
            self.n += 1
            mid = self.n
            self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
            while True:
                msg = json.loads(self.ws.recv())
                if msg.get("id") == mid:
                    if "error" in msg:
                        raise RuntimeError(f"{method}: {msg['error']}")
                    return msg.get("result", {})

    def js(self, expr: str):
        r = self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(json.dumps(r["exceptionDetails"])[:500])
        return r.get("result", {}).get("value")


CURSOR_JS = r"""
window.__demo = window.__demo || {
  cur: null,
  init() {
    if (this.cur) return;
    const c = document.createElement('div');
    c.style.cssText = 'position:fixed;left:1500px;top:700px;width:22px;height:22px;border-radius:50%;' +
      'background:rgba(255,255,255,.92);box-shadow:0 0 0 3px rgba(51,140,237,.75),0 6px 16px #000a;' +
      'z-index:99999;pointer-events:none;transform:translate(-50%,-50%);' +
      'transition:left .75s cubic-bezier(.3,.8,.3,1),top .75s cubic-bezier(.3,.8,.3,1)';
    document.body.appendChild(c); this.cur = c;
  },
  el(sel) { return typeof sel === 'string' ? document.querySelector(sel) : sel; },
  async move(sel, scroll = true) {
    this.init(); const el = this.el(sel);
    if (!el) throw new Error('not found: ' + sel);
    if (scroll) { el.scrollIntoView({block: 'center', behavior: 'smooth'}); await new Promise(r => setTimeout(r, 650)); }
    const r = el.getBoundingClientRect();
    this.cur.style.left = (r.left + Math.min(r.width / 2, 140)) + 'px';
    this.cur.style.top = (r.top + r.height / 2) + 'px';
    await new Promise(r => setTimeout(r, 850));
    return [r.left + r.width / 2, r.top + r.height / 2];
  },
  async click(sel, scroll = true) {
    await this.move(sel, scroll);
    const el = this.el(sel), r = el.getBoundingClientRect();
    const rp = document.createElement('div');
    rp.style.cssText = `position:fixed;left:${this.cur.style.left};top:${this.cur.style.top};width:16px;height:16px;` +
      'border-radius:50%;border:3px solid #338ced;z-index:99998;pointer-events:none;transform:translate(-50%,-50%);' +
      'transition:all .5s ease-out;opacity:1';
    document.body.appendChild(rp);
    requestAnimationFrame(() => { rp.style.width = '64px'; rp.style.height = '64px'; rp.style.opacity = '0'; });
    setTimeout(() => rp.remove(), 600);
    el.click();
    await new Promise(r => setTimeout(r, 400));
    return true;
  },
  async hover(sel) {
    const [x, y] = await this.move(sel, false);
    this.el(sel).dispatchEvent(new MouseEvent('mousemove', {clientX: x, clientY: y, bubbles: true}));
    return true;
  },
  async scrollTo(sel, block = 'start') {
    this.el(sel).scrollIntoView({block, behavior: 'smooth'});
    await new Promise(r => setTimeout(r, 900)); return true;
  }
};
true;
"""


# ======================================================================= recorder
class Recorder:
    def __init__(self, cdp: CDP, scene: str):
        self.cdp, self.scene = cdp, scene
        self.dir = FRAMES / scene
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.frames: list[dict] = []
        self.caption, self.speed = "", 1.0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        import base64
        while not self._stop.is_set():
            t = time.time()
            try:
                data = self.cdp.call("Page.captureScreenshot", format="jpeg", quality=88)["data"]
            except Exception:
                continue
            path = self.dir / f"{len(self.frames):05d}.jpg"
            path.write_bytes(base64.b64decode(data))
            self.frames.append({"file": path.name, "t": t, "speed": self.speed, "caption": self.caption})
            # ~6 fps; slower while sped up (fewer frames needed)
            time.sleep(max(0.0, (0.16 if self.speed == 1 else 0.35) - (time.time() - t)))

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *a):
        self.hold(0.3)
        self._stop.set()
        self._t.join()
        (self.dir / "manifest.json").write_text(json.dumps(self.frames), encoding="utf-8")
        print(f"  scene {self.scene}: {len(self.frames)} frames")

    def say(self, caption: str, hold: float = 0.0):
        self.caption = caption
        self.hold(hold)

    def hold(self, seconds: float):
        time.sleep(seconds)

    def fast(self, speed: float):
        self.speed = speed

    def wait_for(self, js_condition: str, timeout: float = 400):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.cdp.js(js_condition):
                return True
            time.sleep(0.5)
        raise TimeoutError(js_condition)


# ======================================================================= scenes
def act(cdp, expr):
    return cdp.js(f"(async () => {{ {expr} }})()")


def run_done(cdp):
    return ("!document.querySelector('#runBtn').disabled && "
            "document.querySelector('#vtitle').textContent !== 'Running…'")


def scene_live(cdp, rec: Recorder):
    rec.say("CrossCheck web app — one model writes code, a model from another vendor attacks it, the sandbox decides.", 3.5)
    act(cdp, "await __demo.click(\"button.task:nth-child(4)\")")  # LRU cache
    rec.say("Task: an LRU cache class. Let's verify code that another AI assistant already wrote.", 1.5)
    act(cdp, "await __demo.click('#mode button[data-mode=ext]')")
    act(cdp, """await __demo.move('#sample');
        const s = document.querySelector('#sample');
        s.value = [...s.options].find(o => o.text === 'lru_cache_buggy.py').value;
        s.dispatchEvent(new Event('change'));""")
    rec.say("It looks reasonable… but hides two bugs: get() never refreshes recency, and updates evict the wrong key.", 4)
    act(cdp, "await __demo.click('#runBtn')")
    rec.say("The Tester (Gemini, Google) writes adversarial tests from the spec only — it never sees the code.", 2)
    rec.fast(2.5)
    rec.say("Tests run in an isolated sandbox. Failures go back to the Writer (Llama 3.1 8B, Meta) to repair.")
    rec.wait_for(run_done(cdp))
    rec.fast(1)
    act(cdp, "window.scrollTo({top: 0, behavior: 'smooth'}); await new Promise(r => setTimeout(r, 600));")
    act(cdp, "await __demo.move('#verdict', false)")
    rec.say("Bugs caught by executed tests, repaired, and re-tested: VERIFIED, with a trust score.", 3.5)
    act(cdp, "await __demo.move('#tests', false)")
    rec.say("Each card is a test. The coloured squares show its history: red in the first round, green after the repair.", 4)
    act(cdp, "await __demo.scrollTo('#codebar', 'center')")
    act(cdp, "await __demo.click('#dt', false)")
    rec.say("The diff shows exactly what the repair changed versus the original code.", 4)


def scene_esc(cdp, rec: Recorder):
    act(cdp, "window.scrollTo({top: 0, behavior: 'smooth'}); await new Promise(r => setTimeout(r, 700));")
    rec.say("Harder task: a token-bucket rate limiter. This time the small model writes it from scratch.", 1)
    act(cdp, "await __demo.click('#mode button[data-mode=gen]')")
    act(cdp, "const b=[...document.querySelectorAll('button.task')].find(x=>x.textContent.includes('rate limiter')); await __demo.click(b)")
    rec.hold(1.2)
    act(cdp, "await __demo.click('#runBtn')")
    rec.say("Watch the pipeline: draft → tests → sandbox → repair loop…", 2)
    rec.fast(4)
    rec.say("If the cheap model can't get its code verified, CrossCheck escalates the failing tests to a stronger model — and pays for it only on this task.")
    rec.wait_for(run_done(cdp), timeout=600)
    rec.fast(1)
    act(cdp, "window.scrollTo({top: 0, behavior: 'smooth'}); await new Promise(r => setTimeout(r, 600));")
    act(cdp, "await __demo.move('#verdict', false)")
    rec.say("The verdict says whether escalation was needed and which model finished the job.", 3.5)
    act(cdp, "await __demo.scrollTo('#log', 'center')")
    rec.say("The activity log records every step: tests written, rounds, re-checks, escalation.", 4)


def scene_pr(cdp, rec: Recorder):
    act(cdp, "window.scrollTo({top: 0}); await __demo.click('nav button[data-tab=pr]', false)")
    rec.say("Pull request check: CrossCheck reads each changed function's docstring as the spec.", 3)
    act(cdp, "await __demo.click('#prBtn')")
    rec.fast(3)
    rec.say("Tests are written blind from the docstrings and run against the real module. Failures are re-checked before they're reported.")
    rec.wait_for("!document.querySelector('#prBtn').disabled", timeout=600)
    rec.fast(1)
    act(cdp, "window.scrollTo({top: 0, behavior: 'smooth'}); await new Promise(r => setTimeout(r, 700));")
    act(cdp, "await __demo.move('#units .unit:nth-child(1)', false)")
    rec.say("Real bugs found: float money rounding (\"0.29\" → 28 cents), missing validation…", 4)
    act(cdp, "await __demo.scrollTo('#units .unit:nth-child(3)', 'center')")
    act(cdp, "await __demo.move('#units .unit:nth-child(3)', false)")
    rec.say("…and the correct function passes. When the Tester wrote a wrong test, it withdrew it on re-check — no false alarm.", 4.5)
    act(cdp, "await __demo.scrollTo('#units .unit:nth-child(4)', 'center')")
    rec.say("Stock going negative in the Inventory class: caught.", 3)
    act(cdp, "await __demo.scrollTo('#prMd', 'center')")
    rec.say("This markdown is posted on the pull request by the included GitHub Action.", 3.5)


def scene_bench(cdp, rec: Recorder):
    act(cdp, "window.scrollTo({top: 0}); await __demo.click('nav button[data-tab=bench]', false)")
    act(cdp, "await __demo.click('#bset button[data-set=hard]', false)")
    rec.say("Benchmark on 16 hard problems, scored on hidden tests that neither agent ever saw.", 3.5)
    for i in range(4):
        try:
            act(cdp, f"await __demo.hover('#chart .hit[data-i=\"{i}\"]')")
        except Exception:
            continue
        rec.hold(2.2)
    act(cdp, "document.querySelector('#tip').style.display='none'; document.querySelectorAll('#chart .bar').forEach(b=>b.style.opacity=1)")
    act(cdp, "await __demo.move('#kpis', false)")
    rec.say("Cheap model first, big model only when CrossCheck can't verify — near big-model quality at a fraction of the calls.", 4.5)
    act(cdp, "await __demo.move('#btable', false)")
    rec.say("Per-problem results: what CrossCheck fixed, what it escalated, and what it refused to stamp VERIFIED.", 4)


SCENES = {"live": scene_live, "esc": scene_esc, "pr": scene_pr, "bench": scene_bench}


def record(names: list[str]):
    server = subprocess.Popen([sys.executable, "-m", "crosscheck", "serve", "--no-browser", "--port", str(PORT)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    profile = tempfile.mkdtemp(prefix="cc_chrome_")
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={DEBUG_PORT}",
                               "--remote-allow-origins=*", f"--user-data-dir={profile}",
                               f"--window-size={W},{H}", "--hide-scrollbars", "--force-device-scale-factor=1",
                               "--no-first-run", "--no-default-browser-check", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json").read())
                page = next(t for t in tabs if t["type"] == "page")
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/state").read()
                break
            except Exception:
                time.sleep(0.5)
        cdp = CDP(page["webSocketDebuggerUrl"])
        cdp.call("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)
        for name in names:
            cdp.call("Page.navigate", url=f"http://127.0.0.1:{PORT}/")
            time.sleep(2.5)
            cdp.js(CURSOR_JS)
            print(f"recording {name}…")
            with Recorder(cdp, name) as rec:
                if name == "esc":  # continue from the live tab
                    pass
                SCENES[name](cdp, rec)
    finally:
        chrome.kill()
        server.kill()
        shutil.rmtree(profile, ignore_errors=True)


# ======================================================================= build
def _font(size, bold=False):
    from PIL import ImageFont
    for name in (["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]):
        p = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def card(title: str, lines: list[str], kicker: str = "", footer: str = ""):
    from PIL import Image, ImageDraw, ImageFilter
    img = Image.new("RGB", (W, H), "#0a0c11")
    glow = Image.new("RGB", (W, H), "#0a0c11")
    ImageDraw.Draw(glow).ellipse((W / 2 - 700, H * 0.42 - 330, W / 2 + 700, H * 0.42 + 330), fill=(20, 38, 78))
    img = glow.filter(ImageFilter.GaussianBlur(160))
    d = ImageDraw.Draw(img)
    y = 360 if lines else 470
    # logo
    cx = W // 2
    d.ellipse((cx - 70, y - 120, cx + 10, y - 40), outline="#338ced", width=7)
    d.ellipse((cx - 10, y - 120, cx + 70, y - 40), outline="#22c55e", width=7)
    d.line((cx - 22, y - 80, cx - 4, y - 62, cx + 28, y - 98), fill="#e8eaf0", width=9, joint="curve")
    if kicker:
        f = _font(30)
        d.text((cx, y + 5), kicker.upper(), font=f, fill="#6b7385", anchor="mm")
        y += 40
    f = _font(84, True)
    d.text((cx, y + 50), title, font=f, fill="#e8eaf0", anchor="mm")
    y += 140
    f = _font(40)
    for ln in lines:
        for part in _wrap(d, ln, f, 1400):
            d.text((cx, y), part, font=f, fill="#9aa3b5", anchor="mm")
            y += 58
        y += 14
    if footer:
        d.text((cx, H - 90), footer, font=_font(30), fill="#6b7385", anchor="mm")
    return img


def overlay(img, caption: str, speed: float):
    from PIL import Image, ImageDraw
    img = img.convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if caption:
        f = _font(38, True)
        lines = _wrap(d, caption, f, 1600)
        bh = 40 + 54 * len(lines)
        d.rounded_rectangle((110, H - bh - 46, W - 110, H - 46), radius=18, fill=(8, 10, 16, 228),
                            outline=(51, 140, 237, 160), width=2)
        for i, ln in enumerate(lines):
            d.text((W / 2, H - bh - 46 + 20 + 54 * i + 27), ln, font=f, fill="#f2f4f8", anchor="mm")
    if speed > 1:
        f = _font(28, True)
        d.rounded_rectangle((W - 260, 120, W - 40, 172), radius=12, fill=(245, 165, 36, 235))
        for k in (0, 16):  # fast-forward glyph
            d.polygon([(W - 238 + k, 132), (W - 238 + k, 160), (W - 220 + k, 146)], fill="#111")
        d.text((W - 125, 146), f"{speed:g}× speed", font=f, fill="#111", anchor="mm")
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def build(order: list[str]):
    from PIL import Image
    import imageio_ffmpeg
    summary = _bench_summary()
    work = OUT / "_build"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    entries: list[tuple[Path, float]] = []
    n = 0

    def add(img, dur):
        nonlocal n
        p = work / f"{n:06d}.jpg"
        img.save(p, quality=90)
        entries.append((p, dur))
        n += 1

    def add_card(img, dur, fade=0.45):
        black = Image.new("RGB", (W, H), "#0a0c11")
        for k in range(1, 7):  # fade in
            add(Image.blend(black, img, k / 6), fade / 6)
        add(img, dur)

    add_card(card("CrossCheck", ["Coding agents generate code.", "CrossCheck proves it works — with any model, no vendor lock-in."],
                  kicker="GDG Kolachi Buildathon 2026"), 3.5)
    add_card(card("The problem", ["Self-grading: the model that wrote the code also checks it.",
                                  "Opinion, not evidence: \"looks fine\" — nothing actually runs.",
                                  "Vendor lock-in: cheap or local models get no safety net."]), 6)
    add_card(card("The idea", ["A Writer model generates the code.",
                               "A Tester from a DIFFERENT vendor attacks it — blind to the code.",
                               "A sandbox runs the tests. Failures go back for repair.",
                               "Only executed, passing code is stamped VERIFIED."]), 6.5)
    titles = {"live": "1 · Verify AI-written code", "esc": "2 · Repair loop & escalation",
              "pr": "3 · Pull request check", "bench": "4 · Benchmark"}
    for scene in order:
        man = FRAMES / scene / "manifest.json"
        if not man.exists():
            print(f"  (skipping {scene}: not recorded)")
            continue
        add_card(card(titles[scene], []), 1.6)
        frames = json.loads(man.read_text(encoding="utf-8"))
        for i, fr in enumerate(frames):
            nxt = frames[i + 1]["t"] if i + 1 < len(frames) else fr["t"] + 0.4
            dur = max(0.03, (nxt - fr["t"]) / fr["speed"])
            add(overlay(Image.open(FRAMES / scene / fr["file"]), fr["caption"], fr["speed"]), dur)
    close = ["github.com/furqan-debug/CrossCheck"]
    if summary:
        close = [summary] + close
    add_card(card("CrossCheck", close + ["crosscheck serve  ·  crosscheck diff  ·  GitHub Action"],
                  kicker="Make cheap models trustworthy"), 5)

    lst = work / "list.txt"
    with open(lst, "w", encoding="utf-8") as f:
        for p, dur in entries:
            f.write(f"file '{p.as_posix()}'\nduration {dur:.4f}\n")
        f.write(f"file '{entries[-1][0].as_posix()}'\n")
    out = OUT / "crosscheck_demo.mp4"
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
           "-i", str(lst), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    total = sum(d for _, d in entries)
    print(f"video: {out}  ({total:.0f}s, {len(entries)} frames)")
    shutil.rmtree(work, ignore_errors=True)


def _bench_summary() -> str:
    p = ROOT / "benchmark" / "results_hard" / "results.json"
    if not p.exists():
        return ""
    s = json.loads(p.read_text(encoding="utf-8")).get("summary") or {}
    if not s:
        return ""
    parts = [f"Hard set: {s['pass_rate_alone']:.0f}% → {s['pass_rate_crosscheck']:.0f}% with CrossCheck"]
    if s.get("pass_rate_escalated") is not None:
        parts.append(f"{s['pass_rate_escalated']:.0f}% with escalation (big model on {s['escalation_rate']:.0f}% of tasks)")
    return ", ".join(parts)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
    elif sys.argv[1] == "record":
        record(sys.argv[2:] or list(SCENES))
    elif sys.argv[1] == "build":
        build(sys.argv[2:] or list(SCENES))
