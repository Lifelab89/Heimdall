#!/bin/bash
# heimdall-lib.sh – gemeinsame Grundlage aller Heimdall-Teile (wird per „source“ eingebunden)
# Lädt /etc/heimdall/heimdall.conf (oder $HEIMDALL_CONF), setzt Standardwerte, stellt log/mail/hssh bereit.

HEIMDALL_CONF=${HEIMDALL_CONF:-/etc/heimdall/heimdall.conf}
# Standardwerte (werden von der Einstellungsdatei überschrieben)
NAME_HAUPT="Hauptserver"; NAME_ERSATZ="Ersatzserver"; MAIL_AN=""; MAIL_ABSENDER="Heimdall <heimdall@localhost>"
LINK_GRAFANA=""; LINK_STATUS=""; HAUPT_SSH=""; HAUPT_WG_PEER=""; HAUPT_WG_DEV="wg0"; HAUPT_DOMAIN=""; ERSATZ_IP=""
DYNDNS_DATEI="/etc/heimdall/dyndns.json"; DNS_PRUEF_SERVER=""; WEBROOT="/var/www/html"; DIENSTE=""; DIENSTE_PAUSE_WENN=""; HINWEIS_HOSTS=""
TRAEFIK_DYNAMIC="/root/docker/traefik/dynamic"; TRAEFIK_ACME="/root/docker/traefik/letsencrypt/acme.json"
TRAEFIK_ACME_IM_CONTAINER="/letsencrypt"; HAUPT_ACME="/root/docker/traefik/letsencrypt/acme.json"
APACHE_SERVICE="apache2-service"; ZERT_DOMAINS=""
AUSFALL_MINUTEN=5; AUSFALL_MINUTEN_WARTUNG=20; WARTUNG_FENSTER=""; RUECKKEHR_MINUTEN=30; AUTO_UMSCHALTUNG=0
ZERTIFIKAT_TAGE=14; KOPIE_FEHLT_MAIL_NACH=2; TEXTFILE_DIR=""; DATEN="/var/lib/heimdall"
[ -r "$HEIMDALL_CONF" ] && . "$HEIMDALL_CONF"

HBIN=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
mkdir -p "$DATEN"
SSHO="-o BatchMode=yes -o ConnectTimeout=10"
hssh() { ssh -n $SSHO "$HAUPT_SSH" "$@"; }          # Befehl auf dem Hauptserver
hssh_in() { ssh $SSHO "$HAUPT_SSH" "$@"; }          # … mit Eingabe von stdin
log() { echo "$(date '+%F %T') $*" >> "$DATEN/${LOGNAME_TEIL:-heimdall}.log"; }
# mail <betreff> <text> [art]   art: auto|warnung|fehler|ok|info|notfall
mail() { [ -n "$MAIL_AN" ] || return 0
  printf '%s\n' "$2" | "$HBIN/mail-schoen" --art "${3:-auto}" --server "$NAME_ERSATZ" --betreff "$1" --an "$MAIL_AN" \
    --absender "$MAIL_ABSENDER" --grafana "$LINK_GRAFANA" --status "$LINK_STATUS"; }

# Heim-IP des Hauptservers aus der WireGuard-Verbindung (leer, wenn unbekannt)
haupt_ip() { wg show "$HAUPT_WG_DEV" endpoints 2>/dev/null | awk -v p="$HAUPT_WG_PEER" '$1==p{split($2,a,":"); print a[1]}' | grep -v none; }
haupt_handshake_alter() { local h; h=$(wg show "$HAUPT_WG_DEV" latest-handshakes 2>/dev/null | awk -v p="$HAUPT_WG_PEER" '$1==p{print $2}')
  echo $(( $(date +%s) - ${h:-0} )); }

# im Wartungsfenster?  Format: "So 22:55-Mo 01:30" (Wochentage: Mo Di Mi Do Fr Sa So)
im_wartungsfenster() { [ -n "$WARTUNG_FENSTER" ] || return 1
  local tage=(x Mo Di Mi Do Fr Sa So) a b at bt az bz jetzt i
  a=${WARTUNG_FENSTER%%-*}; b=${WARTUNG_FENSTER#*-}
  for i in 1 2 3 4 5 6 7; do [ "${tage[$i]}" = "${a%% *}" ] && at=$i; [ "${tage[$i]}" = "${b%% *}" ] && bt=$i; done
  [ -n "${at:-}" ] && [ -n "${bt:-}" ] || return 1
  az=$(( at * 10000 + 10#$(echo "${a##* }" | tr -d :) ))
  bz=$(( bt * 10000 + 10#$(echo "${b##* }" | tr -d :) )); jetzt=$(( $(date +%u) * 10000 + 10#$(date +%H%M) ))
  if [ $az -le $bz ]; then [ $jetzt -ge $az ] && [ $jetzt -le $bz ]
  else [ $jetzt -ge $az ] || [ $jetzt -le $bz ]; fi
}

dienst_laden() {   # lädt /etc/heimdall/dienste.d/<name>.conf in Variablen
  VERZEICHNIS=""; APP_CONTAINER=""; DB_TYP="keine"; DB_CONTAINER=""; DB_NAME=""; DB_USER=""; DB_DIENST=""; ORDNER=""; VOLUMES=""; RETTEN_OHNE=""
  local f="/etc/heimdall/dienste.d/$1.conf"; [ -r "$f" ] || { echo "Dienst $1: $f fehlt" >&2; return 1; }
  . "$f"
}
