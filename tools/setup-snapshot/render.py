#!/usr/bin/env python3
"""Setup Snapshot renderer.

Usage:
  python3 render.py inputs.json [out.pdf]

Reads one order's inputs, computes ride frequencies and roll stiffness share,
writes the one-page A4 HTML, then renders it to PDF with headless Chrome.
Nothing is invented here: every number on the page is either computed from
the inputs file or copied from a string in it.
"""
import json, math, os, subprocess, sys, tempfile

CHROME = "/usr/bin/google-chrome"

def compute(c):
    """The two computations. Everything else on the page is written text."""
    m_f = c["test_weight_kg"] * c["front_split"] / 2.0
    m_r = c["test_weight_kg"] * (1.0 - c["front_split"]) / 2.0
    kw_f = c["spring_f_nmm"] * 1000.0 * c["mr_f"] ** 2
    kw_r = c["spring_r_nmm"] * 1000.0 * c["mr_r"] ** 2
    ride = lambda kw, m: math.sqrt(kw / m) / (2.0 * math.pi)
    roll = lambda kw, t: kw * t * t / 2.0 * math.pi / 180.0   # N.m per degree
    f_f, f_r = ride(kw_f, m_f), ride(kw_r, m_r)
    k_f, k_r = roll(kw_f, c["track_f_m"]), roll(kw_r, c["track_r_m"])
    out = {
        "f_f": round(f_f, 2), "f_r": round(f_r, 2), "ratio": round(f_f / f_r, 2),
        "k_f": round(k_f, 1), "k_r": round(k_r, 1),
        "share": round(100.0 * k_f / (k_f + k_r), 1),
        "m_f": round(m_f, 1), "m_r": round(m_r, 1),
    }
    if c.get("rear_spring_test_nmm"):
        kw_r2 = c["rear_spring_test_nmm"] * 1000.0 * c["mr_r"] ** 2
        k_r2 = roll(kw_r2, c["track_r_m"])
        out["f_r2"] = round(ride(kw_r2, m_r), 2)
        out["share2"] = round(100.0 * k_f / (k_f + k_r2), 1)
    return out

CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; margin:0; padding:0; }
body { font-family: "Liberation Sans", "Noto Sans", Arial, sans-serif; background:#0b0b0c; color:#e9ecef;
       width:210mm; height:297mm; padding:13mm 14mm 11mm; -webkit-print-color-adjust:exact; print-color-adjust:exact; }
