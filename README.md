# 🛡️ Heimdall

🇩🇪 Deutsch · 🇬🇧 [English](README.en.md)

**Ausfallsicherung für den Server zu Hause** – ein kleiner, gemieteter Ersatzserver bewacht deinen Heimserver.
Fällt der Heimserver aus (Strom, Internet, Defekt), übernimmt der Ersatzserver automatisch die wichtigsten Webseiten
und Dienste. Ist der Heimserver wieder da, wird alles zurückkopiert und zurückgeschaltet.

```
   Heimserver (Hauptserver)  ◀── WireGuard ──▶  Ersatzserver (feste IP, Heimdall läuft hier)
          ▲                                              │
          └──────── DNS zeigt normal hierher ────────────┘  im Notfall: DNS → Ersatzserver
```

![Heimdall: Mails und Status](docs/heimdall-vorschau.png)

## Warum „Heimdall“?

In der nordischen Sage ist **Heimdall** der Wächter der Götter. Er wohnt am Ende von **Bifröst**, der Regenbogenbrücke
zwischen der Welt der Menschen und der Welt der Götter, und lässt sie nie aus den Augen. Er braucht weniger Schlaf als ein
Vogel, sieht hundert Meilen weit – bei Tag und bei Nacht – und hört sogar das Gras wachsen. Naht Gefahr, bläst er in sein
Horn **Gjallarhorn**, dass es in allen Welten zu hören ist.

Genau das ist die Aufgabe dieses Projekts:

| Heimdall in der Sage | Heimdall hier |
|---|---|
| bewacht die Brücke zwischen den Welten | bewacht die Verbindung zwischen deinen **Servern** (heute: ein Heimserver und ein Ersatzserver) |
| schläft nie, sieht und hört alles | prüft **jede Minute** – über den VPN-Tunnel **und** von außen über das Internet |
| bläst bei Gefahr das Gjallarhorn | schickt eine **Mail**, sobald etwas nicht stimmt |
| hält die Brücke offen | sorgt dafür, dass die **Seiten erreichbar bleiben** – egal, welcher Server gerade ausfällt |

## Was Heimdall macht

| Teil | Takt | Aufgabe |
|---|---|---|
| **Wächter** | jede Minute | Ist der Heimserver erreichbar (über WireGuard **und** von außen)? Nach X Minuten Ausfall → Notbetrieb. Heim-IP geändert → DNS nachziehen. |
| **Spiegel** | alle 15 Min | Kopiert Webseiten (inkl. SQLite sauber per `.backup`), Docker-Dienste (Daten + Datenbank-Dump + `docker-compose.yml` mit gleichen Image-Versionen) und HTTPS-Zertifikate. Prüft, ob die Kopie vollständig ist. |
| **Notbetrieb** | auf Befehl / automatisch | Dienste starten, Traefik-Router an, DNS umstellen, Offline-Seite für alles, was nicht gespiegelt wird. **Rückkehr:** Änderungen zurückkopieren, DNS zurück. |
| **Mails** | bei Ereignissen | Schöne HTML-Mails (Farbe + Icons) mit Textfassung – nur, wenn etwas passiert. |
| **Grafana** | optional | Messwerte über den node_exporter-textfile-collector. |

**„Plan B“** (geplant umschalten, z. B. vor einem Umzug): `heimdall plan-b` – erst wird auf dem Heimserver alles angehalten und ein letztes Mal kopiert, dann übernimmt der Ersatzserver. Kein Datenverlust.

## Voraussetzungen

