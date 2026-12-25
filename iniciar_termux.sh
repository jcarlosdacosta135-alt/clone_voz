#!/data/data/com.termux/files/usr/bin/bash
# Inicia o Clonar-voz adaptado (Flask, CPU) sem tocar no VozIA ULTRA.
set -u
cd "$(dirname "$0")" || exit 1
if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock || true
fi
export PUERTO="${PUERTO:-8081}"
echo "Clonar-voz (Termux) em http://127.0.0.1:$PUERTO"
echo "Ctrl+C encerra. Use apenas voz propria ou com consentimento."
if command -v termux-open-url >/dev/null 2>&1; then
  (sleep 2; termux-open-url "http://127.0.0.1:$PUERTO") &
fi
exec python app_termux.py
