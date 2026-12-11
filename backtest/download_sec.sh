#!/bin/bash
# Descarga los ficheros trimestrales de Form 3/4/5 de la SEC. El contacto sale de $SEC_CONTACT.
set -e
[ -n "$SEC_CONTACT" ] || { echo "falta SEC_CONTACT"; exit 1; }
mkdir -p "$(dirname "$0")/sec" && cd "$(dirname "$0")/sec"
for q in 2022q1 2022q2 2022q3 2022q4 2023q1 2023q2 2023q3 2023q4 2024q1 2024q2 2024q3 2024q4 2025q1 2025q2 2025q3 2025q4 2026q1 2026q2 2026q3; do
  [ -s $q.zip ] && unzip -tq $q.zip >/dev/null 2>&1 && continue
  curl -s -A "Stonks backtest $SEC_CONTACT" -H "Accept-Encoding: gzip, deflate" -o $q.zip -w "$q %{http_code} %{size_download}\n" \
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/${q}_form345.zip"
  sleep 1
done
# Enlaces publicados (por si los trimestres recientes tienen otro nombre)
curl -s -A "Stonks backtest $SEC_CONTACT" "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets" | grep -oE 'href="[^"]*(2026|form345)[^"]*"' | sort -u | head -40
