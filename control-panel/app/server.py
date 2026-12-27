"""Website for turning the Minecraft server on and off and managing it.

Uses only Python's standard library and the docker command line.
"""
import base64, hashlib, hmac, http.server, ipaddress, json, os, re, secrets
import socket, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import unquote, urlsplit

STATE = Path(os.environ.get("PANEL_STATE", "/state"))
BACKUPS = Path(os.environ.get("PANEL_BACKUPS", "/backups"))
STATIC = Path(__file__).parent / "static"
PORT = int(os.environ.get("PANEL_PORT", "8090"))
EXTRA_HOSTS = {h.strip().lower() for h in os.environ.get("PANEL_HOSTS", "").split(",") if h.strip()}
# Docker files the world under this name, so changing it would hide an existing world.
PROJECT = os.environ.get("MC_PROJECT", "docker-minecraft-server")
SERVICE = "mc"
# The names shown by "docker ps".
GAME_NAME, TUNNEL_NAME = "server-game", "server-tunnel"
VOLUME = f"{PROJECT}_data"
IMAGE = "itzg/minecraft-server:latest"
TUNNEL_IMAGE = "ghcr.io/playit-cloud/playit-agent:latest"
HELPER = os.environ.get("PANEL_IMAGE", "server-panel")
SESSION_DAYS = 30


class Problem(Exception):
    """An error whose text can be shown to the person."""
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


# ---------- small file helpers ----------
def load(name, default=None):
    try:
        return json.loads((STATE / name).read_text())
    except (FileNotFoundError, ValueError):
        return default


def save(name, value):
    STATE.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=STATE)
    with os.fdopen(fd, "w") as f:
        json.dump(value, f, indent=1)
    os.replace(tmp, STATE / name)


# ---------- docker ----------
def docker(*args, timeout=30, check=True, text=True, **kw):
    try:
        p = subprocess.run(["docker", *args], capture_output=True, text=text, timeout=timeout,
                           errors="replace" if text else None, **kw)
    except subprocess.TimeoutExpired:
        raise Problem("Docker took too long to answer. Try again in a moment.", 504)
    if check and p.returncode:
        err = (p.stderr if text else p.stderr.decode(errors="replace")).strip()
        raise Problem(explain(err), 502)
    return p


def explain(err):
    low = err.lower()
    if "cannot connect to the docker" in low or "failed to connect to the docker" in low:
        return "Docker isn't running on the host computer."
    if "port is already allocated" in low or "address already in use" in low:
        return "Port 25565 is already used by another program or game server. Stop that one first."
    if "no space left" in low:
        return "The disk is full. Free some space, then try again."
    if "toomanyrequests" in low:
        return "Docker Hub is limiting downloads right now. Try again later."
    return (err.splitlines() or ["Docker reported an error."])[-1][:300]


def find(service=SERVICE):
    """Details of a container (Minecraft unless told otherwise), or None when it doesn't exist."""
    ids = docker("ps", "-aq", "--filter", f"label=com.docker.compose.project={PROJECT}",
                 "--filter", f"label=com.docker.compose.service={service}").stdout.split()
    if not ids:
        return None
    p = docker("inspect", ids[0], check=False)
    return json.loads(p.stdout)[0] if p.returncode == 0 else None


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]|§.")


def clean(s):
    return ANSI.sub("", s).replace("\r", "")


def running(c):
    return bool(c) and c["State"]["Status"] == "running"


def rcon(command, c=None, timeout=15):
    c = c or find()
    if not running(c):
        raise Problem("The server is off. Turn it on first.", 409)
    p = docker("exec", c["Id"], "rcon-cli", command, timeout=timeout, check=False)
    if p.returncode:
        raise Problem("The server isn't ready for commands yet. Wait until it says it's on.", 409)
    return clean(p.stdout).strip()


