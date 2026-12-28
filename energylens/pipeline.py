"""Generate a labeled synthetic hourly dataset, fit a robust baseline, and persist SQLite."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime,timedelta
from pathlib import Path
from statistics import median
import csv, json, math, random, sqlite3

ROOT=Path(__file__).resolve().parent.parent
DEFAULT_DB=ROOT/"data"/"energylens.sqlite3"
SEED=2027
START=datetime(2026,1,1)
DAYS=120
TRAIN_DAYS=42
BUILDINGS={
 "ATLAS":("Atlas · Office", 4000, 17.5, 58.0, 2.4),
 "BEACON":("Beacon · Lab", 2600, 25.0, 44.0, 3.2),
 "COVE":("Cove · Service Hub", 3200, 12.0, 36.0, 1.6),
}
# A fictional time-of-use tariff for illustrative costing ONLY (INR/kWh).
def tariff(hour:int)->float:
    return 9.5 if 17<=hour<22 else 4.8 if hour<6 else 6.8

@dataclass(frozen=True)
class Reading:
    building:str
    timestamp:str
    temperature:float
    kwh:float
    label:str

def temp_at(dt:datetime,rng:random.Random)->float:
    day=(dt-START).days
    t=21 + 0.095*day + 4.2*math.sin(2*math.pi*(dt.hour-8)/24)
    return round(t+rng.gauss(0,0.8),2)

def generate(seed:int=SEED)->list[Reading]:
    rng=random.Random(seed)
    # Events are seeded after the baseline training period only.
    events={}
    for day,building,start,length,label in [
      (47,"ATLAS",19,4,"after-hours HVAC"),
      (55,"BEACON",13,4,"equipment surge"),
      (61,"COVE",2,5,"overnight load"),
      (69,"ATLAS",8,5,"equipment surge"),
      (75,"BEACON",20,4,"after-hours HVAC"),
      (83,"COVE",13,4,"meter drop"),
      (90,"ATLAS",1,5,"overnight load"),
      (96,"BEACON",9,3,"meter drop"),
      (105,"COVE",17,5,"equipment surge"),
      (113,"ATLAS",20,4,"after-hours HVAC"),
      (72,"COVE",10,5,"subtle equipment drift"),
      (100,"BEACON",15,5,"subtle meter drift"),
    ]:
        for offset in range(length):
            events[(day,building,start+offset)]=label
    rows=[]
    for day in range(DAYS):
        for hour in range(24):
            dt=START+timedelta(days=day,hours=hour)
            t=temp_at(dt,rng)
            for bid,(_,_,base,active,cooling) in BUILDINGS.items():
                weekday=dt.weekday()<5
                occupied=7<=hour<19 and weekday
                evening=6<=hour<21 and not occupied
                occ=active if occupied else active*0.22 if evening else 0
                cooling_load=max(0,t-22)*cooling*(1 if occupied else .36)
                kwh=base+occ+cooling_load+rng.gauss(0,1.65)
                label=events.get((day,bid,hour),"normal")
                if label=="meter drop":kwh*=.29
                elif label=="subtle equipment drift":kwh+=6.5
                elif label=="subtle meter drift":kwh-=5.5
                elif label!="normal":kwh+=max(23,0.65*kwh)
                # Ordinary transient variation may resemble an injected incident.
                if label=="normal" and day>=TRAIN_DAYS and rng.random()<.002:
                    kwh+=rng.choice([-1,1])*rng.uniform(5,11)
                rows.append(Reading(bid,dt.isoformat(timespec="hours")+":00:00",t,round(max(kwh,.1),3),label))
    return rows

def validate(rows:list[Reading])->dict:
    seen=set();errors=[]
    expected={(b,(START+timedelta(hours=h)).isoformat(timespec="hours")+":00:00") for b in BUILDINGS for h in range(DAYS*24)}
    for r in rows:
        key=(r.building,r.timestamp)
        if key in seen:errors.append("Duplicate reading: "+str(key))
        seen.add(key)
        if r.building not in BUILDINGS:errors.append("Unknown building")
        if not math.isfinite(r.kwh) or r.kwh<0:errors.append("Invalid energy reading")
        if not math.isfinite(r.temperature) or not -10<=r.temperature<=55:errors.append("Invalid temperature")
        try: datetime.fromisoformat(r.timestamp)
        except ValueError: errors.append("Invalid timestamp")
    if seen!=expected:errors.append("Missing or unexpected hourly key(s)")
    return {"valid":not errors,"rows":len(rows),"unique_keys":len(seen),"expected_rows":len(expected),
        "coverage_pct":round(100*len(seen&expected)/len(expected),2),"errors":errors[:10]}

def slot(r:Reading)->tuple[str,bool,int]:
    dt=datetime.fromisoformat(r.timestamp)
    return r.building,dt.weekday()<5,dt.hour

def cooling_feature(r:Reading)->float:
    dt=datetime.fromisoformat(r.timestamp)
    return max(0,r.temperature-22)*(1 if dt.weekday()<5 and 7<=dt.hour<19 else .36)

def fit_baseline(rows:list[Reading])->dict:
    training=[r for r in rows if datetime.fromisoformat(r.timestamp)<START+timedelta(days=TRAIN_DAYS)]
    groups=defaultdict(list)
    for r in training:groups[slot(r)].append(r)
    # Fit one temperature coefficient per building using within-slot centered OLS.
    # This separates the hourly occupancy shape from the cooling response.
    coefs={}
    for building in BUILDINGS:
        numer=denom=0.0
        for key, vals in groups.items():
            if key[0]!=building:continue
            xs=[cooling_feature(r) for r in vals];ys=[r.kwh for r in vals]
            mx=sum(xs)/len(xs);my=sum(ys)/len(ys)
            numer+=sum((x-mx)*(y-my) for x,y in zip(xs,ys))
            denom+=sum((x-mx)**2 for x in xs)
        coefs[building]=max(0,numer/denom) if denom else 0
    centers={}
    for key,vals in groups.items():
        centers[key]=median(r.kwh-coefs[r.building]*cooling_feature(r) for r in vals)
    spreads={}
    for building in BUILDINGS:
        residuals=[r.kwh-centers[slot(r)]-coefs[building]*cooling_feature(r) for r in training if r.building==building]
        center=median(residuals)
        mad=median(abs(v-center) for v in residuals)
        spreads[building]=max(1.75,1.4826*mad)
    return {"centers":centers,"coefs":coefs,"spreads":spreads,"training":len(training)}

def score_reading(r:Reading,model:dict,threshold:float=4.6)->tuple[float,float,bool,str]:
    expected=model["centers"][slot(r)]+model["coefs"][r.building]*cooling_feature(r)
    z=(r.kwh-expected)/model["spreads"][r.building]
    phase="train" if datetime.fromisoformat(r.timestamp)<START+timedelta(days=TRAIN_DAYS) else "test"
    return round(expected,3),round(z,3),phase=="test" and abs(z)>=threshold,phase

def connect(db:Path=DEFAULT_DB)->sqlite3.Connection:
    conn=sqlite3.connect(db)
    conn.row_factory=sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def build_database(db:Path=DEFAULT_DB,seed:int=SEED)->dict:
    db=Path(db);db.parent.mkdir(parents=True,exist_ok=True)
    # Rebuild our generated database only; never modify unrelated SQLite databases.
    rows=generate(seed)
    quality=validate(rows)
    if not quality["valid"]:raise ValueError(quality["errors"])
    model=fit_baseline(rows)
    conn=connect(db)
    try:
        # A nonempty existing DB must identify itself as this app.
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables and ("metadata" not in tables or not conn.execute("SELECT 1 FROM metadata WHERE key='application' AND value=?", (json.dumps("EnergyLens"),)).fetchone()):
            raise ValueError("Refusing to replace a database not generated by EnergyLens.")
        conn.executescript((ROOT/"sql"/"schema.sql").read_text())
        with conn:
            conn.execute("DELETE FROM readings")
            conn.execute("DELETE FROM buildings")
            conn.execute("DELETE FROM metadata")
            conn.executemany("INSERT INTO buildings VALUES (?,?,?)",[(b,info[0],info[1]) for b,info in BUILDINGS.items()])
            values=[]
            for r in rows:
                dt=datetime.fromisoformat(r.timestamp)
                expected,z,flag,phase=score_reading(r,model)
                values.append((r.building,r.timestamp,dt.date().isoformat(),dt.hour,dt.weekday(),r.temperature,r.kwh,
                  tariff(dt.hour),round(r.kwh*tariff(dt.hour),5),expected,z,int(flag),phase,r.label))
            conn.executemany("INSERT INTO readings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",values)
            metadata={"application":"EnergyLens","seed":seed,"start":START.date().isoformat(),"end":(START+timedelta(days=DAYS-1)).date().isoformat(),
              "baseline_end":(START+timedelta(days=TRAIN_DAYS-1)).date().isoformat(),"quality":quality,
              "threshold":4.6,"coefficients":{k:round(v,3) for k,v in model["coefs"].items()},
              "robust_spreads":{k:round(v,3) for k,v in model["spreads"].items()}}
            conn.executemany("INSERT INTO metadata VALUES (?,?)",[(k,json.dumps(v)) for k,v in metadata.items()])
        return metadata
    finally:conn.close()

def evaluate(conn:sqlite3.Connection)->dict:
    m=dict(conn.execute("""SELECT count(*) AS test_rows,
       sum(CASE WHEN flag=1 AND label!='normal' THEN 1 ELSE 0 END) AS tp,
       sum(CASE WHEN flag=1 AND label='normal' THEN 1 ELSE 0 END) AS fp,
       sum(CASE WHEN flag=0 AND label!='normal' THEN 1 ELSE 0 END) AS fn,
       sum(CASE WHEN flag=0 AND label='normal' THEN 1 ELSE 0 END) AS tn
       FROM readings WHERE phase='test'""").fetchone())
    precision=m["tp"]/max(1,m["tp"]+m["fp"])
    recall=m["tp"]/max(1,m["tp"]+m["fn"])
    return {**m,"precision":round(precision,4),"recall":round(recall,4),
      "f1":round(2*precision*recall/max(1e-12,precision+recall),4),
      "false_positive_rate":round(m["fp"]/max(1,m["fp"]+m["tn"]),6),
      "evaluation_note":"Chronological holdout; ground truth is injected synthetic event labels, not real field validation."}

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,default=DEFAULT_DB);p.add_argument("--seed",type=int,default=SEED)
    a=p.parse_args();meta=build_database(a.db,a.seed)
    with connect(a.db) as c:print(json.dumps({"metadata":meta,"evaluation":evaluate(c)},indent=2))
