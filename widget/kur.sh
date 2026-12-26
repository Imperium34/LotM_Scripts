#!/usr/bin/env bash
# Widget köprüsünü kurar (bir kez; yeniden çalıştırmak zararsız). Kaldırmak:
#   systemctl --user disable --now lotm-widget.service
#   tailscale serve --https=443 --set-path=/lotm off
set -euo pipefail
cd "$(dirname "$0")"
for k in tmux tailscale python3 curl; do
  command -v "$k" >/dev/null || { echo "HATA: $k kurulu değil." >&2; exit 1; }
done
mkdir -p ~/.config/systemd/user ../Reports
ln -sf "$PWD/lotm-widget.service" ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable lotm-widget.service
systemctl --user restart lotm-widget.service

# Yalnız tailnet'e açar (serve). Funnel değil: internete açılmaz.
# HTTPS sertifikaları kapalıysa tailscale açma bağlantısını yazar.
serve=(tailscale serve --bg --https=443 --set-path=/lotm http://127.0.0.1:8767)
"${serve[@]}" || { echo "Yetki gerekiyor, sudo ile deneniyor..."; sudo "${serve[@]}"; }

ad=$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
echo "Deneniyor: https://$ad/lotm/durum (ilk sertifika bir dakika sürebilir)"
if curl -fsS --max-time 90 --retry 3 --retry-all-errors "https://$ad/lotm/durum" | python3 -m json.tool; then
  echo "$ad" > ../Reports/widget_adres.txt
  echo "TAMAM: https://$ad/lotm/  (telefonda tarayıcıdan da açılır)"
else
  echo "HATA: köprü yanıt vermedi. Günlük: journalctl --user -u lotm-widget -n 30" >&2
  exit 1
fi
