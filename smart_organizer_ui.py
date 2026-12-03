#!/usr/bin/env python3
"""
Smart Organizer - modern web UI (local only).

Starts a tiny server on 127.0.0.1, opens your browser, and talks to the engine in
smart_organizer_v2.py. Works on Windows / macOS / Linux with no tkinter and no extra
packages. Security: localhost only, random port, secret token on every request, Host/Origin
checks, system folders are refused. Closing the tab quits the app after ~2 minutes
(unless "watch folders" is running).
"""
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import smart_organizer_lang as lang_mod
import smart_organizer_v2 as so

VERSION = "2.2"
BUILTIN = lang_mod.load_builtin()
LANG_DIR = so.APP_DIR / "lang"
ANDROID = so.ANDROID
ANDROID_STORAGE_ROOT = os.environ.get("SO_STORAGE_ROOT") or "/storage/emulated/0"
ON_CHANGED = None   # set by the Android wrapper: called with a list of paths after files moved (media rescan)
RTL_NAMES = {"arabic", "urdu", "hebrew", "persian", "farsi", "pashto", "sindhi", "uyghur"}
BLOCK_ANDROID = ("/system", "/data", "/vendor", "/apex", "/proc", "/dev", "/sys", "/etc", "/mnt/vendor")
BLOCK_UNIX = ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/proc", "/run", "/sbin", "/sys", "/usr",
              "/var", "/System", "/Library", "/Applications")


class ApiError(Exception):
    def __init__(self, msg, code=400, **extra):
        super().__init__(msg)
        self.code, self.extra = code, extra


def safe_folder(p):
    try:
        d = Path(str(p)).expanduser().resolve()
    except Exception:
        raise ApiError("Invalid path")
    if not d.is_dir():
        raise ApiError(f"Not a folder: {p}")
    if d == d.parent or d == Path.home().resolve():
        raise ApiError("Please choose a specific folder such as Downloads - not a drive root or your whole home folder.")
    s = str(d)
    if ANDROID:
        root = ANDROID_STORAGE_ROOT.rstrip("/")
        if s in (root, root + "/Android") or (len(d.parts) == 3 and d.parts[1] == "storage"):
            raise ApiError("Please choose a folder such as Download, DCIM or Pictures - not the whole storage.")
        if any(s == b or s.startswith(b + "/") for b in BLOCK_ANDROID) or s.startswith(root + "/Android/"):
            raise ApiError("That is a protected system folder.")
    elif os.name == "nt":
        if re.match(r"^[a-z]:\\(windows|program files|program files \(x86\)|programdata)(\\|$)", s.lower()):
            raise ApiError("That is a protected system folder.")
    elif any(s == b or s.startswith(b + "/") for b in BLOCK_UNIX):
        raise ApiError("That is a protected system folder.")
    return d


def to_opts(d):
    b = lambda k: bool(d.get(k))
    subs = d.get("subs") if d.get("subs") in ("leave", "move", "inside") else "leave"
    date = d.get("date") if d.get("date") in ("none", "year", "month") else "none"
    try:
        days = max(1, min(3650, int(d.get("old_days", 30))))
    except (TypeError, ValueError):
        days = 30
    ex = d.get("exclude", "")
    ex = [x.strip() for x in re.split(r"[,\n]", ex) if x.strip()][:50] if isinstance(ex, str) else []
    return so.make_opts(
        by_type=b("by_type"), keep_together=b("keep_together"), move_dirs=subs == "move", recursive=subs == "inside",
        date=date, patterns=b("patterns"), metadata=b("metadata"), content=b("content"), rules=b("rules"),
        ai=b("ai"), ai_excerpts=bool(so.ai_cfg().get("excerpts")), duplicates=b("duplicates"),
        dup_action="trash" if b("dup_trash") else "folder", clean_empty=b("clean_empty"),
        clean_old=b("clean_old"), old_days=days, verify=b("verify"), exclude=ex)


def _changed(paths):
    if ON_CHANGED and paths:
        try:
            ON_CHANGED(list(dict.fromkeys(str(p) for p in paths))[:800])
        except Exception:
            pass


def tag_of(why):
    w = why.lower()
    for pre, tg in (("duplicate", "dup"), ("old installer", "old"), ("empty folder", "empty"), ("rule", "rule"),
                    ("name pattern", "pattern"), ("photo exif", "meta"), ("music tags", "meta"),
                    ("content", "content"), ("ai", "ai"), ("folder", "folder")):
        if w.startswith(pre):
            return tg
    return "type"


