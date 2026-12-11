#!/usr/bin/env python3
# Kontrola cívky před tiskem (2026-12-11).
# Porovná materiál a výrobce ze sliceru (Orca filament_type / filament_vendor) s aktivní cívkou ve Spoolmanu.
# Volá ho makro SPOOL_CHECK přes gcode_shell_command. Při neshodě pošle na pozadí do Moonrakeru
# _SPOOL_MISMATCH, který tisk pozastaví hned po SPOOL_CHECK, ještě před PRINT_START.
# Použití: spool_check.py MATERIAL [VENDOR] [--dry]
import json, sys, subprocess, urllib.request, urllib.parse

MOON = "http://localhost:7125"
args = [a for a in sys.argv[1:] if a != "--dry"]
dry = "--dry" in sys.argv

# skupiny materiálů, které se berou jako shodné
ALIASES = {"PET": "PETG", "CPE HG100": "PETG", "Z-ABS": "ABS"}
# výrobce, u kterých se kontrola výrobce přeskakuje
UNKNOWN_VENDORS = {"", "GENERIC", "NEZNÁMÝ", "NEZNAMY", "UNKNOWN", "PŘEBĚH"}

def norm(m):
    m = (m or "").strip().upper()
    return ALIASES.get(m, m)

want_mat = norm(args[0] if args else "")
want_ven = (args[1] if len(args) > 1 else "").strip().strip('"')

def get(url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=4) as r:
        return json.load(r)

def mismatch(msg):
    print("SPOOL CHECK: " + msg)
    if dry:
        return
    script = '_SPOOL_MISMATCH MSG="%s"' % msg.replace('"', "'")
    url = MOON + "/printer/gcode/script?script=" + urllib.parse.quote(script)
    # Na pozadí: požadavek počká na gcode mutex, dokud SPOOL_CHECK neskončí.
    subprocess.Popen(["curl", "-s", "-m", "60", "-X", "POST", url],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)

if not want_mat:
    print("SPOOL CHECK: slicer neposlal MATERIAL, kontrola přeskočena")
    sys.exit(0)
try:
    sid = get(MOON + "/server/spoolman/spool_id")["result"]["spool_id"]
    if sid is None:
        mismatch("Ve Spoolmanu není aktivní cívka (gcode: %s %s)" % (want_ven, want_mat))
        sys.exit(0)
    spool = get(MOON + "/server/spoolman/proxy",
                {"request_method": "GET", "path": "/v1/spool/%d" % sid})
    spool = spool.get("result", spool)
    f = spool["filament"]
    have_mat = norm(f.get("material"))
    have_ven = ((f.get("vendor") or {}).get("name") or "").strip()
    name = "#%d %s %s %s" % (sid, have_ven, f.get("name", ""), f.get("material") or "?")
except Exception as e:
    print("SPOOL CHECK: Spoolman nedostupný (%s), kontrola přeskočena" % e)
    sys.exit(0)

if have_mat != want_mat:
    mismatch("Materiál nesedí: gcode %s, aktivní cívka %s" % (want_mat, name))
elif (want_ven.upper() not in UNKNOWN_VENDORS and have_ven.upper() not in UNKNOWN_VENDORS
      and want_ven.upper() != have_ven.upper()):
    mismatch("Výrobce nesedí: gcode %s %s, aktivní cívka %s" % (want_ven, want_mat, name))
else:
    print("SPOOL CHECK OK: %s" % name)
