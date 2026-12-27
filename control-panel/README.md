# Our server

A Fabric 26.3 server that only runs when you want to play, with a website to control it from any phone or laptop.

- The **server PC** stays on all the time and runs the website.
- **Minecraft** starts when you tap **Turn on**, and turns itself off after 30 minutes with nobody playing.
- **Friends** join from any network. They only need Minecraft Java Edition.

## You'll have two addresses

| Address | What it's for | Who gets it |
|---|---|---|
| Website, ending in `.ts.net` | Turning the server on and off, and managing it | You, and people you trust with the password |
| Game, such as `something.joinmc.link` | Joining in Minecraft | All your friends |

---

# Set it up once

Do these steps on the server PC. It needs [Docker](https://docs.docker.com/get-started/get-docker/) and [Tailscale](https://tailscale.com/download), with Tailscale signed in.

## 1. Get the code and start the website

```
git clone https://github.com/AdityaTummuri/docker-minecraft-server.git
cd docker-minecraft-server/control-panel
docker compose up -d --build
```

## 2. Choose a password

On the server PC, open http://localhost:8090 and choose a long password that you use nowhere else. **Do this before step 3.**

No screen on the server PC? Run `ssh -L 8090:localhost:8090 you@server-pc` on your laptop, leave it open, and use http://localhost:8090 there.

## 3. Put the website online

```
tailscale funnel --bg 8090
```

- **Linux:** put `sudo` in front.
- **Mac:** if the command isn't found, use `/Applications/Tailscale.app/Contents/MacOS/Tailscale` in place of `tailscale`.

The first time, it may give you a link for allowing Funnel. It then prints your website address. Bookmark it on your phone and laptop. It works on any network, with or without Tailscale.

## 4. Turn Minecraft on

Open the website and tap **Turn on**. A new server is already set to **Fabric 26.3** with 4 GB of memory and all the mods listed below, so there's nothing to choose.

The first start takes several minutes because it downloads Minecraft and the mods. Wait for **Server is on**.

- **Less than 8 GB of memory in the PC?** Lower **Memory for the server** in **Settings** first.
- **Already had a server from this folder on this PC?** It keeps its own type, version and world.

## 5. Get the game address

On the website, open **Players** and tap **Let people join from any network**. The page takes you through it:

1. Make a [playit.gg](https://playit.gg/) account, choose Docker, and paste the secret key into the website. Never share that key.
2. Tap **Save key**. Minecraft must be on for the next part.
3. In playit, create a **Minecraft Java** tunnel with local address `127.0.0.1` and port `25565`.
4. Paste the address playit gives you into the website and tap **Save**.
5. Tap **Change**, then **Check it works**.

## 6. Let your friends in

While the server is on, open **Players** and add each friend's Minecraft name under **Allowed list**. Add your own name too. To give yourself every command in the game, also add it under **Admins**.

Then tap **Send to friends** to share the game address.

## 7. Make exploring smoother (optional)

This makes the map around spawn ahead of time. Join the game first and stay online until it finishes, or the server may turn itself off. In **Console**, send these one at a time:

```
chunky radius 2000
chunky start
```

---

# Every time you play

1. Open the website and tap **Turn on**.
2. Wait for **Server is on**, usually a minute or two.
3. Everyone joins with the game address.
4. When you're done, just leave. The world is saved and Minecraft turns off after 30 empty minutes, or tap **Turn off**.

You can change the 30 minutes in **Settings**.

---

# For your friends

**You need** Minecraft Java Edition on a computer. Phones, tablets and consoles run Bedrock Edition, which can't join this server.

1. In the Minecraft Launcher, open **Installations**, choose **New installation**, and pick version **26.3**.
2. Play that installation, open **Multiplayer**, and add the game address.

You don't have to install any mods.

## Optional mods for a smoother game

In the [Modrinth App](https://modrinth.com/app), create an instance with **Fabric** and **26.3**, then add the ones you want:

| For | Mods |
|---|---|
| More FPS | Sodium, Lithium, FerriteCore, ImmediatelyFast, EntityCulling, Dynamic FPS |
| Maps | Xaero's Minimap, Xaero's World Map |
| Easier play | Jade, AppleSkin, JEI, Mouse Tweaks, Inventory Profiles Next, Zoomify |
| Changing mod settings | Mod Menu |
| Shaders, on a good graphics card | Iris |

Don't add these to the server's mod list. Mods such as Sodium, Iris and minimaps only belong on a player's computer and can stop the server from starting.

## What the server's mods do

| Mod | What you get |
|---|---|
| FallingTree | Chop a whole tree at once |
| Veinminer | Mine a whole ore vein |
| RightClickHarvest | Right-click ripe crops to harvest and replant |
| Universal Graves | Your items wait in a grave when you die |
| Essential Commands | `/home`, `/tpa`, `/spawn` and `/back` |
| NetherPortalFix | Portals take you back to the right place |
| Jade, AppleSkin | Extra details for players who also install them |
| Lithium, FerriteCore, Krypton, Clumps, Chunky | Less lag |

---

# Looking after it

## Backups

**Backups** on the website saves the world, admins, allowed list and bans to `control-panel/backups`. Tap **Back up now** before you change mods or versions, and copy important backups to another device.

You can move a world to a newer Minecraft version, but not back to an older one.

## After the PC restarts

The website comes back by itself if Docker starts by itself:

- **Docker Desktop:** turn on starting at sign-in. The PC also has to sign in.
- **Linux:** run `sudo systemctl enable docker`.

Minecraft stays off if it was off before.

## Change mods or the version

Both are in **Settings**. Back up first, and check on [Modrinth](https://modrinth.com/mods) that every mod in the list supports the version you want. Avoid `LATEST`, because it can move to a version that some mods don't support yet.

## The containers

| Container | What it is |
|---|---|
| `server-panel` | The website |
| `server-game` | Minecraft. It shows **Exited** when the server is off. |
| `server-tunnel` | The public game address |

`docker ps -a` lists them, and `docker logs -f server-game` shows Minecraft's messages. Turn the server on and off from the website rather than with `docker start` or `docker stop`.

## If something goes wrong

| Problem | What to do |
|---|---|
| The website doesn't open | Check that the PC is on and online and that Docker is running. Then run `tailscale funnel status` on the PC. |
| "Something's wrong" after you turn it on | Open **Console** and read the red lines. If they name a mod, remove it from the list in **Settings** and start again. |
| Friends can't connect | Check that the server is on, their name is on the allowed list, and they're playing 26.3. Then use **Check it works**. |
| One friend still can't connect | Ask them to try mobile data. Some internet providers may block playit addresses. |
| "Port 25565 is already used" | Another Minecraft server is running on the PC. Stop that one first. |

## Forgot the password?

On the server PC, run this in the `control-panel` folder, then open http://localhost:8090 to choose a new one:

```
docker compose exec panel python3 /app/server.py reset-password
```

## Install a newer copy of this website

In this folder, run:

```
git pull
docker compose up -d --build
```

Your password, settings, backups and world stay.

## Take it offline or remove it

- **Take the website off the internet:** `tailscale funnel reset`. This clears all Funnel and Serve sharing on that PC.
- **Remove the website:** remove the public address on the website first, then run `docker compose down` in this folder. The Minecraft server and its world stay.

## Keep it safe

- The website controls Docker, which means it could control the whole PC. Only share the password with people you trust.
- Keep "Only let in people on the allowed list" on. Strangers can find public servers.
