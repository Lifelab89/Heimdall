#!/usr/bin/env python3
# heimdall-compose.py <quelle.yml> <ziel.yml> [bild=digest …]
# Baut aus der docker-compose.yml des Hauptservers die Fassung für den Ersatzserver:
#  - Images exakt wie auf dem Hauptserver (per Digest), damit Datenbank und Programm zusammenpassen
#  - traefik.enable=true → ${NOTBETRIEB:-false}: von außen erreichbar NUR im Notbetrieb
#  - restart: always → unless-stopped (sonst starten die Bereitschafts-Container nach einem Neustart von selbst)
# Benötigt PyYAML (apt install python3-yaml). Namenskonflikte mit Containern/Netzen des Ersatzservers ggf. von Hand lösen.
import sys, yaml
quelle, ziel, *paare = sys.argv[1:]
digest = dict(p.split('=', 1) for p in paare if '=' in p and p.split('=', 1)[1])
c = yaml.safe_load(open(quelle))
for s in c.get('services', {}).values():
    if s.get('image') in digest:
        s['image'] = digest[s['image']]
    if isinstance(s.get('labels'), list):
        s['labels'] = ['traefik.enable=${NOTBETRIEB:-false}' if l.strip() == 'traefik.enable=true' else l for l in s['labels']]
    elif isinstance(s.get('labels'), dict) and str(s['labels'].get('traefik.enable')).lower() == 'true':
        s['labels']['traefik.enable'] = '${NOTBETRIEB:-false}'
    if s.get('restart') == 'always':
        s['restart'] = 'unless-stopped'
open(ziel, 'w').write('# AUTOMATISCH von Heimdall erzeugt (Vorlage: Hauptserver) – nicht von Hand ändern.\n'
                      + yaml.safe_dump(c, sort_keys=False, allow_unicode=True))