# ---------- settings ----------
# A new server starts as Fabric 26.3 with these mods. Each one has a stable 26.3 release,
# and players can join without installing any of them.
STARTER_MODS = """fabric-api
lithium
ferrite-core
krypton
clumps
fallingtree
veinminer
rightclickharvest
universal-graves
essential-commands
netherportalfix
chunky
jade
appleskin"""
# What a server that already existed was using when it doesn't say otherwise.
BEFORE = {"TYPE": "VANILLA", "VERSION": "LATEST", "MODRINTH_PROJECTS": "", "MEMORY": 1}
FIELDS = [
    dict(key="MOTD", group="Game", label="Server message", type="text", max=100, default="Our server",
         help="Shown under the server's name in the game's server list."),
    dict(key="DIFFICULTY", group="Game", label="Difficulty", type="choice", default="easy",
         options=[["peaceful", "Peaceful"], ["easy", "Easy"], ["normal", "Normal"], ["hard", "Hard"]]),
    dict(key="MODE", group="Game", label="Game mode for new players", type="choice", default="survival",
         options=[["survival", "Survival"], ["creative", "Creative"], ["adventure", "Adventure"], ["spectator", "Spectator"]]),
    dict(key="HARDCORE", group="Game", label="Hardcore", type="bool", default=False,
         help="Players who die can only watch."),
    dict(key="SEED", group="Game", label="World seed", type="text", max=60, default="",
         help="Only used when a new world is made."),
    dict(key="MAX_PLAYERS", group="Players", label="Most players at once", type="int", min=1, max=200, default=20),
    dict(key="ENABLE_WHITELIST", group="Players", label="Only let in people on the allowed list", type="bool", default=False,
         help="Add people in the Players tab."),
    dict(key="ONLINE_MODE", group="Players", label="Check Minecraft accounts", type="bool", default=True,
         help="Keep this on. When it's off, anyone can join using someone else's name."),
    dict(key="ALLOW_FLIGHT", group="Players", label="Don't kick players for flying", type="bool", default=False,
         help="Some mods need this."),
    dict(key="SPAWN_PROTECTION", group="Players", label="Protected blocks around spawn", type="int", min=0, max=1000, default=16),
    dict(key="TYPE", group="Server", label="Server type", type="choice", default="FABRIC",
         options=[["VANILLA", "Vanilla"], ["PAPER", "Paper (plugins)"], ["PURPUR", "Purpur (plugins)"],
                  ["FABRIC", "Fabric (mods)"], ["QUILT", "Quilt (mods)"], ["FORGE", "Forge (mods)"], ["NEOFORGE", "NeoForge (mods)"]]),
    dict(key="VERSION", group="Server", label="Minecraft version", type="text", max=30, default="26.3",
         pattern=r"[A-Za-z0-9][A-Za-z0-9._\-]*", help="Such as 26.3. Check that your mods support a version before you change it. Going back to an older one can damage a world."),
    dict(key="MODRINTH_PROJECTS", group="Server", label="Mods or plugins from Modrinth", type="lines", max=3000, default=STARTER_MODS,
         pattern=r"[A-Za-z0-9_\-:.!?@+]+", help="One per line, using the last part of its Modrinth address, such as fallingtree. If you change the server type, change this list too. Not used by Vanilla."),
    dict(key="AUTO_OFF", group="Server", label="Turn off after nobody has played for (minutes)", type="int", min=0, max=1440, default=30,
         panel=True, help="Works even when this site is closed. Enter 0 to keep the server on until someone turns it off."),
    dict(key="MEMORY", group="Performance", label="Memory for the server (GB)", type="int", min=1, max=32, default=4,
         help="Must be less than the memory Docker is allowed to use."),
    dict(key="VIEW_DISTANCE", group="Performance", label="View distance (chunks)", type="int", min=3, max=32, default=10,
         help="Lower is faster."),
    dict(key="SIMULATION_DISTANCE", group="Performance", label="Simulation distance (chunks)", type="int", min=3, max=32, default=10,
         help="How far from players animals, crops and machines keep working."),
]
BY_KEY = {f["key"]: f for f in FIELDS}
MANAGED = set(BY_KEY) | {"EULA", "MODRINTH_DOWNLOAD_DEPENDENCIES"}


def check(field, v):
    t, label = field["type"], field["label"]
    if t == "bool":
        if not isinstance(v, bool):
            raise Problem(f"{label}: choose on or off.")
        return v
    if t == "int":
        try:
            v = int(v)
        except (TypeError, ValueError):
            raise Problem(f"{label}: enter a whole number.")
        if not field["min"] <= v <= field["max"]:
            raise Problem(f"{label}: enter a number from {field['min']} to {field['max']}.")
        return v
    if not isinstance(v, str):
        raise Problem(f"{label}: enter some text.")
    v = v.strip()
    if t == "choice":
        if v not in [o[0] for o in field["options"]]:
            raise Problem(f"{label}: pick one from the list.")
        return v
    if len(v) > field["max"]:
        raise Problem(f"{label}: use {field['max']} characters or fewer.")
    parts = [p.strip() for p in re.split(r"[\n,]", v) if p.strip()] if t == "lines" else [v]
    if any(ord(ch) < 32 for p in parts for ch in p):
        raise Problem(f"{label}: remove the special characters.")
    if field.get("pattern"):
        for p in parts:
            if p and not re.fullmatch(field["pattern"], p):
                raise Problem(f"{label}: \u201c{p[:40]}\u201d doesn't look right.")
        if t == "text" and not v:
            return field["default"]
    return "\n".join(parts)


