from flask import Flask, request, Response, jsonify, send_from_directory
import threading, time, os, csv
from collections import deque

app = Flask(__name__, static_folder="static", static_url_path="/static")
lock = threading.Lock()

HERE = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(HERE, "history.csv")   # 每次板子上傳都記一列,重開 server 資料還在
MAX_RECORDS = 300000                              # 記憶體最多保留幾筆(約 2 天)

CLASSES = ("milkTea", "greenTea", "blackTea")

state = {"jpg": None, "milkTea": 0, "greenTea": 0, "blackTea": 0, "ts": 0.0}
history = deque(maxlen=MAX_RECORDS)               # (ts, milk, green, black)


def load_history():
    if not os.path.exists(HISTORY_FILE):
        return
    with open(HISTORY_FILE, newline="") as f:
        for row in csv.reader(f):
            try:
                history.append((float(row[0]), int(row[1]), int(row[2]), int(row[3])))
            except (ValueError, IndexError):
                continue


def to_int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


@app.post("/upload")
def upload():
    data = request.get_data()
    milk = to_int(request.headers.get("X-Milk", 0))
    green = to_int(request.headers.get("X-Green", 0))
    black = to_int(request.headers.get("X-Black", 0))
    now = time.time()
    with lock:
        state["jpg"] = data
        state["milkTea"], state["greenTea"], state["blackTea"] = milk, green, black
        state["ts"] = now
        history.append((now, milk, green, black))
        with open(HISTORY_FILE, "a", newline="") as f:
            csv.writer(f).writerow([f"{now:.2f}", milk, green, black])
    return "ok"


@app.get("/latest.jpg")
def latest():
    with lock:
        jpg = state["jpg"]
    if not jpg:
        return Response("no frame yet", status=503)
    return Response(jpg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/status")
def status():
    with lock:
        age = (time.time() - state["ts"]) if state["ts"] else None
        return jsonify(milkTea=state["milkTea"], greenTea=state["greenTea"],
                       blackTea=state["blackTea"], age=age)


@app.get("/stats")
def stats():
    """統計資料。?minutes=60 代表看最近 60 分鐘,0 代表全部。"""
    minutes = to_int(request.args.get("minutes", 60))
    now = time.time()
    since = now - minutes * 60 if minutes > 0 else 0
    with lock:
        rows = [r for r in history if r[0] >= since]

    n = len(rows)
    totals = {k: 0 for k in CLASSES}
    frames_with = {k: 0 for k in CLASSES}
    peak = {k: 0 for k in CLASSES}
    peak_total, empty_frames = 0, 0
    for _, m, g, b in rows:
        for k, v in zip(CLASSES, (m, g, b)):
            totals[k] += v
            peak[k] = max(peak[k], v)
            if v:
                frames_with[k] += 1
        t = m + g + b
        peak_total = max(peak_total, t)
        if t == 0:
            empty_frames += 1

    grand = sum(totals.values())
    share = {k: (totals[k] / grand * 100 if grand else 0) for k in CLASSES}
    avg = {k: (totals[k] / n if n else 0) for k in CLASSES}

    # 時間趨勢:切成最多 60 個區間,每區間取平均
    series = []
    if n:
        t0, t1 = rows[0][0], rows[-1][0]
        span = max(t1 - t0, 1.0)
        nb = 60
        step = span / nb
        buckets = [[0, 0, 0, 0] for _ in range(nb)]    # n, milk, green, black
        for ts, m, g, b in rows:
            i = min(int((ts - t0) / step), nb - 1)
            bk = buckets[i]
            bk[0] += 1; bk[1] += m; bk[2] += g; bk[3] += b
        for i, bk in enumerate(buckets):
            if bk[0]:
                series.append({"t": t0 + step * i,
                               "milkTea": bk[1] / bk[0],
                               "greenTea": bk[2] / bk[0],
                               "blackTea": bk[3] / bk[0]})

    return jsonify(
        frames=n,
        totals=totals, share=share, avg=avg, peak=peak, framesWith=frames_with,
        peakTotal=peak_total,
        emptyPct=(empty_frames / n * 100 if n else 0),
        first=rows[0][0] if n else None, last=rows[-1][0] if n else None,
        series=series,
    )


@app.post("/reset")
def reset():
    """清空統計資料(畫面不受影響)。"""
    with lock:
        history.clear()
        open(HISTORY_FILE, "w").close()
    return "ok"


@app.get("/")
def index():
    return send_from_directory(HERE, "index.html")


if __name__ == "__main__":
    load_history()
    print(f"已載入 {len(history)} 筆歷史紀錄")
    app.run(host="0.0.0.0", port=5000, threaded=True)
