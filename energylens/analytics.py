"""Read-only parameterized dashboard queries."""
from datetime import date
import json,sqlite3

def metadata(conn:sqlite3.Connection)->dict:
    return {r["key"]:json.loads(r["value"]) for r in conn.execute("SELECT * FROM metadata")}

def filters(conn,building,start,end):
    meta=metadata(conn)
    start=start or meta["start"]
    end=end or meta["end"]
    # ISO validation and range checks prevent broad/unexpected reads.
    try:
        start=date.fromisoformat(start).isoformat();end=date.fromisoformat(end).isoformat()
    except (ValueError,TypeError):raise ValueError("Dates must be YYYY-MM-DD.")
    if not meta["start"]<=start<=end<=meta["end"]:
        raise ValueError("Choose a date range inside the available dataset.")
    if building not in ("ALL",None) and not conn.execute("SELECT 1 FROM buildings WHERE building_id=?",(building,)).fetchone():
        raise ValueError("Unknown building.")
    where="WHERE day BETWEEN ? AND ?"
    args=[start,end]
    if building not in ("ALL",None):
        where+=" AND building_id=?";args.append(building)
    return where,args,start,end

def records(cur):return [dict(r) for r in cur]

def dashboard(conn,building="ALL",start=None,end=None):
    w,a,start,end=filters(conn,building,start,end)
    kpi=dict(conn.execute(f"""SELECT count(*) AS records,round(sum(kwh),2) AS total_kwh,
      round(sum(illustrative_cost_inr),2) AS illustrative_cost_inr,round(sum(expected_kwh),2) AS baseline_kwh,
      round(100*sum(case when hour<6 or hour>=22 then kwh else 0 end)/sum(kwh),2) AS night_pct,
      round(100*sum(case when hour>=17 and hour<22 then kwh else 0 end)/sum(kwh),2) AS peak_tariff_pct,
      sum(flag) AS anomalies, sum(case when phase='test' then 1 else 0 end) AS holdout_rows,
      round(sum(case when flag=1 then max(0,kwh-expected_kwh) else 0 end),2) AS flagged_positive_deviation_kwh
      FROM readings {w}""",a).fetchone())
    peak=conn.execute(f"""SELECT ts,round(sum(kwh),3) AS coincident_peak_kw
      FROM readings {w} GROUP BY ts ORDER BY coincident_peak_kw DESC LIMIT 1""",a).fetchone()
    kpi.update(dict(peak))
    kpi["load_factor_pct"]=round(100*kpi["total_kwh"]/((date.fromisoformat(end)-date.fromisoformat(start)).days+1)/24/kpi["coincident_peak_kw"],2)
    trend=records(conn.execute(f"""SELECT day,round(sum(kwh),2) AS kwh,round(sum(expected_kwh),2) AS baseline_kwh,
      sum(flag) AS flags FROM readings {w} GROUP BY day ORDER BY day""",a))
    heatmap=records(conn.execute(f"""SELECT weekday,hour,round(avg(kwh),2) AS mean_meter_kwh
      FROM readings {w} GROUP BY weekday,hour ORDER BY weekday,hour""",a))
    summaries=records(conn.execute(f"""WITH subset AS (SELECT * FROM readings {w})
      SELECT s.building_id,b.name,b.floor_area_m2,round(sum(kwh),2) AS kwh,round(max(kwh),2) AS peak_kw,
      round(sum(kwh)/b.floor_area_m2,3) AS intensity_kwh_m2, sum(flag) AS flags,
      round(100*sum(case when hour<6 or hour>=22 then kwh else 0 end)/sum(kwh),2) AS night_pct
      FROM subset s JOIN buildings b USING (building_id) GROUP BY s.building_id ORDER BY kwh DESC""",a))
    anomalies=records(conn.execute(f"""SELECT ts,building_id,kwh,expected_kwh,robust_z,label,
      round(kwh-expected_kwh,2) AS deviation_kwh FROM readings {w} AND flag=1 ORDER BY abs(robust_z) DESC LIMIT 30""",a))
    time_of_use=records(conn.execute(f"""SELECT case when hour<6 then 'Off-peak' when hour>=17 and hour<22 then 'Peak' else 'Standard' end AS window,
      min(tariff_inr) AS tariff_inr,round(sum(kwh),2) AS kwh,round(sum(illustrative_cost_inr),2) AS illustrative_cost_inr
      FROM readings {w} GROUP BY window ORDER BY tariff_inr""",a))
    return {"filters":{"building":building,"start":start,"end":end},"kpi":kpi,"trend":trend,"heatmap":heatmap,
      "buildings":summaries,"anomalies":anomalies,"time_of_use":time_of_use}
