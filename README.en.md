# 🛡️ Heimdall

🇩🇪 [Deutsch](README.md) · 🇬🇧 English

**Failover for your home server** – a small rented backup server keeps watch over your home server.
If the home server goes down (power, internet, hardware), the backup server automatically takes over the most important
websites and services. When the home server is back, all changes are copied back and traffic is switched back.

```
   Home server (main)  ◀── WireGuard ──▶  Backup server (static IP, Heimdall runs here)
          ▲                                        │
          └────── DNS points here normally ────────┘  on failure: DNS → backup server
```

![Heimdall mails and status](docs/heimdall-vorschau.png)

## Why “Heimdall”?

In Norse mythology **Heimdall** is the watchman of the gods. He lives at the end of **Bifröst**, the rainbow bridge between
the world of humans and the world of the gods, and never lets it out of his sight. He needs less sleep than a bird, sees a
hundred miles by day and by night and can even hear the grass grow. When danger approaches, he blows his horn
**Gjallarhorn** so loudly that it is heard in all worlds.

That is exactly what this project does:

| Heimdall in the saga | Heimdall here |
|---|---|
| guards the bridge between the worlds | guards the link between your **servers** (today: one home server and one backup server) |
| never sleeps, sees and hears everything | checks **every minute** – through the VPN tunnel **and** from the outside internet |
| blows the Gjallarhorn when danger comes | sends you an **e-mail** as soon as something is wrong |
| keeps the bridge open | makes sure your **sites stay reachable** – no matter which server is down |

## What Heimdall does

| Part | Interval | Task |
|---|---|---|
| **Watcher** | every minute | Is the home server reachable (via WireGuard **and** from outside)? After X minutes of outage → failover. Home IP changed → update DNS. |
| **Mirror** | every 15 min | Copies websites (SQLite safely via `.backup`), Docker services (data + database dump + `docker-compose.yml` pinned to the same image versions) and HTTPS certificates. Verifies that the copy is complete. |
| **Failover** | on demand / automatic | Starts services, enables Traefik routers, switches DNS, shows an offline page for everything not mirrored. **Failback:** copies changes back, switches DNS back. |
| **Mails** | on events | Nice HTML mails (colours + icons) with a plain-text part – only when something happens. |
| **Grafana** | optional | Metrics via the node_exporter textfile collector. |

**“Plan B”** (planned switchover, e.g. before a move): `heimdall plan-b` – everything on the home server is stopped and copied
one last time, then the backup server takes over. No data loss.

## Requirements

- **Two Linux servers** (tested with Debian/Ubuntu/Linux Mint); Heimdall runs on the **backup server** as root
- **WireGuard** between them; the backup server can log in to the home server as root with an SSH key
- **Docker + Docker Compose**, **Traefik** as reverse proxy (file provider + Let's Encrypt), **Apache + PHP-FPM** for websites
- **Dynamic DNS** with the dyndns2 protocol (e.g. Strato, DuckDNS, dynv6, No-IP) for the main domain
- Packages: `rsync sqlite3 dnsutils curl openssl msmtp python3 python3-yaml wireguard-tools`

> ℹ️ Configuration keys, messages and comments are in German (the project started as a German home-lab setup).
> The example config explains every setting – a translation tool helps if needed.

## Installation (on the backup server)

```bash
git clone https://github.com/Lifelab89/Heimdall.git /opt/heimdall
mkdir -p /etc/heimdall/dienste.d
cp /opt/heimdall/konfig/heimdall.conf.beispiel /etc/heimdall/heimdall.conf
cp /opt/heimdall/konfig/dyndns.json.beispiel   /etc/heimdall/dyndns.json
chmod 600 /etc/heimdall/heimdall.conf /etc/heimdall/dyndns.json
nano /etc/heimdall/heimdall.conf      # replace every <…>
nano /etc/heimdall/dyndns.json
# optional: Docker services – one file per service, template: konfig/dienste.d/paperless.conf.beispiel
ln -s /opt/heimdall/bin/heimdall /usr/local/bin/heimdall
cp /opt/heimdall/systemd/* /etc/systemd/system/ && systemctl daemon-reload
# Apache: adapt and enable apache/heimdall-spiegel.conf, put the offline page into /var/www/heimdall-offline/
```

**Important – in this order:**
1. Start the **mirror** only: `systemctl enable --now heimdall-spiegel.timer`, run `heimdall` until it shows “Kopie vollständig ✓”.
2. Then the **watcher**: `systemctl enable --now heimdall-waechter.timer` (with `AUTO_UMSCHALTUNG=0` – mails only at first).
3. Do a **test run**: `heimdall plan-b` → check everything → `heimdall zurueck`.
4. Only then set `AUTO_UMSCHALTUNG=1`.
5. **Disable** other dynamic-DNS clients on the home server (e.g. ddclient) – from now on only Heimdall sets the address.

**Tip:** Create subdomains as **CNAME** of the main domain – then only **one** record has to change during a switchover.

**Tip:** If your nightly backup on the home server stops the containers for a while, the mirror would report an error every night. Set `DIENSTE_PAUSE_WENN` (e.g. `"systemctl is-active borg-backup.service | grep -Eqx 'active|activating|deactivating'"`) and Heimdall simply skips the Docker services during that time.

## Grafana (optional)

![Heimdall in Grafana](docs/heimdall-grafana.png)

1. Set `TEXTFILE_DIR` in `heimdall.conf` to your node_exporter textfile-collector directory – the watcher writes `heimdall.prom` there every minute.
2. In Grafana: **Dashboards → New → Import** → upload `grafana/heimdall-dashboard.json` → pick your Prometheus data source.

Four tiles with several values each: **Server** (where is everything running, is the home server reachable via WireGuard / internet?),
**Überwachung** (watcher running, outage duration, automation on), **Bereitschaft** (last copy, complete, DynDNS ok) and **Verlauf** (grey, info only).

## Commands

```
heimdall                 status at a glance
heimdall log waechter    latest messages (waechter | spiegel | notbetrieb)
heimdall einstellungen   show settings (without passwords)
heimdall plan-b          planned switchover (home server stays on; to power it off: heimdall-notbetrieb an --geplant --ausschalten)
heimdall zurueck         switch back
```

## Limitations – please read

- Heimdall grew out of a private home setup and is built for **this pattern** (Traefik + Apache + Docker Compose).
  Other setups need changes to the scripts.
- **Deletions** made in website folders during failover are not copied back (only new/changed files).
- On return, services take the state of the standby server. Files saved on the main server **shortly before the outage**
  but not yet mirrored are first rescued to `RETTEN_ORDNER-<date>/` and listed in the return mail (deleted after
  `RETTEN_TAGE`). Their database entries are lost – re-upload the files if needed.
- Container/network names that exist on both servers may clash on the backup server – adjust the backup server's
  `docker-compose.yml` then (see `bin/heimdall-compose.py`).
- **No warranty** – do a test run before you rely on it, and keep your normal backups!

## License

**PolyForm Noncommercial 1.0.0** (see [LICENSE.md](LICENSE.md)):
✅ **free for personal use**, clubs, schools and other non-commercial purposes.
💼 **Commercial use** requires a license – prices and how to get one: **[KOMMERZIELL.md](KOMMERZIELL.md)**
(German; in short: small company 49 €/year, company 149 €/year, service providers 19 € per customer/year, one-time 129 € –
contact **jason@illg.me** or open a GitHub issue).

Required Notice: Copyright (c) 2026 Jason (https://github.com/Lifelab89/Heimdall)
