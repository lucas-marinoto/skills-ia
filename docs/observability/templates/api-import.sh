#!/usr/bin/env bash
# api-import.sh — Import idempotente de artefatos Datadog via API
#
# Uso:
#   ./api-import.sh <kind> <file.json>
#
#   <kind>: dashboard | monitor | slo
#
# Segurança (regras NÃO-NEGOCIÁVEIS):
#   - Credenciais SÓ vêm de variável de ambiente exportada no shell.
#   - Este script NUNCA logga o valor de DD_API_KEY ou DD_APP_KEY.
#   - O script recusa rodar se as variáveis vierem vazias.
#   - Nunca passe a chave como argumento posicional (vai pro histórico).
#
# Variáveis de ambiente esperadas:
#   DD_SITE      (default: datadoghq.com)
#   DD_API_KEY   (obrigatório, exportado, nunca em arquivo versionado)
#   DD_APP_KEY   (obrigatório, exportado, nunca em arquivo versionado)
#
# Idempotência:
#   Grava o ID retornado em ./.dd-state/<kind>/<basename>.id
#   Em runs seguintes faz PUT em vez de POST.

set -euo pipefail

DD_SITE="${DD_SITE:-datadoghq.com}"

# Verificação explícita — mensagem útil em vez de erro críptico
if [[ -z "${DD_API_KEY:-}" || -z "${DD_APP_KEY:-}" ]]; then
  cat >&2 <<'EOF'
ERRO: DD_API_KEY e DD_APP_KEY precisam estar exportadas no ambiente.

Exemplos:
  export DD_API_KEY="$(op read 'op://Eng/Datadog/api-key')"            # 1Password CLI
  export DD_APP_KEY="$(op read 'op://Eng/Datadog/app-key')"
  # ou
  export DD_API_KEY="$(aws secretsmanager get-secret-value \
    --secret-id datadog/api-key --query SecretString --output text)"

NUNCA coloque as chaves em arquivo versionado, nem como argumento
posicional na linha de comando.
EOF
  exit 1
fi

# Reforço: variáveis NÃO devem ser exportadas como nome contendo "PRINT"
# nem aparecer em `set -x`. Desabilita debug se acidentalmente ativo.
set +x

if ! command -v jq >/dev/null; then
  echo "Erro: jq é obrigatório (apt install jq / brew install jq)" >&2
  exit 1
fi

KIND="${1:?Falta <kind>: dashboard | monitor | slo}"
FILE="${2:?Falta <file.json>}"

case "$KIND" in
  dashboard) ENDPOINT="api/v1/dashboard" ;;
  monitor)   ENDPOINT="api/v1/monitor"   ;;
  slo)       ENDPOINT="api/v1/slo"       ;;
  *) echo "kind inválido: $KIND" >&2; exit 2 ;;
esac

STATE_DIR=".dd-state/$KIND"
mkdir -p "$STATE_DIR"
STATE_FILE="$STATE_DIR/$(basename "$FILE" .json).id"

API_URL="https://api.${DD_SITE}/${ENDPOINT}"

if [[ -f "$STATE_FILE" ]]; then
  ID="$(cat "$STATE_FILE")"
  echo "==> UPDATE $KIND id=$ID  (file=$FILE)"
  HTTP_METHOD="PUT"
  TARGET_URL="${API_URL}/${ID}"
else
  echo "==> CREATE $KIND  (file=$FILE)"
  HTTP_METHOD="POST"
  TARGET_URL="$API_URL"
fi

RESPONSE_FILE="$(mktemp)"
HTTP_CODE="$(curl -sS -o "$RESPONSE_FILE" -w "%{http_code}" \
  -X "$HTTP_METHOD" "$TARGET_URL" \
  -H "Content-Type: application/json" \
  -H "DD-API-KEY: ${DD_API_KEY}" \
  -H "DD-APPLICATION-KEY: ${DD_APP_KEY}" \
  --data-binary "@${FILE}")"

if [[ ! "$HTTP_CODE" =~ ^2 ]]; then
  echo "ERRO HTTP $HTTP_CODE" >&2
  cat "$RESPONSE_FILE" >&2
  rm -f "$RESPONSE_FILE"
  exit 3
fi

NEW_ID="$(jq -r '.id // .data.id // empty' "$RESPONSE_FILE")"
if [[ -z "$NEW_ID" ]]; then
  echo "Aviso: resposta sem campo .id — verifique manualmente:" >&2
  cat "$RESPONSE_FILE" >&2
else
  echo "$NEW_ID" > "$STATE_FILE"
  echo "OK  $KIND id=$NEW_ID"
  case "$KIND" in
    dashboard) echo "URL: https://app.${DD_SITE}/dashboard/${NEW_ID}" ;;
    monitor)   echo "URL: https://app.${DD_SITE}/monitors/${NEW_ID}"  ;;
    slo)       echo "URL: https://app.${DD_SITE}/slo?slo_id=${NEW_ID}" ;;
  esac
fi

rm -f "$RESPONSE_FILE"