class App:
    def __init__(self, keep=False):
        self.token = secrets.token_urlsafe(24)
        self.keep = keep or bool(os.environ.get("SO_NO_AUTOEXIT"))
        self.lock = threading.RLock()
        self.jobs, self.plans = {}, {}
        self.last_beat = time.time()
        self.w = {"on": False, "folders": [], "count": 0, "stop": None}

    # ---------------- jobs ----------------
    def start_job(self, fn):
        jid = secrets.token_hex(6)
        job = {"state": "running", "log": [], "progress": None, "result": None, "error": None}

        def run():
            try:
                job["result"] = fn(job)
            except ApiError as e:
                job["error"] = str(e)
            except so.AIError as e:
                job["error"] = str(e)
            except Exception as e:  # never let a thread die silently
                job["error"] = f"{type(e).__name__}: {e}"
            job["state"] = "error" if job["error"] else "done"

        self.jobs[jid] = job
        for old in list(self.jobs)[:-40]:
            self.jobs.pop(old, None)
        threading.Thread(target=run, daemon=True).start()
        return jid

    # ---------------- helpers ----------------
    def history_flags(self):
        h = so.load_history()
        return {"count": len(h["sessions"]), "can_undo": h["pos"] > 0, "can_redo": h["pos"] < len(h["sessions"])}

    def watch_info(self):
        return {"on": self.w["on"], "folders": self.w["folders"], "count": self.w["count"]}

    def cfg(self):
        return so.load_json(so.CONFIG, {})

    def save_cfg(self, upd):
        with self.lock:
            c = so.load_json(so.CONFIG, {})
            c.update(upd)
            so.save_json(so.CONFIG, c)

    # ---------------- GET endpoints ----------------
    def api_state(self, q, b):
        cfg = self.cfg()
        ai = cfg.get("ai", {})
        prov = ai.get("provider")
        P = so.AI_PROVIDERS.get(prov or "")
        has_key = bool(prov and (ai.get("keys", {}).get(prov) or (P and P["env"] and os.environ.get(P["env"]))))
        home = Path.home()
        if ANDROID:
            base = Path(ANDROID_STORAGE_ROOT)
            quick = [str(base / n) for n in ("Download", "DCIM", "Pictures", "Documents", "Movies", "Music") if (base / n).is_dir()]
        else:
            quick = [str(home / n) for n in ("Downloads", "Desktop", "Documents", "Pictures") if (home / n).is_dir()]
        folders = [f for f in cfg.get("folders", []) if Path(f).is_dir()]
        return {
            "version": VERSION, "folders": folders, "quick": quick, "lang": cfg.get("lang"), "theme": cfg.get("theme", "auto"),
            "history": self.history_flags(), "watch": self.watch_info(),
            "deps": {d: {"ok": so.dep_ok(d), "what": so.OPTIONAL_DEPS[d][1]} for d in ("pillow", "mutagen", "pypdf")},
            "auto_install": bool(cfg.get("auto_install")),
            "ai": {"provider": prov or "gemini", "base": ai.get("base", ""), "model": ai.get("model", ""),
                   "excerpts": bool(ai.get("excerpts")), "has_key": has_key,
                   "ready": bool(P and (has_key or P.get("local") or prov == "custom")),
                   "providers": [{"id": k, "label": v["label"], "env": v["env"], "local": bool(v.get("local")),
                                  "base": v["base"]} for k, v in so.AI_PROVIDERS.items()]},
            "data_dir": str(so.APP_DIR), "trash_size": so.trash_size(), "backup_default": (str(Path(ANDROID_STORAGE_ROOT) / "Documents") if ANDROID else str(home / "Documents"
                                                                                           if (home / "Documents").is_dir() else home)),
            "exclude": cfg.get("exclude", []),
            "first_run": not cfg.get("onboarded"), "portable": so.PORTABLE, "frozen": so.FROZEN, "android": ANDROID,
        }

    def api_ping(self, q, b):
        self.last_beat = time.time()
        return {"history": self.history_flags(), "watch": self.watch_info(), "trash_size": so.trash_size()}

    def api_job(self, q, b):
        j = self.jobs.get(q.get("id", [""])[0])
        if not j:
            raise ApiError("Unknown job", 404)
        return {"state": j["state"], "progress": j["progress"], "log": j["log"][-30:], "result": j["result"], "error": j["error"]}

    def api_ls(self, q, b):
        raw = q.get("path", [""])[0]
        p = Path(raw).expanduser() if raw else (Path(ANDROID_STORAGE_ROOT) if ANDROID else Path.home())
        try:
            p = p.resolve()
            if not p.is_dir():
                p = p.parent
            dirs = sorted((c.name for c in p.iterdir() if c.is_dir() and not c.name.startswith(".")), key=str.lower)[:600]
        except OSError:
            dirs, p = [], p
        roots = []
        if ANDROID:  # internal storage + SD cards / USB drives
            try:
                roots = [str(v) for v in sorted(Path("/storage").iterdir()) if v.is_dir() and v.name not in ("self", "emulated")]
                roots.insert(0, ANDROID_STORAGE_ROOT)
            except OSError:
                roots = [ANDROID_STORAGE_ROOT]
        elif os.name == "nt":
            roots = [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{c}:\\").exists()]
        return {"path": str(p), "parent": "" if p == p.parent else str(p.parent), "dirs": dirs, "sep": os.sep,
                "home": ANDROID_STORAGE_ROOT if ANDROID else str(Path.home()), "roots": roots}

    def api_history(self, q, b):
        h = so.load_history()
        out = []
        for si, s in enumerate(h["sessions"]):
            moves = [{"oi": oi, "name": Path(o["src"]).name, "dst": str(Path(o["dst"]).parent), "restored": bool(o.get("restored"))}
                     for oi, o in enumerate(s["ops"]) if o["op"] == "move"]
            out.append({"si": si, "time": s["time"], "label": s.get("label", ""), "n": len(moves),
                        "state": "applied" if si < h["pos"] else "undone", "moves": moves[:300]})
        return {"sessions": out[::-1]}

    def api_rules(self, q, b):
        if b is None:
            txt = so.RULES.read_text(encoding="utf-8") if so.RULES.exists() else json.dumps(so.SAMPLE_RULES, indent=2)
            return {"text": txt, "exists": so.RULES.exists()}
        try:
            d = json.loads(b.get("text", ""))
            ok = isinstance(d, dict) and isinstance(d.get("profiles"), dict) and all(
                isinstance(v, list) and all(isinstance(r, dict) and isinstance(r.get("to"), str) for r in v)
                for v in d["profiles"].values())
        except ValueError as e:
            raise ApiError(f"Not valid JSON: {e}")
        if not ok:
            raise ApiError('Expected {"profiles": {"Name": [{"if": {...}, "to": "Folder"}]}}')
        so.save_json(so.RULES, d)
        return {"ok": True}

    # ---------------- POST endpoints ----------------
    def api_config(self, q, b):
        upd = {}
        for k in ("lang", "theme", "folders", "exclude", "auto_install"):
            if k in b:
                upd[k] = b[k]
        if "folders" in upd:
            upd["folders"] = [str(safe_folder(f)) for f in upd["folders"]][:30]
        self.save_cfg(upd)
        return {"ok": True}

    def api_onboard(self, q, b):
        """First-run wizard result: language + folders. Nothing is organized here."""
        upd = {"onboarded": True}
        if b.get("lang") in all_langs():
            upd["lang"] = b["lang"]
        upd["folders"] = [str(safe_folder(f)) for f in b.get("folders", [])][:30]
        self.save_cfg(upd)
        return {"folders": upd["folders"]}

    def api_addfolder(self, q, b):
        d = safe_folder(b.get("path", ""))
        fl = [f for f in self.cfg().get("folders", []) if f != str(d)] + [str(d)]
        self.save_cfg({"folders": fl[-30:]})
        return {"folders": fl[-30:]}

    def api_preview(self, q, b):
        folders = [safe_folder(f) for f in b.get("folders", [])]
        if not folders:
            raise ApiError("Add a folder first.")
        o = to_opts(b)
        if o.move_dirs and o.recursive:
            raise ApiError("Choose either 'move as units' or 'go inside'.")
        if not so.has_features(o):
            raise ApiError("Choose at least one option first.")
        feats = [k for k in ("metadata", "content") if o[k]] + (["content"] if o.ai and o.ai_excerpts else [])
        need = sorted({d for f in feats for d in so.FEATURE_DEPS.get(f, []) if not so.dep_ok(d)})
        if need and not b.get("skip_deps"):
            if self.cfg().get("auto_install"):
                so.install_deps(need, lambda m: None)
            else:
                return {"need_deps": [{"name": d, "what": so.OPTIONAL_DEPS[d][1]} for d in need]}
        if o.ai:
            try:
                so.ai_resolve(o)
            except so.AIError as e:
                raise ApiError(str(e), goto="ai")

        def run(job):
            plan = []
            for f in folders:
                plan += so.build_plan(f, o, lambda m: job["log"].append(str(m)))
            pid = secrets.token_hex(6)
            self.plans[pid] = (plan, o)
            for old in list(self.plans)[:-5]:
                self.plans.pop(old, None)
            entries = []
            for e in plan:
                root = Path(e["root"])
                to = ""
                if e["kind"] == "move":
                    try:
                        to = str(Path(e["dst"]).parent.relative_to(root)).replace("\\", "/") + "/"
                    except ValueError:
                        to = str(Path(e["dst"]).parent)
                entries.append({"name": Path(e["src"]).name, "root": root.name, "kind": e["kind"], "to": to,
                                "tag": tag_of(e["why"]), "why": e["why"], "gid": e["gid"], "group": e["group"]})
            return {"plan_id": pid, "entries": entries, "roots": len(folders)}

        return {"job": self.start_job(run)}

    def api_apply(self, q, b):
        pl = self.plans.get(b.get("plan_id"))
        if not pl:
            raise ApiError("This preview expired. Please preview again.")
        plan, o = pl
        skip = {int(x) for x in b.get("unchecked", []) if str(x).lstrip("-").isdigit()}
        entries = [e for e in plan if e["gid"] not in skip]

        def run(job):
            with self.lock:
                n = so.apply_plan(entries, o, lambda m: job["log"].append(str(m)),
                                  lambda i, n: job.__setitem__("progress", [i, n]))
            self.plans.pop(b.get("plan_id"), None)
            _changed([e["src"] for e in entries] + [e["dst"] for e in entries if e.get("dst")])
            return {"moved": n}

        return {"job": self.start_job(run)}

    def _session_paths(self, which):
        h = so.load_history()
        i = h["pos"] - 1 if which == "undo" else h["pos"]
        if not 0 <= i < len(h["sessions"]):
            return []
        return [x for o in h["sessions"][i]["ops"] if o["op"] == "move" for x in (o["src"], o["dst"])]

    def _hist_action(self, fn, which=None):
        lines = []
        with self.lock:
            paths = self._session_paths(which) if which else []
            r = fn(lines.append)
        _changed(paths)
        return {"log": lines, "done": r[0] if r else 0, "skipped": r[1] if r else 0, "history": self.history_flags()}

    def api_undo(self, q, b):
        return self._hist_action(so.undo, "undo")

    def api_redo(self, q, b):
        return self._hist_action(so.redo, "redo")

    def api_toggle(self, q, b):
        lines = []
        with self.lock:
            h = so.load_history()
            try:
                op = h["sessions"][int(b["si"])]["ops"][int(b["oi"])]
                paths = [op.get("src"), op.get("dst")]
            except (IndexError, KeyError, ValueError):
                paths = []
            so.toggle_op(int(b["si"]), int(b["oi"]), lines.append)
        _changed(paths)
        return {"log": lines, "history": self.history_flags()}

    def api_report(self, q, b):
        out = []
        for f in b.get("folders", []):
            d = safe_folder(f)
            cats, files = {}, []
            for p in so.walk_files(d, True, so.make_opts()):
                try:
                    sz = p.stat().st_size
                except OSError:
                    continue
                c = so.EXT_MAP.get(p.suffix.lower(), "Others")
                x = cats.setdefault(c, [0, 0])
                x[0] += sz
                x[1] += 1
                files.append((sz, str(p.relative_to(d))))
            files.sort(reverse=True)
            out.append({"path": str(d), "total": sum(v[0] for v in cats.values()), "count": len(files),
                        "cats": [{"name": k, "size": v[0], "count": v[1]} for k, v in sorted(cats.items(), key=lambda kv: -kv[1][0])],
                        "largest": [{"path": p, "size": s} for s, p in files[:10]]})
        return {"folders": out, "trash": so.trash_size()}

    def api_watch(self, q, b):
        self.watch_stop()
        if not b.get("on"):
            return {"watch": self.watch_info()}
        folders = [safe_folder(f) for f in b.get("folders", [])]
        o = to_opts(b)
        if not folders or not so.has_features(o):
            raise ApiError("Choose a folder and at least one option first.")
        stop = threading.Event()
        self.w = {"on": True, "folders": [str(f) for f in folders], "count": 0, "stop": stop}
        base = {f: {p.name for p in f.iterdir()} for f in folders}

        def loop():
            while not stop.wait(10):
                for f in folders:
                    try:
                        with self.lock:
                            self.w["count"] += so.watch_tick(f, o, base[f], lambda m: None)
                    except Exception:
                        pass

        threading.Thread(target=loop, daemon=True).start()
        return {"watch": self.watch_info()}

    def watch_stop(self):
        if self.w.get("stop"):
            self.w["stop"].set()
        self.w = {"on": False, "folders": [], "count": 0, "stop": None}

    def api_ai_save(self, q, b):
        prov = b.get("provider")
        if prov not in so.AI_PROVIDERS:
            raise ApiError("Unknown provider")
        so.ai_save({"provider": prov, "base": str(b.get("base", "")).strip(), "model": str(b.get("model", "")).strip(),
                    "excerpts": bool(b.get("excerpts"))}, (b.get("key") or "").strip() or None, prov)
        return {"ai": self.api_state({}, None)["ai"]}

    def _ai_overrides(self, b):
        return dict(provider=b.get("provider"), base=(b.get("base") or "").strip() or None,
                    model=(b.get("model") or "").strip() or "x", key=(b.get("key") or "").strip() or None)

    def api_ai_models(self, q, b):
        try:
            S = so.ai_resolve(None, **self._ai_overrides(b))
            ids = so.list_models(S)
            return {"models": ids, "picked": so.pick_model(S["provider"], ids)}
        except so.AIError as e:
            raise ApiError(str(e))

    def api_ai_test(self, q, b):
        ov = self._ai_overrides(b)
        if ov["model"] == "x":
            ov.pop("model")
        lines = []
        ok = so.ai_test(None, lines.append, **{k: v for k, v in ov.items() if v})
        return {"ok": ok, "message": "\n".join(lines)}

    def api_deps_install(self, q, b):
        names = [n for n in b.get("names", []) if n in so.OPTIONAL_DEPS]
        return {"job": self.start_job(lambda job: {"ok": so.install_deps(names, lambda m: job["log"].append(str(m)))})}

    def api_deps_remove(self, q, b):
        lines = []
        so.uninstall_deps(lines.append)
        return {"log": lines}

    def api_open_data(self, q, b):
        if not ANDROID:
            so.open_in_editor(so.APP_DIR)
        return {"ok": True}

    def api_backup(self, q, b):
        dest = safe_folder(b.get("dest") or Path.home())
        path = so.backup_data(str(dest), lambda m: None)
        return {"path": str(path)}

    def api_empty_trash(self, q, b):
        if b.get("confirm") != "EMPTY":
            raise ApiError("Not confirmed")
        so.empty_trash(lambda m: None)
        return {"trash_size": so.trash_size()}

    def api_lang_ai(self, q, b):
        name = str(b.get("name", "")).strip()
        if not re.fullmatch(r"[\w .'’()-]{2,30}", name):
            raise ApiError("Please enter a language name, e.g. Marathi")
        S = so.ai_resolve(None)

        def run(job):
            en = BUILTIN["en"]
            keys = [k for k in en if not k.startswith("_")]
            out, fallback = {}, 0
            sysmsg = (f"You translate software UI strings. Translate the values from English into {name}. Keep placeholders "
                      "such as {n}, {m}, {size}, emoji, and names (Smart Organizer, App Trash, JSON, AI, API, URL, PDF, "
                      "WhatsApp, Ollama) unchanged. Return ONLY a JSON object with exactly the same keys.")
            for i in range(0, len(keys), 40):
                chunk = {k: en[k] for k in keys[i:i + 40]}
                job["progress"] = [i, len(keys)]
                got = so._parse_obj(so.ai_chat(S, sysmsg, json.dumps(chunk, ensure_ascii=False), max_tokens=8000))
                for k, src in chunk.items():
                    v = got.get(k)
                    good = isinstance(v, str) and v.strip() and sorted(re.findall(r"\{\w+\}", v)) == sorted(re.findall(r"\{\w+\}", src))
                    out[k] = v.strip() if good else src
                    fallback += 0 if good else 1
            code = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:20] or "custom"
            pack = {"_name": name, "_dir": "rtl" if name.lower() in RTL_NAMES else "ltr", **out}
            LANG_DIR.mkdir(parents=True, exist_ok=True)
            (LANG_DIR / f"{code}.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
            return {"code": code, "pack": pack, "fallback": fallback}

        return {"job": self.start_job(run)}

    def api_quit(self, q, b):
        self.watch_stop()
        threading.Timer(0.4, lambda: os._exit(0)).start()
        return {"ok": True}


# =============================================================================
# HTTP layer
# =============================================================================
class Handler(BaseHTTPRequestHandler):
    server_version = "SmartOrganizer"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = (json.dumps(body, ensure_ascii=False) if ctype.startswith("application/json") else str(body)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'")
        self.end_headers()
        self.wfile.write(body)

    def _guard(self):
        if self.headers.get("Host", "") not in self.server.allowed_hosts:
            self._send(403, "Forbidden", "text/plain")
            return False
        return True

    def do_GET(self):
        if not self._guard():
            return
        u = urlparse(self.path)
        q = parse_qs(u.query)
        app = self.server.app
        if u.path == "/":
            if not hmac.compare_digest(q.get("t", [""])[0], app.token):
                return self._send(403, "Open the link printed by Smart Organizer in your terminal.", "text/plain")
            return self._send(200, build_html(app.token, False), "text/html; charset=utf-8")
        if u.path.startswith("/api/"):
            return self._api("GET", u.path[5:], q, None)
        self._send(404, "Not found", "text/plain")

    def do_POST(self):
        if not self._guard():
            return
        origin = self.headers.get("Origin")
        if origin and origin.replace("http://", "") not in self.server.allowed_hosts:
            return self._send(403, {"error": "bad origin"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 5_000_000:
                return self._send(413, {"error": "too large"})
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        u = urlparse(self.path)
        if not u.path.startswith("/api/"):
            return self._send(404, "Not found", "text/plain")
        self._api("POST", u.path[5:], parse_qs(u.query), body)

    def _api(self, method, name, q, body):
        app = self.server.app
        if not hmac.compare_digest(self.headers.get("X-Token", ""), app.token):
            return self._send(403, {"error": "bad token"})
        fn = getattr(app, "api_" + name.replace("/", "_"), None)
        if not fn or not name.replace("_", "").isalnum():
            return self._send(404, {"error": "unknown endpoint"})
        if method == "POST" and body is None:
            body = {}
        try:
            self._send(200, fn(q, body))
        except ApiError as e:
            self._send(e.code, {"error": str(e), **e.extra})
        except Exception as e:
            self._send(500, {"error": f"{type(e).__name__}: {e}"})


def all_langs(include_extra=True):
    langs = dict(BUILTIN)
    if include_extra:
        langs.update(lang_mod.load_extra(LANG_DIR))
    return langs


def build_html(token, demo):
    langs = json.dumps(all_langs(not demo), ensure_ascii=False).replace("</", "<\\/")
    return (HTML.replace("@@TOKEN@@", token).replace("@@DEMO@@", "true" if demo else "false")
            .replace("@@VERSION@@", VERSION).replace("@@LANGS@@", langs))


def write_demo(path):
    Path(path).write_text(build_html("", True), encoding="utf-8")
    print(f"Wrote offline UI preview: {path}  (open it in any browser - sample data only, nothing is touched)")


def find_app_browser():
    """A Chromium-family browser that can open an 'app window' (no tabs / address bar).
    Microsoft Edge ships with Windows 10/11, so this normally needs nothing extra."""
    env = os.environ.get("SO_BROWSER")
    if env:
        return Path(env)
    cands = []
    if os.name == "nt":
        for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(var)
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                          Path(base) / "Google/Chrome/Application/chrome.exe",
                          Path(base) / "BraveSoftware/Brave-Browser/Application/brave.exe"]
    elif sys.platform == "darwin":
        for n in ("Microsoft Edge", "Google Chrome", "Brave Browser", "Chromium"):
            cands.append(Path(f"/Applications/{n}.app/Contents/MacOS/{n}"))
    else:
        for n in ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "chromium",
                  "chromium-browser", "brave-browser"):
            w = shutil.which(n)
            if w:
                cands.append(Path(w))
    return next((c for c in cands if c.exists()), None)


def open_app_window(url):
    """Open the UI in its own window (own browser profile so the process lives exactly as long as the window)."""
    exe = find_app_browser()
    if not exe:
        return None
    prof = so.APP_DIR / "webprofile"
    try:
        prof.mkdir(parents=True, exist_ok=True)
        return subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={prof}", "--no-first-run",
                                 "--no-default-browser-check", "--window-size=1280,860", "--disable-extensions"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except OSError:
        return None


def _instance_file():
    return so.APP_DIR / "instance.json"


def _request(port, token, name, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/{name}", headers={"X-Token": token, "Content-Type": "application/json"},
                                 data=None if body is None else json.dumps(body).encode(), method="GET" if body is None else "POST")
    with urllib.request.urlopen(req, timeout=2) as r:
        return r.status == 200


def start_background(port=0, keep=True):
    """Start the server in a daemon thread and return (server, app, url). Used by the Android app."""
    app = App(keep)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.app = app
    port = srv.server_address[1]
    srv.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, app, f"http://127.0.0.1:{port}/?t={app.token}"


def run_web(folder=None, port=0, open_browser=True, keep=False, window=True):
    for name in ("stdout", "stderr"):  # windowed .exe / pythonw have no console: printing must not crash
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))
    # --- one running copy only: a second launch just shows the existing window
    inst = so.load_json(_instance_file(), None)
    if inst:
        try:
            if _request(inst["port"], inst["token"], "ping"):
                if folder:
                    try:
                        _request(inst["port"], inst["token"], "addfolder", {"path": folder})
                    except Exception:
                        pass
                old_url = f"http://127.0.0.1:{inst['port']}/?t={inst['token']}"
                print("Smart Organizer is already running - opening its window.")
                if open_browser and not (window and open_app_window(old_url)):
                    webbrowser.open(old_url)
                return
        except Exception:
            pass  # stale file from a crash
    app = App(keep)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.app = app
    port = srv.server_address[1]
    srv.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if folder:
        try:
            app.api_addfolder({}, {"path": folder})
        except ApiError as e:
            print(f"(Folder ignored: {e})")
    url = f"http://127.0.0.1:{port}/?t={app.token}"
    try:
        so.save_json(_instance_file(), {"port": port, "token": app.token})
    except OSError:
        pass
    print(f"Smart Organizer is running:\n   {url}")

    def waiter(proc):
        t0 = time.time()
        proc.wait()
        if time.time() - t0 < 4:
            return  # browser handed the window to another instance: the heartbeat monitor decides instead
        app.watch_stop()  # closing the window quits the app (and stops watching)
        srv.shutdown()

    def launch():
        proc = open_app_window(url) if window else None
        if proc is None:
            webbrowser.open(url)
        else:
            threading.Thread(target=waiter, args=(proc,), daemon=True).start()

    if open_browser:
        threading.Timer(0.5, launch).start()

    def monitor():
        while True:
            time.sleep(5)
            if not app.keep and not app.w["on"] and time.time() - app.last_beat > 120:
                srv.shutdown()
                return

    threading.Thread(target=monitor, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.watch_stop()
        srv.server_close()
        cur = so.load_json(_instance_file(), {})
        if cur.get("token") == app.token:
            try:
                _instance_file().unlink()
            except OSError:
                pass


HTML = r"""<!doctype html>
<html lang="en" data-theme="auto"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Smart Organizer</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%236366f1'/%3E%3Cstop offset='1' stop-color='%23ec4899'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='64' height='64' rx='16' fill='url(%23g)'/%3E%3Cpath d='M32 14l5 13 13 5-13 5-5 13-5-13-13-5 13-5z' fill='white'/%3E%3C/svg%3E">
<style>
:root{--bg:#f4f5fb;--sf:#fff;--sf2:#f0f2fa;--tx:#171a2b;--mu:#667085;--bd:#e4e7f2;--pr:#6366f1;--pr2:#8b5cf6;--ok:#10b981;--wn:#f59e0b;--er:#ef4444;--sh:0 10px 30px rgba(40,50,110,.08);--grad:linear-gradient(135deg,#6366f1,#8b5cf6 55%,#ec4899)}
:root[data-theme=dark]{--bg:#0d0f1f;--sf:#161a2e;--sf2:#1e2340;--tx:#eceefa;--mu:#98a0c6;--bd:#2a2f52;--sh:0 10px 30px rgba(0,0,0,.4)}
@media(prefers-color-scheme:dark){:root[data-theme=auto]{--bg:#0d0f1f;--sf:#161a2e;--sf2:#1e2340;--tx:#eceefa;--mu:#98a0c6;--bd:#2a2f52;--sh:0 10px 30px rgba(0,0,0,.4)}}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans","Noto Sans Devanagari","Noto Sans Bengali","Noto Sans Arabic","Noto Sans SC","Microsoft YaHei",sans-serif}
button,input,select,textarea{font:inherit;color:inherit}
.app{display:grid;grid-template-columns:260px 1fr;min-height:100vh}
.side{position:sticky;top:0;height:100vh;padding:22px 16px;background:var(--sf);border-inline-end:1px solid var(--bd);display:flex;flex-direction:column;gap:6px}
.brand{display:flex;gap:12px;align-items:center;padding:4px 8px 18px}.brand b{display:block;font-size:16px;line-height:1.2}.brand small{color:var(--mu)}
.logo{width:42px;height:42px;border-radius:13px;background:var(--grad);display:grid;place-items:center;color:#fff;font-size:21px;box-shadow:0 8px 20px rgba(99,102,241,.4)}
.nav{display:flex;align-items:center;gap:12px;padding:11px 14px;border-radius:12px;border:0;background:none;cursor:pointer;color:var(--mu);font-weight:600;text-align:start;width:100%}
.nav:hover{background:var(--sf2);color:var(--tx)}.nav.on{background:var(--grad);color:#fff;box-shadow:0 8px 18px rgba(99,102,241,.35)}
.side-foot{margin-top:auto;display:flex;flex-direction:column;gap:10px}
.row2{display:flex;gap:8px}.pill-btn{flex:1;display:flex;gap:8px;align-items:center;justify-content:center;padding:9px 12px;border-radius:12px;border:1px solid var(--bd);background:var(--sf2);cursor:pointer;font-weight:600}
.icon-btn{width:42px;border-radius:12px;border:1px solid var(--bd);background:var(--sf2);cursor:pointer;font-size:17px}
.priv{margin:4px 6px;color:var(--mu);font-size:12px}.link{background:none;border:0;color:var(--mu);cursor:pointer;text-decoration:underline;font-size:12px;padding:0 6px;text-align:start}
.main{padding:28px 36px 90px;max-width:1080px;width:100%}
.top{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:20px;flex-wrap:wrap}
.top h1{margin:0;font-size:26px}.top p{margin:2px 0 0;color:var(--mu)}
.card{background:var(--sf);border:1px solid var(--bd);border-radius:20px;padding:22px;margin-bottom:18px;box-shadow:var(--sh)}
.card h3{margin:0 0 14px;font-size:17px;display:flex;align-items:center;gap:10px}
.card h3 i{width:26px;height:26px;border-radius:9px;background:var(--grad);color:#fff;display:grid;place-items:center;font-style:normal;font-size:13px}
.hero{background:var(--grad);color:#fff;border:0;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;inset-inline-end:-50px;top:-60px;width:220px;height:220px;border-radius:50%;background:rgba(255,255,255,.14)}
.hero h2{margin:0 0 12px;font-size:22px;max-width:640px;position:relative}
.badge{display:inline-flex;gap:6px;align-items:center;padding:6px 12px;border-radius:99px;background:rgba(255,255,255,.22);font-size:13px;font-weight:600;position:relative}
.muted{color:var(--mu)}.btn{border:0;border-radius:13px;padding:11px 18px;font-weight:700;cursor:pointer;display:inline-flex;gap:8px;align-items:center;justify-content:center;transition:.15s}
.btn.primary{background:var(--grad);color:#fff;box-shadow:0 8px 20px rgba(99,102,241,.4)}.btn.primary:hover{transform:translateY(-1px)}
.btn.ghost{background:var(--sf2);border:1px solid var(--bd)}.btn.danger{background:var(--er);color:#fff}.btn.sm{padding:7px 12px;font-size:13px}
.btn:disabled{opacity:.45;cursor:not-allowed;transform:none}
.chips{display:flex;flex-wrap:wrap;gap:10px}.chip{display:inline-flex;align-items:center;gap:8px;padding:9px 14px;border-radius:99px;background:var(--sf2);border:1px solid var(--bd);font-weight:600;max-width:100%}
.chip span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:340px}.chip button{border:0;background:none;cursor:pointer;color:var(--mu);font-size:15px}
.chip.add{border-style:dashed;cursor:pointer;color:var(--pr)}.chip.quick{cursor:pointer;color:var(--mu)}
.presets{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:12px}
.preset{text-align:start;padding:14px;border-radius:16px;border:1px solid var(--bd);background:var(--sf2);cursor:pointer}
.preset:hover{border-color:var(--pr);transform:translateY(-2px)}.preset b{display:block}.preset small{color:var(--mu)}.preset .e{font-size:22px}
.sec{margin:20px 0 8px;font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--mu);font-weight:700}
.opt{display:flex;align-items:center;gap:14px;padding:13px 14px;border:1px solid var(--bd);border-radius:15px;margin-bottom:9px;background:var(--sf)}
.opt.on{border-color:var(--pr);background:color-mix(in srgb,var(--pr) 7%,var(--sf))}
.opt .ic{font-size:20px;width:38px;height:38px;display:grid;place-items:center;border-radius:11px;background:var(--sf2)}
.opt .tx{flex:1;min-width:0}.opt .tx b{display:block}.opt .tx small{color:var(--mu);display:block}
.sub{margin-top:8px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px}
.sw{position:relative;width:46px;height:26px;flex:none}.sw input{opacity:0;width:0;height:0}
.sw span{position:absolute;inset:0;background:var(--bd);border-radius:99px;cursor:pointer;transition:.2s}
.sw span:before{content:"";position:absolute;width:20px;height:20px;inset-inline-start:3px;top:3px;background:#fff;border-radius:50%;transition:.2s;box-shadow:0 2px 6px rgba(0,0,0,.25)}
.sw input:checked+span{background:var(--grad)}.sw input:checked+span:before{inset-inline-start:23px}
.seg{display:flex;background:var(--sf2);border:1px solid var(--bd);border-radius:12px;padding:3px;gap:2px;flex-wrap:wrap}
.seg button{border:0;background:none;padding:7px 12px;border-radius:9px;cursor:pointer;font-weight:600;color:var(--mu)}.seg button.on{background:var(--sf);color:var(--tx);box-shadow:0 2px 8px rgba(0,0,0,.12)}
input[type=text],input[type=number],select,textarea{background:var(--sf2);border:1px solid var(--bd);border-radius:11px;padding:9px 12px;width:100%}
input[type=number]{width:84px}textarea{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;min-height:220px}
.actionbar{position:sticky;bottom:16px;display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;z-index:5;padding:14px 18px;border-radius:20px}
.pv-head{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:10px}.pv-tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.search{width:220px!important}
.grp{border:1px solid var(--bd);border-radius:14px;margin-bottom:10px;overflow:hidden}
.grp>summary{padding:11px 14px;background:var(--sf2);cursor:pointer;font-weight:700;display:flex;gap:10px;align-items:center;list-style:none}
.grp>summary .n{margin-inline-start:auto;color:var(--mu);font-weight:600}
.pr{display:flex;align-items:center;gap:12px;padding:8px 14px;border-top:1px solid var(--bd);cursor:pointer}.pr:hover{background:var(--sf2)}.pr .fn{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pr input{width:17px;height:17px;accent-color:var(--pr)}
.tag{font-size:11px;font-weight:700;padding:3px 9px;border-radius:99px;background:var(--sf2);color:var(--mu);text-transform:uppercase;letter-spacing:.03em}
.t-ai{background:#ede9fe;color:#6d28d9}.t-rule{background:#dbeafe;color:#1d4ed8}.t-dup{background:#fee2e2;color:#b91c1c}.t-old,.t-empty{background:#fef3c7;color:#b45309}.t-meta,.t-content,.t-pattern{background:#d1fae5;color:#047857}
.pv-foot{display:flex;justify-content:space-between;align-items:center;margin-top:14px;gap:10px;flex-wrap:wrap}
.note{background:var(--sf2);border:1px dashed var(--pr);border-radius:12px;padding:10px 14px;margin:10px 0}.empty{text-align:center;padding:36px;color:var(--mu);font-size:16px}
.sess summary{display:flex;gap:12px;align-items:center;cursor:pointer;list-style:none;flex-wrap:wrap}.sess summary::-webkit-details-marker{display:none}
.sess{padding:16px 20px}.when{font-weight:700}.pill{padding:3px 11px;border-radius:99px;font-size:12px;font-weight:700}.pill.applied{background:#d1fae5;color:#047857}.pill.undone{background:#fef3c7;color:#b45309}
.files{margin-top:12px;border-top:1px solid var(--bd)}.frow{display:flex;gap:12px;align-items:center;padding:8px 0;border-bottom:1px dashed var(--bd)}.frow .fn{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.frow small{color:var(--mu);max-width:42%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.field label{display:block;font-size:13px;color:var(--mu);margin-bottom:4px;font-weight:600}
.langs{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}.langs button{padding:10px;border-radius:12px;border:1px solid var(--bd);background:var(--sf2);cursor:pointer;font-weight:600}.langs button.on{background:var(--grad);color:#fff;border:0}
.dep{display:flex;gap:10px;align-items:center;padding:7px 0}.ok{color:var(--ok)}.bad{color:var(--er)}
.bar{height:10px;border-radius:99px;background:var(--sf2);overflow:hidden}.bar i{display:block;height:100%;background:var(--grad);border-radius:99px}
.rep{display:grid;grid-template-columns:120px 1fr 120px;gap:12px;align-items:center;margin:7px 0}
.ov{position:fixed;inset:0;background:rgba(10,12,30,.55);display:grid;place-items:center;z-index:50;padding:20px;backdrop-filter:blur(4px)}
.md{background:var(--sf);border:1px solid var(--bd);border-radius:22px;padding:24px;width:min(560px,100%);max-height:86vh;overflow:auto;box-shadow:0 30px 80px rgba(0,0,0,.4)}
.md h3{margin:0 0 12px}.md .acts{display:flex;gap:10px;justify-content:flex-end;margin-top:18px;flex-wrap:wrap}.md pre{white-space:pre-wrap;font:inherit;margin:0}
.dirs{max-height:300px;overflow:auto;border:1px solid var(--bd);border-radius:12px;margin:10px 0}.dirs button{display:block;width:100%;text-align:start;padding:9px 14px;border:0;border-bottom:1px solid var(--bd);background:none;cursor:pointer}.dirs button:hover{background:var(--sf2)}
.toast{position:fixed;inset-inline-end:22px;bottom:22px;z-index:60;display:flex;flex-direction:column;gap:10px}.toast div{background:var(--tx);color:var(--bg);padding:13px 18px;border-radius:14px;box-shadow:0 12px 30px rgba(0,0,0,.35);display:flex;gap:14px;align-items:center;max-width:420px;animation:up .25s}
.toast div.e{background:var(--er);color:#fff}.toast div.w{background:var(--wn);color:#241a00}.toast button{background:rgba(255,255,255,.2);border:0;border-radius:9px;padding:6px 12px;color:inherit;font-weight:700;cursor:pointer}
@keyframes up{from{transform:translateY(12px);opacity:0}}
.spin{width:38px;height:38px;border-radius:50%;border:4px solid var(--bd);border-top-color:var(--pr);animation:sp 0.8s linear infinite;margin:0 auto 12px}@keyframes sp{to{transform:rotate(360deg)}}
.langmenu{position:fixed;z-index:70;background:var(--sf);border:1px solid var(--bd);border-radius:16px;box-shadow:0 20px 50px rgba(0,0,0,.3);padding:8px;width:220px;max-height:70vh;overflow:auto}
.langmenu button{display:flex;justify-content:space-between;width:100%;border:0;background:none;padding:9px 12px;border-radius:10px;cursor:pointer;text-align:start;font-weight:600}.langmenu button:hover{background:var(--sf2)}.langmenu button.on{color:var(--pr)}
.mob-only{display:none}
@media(max-width:860px){
.app{display:block}
.side{position:fixed;inset:auto 0 0 0;top:auto;height:auto;flex-direction:row;padding:6px 8px calc(6px + env(safe-area-inset-bottom,0px));gap:4px;border-inline-end:0;border-top:1px solid var(--bd);z-index:40;justify-content:space-around}
.side .brand,.side-foot{display:none}
.nav{flex:1;flex-direction:column;gap:2px;padding:7px 6px;font-size:12px;align-items:center;justify-content:center;text-align:center}
.mob-only{display:inline-flex;align-items:center;justify-content:center}
.main{padding:14px 12px calc(100px + env(safe-area-inset-bottom,0px))}
.top h1{font-size:22px}.top{margin-bottom:12px}
.hero h2{font-size:18px}.card{padding:16px;border-radius:18px}
.presets{grid-template-columns:1fr 1fr}.preset small{display:none}
.actionbar{bottom:calc(74px + env(safe-area-inset-bottom,0px));padding:10px;flex-direction:column-reverse;align-items:stretch;gap:8px}.actionbar .row2{width:100%}.actionbar .btn{flex:1;padding:10px 6px;font-size:14px;white-space:nowrap}
.btn,.icon-btn{min-height:44px}.icon-btn{width:44px}.search{width:100%!important}.pv-tools{width:100%}
.rep{grid-template-columns:90px 1fr 80px}.opt{padding:11px}.frow small{display:none}.chip span{max-width:190px}
.toast{inset-inline:12px;bottom:calc(150px + env(safe-area-inset-bottom,0px))}.toast div{max-width:none}
}
</style></head><body>
<div id="app" class="app"></div><div id="modal-root"></div><div id="toast-root" class="toast"></div>
<script>
window.__TOKEN__="@@TOKEN@@";window.__DEMO__=@@DEMO@@;window.__LANGS__=@@LANGS@@;window.__VERSION__="@@VERSION@@";
(()=>{
const LANGS=window.__LANGS__,TOKEN=window.__TOKEN__,VER=window.__VERSION__,DEMO=window.__DEMO__||location.protocol==='file:';
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const lsGet=k=>{try{return localStorage.getItem(k)}catch(e){return null}},lsSet=(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}};
let L='en',S={folders:[],quick:[],history:{},watch:{on:false},deps:{},ai:{providers:[]},data_dir:'',trash_size:0,theme:'auto',version:VER};
let page='organize',P=null,H=null,R=null,AIF={},AIM=[],AIS='',unchecked=new Set(),filter='',RP=null;
const O={by_type:false,keep_together:false,subs:'leave',date:'none',patterns:false,metadata:false,content:false,rules:false,ai:false,duplicates:false,dup_trash:false,clean_empty:false,clean_old:false,old_days:30,verify:false,exclude:''};
const t=(k,p)=>{let s=(LANGS[L]&&LANGS[L][k]!=null)?LANGS[L][k]:(LANGS.en[k]!=null?LANGS.en[k]:k);if(p)for(const x in p)s=s.split('{'+x+'}').join(p[x]);return s};
const fmtSize=n=>{const u=['B','KB','MB','GB','TB'];let i=0;n=+n||0;while(n>=1024&&i<4){n/=1024;i++}return (i?n.toFixed(1):n)+' '+u[i]};
const fmtDate=s=>{try{return new Date(s).toLocaleString(L==='hinglish'?'en-IN':(L.length<=5?L:undefined),{dateStyle:'medium',timeStyle:'short'})}catch(e){return s}};
const PRESETS={tidy:['🧹',{by_type:1,keep_together:1}],deep:['🧼',{by_type:1,keep_together:1,duplicates:1,clean_empty:1}],media:['📸',{by_type:1,keep_together:1,patterns:1,metadata:1,date:'month'}],docs:['📄',{by_type:1,keep_together:1,content:1}]};

/* ---------- api ---------- */
async function api(path,body){
  if(DEMO)return demoApi(path,body);
  try{const r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers:{'X-Token':TOKEN,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
    const j=await r.json();if(!r.ok&&!j.error)j.error='HTTP '+r.status;return j}catch(e){return{error:'__offline__'}}}
async function waitJob(id,onp){for(;;){const j=await api('job?id='+encodeURIComponent(id));if(j.error)return{state:'error',error:j.error};if(onp)onp(j);if(j.state!=='running')return j;await sleep(300)}}
const payload=()=>({...O,folders:S.folders,plan_id:P&&P.id});
const anyOpt=()=>['by_type','patterns','metadata','content','rules','ai','duplicates','clean_empty','clean_old'].some(k=>O[k])||O.subs==='move';

/* ---------- ui helpers ---------- */
function toast(msg,o={}){const el=document.createElement('div');if(o.kind==='error')el.className='e';if(o.kind==='warn')el.className='w';el.innerHTML=`<span>${esc(msg)}</span>`;
  if(o.action){const b=document.createElement('button');b.textContent=o.action.label;b.onclick=()=>{el.remove();o.action.fn()};el.appendChild(b)}
  $('#toast-root').appendChild(el);setTimeout(()=>el.remove(),o.ms||8000)}
const fail=m=>m==='__offline__'?toast(t('offline'),{kind:'error'}):toast(m,{kind:'error'});
function modal(html,acts){closeModal();const o=document.createElement('div');o.className='ov';o.id='ov';o.innerHTML=`<div class="md">${html}<div class="acts">${(acts||[]).map((a,i)=>`<button class="btn ${a.cls||'ghost'}" data-mi="${i}">${esc(a.label)}</button>`).join('')}</div></div>`;
  o.addEventListener('click',e=>{const b=e.target.closest('[data-mi]');if(b){const a=acts[+b.dataset.mi];if(a.fn)a.fn();if(!a.keep)closeModal()}});$('#modal-root').appendChild(o);return o}
const closeModal=()=>{$('#modal-root').innerHTML=''};
const confirmBox=(msg,title)=>new Promise(res=>modal(`<h3>${esc(title||t('confirm_title'))}</h3><pre>${esc(msg)}</pre>`,[{label:t('cancel'),fn:()=>res(false)},{label:t('ok'),cls:'primary',fn:()=>res(true)}]));
function busy(msg){modal(`<div style="text-align:center;padding:10px 30px"><div class="spin"></div><b>${esc(msg)}</b><div class="bar" style="margin-top:14px"><i id="bz" style="width:6%"></i></div></div>`,[])}
const busyPct=j=>{const b=$('#bz');if(b&&j.progress&&j.progress[1])b.style.width=Math.max(6,Math.round(100*j.progress[0]/j.progress[1]))+'%'};

/* ---------- views ---------- */
const nav=(id,ic,l)=>`<button class="nav ${page===id?'on':''}" data-act="page" data-p="${id}"><span>${ic}</span>${esc(l)}</button>`;
const themeIcon=()=>({auto:'🖥️',light:'☀️',dark:'🌙'}[S.theme||'auto']);
function sidebar(){return `<aside class="side"><div class="brand"><div class="logo">✦</div><div><b>${esc(t('app'))}</b><small>v${esc(VER)}</small></div></div>
${nav('organize','✨',t('nav_organize'))}${nav('history','🕘',t('nav_history'))}${nav('settings','⚙️',t('nav_settings'))}
<div class="side-foot"><div class="row2"><button class="pill-btn langbtn" data-act="langmenu" id="langbtn"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.500 0 18M12 3c-3 3.5-3 14.500 0 18"/></svg><span>${esc(LANGS[L]._name)}</span></button><button class="icon-btn" data-act="theme" title="${esc(t('theme'))}">${themeIcon()}</button></div>
<p class="priv">🔒 ${esc(t('privacy'))}</p>${S.android?'':`<button class="link" data-act="quit">${esc(t('quit'))}</button>`}</div></aside>`}
function topbar(){const T={organize:t('nav_organize'),history:t('hist_title'),settings:t('nav_settings')}[page];const h=S.history||{};
  return `<header class="top"><div><h1>${esc(T)}</h1></div><div class="row2"><button class="icon-btn mob-only langbtn" data-act="langmenu" title="${esc(t('language'))}">🌐</button><button class="icon-btn mob-only" data-act="theme" title="${esc(t('theme'))}">${themeIcon()}</button><button class="btn ghost" data-act="undo" ${h.can_undo?'':'disabled'}>↩ ${esc(t('undo'))}</button><button class="btn ghost" data-act="redo" ${h.can_redo?'':'disabled'}>↪ ${esc(t('redo'))}</button></div></header>`}
function foldersHtml(){const q=(S.quick||[]).filter(f=>!S.folders.includes(f));
  return `<div class="chips">${S.folders.map((f,i)=>`<div class="chip">📁<span title="${esc(f)}">${esc(f)}</span><button data-act="rmfolder" data-i="${i}">✕</button></div>`).join('')}<button class="chip add" data-act="addfolder">＋ ${esc(t('add_folder'))}</button>${q.map(f=>`<button class="chip quick" data-act="quick" data-f="${esc(f)}">＋ ${esc(f.split(/[\\/]/).pop())}</button>`).join('')}</div>${S.folders.length?'':`<p class="muted">${esc(t('no_folders'))}</p>`}`}
const row=(k,ic,l,d,extra)=>`<div class="opt ${O[k]?'on':''}"><div class="ic">${ic}</div><div class="tx"><b>${esc(l)}</b><small>${esc(d)}</small>${extra||''}</div><label class="sw"><input type="checkbox" data-opt="${k}" ${O[k]?'checked':''}><span></span></label></div>`;
const seg=(k,ic,l,vals)=>`<div class="opt"><div class="ic">${ic}</div><div class="tx"><b>${esc(l)}</b></div><div class="seg">${vals.map(([v,lab])=>`<button class="${O[k]===v?'on':''}" data-act="seg" data-k="${k}" data-v="${v}">${esc(lab)}</button>`).join('')}</div></div>`;
function optionsHtml(){const ai=S.ai||{};
  return `<div class="sec">${esc(t('sec_sort'))}</div>${row('by_type','🗂️',t('o_type'),t('o_type_d'))}${row('keep_together','🔗',t('o_together'),t('o_together_d'))}
${seg('subs','📂',t('o_subs'),[['leave',t('o_subs_leave')],['move',t('o_subs_move')],['inside',t('o_subs_inside')]])}${seg('date','📅',t('o_date'),[['none',t('o_date_none')],['year',t('o_date_year')],['month',t('o_date_month')]])}
<div class="sec">${esc(t('sec_smart'))}</div>${row('patterns','📱',t('o_patterns'),t('o_patterns_d'))}${row('metadata','🎞️',t('o_meta'),t('o_meta_d'))}${row('content','🔍',t('o_content'),t('o_content_d'))}
${row('rules','📐',t('o_rules'),t('o_rules_d'),O.rules?`<div class="sub"><button class="link" data-act="goto" data-p="settings">⚙ ${esc(t('set_rules'))}</button></div>`:'')}
${row('ai','🤖',t('o_ai'),t('o_ai_d'),(!ai.ready)?`<div class="sub"><button class="link" data-act="goto" data-p="settings">${esc(t('o_ai_setup'))} →</button></div>`:'')}
<div class="sec">${esc(t('sec_clean'))}</div>${row('duplicates','👯',t('o_dups'),t('o_dups_d'),O.duplicates?`<div class="sub"><label><input type="checkbox" data-opt="dup_trash" ${O.dup_trash?'checked':''}> ${esc(t('o_dups_trash'))}</label></div>`:'')}
${row('clean_empty','🧹',t('o_empty'),t('o_empty_d'))}${row('clean_old','🕰️',t('o_old'),t('o_old_d')+' '+O.old_days+' '+t('days'),O.clean_old?`<div class="sub">${esc(t('o_old_d'))} <input type="number" min="1" id="old_days" value="${O.old_days}"> ${esc(t('days'))}</div>`:'')}
<div class="sec">${esc(t('sec_safe'))}</div>${row('verify','✅',t('o_verify'),t('o_verify_d'))}
<div class="opt"><div class="ic">🚫</div><div class="tx"><b>${esc(t('o_exclude'))}</b><input type="text" id="exclude" placeholder="${esc(t('o_exclude_ph'))}" value="${esc(O.exclude)}" style="margin-top:6px"></div></div>`}
function organizePage(){const w=S.watch||{};
  return `<section class="card hero"><h2>${esc(t('tagline'))}</h2><span class="badge">🔒 ${esc(t('safe_badge'))}</span></section>
<section class="card"><h3><i>1</i>${esc(t('step1'))}</h3>${foldersHtml()}</section>
<section class="card"><h3><i>2</i>${esc(t('step2'))}</h3><div class="sec" style="margin-top:0">${esc(t('presets'))}</div>
<div class="presets">${Object.entries(PRESETS).map(([k,[e]])=>`<button class="preset" data-act="preset" data-k="${k}"><span class="e">${e}</span><b>${esc(t('p_'+k))}</b><small>${esc(t('p_'+k+'_d'))}</small></button>`).join('')}</div>
<p class="muted" style="margin:6px 0 0">${esc(t('nothing_default'))}</p>${optionsHtml()}</section>
<div class="card actionbar"><div class="row2">${S.android?'':`<button class="btn ${w.on?'danger':'ghost'}" data-act="watch">${w.on?'⏹ '+esc(t('watch_stop')):'👀 '+esc(t('watch_start'))}</button>`}<button class="btn ghost" data-act="report">📊 ${esc(t('report'))}</button></div>
<div class="row2"><button class="btn ghost" data-act="now">⚡ ${esc(t('btn_now'))}</button><button class="btn primary" data-act="preview">👁 ${esc(t('btn_preview'))}</button></div></div>
<section id="preview">${previewHtml()}</section>`}
function groupsOf(){const g=new Map();const multi=P.roots>1;for(const e of P.entries){if(filter&&!e.name.toLowerCase().includes(filter.toLowerCase()))continue;
  const key=e.kind==='trash'?'🗑 '+t('to_trash'):e.kind==='rmdir'?'🧹 '+t('tg_empty'):'📁 '+(multi?e.root+'/':'')+e.to;if(!g.has(key))g.set(key,[]);g.get(key).push(e)}return g}
function pvList(){let h='';for(const[k,es]of groupsOf()){h+=`<details class="grp" open><summary>${esc(k)}<span class="n">${es.length}</span></summary>${es.map(e=>`<label class="pr"><input type="checkbox" data-gid="${e.gid}" ${unchecked.has(e.gid)?'':'checked'}><span class="fn">${esc(e.name)}</span>${e.group?`<span title="${esc(e.why)}">🔗</span>`:''}<span class="tag t-${e.tag}" title="${esc(e.why)}">${esc(t('tg_'+e.tag))}</span></label>`).join('')}</details>`}return h}
const pvSum=()=>{const sel=P.entries.filter(e=>!unchecked.has(e.gid)).length;return t('summary',{n:sel,m:P.entries.length})};
function previewHtml(){if(!P)return '';if(!P.entries.length)return `<div class="card empty">✔ ${esc(t('nothing_todo'))}</div>`;
  return `<div class="card"><div class="pv-head"><h3 style="margin:0"><i>3</i>${esc(t('step3'))}</h3><div class="pv-tools"><input type="text" class="search" id="flt" placeholder="${esc(t('filter_ph'))}" value="${esc(filter)}"><button class="btn ghost sm" data-act="selall">${esc(t('sel_all'))}</button><button class="btn ghost sm" data-act="selnone">${esc(t('sel_none'))}</button></div></div>
<div id="pvlist">${pvList()}</div><div class="pv-foot"><span class="muted" id="pvsum">${esc(pvSum())}</span><button class="btn primary" data-act="apply">✔ ${esc(t('btn_apply'))}</button></div></div>`}
function historyPage(){if(!H)return `<div class="card empty">${esc(t('working'))}</div>`;if(!H.sessions.length)return `<div class="card empty">🕘 ${esc(t('hist_empty'))}</div>`;
  return `<p class="muted">${esc(t('hist_note'))}</p>`+H.sessions.map(s=>`<details class="card sess"><summary><span class="when">${esc(fmtDate(s.time))}</span><span class="pill ${s.state}">${esc(t(s.state==='applied'?'hist_applied':'hist_undone'))}</span><span class="muted">${esc(t('hist_moves',{n:s.n}))}</span><span class="muted">${esc(s.label)}</span></summary><div class="files">${s.moves.map(m=>`<div class="frow"><span class="fn">${esc(m.name)}</span><small title="${esc(m.dst)}">${esc(m.dst)}</small><button class="btn ghost sm" data-act="toggle" data-si="${s.si}" data-oi="${m.oi}" ${s.state==='undone'?'disabled':''}>${esc(m.restored?t('hist_putback'):t('hist_restore'))}</button></div>`).join('')}${s.n>s.moves.length?'<p class="muted">…</p>':''}</div></details>`).join('')}
function settingsPage(){const ai=AIF,pr=(S.ai.providers||[]),cur=pr.find(p=>p.id===ai.provider)||{};
  return `<section class="card"><h3>🌐 ${esc(t('set_lang'))}</h3><div class="langs">${Object.keys(LANGS).map(c=>`<button class="${c===L?'on':''}" data-act="lang" data-c="${esc(c)}">${esc(LANGS[c]._name)}</button>`).join('')}</div>
<div class="sec">${esc(t('theme'))}</div><div class="seg" style="width:max-content">${['auto','light','dark'].map(x=>`<button class="${(S.theme||'auto')===x?'on':''}" data-act="settheme" data-v="${x}">${{auto:'🖥️',light:'☀️',dark:'🌙'}[x]} ${x}</button>`).join('')}</div>
<div class="sec">${esc(t('lang_ai_title'))}</div><div class="row2"><input type="text" id="langname" placeholder="${esc(t('lang_ai_ph'))}" ${S.ai.ready?'':'disabled'}><button class="btn ghost" data-act="langai" ${S.ai.ready?'':'disabled'}>✨ ${esc(t('lang_ai_btn'))}</button></div></section>
<section class="card"><h3>🤖 ${esc(t('set_ai'))}</h3><div class="grid2"><div class="field"><label>${esc(t('ai_provider'))}</label><select data-ai="provider">${pr.map(p=>`<option value="${p.id}" ${p.id===ai.provider?'selected':''}>${esc(p.label)}</option>`).join('')}</select></div>
<div class="field"><label>${esc(t('ai_base'))}</label><input type="text" data-ai="base" placeholder="${esc(cur.base||'')}" value="${esc(ai.base)}"></div>
<div class="field"><label>${esc(t('ai_model'))}</label><input type="text" data-ai="model" list="mdl" placeholder="${esc(t('ai_auto'))}" value="${esc(ai.model)}"><datalist id="mdl">${AIM.map(m=>`<option value="${esc(m)}">`).join('')}</datalist></div>
<div class="field"><label>${esc(t('ai_key'))} ${cur.env?'('+esc(cur.env)+')':''}</label><input type="text" data-ai="key" autocomplete="off" placeholder="${S.ai.has_key?'••••••••':''}" value="${esc(ai.key||'')}"></div></div>
<p class="muted" style="font-size:13px">${esc(t('ai_key_hint'))}</p><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" data-ai="excerpts" ${ai.excerpts?'checked':''}> ${esc(t('ai_excerpts'))}</label><p class="muted" style="font-size:13px">🔒 ${esc(t('ai_privacy'))}</p>
<div class="row2" style="flex-wrap:wrap"><button class="btn ghost" data-act="aifetch">${esc(t('ai_fetch'))}</button><button class="btn ghost" data-act="aitest">${esc(t('ai_test'))}</button><button class="btn primary" data-act="aisave">${esc(t('save'))}</button></div><pre class="muted" style="white-space:pre-wrap;margin:10px 0 0">${esc(AIS)}</pre></section>
<section class="card"><h3>📐 ${esc(t('set_rules'))}</h3><p class="muted">${esc(t('rules_help'))}</p><textarea id="rules_text" spellcheck="false">${esc(R?R.text:'')}</textarea><div style="margin-top:10px"><button class="btn primary" data-act="rulessave">${esc(t('save'))}</button></div></section>
<section class="card"><h3>🧩 ${esc(t('set_helpers'))}</h3><p class="muted">${esc(t('helpers_d'))}</p>${Object.entries(S.deps||{}).map(([k,v])=>`<div class="dep"><b class="${v.ok?'ok':'bad'}">${v.ok?'✔':'✘'}</b><b>${esc(k)}</b><span class="muted">${esc(v.what)}</span></div>`).join('')}
<div class="row2" style="margin-top:10px"><button class="btn ghost" data-act="depsinstall">${esc(t('install_missing'))}</button><button class="btn ghost" data-act="depsremove">${esc(t('remove_helpers'))}</button></div></section>
<section class="card"><h3>💾 ${esc(t('set_data'))}</h3><p class="muted">${esc(t('data_where'))}:<br><code>${esc(S.data_dir)}</code></p>${S.portable?`<div class="note">💼 ${esc(t('portable_note'))}</div>`:''}<p>⚠️ ${esc(t('data_warn'))}</p>
${S.android?'':`<div class="row2" style="flex-wrap:wrap"><button class="btn ghost" data-act="opendata">📂 ${esc(t('open_data'))}</button></div>`}
<div class="sec">${esc(t('backup_to'))}</div><div class="row2"><input type="text" id="bk_dest" value="${esc(S.backup_default||'')}"><button class="btn primary" data-act="backup">${esc(t('backup_now'))}</button></div>
<div class="sec" style="color:var(--er)">${esc(t('danger'))}</div><div class="opt" style="border-color:var(--er)"><div class="tx"><b>🗑 ${esc(t('empty_trash'))} (${esc(fmtSize(S.trash_size))})</b><small>${esc(t('empty_trash_d'))}</small></div><button class="btn danger sm" data-act="emptytrash">${esc(t('empty_trash'))}</button></div></section>`}

/* ---------- first-run wizard ---------- */
const WZ={folders:null};
function showWizard(){
  if(!WZ.folders){const base=[...new Set([...(S.quick||[]),...S.folders])];WZ.folders=Object.fromEntries(base.map(f=>[f,/Downloads$/i.test(f)||S.folders.includes(f)]))}
  modal(`<h3>✦ ${esc(t('wz_title'))}</h3><p class="muted">${esc(t('wz_sub'))}</p><div class="sec">${esc(t('wz_lang'))}</div><div class="langs">${Object.keys(LANGS).map(c=>`<button class="${c===L?'on':''}" data-act="wzlang" data-c="${esc(c)}">${esc(LANGS[c]._name)}</button>`).join('')}</div>
  <div class="sec">${esc(t('wz_folders'))}</div>${Object.keys(WZ.folders).map(f=>`<label class="dep"><input type="checkbox" data-wz="${esc(f)}" ${WZ.folders[f]?'checked':''}> 📁 ${esc(f)}</label>`).join('')}<p class="muted" style="margin-top:12px">🔒 ${esc(t('privacy'))}</p>`,
  [{label:t('wz_finish'),cls:'primary',fn:finishWizard}])}
async function finishWizard(){const folders=Object.keys(WZ.folders).filter(f=>WZ.folders[f]);const r=await api('onboard',{lang:L,folders});if(r.error)return fail(r.error);S.folders=r.folders;S.first_run=false;render()}

/* ---------- render ---------- */
function render(){const y=window.scrollY;document.documentElement.lang=L;document.documentElement.dir=LANGS[L]._dir||'ltr';document.documentElement.dataset.theme=S.theme||'auto';document.title=t('app');
  $('#app').innerHTML=sidebar()+`<main class="main">${topbar()}${page==='organize'?organizePage():page==='history'?historyPage():settingsPage()}</main>`;window.scrollTo(0,y)}
function setLang(c){if(!LANGS[c])return;L=c;lsSet('so_lang',c);api('config',{lang:c});render()}
async function loadHistory(){H=null;render();H=await api('history');render()}
async function loadSettings(){R=await api('rules');const a=S.ai;AIF={provider:a.provider,base:a.base,model:a.model,key:'',excerpts:a.excerpts};render()}
async function refresh(){const s=await api('state');if(!s.error){S={...S,...s}}}
async function goPage(p){page=p;if(p==='history')await loadHistory();else if(p==='settings')await loadSettings();else render()}

/* ---------- flows ---------- */
async function doPreview(thenApply){
  if(!S.folders.length)return toast(t('need_folder'),{kind:'warn'});if(!anyOpt())return toast(t('need_option'),{kind:'warn'});
  busy(t('working'));let r=await api('preview',payload());
  if(r.need_deps){closeModal();const ok=await confirmBox(t('install_ask')+'\n\n'+r.need_deps.map(d=>'• '+d.name+' — '+d.what).join('\n'));
    if(ok){busy(t('working'));const jj=await api('deps_install',{names:r.need_deps.map(d=>d.name)});await waitJob(jj.job,busyPct);await refresh()}else busy(t('working'));
    r=await api('preview',{...payload(),skip_deps:!ok})}
  if(r.error){closeModal();fail(r.error);if(r.goto==='ai')goPage('settings');return}
  const j=await waitJob(r.job,busyPct);closeModal();if(j.state==='error')return fail(j.error);
  P={id:j.result.plan_id,entries:j.result.entries,roots:j.result.roots};unchecked=new Set();filter='';render();
  if(thenApply&&P.entries.length)await doApply();else if(P.entries.length)document.getElementById('preview').scrollIntoView({behavior:'smooth'})}
async function doApply(){
  const sel=P.entries.filter(e=>!unchecked.has(e.gid)).length;if(!sel)return;
  if(sel>200&&!await confirmBox(t('confirm_many',{n:sel})))return;
  busy(t('working'));const r=await api('apply',{plan_id:P.id,unchecked:[...unchecked]});if(r.error){closeModal();return fail(r.error)}
  const j=await waitJob(r.job,busyPct);closeModal();if(j.state==='error')return fail(j.error);
  P=null;await refresh();render();toast(t('done',{n:j.result.moved}),{action:{label:'↩ '+t('undo'),fn:doUndo},ms:12000})}
async function doUndo(){const r=await api('undo',{});if(r.error)return fail(r.error);S.history=r.history;await refresh();if(page==='history')await loadHistory();else render();toast(r.done||r.skipped?t('undone',{n:r.done}):t('nothing_undo'),{ms:6000})}
async function doRedo(){const r=await api('redo',{});if(r.error)return fail(r.error);S.history=r.history;await refresh();if(page==='history')await loadHistory();else render();toast(r.done?t('redone'):t('nothing_undo'),{ms:5000})}
async function openPicker(path){const d=await api('ls?path='+encodeURIComponent(path||''));if(d.error)return fail(d.error);RP=d;
  modal(`<h3>${esc(t('pick_folder'))}</h3><input type="text" id="pk_path" value="${esc(d.path)}" placeholder="${esc(t('path_ph'))}"><div class="dirs">${d.parent?`<button data-pk="${esc(d.parent)}">⬆ ..</button>`:''}${(d.roots||[]).map(r=>`<button data-pk="${esc(r)}">💽 ${esc(r)}</button>`).join('')}${d.dirs.map(n=>`<button data-pk="${esc(d.path.replace(/[\\/]$/,'')+d.sep+n)}">📁 ${esc(n)}</button>`).join('')}</div>`,
   [{label:t('cancel')},{label:t('use_folder'),cls:'primary',fn:async()=>{const p=$('#pk_path').value;const r=await api('addfolder',{path:p});if(r.error)return fail(r.error);S.folders=r.folders;render()}}]);}

/* ---------- events ---------- */
document.addEventListener('click',async e=>{
  const pk=e.target.closest('[data-pk]');if(pk){openPicker(pk.dataset.pk);return}
  if(!e.target.closest('.langmenu')&&!e.target.closest('.langbtn'))$$('.langmenu').forEach(x=>x.remove());
  const a=e.target.closest('[data-act]');if(!a)return;const d=a.dataset;
  switch(d.act){
   case'page':goPage(d.p);break;case'goto':goPage(d.p);break;
   case'undo':doUndo();break;case'redo':doRedo();break;
   case'langmenu':{const r=a.getBoundingClientRect();const m=document.createElement('div');m.className='langmenu';m.style.left=Math.min(Math.max(8,r.left),innerWidth-232)+'px';if(r.top>innerHeight/2)m.style.bottom=(innerHeight-r.top+8)+'px';else m.style.top=(r.bottom+8)+'px';m.innerHTML=Object.keys(LANGS).map(c=>`<button class="${c===L?'on':''}" data-act="lang" data-c="${esc(c)}">${esc(LANGS[c]._name)}<span>${c===L?'✓':''}</span></button>`).join('');document.body.appendChild(m);break}
   case'wzlang':setLang(d.c);showWizard();break;
   case'lang':$$('.langmenu').forEach(x=>x.remove());setLang(d.c);break;
   case'theme':{const o=['auto','light','dark'];S.theme=o[(o.indexOf(S.theme||'auto')+1)%3];api('config',{theme:S.theme});render();break}
   case'settheme':S.theme=d.v;api('config',{theme:d.v});render();break;
   case'addfolder':openPicker('');break;
   case'quick':{const r=await api('addfolder',{path:d.f});if(r.error)fail(r.error);else{S.folders=r.folders;render()}break}
   case'rmfolder':S.folders.splice(+d.i,1);api('config',{folders:S.folders});render();break;
   case'preset':{const[,c]=PRESETS[d.k];Object.assign(O,{by_type:false,keep_together:false,patterns:false,metadata:false,content:false,rules:false,ai:false,duplicates:false,clean_empty:false,clean_old:false,date:'none',subs:'leave'});for(const k in c)O[k]=c[k]===1?true:c[k];render();break}
   case'seg':O[d.k]=d.v;render();break;
   case'preview':doPreview(false);break;case'now':doPreview(true);break;case'apply':doApply();break;
   case'selall':unchecked=new Set();$('#pvlist').innerHTML=pvList();$('#pvsum').textContent=pvSum();break;
   case'selnone':unchecked=new Set(P.entries.map(x=>x.gid));$('#pvlist').innerHTML=pvList();$('#pvsum').textContent=pvSum();break;
   case'watch':{const on=!(S.watch&&S.watch.on);if(on&&(!S.folders.length||!anyOpt()))return toast(S.folders.length?t('need_option'):t('need_folder'),{kind:'warn'});const r=await api('watch',{...payload(),on});if(r.error)return fail(r.error);S.watch=r.watch;render();if(on)toast('👀 '+t('watch_d'),{ms:6000});break}
   case'report':{if(!S.folders.length)return toast(t('need_folder'),{kind:'warn'});busy(t('working'));const r=await api('report',{folders:S.folders});closeModal();if(r.error)return fail(r.error);
     modal(`<h3>📊 ${esc(t('report'))}</h3>`+r.folders.map(f=>{const mx=Math.max(1,...f.cats.map(c=>c.size));return `<p><b>${esc(f.path)}</b><br><span class="muted">${esc(t('report_total'))}: ${fmtSize(f.total)} · ${esc(t('report_files',{n:f.count}))}</span></p>${f.cats.map(c=>`<div class="rep"><span>${esc(c.name)}</span><div class="bar"><i style="width:${Math.max(2,100*c.size/mx)}%"></i></div><span class="muted">${fmtSize(c.size)}</span></div>`).join('')}<p class="sec">${esc(t('report_largest'))}</p>${f.largest.map(x=>`<div class="rep" style="grid-template-columns:1fr 90px"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(x.path)}</span><span class="muted">${fmtSize(x.size)}</span></div>`).join('')}`}).join(''),[{label:t('close'),cls:'primary'}]);break}
   case'toggle':{const r=await api('toggle',{si:+d.si,oi:+d.oi});if(r.error)return fail(r.error);S.history=r.history;await loadHistory();break}
   case'aifetch':{const r=await api('ai_models',{...AIF});AIS=r.error?('✘ '+r.error):('✔ '+r.models.length+' · '+(r.picked||''));if(!r.error){AIM=r.models;if(!AIF.model&&r.picked)AIF.model=r.picked}render();break}
   case'aitest':{AIS='…';render();const r=await api('ai_test',{...AIF});AIS=r.error||r.message;render();break}
   case'aisave':{const r=await api('ai_save',{...AIF});if(r.error)return fail(r.error);S.ai=r.ai;AIF.key='';render();toast(t('saved'),{ms:3000});break}
   case'rulessave':{const r=await api('rules',{text:$('#rules_text').value});if(r.error)fail(r.error);else toast(t('saved'),{ms:3000});break}
   case'depsinstall':{busy(t('working'));const need=Object.entries(S.deps).filter(([k,v])=>!v.ok).map(([k])=>k);const r=await api('deps_install',{names:need});await waitJob(r.job,busyPct);closeModal();await refresh();render();break}
   case'depsremove':await api('deps_remove',{});await refresh();render();break;
   case'opendata':api('open_data',{});break;
   case'backup':{const r=await api('backup',{dest:$('#bk_dest').value});if(r.error)fail(r.error);else toast(t('backup_done')+': '+r.path,{ms:10000});break}
   case'emptytrash':{if(await confirmBox(t('empty_trash_confirm',{size:fmtSize(S.trash_size)}),t('danger'))){const r=await api('empty_trash',{confirm:'EMPTY'});if(r.error)fail(r.error);else{S.trash_size=r.trash_size;render()}}break}
   case'langai':{const nm=$('#langname').value.trim();if(!nm)return;busy(t('working'));const r=await api('lang_ai',{name:nm});if(r.error){closeModal();return fail(r.error)}const j=await waitJob(r.job,busyPct);closeModal();if(j.state==='error')return fail(j.error);LANGS[j.result.code]=j.result.pack;setLang(j.result.code);break}
   case'quit':if(await confirmBox(t('quit_confirm'))){await api('quit',{});document.body.innerHTML=`<div style="display:grid;place-items:center;height:100vh;font-size:18px;text-align:center;padding:20px">✦ ${esc(t('bye'))}</div>`}break;
  }});
document.addEventListener('change',e=>{const el=e.target;
  if(el.dataset.wz){WZ.folders[el.dataset.wz]=el.checked}
  else if(el.dataset.opt){O[el.dataset.opt]=el.checked;render()}
  else if(el.dataset.gid){const g=+el.dataset.gid;el.checked?unchecked.delete(g):unchecked.add(g);$$(`[data-gid="${g}"]`).forEach(x=>x.checked=el.checked);$('#pvsum').textContent=pvSum()}
  else if(el.dataset.ai){const k=el.dataset.ai;AIF[k]=el.type==='checkbox'?el.checked:el.value;if(k==='provider'){AIF.base='';AIF.model='';AIM=[];AIS='';render()}}});
document.addEventListener('input',e=>{const el=e.target;
  if(el.id==='flt'){filter=el.value;$('#pvlist').innerHTML=pvList()}else if(el.id==='exclude')O.exclude=el.value;else if(el.id==='old_days')O.old_days=Math.max(1,+el.value||30);
  else if(el.dataset.ai&&el.type!=='checkbox'&&el.tagName!=='SELECT')AIF[el.dataset.ai]=el.value});

/* ---------- demo backend (used when opened as a file, no server) ---------- */
const DEMO_FILES=[['IMG_2041.jpg','Images/2026/11 - November/','type',1],['IMG_2042.jpg','Images/2026/11 - November/','type',2],['Screenshot_2026-11-02.png','Screenshots/','pattern',3],['WhatsApp Image 2026-11-09.jpeg','WhatsApp/Images/','pattern',4],
 ['Trip.mp4','Videos/Trip/','type',5],['Trip.en.srt','Videos/Trip/','type',5],['invoice_nov.pdf','Documents/Invoices/','content',6],['resume_final.docx','Documents/Resumes/','content',7],['song.mp3','Audio/Arijit Singh/Aashiqui 2/','meta',8],
 ['setup_v3.exe','','old',9],['report (1).pdf','_Duplicates/5891b5b5/','dup',10],['notes_copy.txt','_Duplicates/a12c0de9/','dup',11],['Old Stuff','','empty',12],['budget.xlsx','Spreadsheets/','type',13],['page.html','Web/page/','type',14],['page_files','Web/page/','type',14]];
const demoJobs={};let dHist=[{si:1,time:new Date(Date.now()-3600e3*5).toISOString(),label:'manual',n:4,state:'applied',moves:[['IMG_2041.jpg','Images'],['Trip.mp4','Videos/Trip'],['invoice_nov.pdf','Documents/Invoices'],['song.mp3','Audio']].map((m,i)=>({oi:i,name:m[0],dst:'~/Downloads/'+m[1],restored:false}))},{si:0,time:new Date(Date.now()-864e5*400).toISOString(),label:'manual',n:2,state:'applied',moves:[{oi:0,name:'thesis.pdf',dst:'~/Downloads/Documents',restored:false},{oi:1,name:'old.zip',dst:'~/Downloads/Archives',restored:false}]}];
const demoDone=r=>{const id='d'+Math.random().toString(36).slice(2);demoJobs[id]={state:'done',result:r};return{job:id}};
async function demoApi(path,b){await sleep(120);const p=path.split('?')[0];
  if(p==='state')return{version:VER,folders:['~/Downloads','~/Desktop'],quick:['~/Documents','~/Pictures'],theme:'auto',history:{can_undo:true,can_redo:false,count:2},watch:{on:false},deps:{pillow:{ok:true,what:'photo EXIF'},mutagen:{ok:false,what:'music tags'},pypdf:{ok:true,what:'PDF text'}},auto_install:false,first_run:false,portable:false,android:/android/.test(location.search),
    ai:{provider:'gemini',base:'',model:'',excerpts:false,has_key:false,ready:false,providers:[{id:'anthropic',label:'Claude (Anthropic)',env:'ANTHROPIC_API_KEY',base:''},{id:'openai',label:'OpenAI',env:'OPENAI_API_KEY',base:''},{id:'gemini',label:'Google Gemini',env:'GEMINI_API_KEY',base:''},{id:'openrouter',label:'OpenRouter',env:'OPENROUTER_API_KEY',base:''},{id:'xai',label:'Grok (xAI)',env:'XAI_API_KEY',base:''},{id:'ollama',label:'Ollama (local, free)',env:null,base:''}]},data_dir:'C:\\Users\\you\\.smart_organizer',trash_size:48e6,backup_default:'C:\\Users\\you\\Documents'};
  if(p==='ping')return{history:{can_undo:true,can_redo:false},watch:{on:false}};
  if(p==='preview')return demoDone({plan_id:'demo',roots:1,entries:DEMO_FILES.map(([name,to,tag,gid])=>({name,to,tag,gid,root:'Downloads',kind:tag==='old'?'trash':tag==='empty'?'rmdir':'move',why:tag==='dup'?'duplicate of report.pdf':tag==='content'?'content: '+to:'demo',group:name.startsWith('Trip')||name.startsWith('page')}))});
  if(p==='job'){return demoJobs[new URLSearchParams(path.split('?')[1]).get('id')]||{state:'done',result:{}}}
  if(p==='apply')return demoDone({moved:16});if(p==='history')return{sessions:dHist};
  if(p==='undo'||p==='redo')return{done:16,skipped:0,history:{can_undo:true,can_redo:true}};
  if(p==='report')return{folders:[{path:'~/Downloads',total:5.2e9,count:842,cats:[['Videos',2.9e9,31],['Archives',1.1e9,22],['Images',6.2e8,410],['Documents',3.1e8,190],['Installers',2.4e8,9],['Audio',1.3e8,28]].map(([name,size,count])=>({name,size,count})),largest:[{path:'Trip_final_4k.mp4',size:1.4e9},{path:'backup_2024.zip',size:9.1e8},{path:'setup_v3.exe',size:2.1e8}]}],trash:48e6};
  if(p==='rules')return b?{ok:true}:{text:JSON.stringify({active:'Work',profiles:{Work:[{name:'Invoices',if:{name_contains:['invoice'],ext:['.pdf']},to:'Finance/Invoices'}]}},null,2)};
  if(p==='addfolder')return{folders:['~/Downloads','~/Desktop',b.path]};
  if(p==='ls')return{path:'C:\\Users\\you',parent:'C:\\Users',dirs:['Desktop','Documents','Downloads','Music','Pictures','Videos'],sep:'\\',home:'C:\\Users\\you',roots:['C:\\','D:\\']};
  if(p==='ai_models')return{models:['gemini-3-flash','gemini-3-pro'],picked:'gemini-3-flash'};if(p==='ai_test')return{ok:true,message:'(demo) ✔ Works.'};
  return{ok:true,folders:b&&b.folders,history:{can_undo:true,can_redo:true},path:'~/Documents/backup',watch:{on:!!(b&&b.on)},trash_size:0};}

/* ---------- boot ---------- */
(async()=>{const s=await api('state');if(s.error&&s.error!=='__offline__'){document.body.innerHTML='<p style="padding:30px">'+esc(s.error)+'</p>';return}
  if(!s.error)S={...S,...s};
  const nl=(navigator.language||'en').toLowerCase();const guess=Object.keys(LANGS).find(c=>nl.startsWith(c.slice(0,2))&&c!=='hinglish')||'en';
  L=[S.lang,lsGet('so_lang'),guess].find(c=>c&&LANGS[c])||'en';
  S.folders=(S.folders||[]).slice();render();
  setInterval(async()=>{if(DEMO)return;const p=await api('ping');if(p.error){if(!window._off){window._off=1;fail(p.error)}return}window._off=0;
    const ch=JSON.stringify([p.history,p.watch])!==JSON.stringify([S.history,S.watch]);S.history=p.history;S.watch=p.watch;S.trash_size=p.trash_size;
    if(ch&&!document.querySelector('.ov')&&!/INPUT|TEXTAREA|SELECT/.test((document.activeElement||{}).tagName||''))render()},5000);
  window.__so={render,S:()=>S,O,setLang,showWizard};
  if(S.first_run)showWizard();
})();
})();
</script></body></html>
"""

if __name__ == "__main__":
    if len(sys.argv) > 1:
        so.main()
    else:
        run_web()
