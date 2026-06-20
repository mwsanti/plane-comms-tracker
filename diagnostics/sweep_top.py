"""Parse a hackrf_sweep CSV, report the strongest peaks above the noise floor."""
import sys
import statistics

vals = []
for line in open(sys.argv[1]):
    p = [x.strip() for x in line.split(',')]
    if len(p) < 7:
        continue
    try:
        lo = int(p[2]); bw = float(p[4]); dbs = [float(x) for x in p[6:]]
    except ValueError:
        continue
    for i, db in enumerate(dbs):
        vals.append((lo + i * bw, db))
if not vals:
    print("no sweep data"); sys.exit()

floor = statistics.median(d for _, d in vals)
print(f"bins={len(vals)}  noise floor (median)={floor:.1f} dB")
vals.sort(key=lambda t: t[1], reverse=True)
print("strongest peaks (freq, dB, dB-over-floor):")
seen = []
for hz, db in vals:
    mhz = hz / 1e6
    if any(abs(mhz - s) < 0.2 for s in seen):
        continue
    seen.append(mhz)
    print(f"  {mhz:8.3f} MHz   {db:6.1f} dB   +{db-floor:.1f}")
    if len(seen) >= 12:
        break