- **Zwei Linux-Server** (getestet mit Debian/Ubuntu/Linux Mint), Heimdall läuft auf dem **Ersatzserver** als root
- **WireGuard** zwischen beiden; der Ersatzserver kann sich per SSH-Schlüssel als root am Heimserver anmelden
- **Docker + Docker Compose**, **Traefik** als Reverse-Proxy (file-provider + Let's-Encrypt), **Apache + PHP-FPM** für Webseiten
- **DynDNS** mit dyndns2-Protokoll (z. B. Strato, DuckDNS, dynv6, No-IP) für die Hauptadresse
- Pakete: `rsync sqlite3 dnsutils curl openssl msmtp python3 python3-yaml wireguard-tools`

## Installation (auf dem Ersatzserver)

```bash
git clone https://github.com/Lifelab89/Heimdall.git /opt/heimdall
mkdir -p /etc/heimdall/dienste.d
cp /opt/heimdall/konfig/heimdall.conf.beispiel /etc/heimdall/heimdall.conf
cp /opt/heimdall/konfig/dyndns.json.beispiel   /etc/heimdall/dyndns.json
chmod 600 /etc/heimdall/heimdall.conf /etc/heimdall/dyndns.json
nano /etc/heimdall/heimdall.conf      # alle <…> anpassen
nano /etc/heimdall/dyndns.json
# optional: Docker-Dienste – je Dienst eine Datei, Vorlage: konfig/dienste.d/paperless.conf.beispiel
ln -s /opt/heimdall/bin/heimdall /usr/local/bin/heimdall
cp /opt/heimdall/systemd/* /etc/systemd/system/ && systemctl daemon-reload
# Apache: apache/heimdall-spiegel.conf anpassen und aktivieren, Offline-Seite nach /var/www/heimdall-offline/
```

**Wichtig – Reihenfolge:**
1. Erst nur den **Spiegel** starten: `systemctl enable --now heimdall-spiegel.timer` und `heimdall` aufrufen, bis „Kopie vollständig ✓“ steht.
2. Dann den **Wächter**: `systemctl enable --now heimdall-waechter.timer` (mit `AUTO_UMSCHALTUNG=0` – zunächst nur Mails).
3. Einen **Probelauf** machen: `heimdall plan-b` → alles prüfen → `heimdall zurueck`.
4. Erst danach `AUTO_UMSCHALTUNG=1` setzen.
5. DynDNS-Programme auf dem Heimserver (z. B. ddclient) **abschalten** – ab jetzt setzt nur Heimdall die Adresse.

**Tipp:** Unterdomains als **CNAME** auf die Hauptadresse anlegen – dann muss bei einer Umschaltung nur **eine** Adresse geändert werden.

**Tipp:** Hält dein nächtliches Backup auf dem Hauptserver die Container kurz an, meldet der Spiegel sonst jede Nacht einen Fehler. Mit `DIENSTE_PAUSE_WENN` (z. B. `"systemctl is-active borg-backup.service | grep -Eqx 'active|activating|deactivating'"`) lässt Heimdall die Docker-Dienste in dieser Zeit einfach aus.

## Grafana (optional)

![Heimdall in Grafana](docs/heimdall-grafana.png)

1. In `heimdall.conf` `TEXTFILE_DIR` auf den Ordner des node_exporter-textfile-collectors setzen – der Wächter schreibt dort jede Minute `heimdall.prom`.
2. In Grafana **Dashboards → New → Import** → Datei `grafana/heimdall-dashboard.json` hochladen → deine Prometheus-Datenquelle auswählen.

Vier Kacheln mit je mehreren Werten: **Server** (wo läuft alles, Hauptserver über WireGuard / Internet erreichbar?), **Überwachung**
(Wächter läuft, Ausfall seit, Automatik an), **Bereitschaft** (letzte Kopie, vollständig, DynDNS ok) und **Verlauf** (grau, nur Info).

## Befehle

```
heimdall                 Status auf einen Blick
heimdall log waechter    letzte Meldungen (waechter | spiegel | notbetrieb)
heimdall einstellungen   Einstellungen anzeigen (ohne Passwörter)
heimdall plan-b          geplant umschalten (Hauptserver bleibt an; zum Ausschalten: heimdall-notbetrieb an --geplant --ausschalten)
heimdall zurueck         zurückschalten
```

## Grenzen – bitte lesen

- Heimdall ist aus einem privaten Heim-Setup entstanden und auf **dieses Muster** zugeschnitten (Traefik + Apache + Docker Compose).
  Für andere Setups musst du die Skripte anpassen.
- Während des Notbetriebs gemachte **Löschungen** in Webseiten-Ordnern werden beim Zurückkopieren nicht übertragen (nur neue/geänderte Dateien).
- Bei der Rückkehr gilt für Dienste der Stand des Ersatzservers. Dateien, die **kurz vor dem Ausfall** auf dem Hauptserver
  gespeichert, aber noch nicht gespiegelt wurden, werden vorher nach `RETTEN_ORDNER-<Datum>/` gerettet und in der
  Rückkehr-Mail aufgelistet (nach `RETTEN_TAGE` gelöscht). Datenbank-Einträge dazu gehen verloren – Dateien bei Bedarf neu hochladen.
- Container-/Netz-Namen, die auf beiden Servern gleich heißen, können sich auf dem Ersatzserver in die Quere kommen – dann die
  `docker-compose.yml` auf dem Ersatzserver anpassen (siehe `bin/heimdall-compose.py`).
- **Keine Garantie** – teste mit einem Probelauf, bevor du dich darauf verlässt, und behalte deine normalen Backups!

## Lizenz

**PolyForm Noncommercial 1.0.0** (siehe [LICENSE.md](LICENSE.md)):
✅ **kostenlos für private Nutzung**, Vereine, Schulen und andere nicht-kommerzielle Zwecke.
💼 **Kommerzielle Nutzung** nur mit Lizenz – was als kommerziell gilt und wie du eine Lizenz bekommst: **[KOMMERZIELL.md](KOMMERZIELL.md)**.

Required Notice: Copyright (c) 2026 Jason (https://github.com/Lifelab89/Heimdall)