.lime { color:#bce83c; } .grey { color:#9aa0a6; }
.top { display:flex; justify-content:space-between; align-items:baseline; }
.brand { font-size:9pt; letter-spacing:3.2px; font-weight:700; }
.tag { font-size:7.5pt; letter-spacing:2.2px; color:#9aa0a6; }
.rule { height:1.4px; background:#bce83c; width:38mm; margin:5mm 0 6mm; }
h1 { font-size:27pt; font-weight:700; letter-spacing:-0.4px; line-height:1.05; }
.sub { font-size:9pt; color:#9aa0a6; margin-top:2.5mm; }
.note { margin-top:4mm; font-size:7.5pt; color:#e0b354; border-left:2px solid #e0b354; padding-left:3mm; line-height:1.45; }
.sec { margin-top:7mm; }
.sec-h { display:flex; align-items:baseline; gap:3mm; margin-bottom:3mm; }
.sec-n { font-size:7.5pt; color:#bce83c; font-weight:700; letter-spacing:1.5px; }
.sec-t { font-size:8pt; letter-spacing:2.4px; color:#cfd4d9; font-weight:700; }
table { width:100%; border-collapse:collapse; font-size:8pt; }
td { padding:1.7mm 0; border-bottom:0.4px solid #23262a; vertical-align:top; }
td.k { color:#cfd4d9; width:38%; } td.v { color:#ffffff; width:40%; font-weight:700; }
td.s { text-align:right; width:22%; font-size:6.8pt; letter-spacing:1.2px; }
.yours { color:#bce83c; } .pub { color:#8fb3d9; } .ass { color:#e0b354; }
.stats { display:flex; gap:3mm; }
.stat { flex:1; border:0.4px solid #23262a; border-top:2px solid #bce83c; padding:3mm; }
.sv { font-size:17pt; font-weight:700; color:#fff; line-height:1; }
.sl { font-size:6.6pt; letter-spacing:1.4px; color:#9aa0a6; margin-top:1.6mm; }
.sr { font-size:7pt; color:#cfd4d9; margin-top:2mm; line-height:1.4; }
.chg { display:flex; gap:3.5mm; padding:2.6mm 0; border-bottom:0.4px solid #23262a; }
.cn { font-size:13pt; font-weight:700; color:#bce83c; width:7mm; flex:none; line-height:1; }
.ct { font-size:8.6pt; font-weight:700; color:#fff; }
.cm { font-size:7.4pt; color:#bce83c; margin-top:1.2mm; }
.cw { font-size:7.6pt; color:#cfd4d9; margin-top:1.2mm; line-height:1.42; }
.cant { font-size:7.8pt; color:#cfd4d9; line-height:1.55; }
.cant b { color:#fff; }
.foot { margin-top:6mm; border-top:0.4px solid #23262a; padding-top:3mm; display:flex; justify-content:space-between; font-size:7pt; color:#9aa0a6; }
.foot b { color:#bce83c; }
"""

def fill(text, n):
    """Substitute computed values into any {token} in a string."""
    for k, v in n.items():
        text = text.replace("{" + k + "}", str(v))
    return text

TAG_CLASS = {"YOUR SHEET": "yours", "YOURS": "yours", "PUBLISHED": "pub", "ASSUMED": "ass"}

def build_html(d, n):
    rows = "".join(
        '<tr><td class="k">%s</td><td class="v">%s</td><td class="s %s">%s</td></tr>'
        % (fill(k, n), fill(v, n), TAG_CLASS.get(tag, "pub"), tag) for k, v, tag in d["inputs"])
    stats = "".join(
        '<div class="stat"><div class="sv">%s</div><div class="sl">%s</div><div class="sr">%s</div></div>'
        % (fill(s["value"], n), fill(s["label"], n), fill(s["read"], n)) for s in d["stats"])
    chg = "".join(
        '<div class="chg"><div class="cn">%d</div><div><div class="ct">%s</div>'
        '<div class="cm">%s</div><div class="cw">%s</div></div></div>'
        % (i + 1, fill(c["title"], n), fill(c["moves"], n), fill(c["why"], n)) for i, c in enumerate(d["changes"]))
    cant = "<br>".join("<b>%s</b> %s" % (fill(a, n), fill(b, n)) for a, b in d["cant"])
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="top"><div class="brand lime">SUSPENSIONLAB</div><div class="tag">SETUP SNAPSHOT &nbsp;·&nbsp; 1 OF 1</div></div>
<div class="rule"></div>
<h1>{fill(d['car'], n)}</h1>
<div class="sub">{fill(d['context_line'], n)}</div>
<div class="note">{fill(d['note'], n)}</div>
<div class="sec"><div class="sec-h"><span class="sec-n">01</span><span class="sec-t">WHAT YOU SENT</span></div>
<table>{rows}</table></div>
<div class="sec"><div class="sec-h"><span class="sec-n">02</span><span class="sec-t">WHAT THE NUMBERS SAY</span></div>
<div class="stats">{stats}</div></div>
<div class="sec"><div class="sec-h"><span class="sec-n">03</span><span class="sec-t">THREE CHANGES, RANKED</span></div>{chg}</div>
<div class="sec"><div class="sec-h"><span class="sec-n">04</span><span class="sec-t">WHAT THIS PAGE CANNOT TELL YOU</span></div>
<div class="cant">{cant}</div></div>
<div class="foot"><div>{fill(d['footer'], n)}</div><div><b>suspendlab.gumroad.com</b></div></div>
</body></html>"""

def main():
    src = sys.argv[1]
    d = json.load(open(src))
    n = compute(d["compute"]) if "compute" in d else {}
    html = build_html(d, n)
    tmp = tempfile.mkdtemp()
    hp = os.path.join(tmp, "page.html")
    open(hp, "w").write(html)
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.getcwd(), "setup-snapshot.pdf")
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-sandbox",
                    "--no-pdf-header-footer", "--print-to-pdf=" + os.path.abspath(out),
                    "file://" + hp], check=True, capture_output=True)
    print("computed:", json.dumps(n))
    print("wrote:", os.path.abspath(out))

if __name__ == "__main__":
    main()
