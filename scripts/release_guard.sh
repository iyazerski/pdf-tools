#!/usr/bin/env bash
set -euo pipefail

revision() {
  kubectl -n "${NAMESPACE}" get deployment/pdf-tools --ignore-not-found \
    -o jsonpath='{.metadata.annotations.deployment\.kubernetes\.io/revision}'
}

# Traefik may still route to old pods for a few seconds after rollout.
smoke() {
  local url="$1" code attempt
  for attempt in {1..6}; do
    if code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 15 "$url")" && [[ "$code" == 200 ]]; then
      echo "OK   $code $url"
      return 0
    fi
    if (( attempt < 6 )); then sleep 10; fi
  done
  echo "FAIL $url (expected a complete HTTP 200 response, got $code)" >&2
  return 1
}

case "${1:-}" in
  record)
    previous="$(revision)"
    echo "revision=$previous" >> "$GITHUB_OUTPUT"
    ;;
  smoke)
    smoke "https://${PUBLIC_HOST}/"
    smoke "https://${PUBLIC_HOST}/healthz"
    ;;
  restore)
    current="$(revision)"
    if [[ -n "$PREVIOUS_REVISION" && "$current" != "$PREVIOUS_REVISION" ]]; then
      kubectl -n "${NAMESPACE}" rollout undo deployment/pdf-tools --to-revision="$PREVIOUS_REVISION"
      kubectl -n "${NAMESPACE}" rollout status deployment/pdf-tools --timeout=300s
    fi
    ;;
  *)
    echo "Usage: $0 record|smoke|restore" >&2
    exit 2
    ;;
esac
