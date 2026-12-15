from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import state

BASE = Path(__file__).resolve().parent
app = FastAPI(title="Star Freighter")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(BASE / "templates" / "index.html")


@app.get("/api/state")
def api_state():
    state.tick()
    return state.snapshot()


@app.get("/api/slots")
def api_slots():
    return state.slot_info()


@app.post("/api/action")
async def api_action(request: Request):
    data = await request.json()
    state.tick()
    err = state.apply_action(data)
    if err:
        return {"ok": False, "error": err}
    state.drain()
    return {"ok": True, "state": state.snapshot()}


def main():
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    main()