def adopt(c):
    """Take over an existing server: keep its settings and where its world is stored."""
    values, keep = {}, {"mount": None, "env": {}}
    if not c:
        return values, keep
    env = dict(e.split("=", 1) for e in c["Config"].get("Env") or [] if "=" in e)
    img = docker("image", "inspect", c["Image"], check=False)
    base = {}
    if img.returncode == 0:
        base = dict(e.split("=", 1) for e in json.loads(img.stdout)[0]["Config"].get("Env") or [] if "=" in e)
    for k, v in env.items():
        f = BY_KEY.get(k)
        if f:
            try:
                if f["type"] == "bool":
                    v = v.strip().lower() in ("true", "1", "yes", "on")
                elif k == "MEMORY":
                    m = re.fullmatch(r"(\d+)([GgMm])[Bb]?", v.strip())
                    v = max(1, int(m[1]) // (1 if m[2] in "Gg" else 1024)) if m else f["default"]
                elif f["type"] == "choice":
                    v = next((o[0] for o in f["options"] if o[0].lower() == v.strip().lower()), None)
                values[k] = check(f, v)
            except Problem:
                keep["env"][k] = env[k]      # something this site has no control for
        elif k not in MANAGED and base.get(k) != v:
            keep["env"][k] = v
    for k, v in BEFORE.items():
        if k not in keep["env"]:
            values.setdefault(k, v)
    for m in c.get("Mounts", []):
        if m["Destination"] == "/data":
            if m["Type"] == "volume" and m["Name"] != VOLUME:
                keep["mount"] = {"type": "volume", "source": m["Name"]}
            elif m["Type"] == "bind":
                keep["mount"] = {"type": "bind", "source": re.sub(r"^/host_mnt(?=/)", "", m["Source"])}
    return values, keep


def settings():
    s = load("settings.json")
    if s is None:
        values, keep = adopt(find())
        s = {"values": values, **keep}
        save("settings.json", s)
    elif not s["values"] and (had := load("applied.json")):
        # Set up with an earlier copy of this site and never changed: leave that server as it is.
        s["values"] = {**BEFORE, "MEMORY": 2, **had}
        save("settings.json", s)
    s["values"] = {f["key"]: s["values"].get(f["key"], f["default"]) for f in FIELDS}
    return s


def write_compose(s):
    v = s["values"]
    env = dict(s.get("env") or {})
    for f in FIELDS:
        k, x = f["key"], v[f["key"]]
        if f.get("panel"):
            continue                         # used by this site, not by Minecraft
        if k in env and x == f["default"]:
            continue                         # keep a value this site couldn't read
        if k == "MODRINTH_PROJECTS" and v["TYPE"] == "VANILLA":
            x = ""
        env[k] = f"{x}G" if k == "MEMORY" else str(x).lower() if isinstance(x, bool) else str(x)
    if env.get("MODRINTH_PROJECTS"):
        env["MODRINTH_DOWNLOAD_DEPENDENCIES"] = "required"
        s["used_mods"] = True
        save("settings.json", s)
    elif not s.get("used_mods"):
        env.pop("MODRINTH_PROJECTS", None)   # an empty list tells the server to remove mods
    env["EULA"] = "TRUE"                     # the owner accepted it during setup
    m = s.get("mount")
    volumes = {}
    if m and m["type"] == "bind":
        mount = {"type": "bind", "source": m["source"], "target": "/data"}
    else:
        mount = {"type": "volume", "source": "data", "target": "/data"}
        volumes = {"data": {"name": m["source"], "external": True} if m else {}}
    esc = lambda t: t.replace("$", "$$")
    services = {}
    if (s.get("tunnel") or {}).get("key"):
        # Shares Minecraft's own network, so playit finds the game at 127.0.0.1:25565.
        services["playit"] = {"image": TUNNEL_IMAGE, "container_name": TUNNEL_NAME, "restart": "unless-stopped", "network_mode": f"service:{SERVICE}",
                              "depends_on": [SERVICE], "environment": {"SECRET_KEY": s["tunnel"]["key"]}}
    save("server.json", {
        "name": PROJECT,
        "services": {**services, SERVICE: {
            "image": IMAGE, "container_name": GAME_NAME, "restart": "unless-stopped", "tty": True, "stdin_open": True,
            "stop_grace_period": "90s", "ports": ["25565:25565"], "volumes": [mount],
            "environment": {k: esc(x) for k, x in env.items()},
        }},
        "volumes": volumes,
    })


# ---------- the world: backups, restore, new world ----------
def helper(script, args=(), ro=True, **kw):
    """Run a short script with the server's files at /data."""
    m = settings().get("mount")
    src = m["source"] if m else VOLUME
    return ["docker", "run", "--rm", "-i", "--network", "none", "--entrypoint", "sh",
            "-v", f"{src}:/data{':ro' if ro else ''}", HELPER, "-c", script, "sh", *args]


LEVEL = ('cd /data || exit 9; L=$(sed -n "s/^level-name=//p" server.properties 2>/dev/null | tr -d "\\r" | head -1); '
         'case "$L" in ""|*/*|.*|-*) L=world;; esac; ')
LISTS = "ops.json whitelist.json banned-players.json banned-ips.json"
PACK = LEVEL + ('[ -f "$L/level.dat" ] || exit 3; set -- "$L"; '
                'for f in "${L}_nether" "${L}_the_end" ' + LISTS + '; do [ -e "$f" ] && set -- "$@" "$f"; done; exec tar czf - "$@"')
WIPE = LEVEL + 'rm -rf "$L" "${L}_nether" "${L}_the_end"'
# Unpack beside the current world first, so a damaged backup never replaces it.
UNPACK = LEVEL + ('rm -rf .restore && mkdir .restore && tar xzf - -C .restore || { rm -rf .restore; exit 4; }; '
                  'W=$(cd .restore && ls -d */level.dat 2>/dev/null | head -1); W=${W%/level.dat}; '
                  '[ -n "$W" ] || { rm -rf .restore; exit 4; }; '
                  'rm -rf "$L" "${L}_nether" "${L}_the_end"; mv ".restore/$W" "$L"; '
                  'for d in nether the_end; do [ -d ".restore/${W}_$d" ] && mv ".restore/${W}_$d" "${L}_$d"; done; '
                  'for f in ' + LISTS + '; do [ -f ".restore/$f" ] && mv ".restore/$f" "$f"; done; rm -rf .restore')
NAME = re.compile(r"world-\d{4}-\d\d-\d\d-\d{6}(-auto)?\.tgz")


def make_backup(auto=False, optional=False):
    BACKUPS.mkdir(parents=True, exist_ok=True)
    c = find()
    live = running(c)
    name = time.strftime("world-%Y-%m-%d-%H%M%S", time.gmtime()) + ("-auto" if auto else "") + ".tgz"
    part = BACKUPS / (name + ".part")
    paused = False
    try:
        if live:
            try:
                rcon("save-off", c)
                paused = True
                rcon("save-all flush", c, 60)
            except Problem:
                if not optional:
                    raise Problem("The server is still starting. Wait until it's on, or turn it off, then back up.", 409)
        with open(part, "wb") as f:
            p = subprocess.run(helper(PACK), stdout=f, stderr=subprocess.PIPE, timeout=3600)
        if p.returncode == 3:
            if optional:
                return None
            raise Problem("There's no world to back up yet. Turn the server on once to make one.", 409)
        if p.returncode:
            raise Problem("The backup didn't finish: " + explain(p.stderr.decode(errors="replace").strip()), 502)
        os.replace(part, BACKUPS / name)
    finally:
        part.unlink(missing_ok=True)
        if paused:
            try:
                rcon("save-on", c)
            except Problem:
                pass
    if auto:
        for old in sorted(BACKUPS.glob("world-*-auto.tgz"))[:-5]:
            old.unlink(missing_ok=True)
    return name


def backups():
    out = []
    for p in BACKUPS.glob("world-*.tgz"):
        if NAME.fullmatch(p.name):
            st = p.stat()
            out.append({"name": p.name, "size": st.st_size, "time": int(st.st_mtime), "auto": "-auto" in p.name})
    return sorted(out, key=lambda b: b["name"], reverse=True)


def backup_path(name):
    if not isinstance(name, str) or not NAME.fullmatch(name) or not (BACKUPS / name).is_file():
        raise Problem("That backup no longer exists.", 404)
    return BACKUPS / name


# ---------- long jobs, one at a time ----------
class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.now = None
        self.error = None

    def start(self, kind, text, fn):
        with self.lock:
            if self.now:
                raise Problem("Something else is still in progress. Wait for it to finish.", 409)
            self.now, self.error = {"kind": kind, "text": text}, None

        def run():
            try:
                fn()
            except Problem as e:
                self.error = str(e)
            except Exception as e:
                print("job failed:", repr(e), file=sys.stderr)
                self.error = "Something went wrong. The panel's own log has the details."
            finally:
                self.now = None
                monitor.wake()
        threading.Thread(target=run, daemon=True).start()

    def say(self, text):
        if self.now:
            self.now = {**self.now, "text": text}


jobs = Jobs()


def compose_up(service):
    docker("compose", "-p", PROJECT, "-f", str(STATE / "server.json"), "up", "-d", "--no-deps", service, timeout=600)


def bring_tunnel():
    """Connect the public address. Minecraft keeps running if this fails."""
    if not (settings().get("tunnel") or {}).get("key"):
        drop_tunnel(remove=True)
        return
    jobs.say("Connecting the public address")
    try:
        if docker("image", "inspect", TUNNEL_IMAGE, check=False).returncode:
            docker("pull", "-q", TUNNEL_IMAGE, timeout=1800)
        compose_up("playit")
    except Problem as e:
        raise Problem(f"The server is on, but the public address isn't connected. {e}", 502)


def drop_tunnel(remove=False):
    t = find("playit")
    if t:
        docker(*(("rm", "-f") if remove else ("stop", "-t", "5")), t["Id"], timeout=60)


def bring_up():
    s = settings()
    if docker("image", "inspect", IMAGE, check=False).returncode:
        jobs.say("Downloading the server software. The first time takes a few minutes.")
        docker("pull", "-q", IMAGE, timeout=3600)
    want = {k: s["values"][k] for k in ("TYPE", "VERSION")}
    had = load("applied.json")
    if had and had != want:
        jobs.say("Backing up the world before changing the version")
        make_backup(auto=True, optional=True)
    jobs.say("Turning the server on")
    write_compose(s)
    compose_up(SERVICE)
    save("applied.json", want)
    bring_tunnel()


def take_down():
    drop_tunnel()
    c = find()
    if c and c["State"]["Status"] in ("running", "restarting", "paused"):
        docker("stop", "-t", "90", c["Id"], timeout=150)


def restart():
    take_down()
    bring_up()


def while_off(text, fn):
    was_on = running(find())
    if was_on:
        jobs.say("Turning the server off")
        take_down()
    try:
        make_backup(auto=True, optional=True)
        jobs.say(text)
        fn()
    finally:
        if was_on:                           # also when something failed, so players can come back
            bring_up()


def restore(path):
    def go():
        with open(path, "rb") as f:
            p = subprocess.run(helper(UNPACK, ro=False), stdin=f, capture_output=True, timeout=3600)
        if p.returncode:
            raise Problem("That backup is damaged, so your current world was left as it is.", 502)
    while_off("Putting the backup in place", go)


def new_world():
    def go():
        p = subprocess.run(helper(WIPE, ro=False), capture_output=True, timeout=600)
        if p.returncode:
            raise Problem("The old world couldn't be removed.", 502)
    while_off("Removing the old world", go)


def update():
    jobs.say("Downloading the latest server software")
    docker("pull", "-q", IMAGE, timeout=3600)
    if (settings().get("tunnel") or {}).get("key"):
        docker("pull", "-q", TUNNEL_IMAGE, timeout=1800)
    if running(find()):
        restart()


# ---------- live status, refreshed only while someone is looking ----------
class Monitor:
    def __init__(self):
        self.cond = threading.Condition()
        self.snap, self.at, self.seen, self.stats = None, 0, 0, {}
        threading.Thread(target=self.loop, daemon=True).start()
        threading.Thread(target=self.stat_loop, daemon=True).start()

    def wake(self):
        with self.cond:
            self.at = 0
            self.cond.notify_all()

    def loop(self):
        while True:
            with self.cond:
                if time.time() - self.seen > 15 or time.time() - self.at < 2.5:
                    self.cond.wait(1)
                    if time.time() - self.seen > 15 or time.time() - self.at < 2.5:
                        continue
            try:
                snap = self.read()
            except Problem as e:
                snap = {"state": "unknown", "note": str(e), "players": [], "online": 0}
            except Exception as e:
                print("status failed:", repr(e), file=sys.stderr)
                snap = {"state": "unknown", "note": "Couldn't read the server's status.", "players": [], "online": 0}
            with self.cond:
                self.snap, self.at = snap, time.time()
                self.cond.notify_all()

    def stat_loop(self):
        while True:
            time.sleep(4)
            snap = self.snap
            if time.time() - self.seen > 15 or not snap or snap["state"] not in ("on", "starting"):
                self.stats = {}
                continue
            try:
                r = json.loads(docker("stats", "--no-stream", "--format", "{{json .}}", snap["id"]).stdout)
                self.stats = {"cpu": r["CPUPerc"], "memory": r["MemUsage"].split("/")[0].strip()}
            except Exception:
                self.stats = {}

    def read(self):
        c = find()
        out = {"state": "off", "note": "", "players": [], "online": 0, "max": None, "since": None}
        if not c:
            return out
        st = c["State"]
        out["id"] = c["Id"]
        if st["Status"] == "restarting" or (running(c) and c.get("RestartCount", 0) >= 2):
            out["state"] = "problem"
            out["note"] = "The server keeps stopping by itself. The Console tab shows why."
        if st["Status"] == "running":
            out["since"] = st["StartedAt"]
            try:
                text = rcon("list", c, 6)
                nums = re.findall(r"\d+", text.split(":", 1)[0])
                out["online"] = int(nums[0]) if nums else 0
                out["max"] = int(nums[1]) if len(nums) > 1 else None
                if ":" in text:
                    out["players"] = [n.strip() for n in text.split(":", 1)[1].replace("\n", ",").split(",") if n.strip()][:200]
                out.update(state="on", note="")
            except Problem:
                health = (st.get("Health") or {}).get("Status")
                if out["state"] != "problem":
                    out["state"] = "problem" if health == "unhealthy" else "starting"
                    if health == "unhealthy":
                        out["note"] = "The server is running but not answering. The Console tab may show why."
        elif st["Status"] == "exited" and st.get("ExitCode") not in (0, 130, 137, 143):
            out["note"] = "It stopped because of an error last time. The Console tab shows why."
        return out

    def get(self):
        with self.cond:
            self.seen = time.time()
            self.cond.notify_all()
            if self.snap is None or time.time() - self.at > 10:
                self.cond.wait(8)
            s = dict(self.snap or {"state": "unknown", "note": "Checking the server", "players": [], "online": 0})
        s.pop("id", None)
        job = jobs.now
        if job:
            s["job"] = job
            if job["kind"] in ("start", "restart", "stop"):
                s["state"] = "stopping" if job["kind"] == "stop" else "starting"
        s["error"] = jobs.error
        s["stats"] = self.stats if s["state"] == "on" else {}
        s["offIn"] = idle.minutes_left() if s["state"] == "on" and not s["online"] else None
        return s


class IdleOff:
    """Turns the server off once it has been empty for long enough."""
    def __init__(self, every=float(os.environ.get("PANEL_IDLE_CHECK", "30"))):
        self.every, self.run, self.empty_since = every, None, None
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            time.sleep(self.every)
            try:
                self.tick()
            except Problem:
                pass                         # starting up or busy: look again shortly
            except Exception as e:
                print("idle check failed:", repr(e), file=sys.stderr)

    def tick(self):
        c = find()
        if jobs.now or not running(c):
            self.empty_since = None
            return
        if self.run != (c["Id"], c["State"]["StartedAt"]):
            self.run, self.empty_since = (c["Id"], c["State"]["StartedAt"]), None
        self.mend_tunnel(c)
        head, _, names = rcon("list", c, 10).partition(":")
        count = re.search(r"\d+", head)
        if not count or int(count[0]) or names.strip():
            self.empty_since = None          # someone is playing, or the answer isn't clear
            return
        now = time.monotonic()
        self.empty_since = self.empty_since or now
        limit = settings()["values"]["AUTO_OFF"]
        if limit and now - self.empty_since >= limit * 60:
            print("Nobody was playing, so the server is being turned off.")
            jobs.start("stop", "Nobody is playing, so the server is turning off", take_down)

    def mend_tunnel(self, c):
        """The tunnel loses its connection if Minecraft restarts by itself, so start it again."""
        t = find("playit")
        if t and (settings().get("tunnel") or {}).get("key") and (
                t["State"]["Status"] in ("exited", "created") or t["State"]["StartedAt"] < c["State"]["StartedAt"]):
            docker("restart", "-t", "5", t["Id"], timeout=60, check=False)

    def minutes_left(self):
        limit, since = settings()["values"]["AUTO_OFF"], self.empty_since
        if not limit:
            return None
        return max(1, -int(-(limit * 60 - (time.monotonic() - since)) // 60)) if since else limit


# ---------- password and sessions ----------
def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26, dklen=32)


def set_password(password):
    if not isinstance(password, str) or len(password) < 12:
        raise Problem("Use a password with at least 12 characters.")
    if len(password) > 200:
        raise Problem("Use a password with 200 characters or fewer.")
    salt = secrets.token_bytes(16)
    save("auth.json", {"salt": base64.b64encode(salt).decode(), "hash": base64.b64encode(digest(password, salt)).decode()})
    os.chmod(STATE / "auth.json", 0o600)


class Auth:
    """Checks passwords and slows down guessing."""
    def __init__(self):
        self.lock = threading.Lock()
        self.slots = threading.Semaphore(2)
        self.fails = []                       # (time, visitor)

    def check(self, password, who, local):
        with self.lock:
            now = time.time()
            self.fails = [f for f in self.fails if now - f[0] < 900]
            mine = sum(1 for f in self.fails if f[1] == who)
            # The second limit covers guesses spread over many addresses.
            # It never blocks someone sitting at the host computer.
            if mine >= 8 or (not local and len(self.fails) >= 60):
                raise Problem("Too many wrong passwords. Wait 15 minutes, then try again.", 429)
            entry = (now, who)
            self.fails.append(entry)          # counted first, so parallel guesses can't slip by
        a = load("auth.json")
        with self.slots:
            good = isinstance(password, str) and len(password) <= 200 and hmac.compare_digest(
                digest(password, base64.b64decode(a["salt"])), base64.b64decode(a["hash"]))
        if not good:
            raise Problem("That password isn't right.", 403)
        with self.lock:
            if entry in self.fails:
                self.fails.remove(entry)

    def _key(self, token):
        return hashlib.sha256(token.encode()).hexdigest()

    def new_session(self):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            s = {k: t for k, t in (load("sessions.json") or {}).items() if t > now}
            s[self._key(token)] = now + SESSION_DAYS * 86400
            save("sessions.json", s)
        return token

    def valid(self, token):
        return bool(token) and (load("sessions.json") or {}).get(self._key(token), 0) > time.time()

    def end(self, token=None):
        with self.lock:
            s = load("sessions.json") or {}
            if token:
                s.pop(self._key(token), None)
            else:
                s = {}
            save("sessions.json", s)


auth = Auth()
setup_lock = threading.Lock()
PLAYER = re.compile(r"[A-Za-z0-9_.]{1,32}")
PLAYER_ACTIONS = {"op": "op", "deop": "deop", "kick": "kick", "ban": "ban", "pardon": "pardon",
                  "allow": "whitelist add", "disallow": "whitelist remove"}


# ---------- what the website can ask for ----------
def get_players():
    c = find()
    script = 'cd /data || exit 0; for f in ops whitelist banned-players; do echo "@@$f"; cat "$f.json" 2>/dev/null; echo; done'
    if running(c):
        text = docker("exec", c["Id"], "sh", "-c", script, check=False).stdout
    else:
        text = subprocess.run(helper(script), capture_output=True, text=True, timeout=30).stdout if c else ""
    out = {"ops": [], "whitelist": [], "banned-players": []}
    for part in text.split("@@")[1:]:
        name, _, body = part.partition("\n")
        try:
            out[name] = sorted((x["name"] for x in json.loads(body) if x.get("name")), key=str.lower)
        except (ValueError, KeyError, TypeError):
            pass
    return {"admins": out["ops"], "allowed": out["whitelist"], "banned": out["banned-players"]}


# ---------- letting people join from any network ----------
HOSTNAME = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9]{1,63}(:\d{1,5})?")


def get_join():
    s = settings()
    t, out = s.get("tunnel") or {}, {"state": "off", "note": ""}
    if t.get("key"):
        c = find("playit")
        st = c["State"]["Status"] if c else "none"
        out["state"] = "running" if st == "running" else "failing" if st == "restarting" else "waiting"
        if st == "restarting":
            p = subprocess.run(["docker", "logs", "--tail", "4", c["Id"]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
            out["note"] = clean(p.stdout.decode(errors="replace")).replace(t["key"], "[key]").strip()[-400:]
    return {**out, "hasKey": bool(t.get("key")), "address": t.get("address", ""),
            "allowOnly": s["values"]["ENABLE_WHITELIST"], "accounts": s["values"]["ONLINE_MODE"]}


def post_join(b):
    if jobs.now:
        raise Problem("Something else is still in progress. Wait for it to finish.", 409)
    s = settings()
    t = dict(s.get("tunnel") or {})
    if b.get("remove"):
        s["tunnel"] = None
    else:
        key = b.get("key") or ""
        if key:
            m = re.fullmatch(r"(?:SECRET_KEY=)?[\"']?([A-Za-z0-9_\-]{16,256})[\"']?", key.strip()) if isinstance(key, str) else None
            if not m:
                raise Problem("That doesn't look like a playit secret key. Copy only the long code after SECRET_KEY=.")
            t["key"] = m[1]
        if not t.get("key"):
            raise Problem("Paste your playit secret key first.")
        address = b.get("address") or ""
        address = address.strip().lower() if isinstance(address, str) else "?"
        if address and not HOSTNAME.fullmatch(address):
            raise Problem("That address doesn't look right. Copy it from playit, such as example.joinmc.link.")
        t["address"] = address
        s["tunnel"] = t
        if isinstance(b.get("allowOnly"), bool):
            s["values"]["ENABLE_WHITELIST"] = b["allowOnly"]
    save("settings.json", s)
    c = find()
    if running(c):
        if isinstance(b.get("allowOnly"), bool):
            try:
                rcon("whitelist " + ("on" if b["allowOnly"] else "off"), c)
            except Problem:
                pass                         # still starting; it's applied from the saved settings next time

        def go():
            write_compose(settings())
            bring_tunnel()
        jobs.start("tunnel", "Updating the public address", go)
    elif b.get("remove"):
        drop_tunnel(remove=True)


def find_srv(host):
    """Where a Minecraft address really points (its SRV record), or None."""
    server = "1.1.1.1"
    try:
        for line in Path("/etc/resolv.conf").read_text().splitlines():
            if line.startswith("nameserver") and ":" not in line:
                server = line.split()[1]
                break
    except OSError:
        pass
    server, _, port = os.environ.get("PANEL_DNS", server).partition("#")
    qid = secrets.token_bytes(2)
    name = b"".join(bytes([len(p)]) + p.encode() for p in f"_minecraft._tcp.{host}".split(".")) + b"\0"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(3)
        u.connect((server, int(port or 53)))
        try:
            u.send(qid + b"\1\0\0\1\0\0\0\0\0\0" + name + b"\0\x21\0\1")
            d = u.recv(4096)
        except OSError:
            return None

    def skip(i, depth=0):
        """Read a name; returns (name, position after it)."""
        out = []
        while d[i]:
            if d[i] >= 192:
                if depth > 10:
                    raise ValueError("loop")
                rest, _ = skip((d[i] & 63) << 8 | d[i + 1], depth + 1)
                return ".".join(out + [rest]), i + 2
            out.append(d[i + 1:i + 1 + d[i]].decode("ascii"))
            i += d[i] + 1
        return ".".join(out), i + 1
    try:
        if d[:2] != qid:
            return None
        i = skip(12)[1] + 4
        for _ in range(struct.unpack(">H", d[6:8])[0]):
            i = skip(i)[1]
            kind, _, _, size = struct.unpack(">HHIH", d[i:i + 10])
            if kind == 33:
                return skip(i + 16)[0], struct.unpack(">H", d[i + 14:i + 16])[0]
            i += 10 + size
    except (IndexError, ValueError, struct.error):
        pass
    return None


def varint(n):
    out = b""
    while True:
        n, low = n >> 7, n & 127
        out += bytes([low | (128 if n else 0)])
        if not n:
            return out


def ping(host, port):
    """Ask a Minecraft server for its status, the same way the game's server list does."""
    with socket.create_connection((host, port), 8) as c:
        c.settimeout(8)
        h = host.encode()
        hello = b"\0" + varint(767) + varint(len(h)) + h + struct.pack(">H", port) + b"\1"
        c.sendall(varint(len(hello)) + hello + b"\1\0")
        f = c.makefile("rb")

        def number():
            n = 0
            for shift in range(0, 35, 7):
                x = f.read(1)
                if not x:
                    raise ValueError("closed")
                n |= (x[0] & 127) << shift
                if x[0] < 128:
                    return n
            raise ValueError("bad number")
        number(), number()
        size = number()
        if size > 1 << 20:
            raise ValueError("too large")
        return json.loads(f.read(size))


def post_join_check(b):
    t = settings().get("tunnel") or {}
    if not t.get("address"):
        raise Problem("Add the address from playit first.")
    if not running(find()):
        raise Problem("Turn the server on first, then check again.", 409)
    host, _, port = t["address"].partition(":")
    where = (host, int(port)) if port else find_srv(host) or (host, 25565)
    try:
        answer = ping(*where)
        assert isinstance(answer, dict) and "version" in answer
    except (OSError, ValueError, AssertionError):
        raise Problem("No server answered at that address. Check that the tunnel in playit points to 127.0.0.1 port 25565, "
                      "then wait a minute and check again.", 502)
    return {"reply": "It works. People can join from any network."}


NOISE = re.compile(r"RCON (Client|Listener|running)|\[Rcon: (Automatic saving|Saved the game|Saving)")


def get_logs():
    c = find()
    if not c:
        return {"lines": []}
    p = subprocess.run(["docker", "logs", "--tail", "500", c["Id"]], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=20)
    lines = [l.rstrip() for l in clean(p.stdout.decode(errors="replace")).split("\n")]
    return {"lines": [l[:600] for l in lines if l.strip() and not NOISE.search(l)][-300:]}


def get_settings():
    s = settings()
    return {"fields": FIELDS, "values": s["values"], "kept": sorted(s.get("env") or {})}


def post_power(b):
    action = b.get("action")
    if action == "start":
        jobs.start("start", "Turning the server on", bring_up)
    elif action == "stop":
        jobs.start("stop", "Saving the world and turning off", take_down)
    elif action == "restart":
        jobs.start("restart", "Restarting the server", restart)
    else:
        raise Problem("Unknown action.")


def post_command(b):
    cmd = b.get("command")
    if not isinstance(cmd, str) or not cmd.strip().lstrip("/").strip():
        raise Problem("Type a command first.")
    cmd = cmd.strip().lstrip("/").strip()
    if len(cmd) > 1000 or any(ord(ch) < 32 for ch in cmd) or cmd.startswith("-"):
        raise Problem("That command can't be sent.")
    if cmd.lower() == "stop":                 # otherwise Docker would start it straight back up
        post_power({"action": "stop"})
        return {"reply": "Turning the server off."}
    return {"reply": rcon(cmd)}


def post_player(b):
    act, name = PLAYER_ACTIONS.get(b.get("action")), b.get("name")
    if not act:
        raise Problem("Unknown action.")
    if not isinstance(name, str) or not PLAYER.fullmatch(name.strip()):
        raise Problem("Enter a Minecraft player name, using letters, numbers and underscores.")
    return {"reply": rcon(f"{act} {name.strip()}")}


def post_settings(b):
    vals = b.get("values")
    if not isinstance(vals, dict):
        raise Problem("Nothing to save.")
    if jobs.now:
        raise Problem("Something else is still in progress. Wait for it to finish.", 409)
    s = settings()
    for k, v in vals.items():
        if k in BY_KEY:
            new = check(BY_KEY[k], v)
            if new != s["values"][k]:
                (s.get("env") or {}).pop(k, None)
            s["values"][k] = new
    save("settings.json", s)
    if b.get("restart") and running(find()):
        jobs.start("restart", "Restarting with the new settings", restart)


def post_backup(b):
    act = b.get("action")
    if act == "create":
        jobs.start("backup", "Backing up the world", make_backup)
    elif act == "restore":
        p = backup_path(b.get("name"))
        jobs.start("restore", "Getting ready to restore", lambda: restore(p))
    elif act == "delete":
        if jobs.now and jobs.now["kind"] == "restore":
            raise Problem("Wait for the restore to finish.", 409)
        backup_path(b.get("name")).unlink()
    elif act == "new-world":
        jobs.start("restore", "Getting ready for a new world", new_world)
    else:
        raise Problem("Unknown action.")


def post_update(b):
    jobs.start("update", "Checking for updates", update)


GETS = {"/api/status": lambda: monitor.get(), "/api/players": get_players, "/api/logs": get_logs,
        "/api/settings": get_settings, "/api/join": get_join, "/api/backups": lambda: {"backups": backups()}}
POSTS = {"/api/power": post_power, "/api/command": post_command, "/api/player": post_player,
         "/api/settings": post_settings, "/api/backups": post_backup, "/api/update": post_update,
         "/api/join": post_join, "/api/join-check": post_join_check}
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/app.css": ("app.css", "text/css; charset=utf-8"), "/font.woff2": ("font.woff2", "font/woff2"),
         "/icon.svg": ("icon.svg", "image/svg+xml")}


class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "panel"
    sys_version = ""
    timeout = 30

    def log_message(self, fmt, *args):
        pass

    # who is asking
    def proxied(self):
        """True when the request came through Tailscale rather than this computer's browser."""
        return any(self.headers.get(h) for h in ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto",
                                                 "Tailscale-User-Login", "Tailscale-Funnel-Request"))

    def host(self):
        h = (self.headers.get("Host") or "").lower()
        return re.sub(r":\d+$", "", h).strip("[]").rstrip(".")

    def local(self):
        return not self.proxied() and self.host() in ("localhost", "127.0.0.1", "::1")

    def host_ok(self):
        h = self.host()
        if h == "localhost" or h.endswith(".ts.net") or h in EXTRA_HOSTS:
            return True
        try:
            ipaddress.ip_address(h)
            return True
        except ValueError:
            return False

    def visitor(self):
        return (self.headers.get("X-Forwarded-For") or "local").split(",")[-1].strip()[:64]

    def token(self):
        m = re.search(r"(?:^|;\s*)panel_session=([A-Za-z0-9_\-]{20,100})", self.headers.get("Cookie") or "")
        return m[1] if m else None

    # answers
    def common(self):
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
                         "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("Cache-Control", "no-store")

    def reply(self, code, body, kind="application/json", cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        if cookie is not None:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            age = SESSION_DAYS * 86400 if cookie else 0
            self.send_header("Set-Cookie", f"panel_session={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}")
        self.common()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def guarded(self, fn):
        try:
            if not self.host_ok():
                raise Problem("This address isn't set up for the site.", 421)
            fn()
        except Problem as e:
            self.reply(e.code, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("request failed:", self.path.split("?")[0], repr(e), file=sys.stderr)
            self.close_connection = True
            self.reply(500, {"error": "Something went wrong. Try again."})

    def signed_in(self):
        if not auth.valid(self.token()):
            raise Problem("Sign in first.", 401)

    def do_GET(self):
        self.guarded(self.get)

    do_HEAD = do_GET

    def get(self):
        path = unquote(urlsplit(self.path).path)
        if path in FILES:
            name, kind = FILES[path]
            return self.reply(200, (STATIC / name).read_bytes(), kind)
        if path == "/api/session":
            ready = load("auth.json") is not None
            return self.reply(200, {"ready": ready, "local": self.local(), "signedIn": ready and auth.valid(self.token())})
        self.signed_in()
        if path in GETS:
            return self.reply(200, GETS[path]())
        if path.startswith("/api/backups/"):
            p = backup_path(path.removeprefix("/api/backups/"))
            with open(p, "rb") as f:
                self.send_response(200)
                self.send_header("Content-Type", "application/gzip")
                self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
                self.send_header("Content-Disposition", f'attachment; filename="{p.name}"')
                self.common()
                self.end_headers()
                if self.command != "HEAD":
                    while chunk := f.read(1 << 18):
                        self.wfile.write(chunk)
            return
        raise Problem("Page not found.", 404)

    def do_POST(self):
        self.guarded(self.post)

    def post(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= 65536 or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            raise Problem("That request is too large.", 413)
        raw = self.rfile.read(size)
        # Other websites can't send this header, so they can't press buttons here.
        origin = self.headers.get("Origin")
        if self.headers.get("X-Panel") != "1" or (origin and urlsplit(origin).netloc.lower() != (self.headers.get("Host") or "").lower()):
            raise Problem("Request refused.", 403)
        try:
            b = json.loads(raw or b"{}")
            assert isinstance(b, dict)
        except (ValueError, AssertionError):
            raise Problem("That request couldn't be read.")
        path = urlsplit(self.path).path

        if path == "/api/setup":
            with setup_lock:
                if load("auth.json") is not None:
                    raise Problem("A password is already set. Sign in instead.", 409)
                if not self.local():
                    raise Problem("Open http://localhost:8090 on the host computer to set the password.", 403)
                if b.get("eula") is not True:
                    raise Problem("The server can only run if you accept the Minecraft EULA.")
                set_password(b.get("password"))
            return self.reply(200, {"ok": True}, cookie=auth.new_session())
        if path == "/api/login":
            if load("auth.json") is None:
                raise Problem("No password has been set yet.", 409)
            auth.check(b.get("password"), self.visitor(), self.local())
            return self.reply(200, {"ok": True}, cookie=auth.new_session())

        self.signed_in()
        if path == "/api/logout":
            auth.end(None if b.get("everywhere") else self.token())
            return self.reply(200, {"ok": True}, cookie="")
        if path == "/api/password":
            auth.check(b.get("current"), self.visitor(), self.local())
            set_password(b.get("password"))
            auth.end()
            return self.reply(200, {"ok": True}, cookie=auth.new_session())
        if path in POSTS:
            out = POSTS[path](b) or {}
            monitor.wake()
            return self.reply(200, {"ok": True, **out})
        raise Problem("Page not found.", 404)


if __name__ == "__main__":
    if sys.argv[1:] == ["reset-password"]:
        for n in ("auth.json", "sessions.json"):
            (STATE / n).unlink(missing_ok=True)
        print("Password removed. Open http://localhost:8090 on this computer to set a new one.")
        sys.exit()
    STATE.mkdir(parents=True, exist_ok=True)
    for old in BACKUPS.glob("*.part") if BACKUPS.is_dir() else []:
        old.unlink(missing_ok=True)
    idle = IdleOff()
    monitor = Monitor()
    http.server.ThreadingHTTPServer.daemon_threads = True
    print(f"Ready. Open http://localhost:{PORT} on this computer.")
    http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Site).serve_forever()
