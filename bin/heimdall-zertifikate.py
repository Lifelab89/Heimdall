#!/usr/bin/env python3
# heimdall-zertifikate.py < acme.json-des-Hauptservers
# Legt die Zertifikate (ZERT_DOMAINS) für Traefik auf diesem Server bereit:
#   <TRAEFIK_ACME-Ordner>/von-haupt/<domain>.crt/.key  +  <TRAEFIK_DYNAMIC>/heimdall-zertifikate.yml (tls.certificates)
# So gibt es im Notbetrieb sofort gültiges HTTPS. Abgelaufene Zertifikate werden übersprungen.
# Außerdem: alte, abgelaufene Einträge DIESER Adressen in Traefiks eigenem acme.json entfernen (sonst bevorzugt Traefik sie).
import base64, json, os, subprocess, sys

def conf(name, standard):
    try:
        for z in open(os.environ.get('HEIMDALL_CONF', '/etc/heimdall/heimdall.conf')):
            z = z.split('#')[0].strip()
            if z.startswith(name + '='): return z.split('=', 1)[1].strip().strip('"\'')
    except OSError: pass
    return standard

DOMAINS = conf('ZERT_DOMAINS', '').split()
ACME = conf('TRAEFIK_ACME', '/root/docker/traefik/letsencrypt/acme.json')
ORDNER = os.path.join(os.path.dirname(ACME), 'von-haupt')
IM_CONTAINER = conf('TRAEFIK_ACME_IM_CONTAINER', '/letsencrypt') + '/von-haupt'
DYN = os.path.join(conf('TRAEFIK_DYNAMIC', '/root/docker/traefik/dynamic'), 'heimdall-zertifikate.yml')

def gueltig(pem, sek=86400):
    return subprocess.run(['openssl', 'x509', '-noout', '-checkend', str(sek)], input=pem, capture_output=True).returncode == 0

d = json.load(sys.stdin)
certs = {c['domain']['main']: c for v in d.values() for c in (v.get('Certificates') or [])}
os.makedirs(ORDNER, mode=0o700, exist_ok=True)
geaendert, fehlt = False, []
def schreibe(pfad, daten):
    global geaendert
    if os.path.exists(pfad) and open(pfad, 'rb').read() == daten: return
    tmp = pfad + '.neu'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f: f.write(daten)
    os.replace(tmp, pfad); geaendert = True
yml = ['# AUTOMATISCH von Heimdall – Zertifikate des Hauptservers für den Notbetrieb', 'tls:', '  certificates:']
for dom in DOMAINS:
    if dom not in certs: fehlt.append(dom); continue
    crt = base64.b64decode(certs[dom]['certificate'])
    if not gueltig(crt): fehlt.append(dom + ' (abgelaufen)'); continue
    schreibe(f'{ORDNER}/{dom}.crt', crt); schreibe(f'{ORDNER}/{dom}.key', base64.b64decode(certs[dom]['key']))
    yml += [f'    - certFile: {IM_CONTAINER}/{dom}.crt', f'      keyFile: {IM_CONTAINER}/{dom}.key']
schreibe(DYN, ('\n'.join(yml) + '\n').encode())
print(f"{len(DOMAINS) - len(fehlt)} Zertifikate{' (neu geschrieben)' if geaendert else ' (unverändert)'}" + (f"; FEHLT: {', '.join(fehlt)}" if fehlt else ''))
try:
    a = json.load(open(ACME)); raus = []
    for v in a.values():
        bleibt = []
        for c in (v.get('Certificates') or []):
            (raus.append(c['domain']['main']) if c['domain']['main'] in DOMAINS and not gueltig(base64.b64decode(c['certificate']), 604800) else bleibt.append(c))
        v['Certificates'] = bleibt
    if raus:
        tmp = ACME + '.neu'
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: json.dump(a, f, indent=2)
        os.replace(tmp, ACME); subprocess.run(['docker', 'restart', 'traefik'], capture_output=True)
        print('Alte Traefik-Zertifikate entfernt, Traefik neu gestartet: ' + ', '.join(raus))
except FileNotFoundError:
    pass
sys.exit(3 if fehlt else 0)
