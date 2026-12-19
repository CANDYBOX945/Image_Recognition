from flask import Flask, request, Response, jsonify, send_from_directory
import threading, time

app = Flask(__name__)
lock = threading.Lock()
state = {"jpg": None, "milkTea": 0, "greenTea": 0, "blackTea": 0, "ts": 0.0}

@app.post("/upload")
def upload():
    data = request.get_data()
    with lock:
        state["jpg"] = data
        state["blackTea"] = int(request.headers.get("X-Black", 0))
        state["greenTea"] = int(request.headers.get("X-Green", 0))
        state["milkTea"] = int(request.headers.get("X-Milk", 0))
        state["ts"] = time.time()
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

@app.get("/")
def index():
    return send_from_directory(".", "index.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)