#!/usr/bin/env bash
set -euo pipefail

WITH_EXAMPLES=false
ARGS=()
for arg in "$@"; do
  case "$arg" in
    --with-examples)
      WITH_EXAMPLES=true
      ;;
    -h|--help)
      echo "Usage: $0 [--with-examples] <schema.json|swagger.yaml>" >&2
      exit 0
      ;;
    *)
      ARGS+=("$arg")
      ;;
  esac
done

if [[ ${#ARGS[@]} -lt 1 ]]; then
  echo "Usage: $0 [--with-examples] <schema.json|swagger.yaml>" >&2
  exit 1
fi

FILE="${ARGS[0]}"
if [[ ! -f "$FILE" ]]; then
  echo "Error: File not found: $FILE" >&2
  exit 1
fi

JQ_FILTER='
def ref_link:
  if startswith("#/components/schemas/") then
    sub("^#/components/schemas/"; "") | "[" + . + "](#" + . + ")"
  elif startswith("#/definitions/") then
    sub("^#/definitions/"; "") | "[" + . + "](#" + . + ")"
  elif startswith("#/$defs/") then
    sub("^#/\\$defs/"; "") | "[" + . + "](#" + . + ")"
  elif startswith("#/") then
    sub("^#/"; "") | "[" + . + "](#" + . + ")"
  elif test("/[^/]+\\.json#/") then
    capture(".*/(?<f>[^/]+)\\.json#/(?<m>.+)$") | "[" + .m + "](" + .f + ".md#" + .m + ")"
  else
    .
  end;

def type_str:
  if type == "array" then (map(tostring) | join(" | "))
  elif . == null then "-"
  else tostring
  end;

def fmt_type:
  if (.["$ref"]? // null) != null then (.["$ref"] | ref_link)
  elif .type? == "array" then
    (.items? | if type == "object" then . else {} end) as $it
    | if ($it["$ref"]? // null) != null then "array of " + ($it["$ref"] | ref_link)
      elif ($it.type? // null) != null then "array of " + ($it.type | type_str) + (if ($it.format? // null) != null then " (" + ($it.format | tostring) + ")" else "" end)
      else "array" end
  else
    ((.type? // "-") | type_str) + (if (.format? // null) != null then " (" + (.format | tostring) + ")" else "" end)
  end;

def fmt_opts:
  [
    ((.enum? // []) | map(tostring) | join(", ")),
    ((.items? | if type == "object" then (.enum? // []) else [] end) | map(tostring) | join(", ")),
    (if .minimum? != null then "min: " + (.minimum | tostring) else "" end),
    (if .maximum? != null then "max: " + (.maximum | tostring) else "" end)
  ] | map(select(length > 0)) | join("; ");

def fmt_example:
  if (type == "object") and has("example") and (.example != null) then
    if (.example | type) == "object" or (.example | type) == "array" then
      "`" + (.example | tojson | gsub("\\|"; "\\|")) + "`"
    else
      "`" + (.example | tostring | gsub("[\r\n]+"; " ") | gsub("\\|"; "\\|")) + "`"
    end
  else
    ""
  end;

def flatten_props(prefix):
  to_entries[]
  | .key as $k
  | .value as $v
  | (if prefix == "" then $k else prefix + "." + $k end) as $name
  | if ($v | type == "object") and ($v.properties? != null) then
      ($v.properties | flatten_props($name))
    elif ($v | type == "object") and ($v.type? == "array") and (($v.items? | type) == "object") and ($v.items.properties? != null) then
      ($v.items.properties | flatten_props($name + "[]"))
    elif $with_examples then
      "| `\($name)` | \($v | fmt_type) | \($v | fmt_opts) | \($v | fmt_example) | \((($v.description? // "") | gsub("[\r\n]+"; " ") | gsub("\\|"; "\\|"))) |"
    else
      "| `\($name)` | \($v | fmt_type) | \($v | fmt_opts) | \((($v.description? // "") | gsub("[\r\n]+"; " ") | gsub("\\|"; "\\|"))) |"
    end;

(.components.schemas // .definitions // ."$defs" // .)
| to_entries[]
| select(.value | type == "object")
| if (.value.properties? != null) or ((.value.allOf? // []) | any(type == "object" and .properties? != null)) then
    "### " + .key,
    (if $with_examples then
      "| Field Name | Data Type | Unit / Options | Example | Description |",
      "| :--- | :--- | :--- | :--- | :--- |"
    else
      "| Field Name | Data Type | Unit / Options | Description |",
      "| :--- | :--- | :--- | :--- |"
    end),
    (
      [.value.properties?, (.value.allOf?[]? | select(type == "object") | .properties?)]
      | map(select(type == "object"))
      | .[]
      | flatten_props("")
    ),
    (if $with_examples and (.value.example? != null) then
      "",
      "**Example:**",
      "```json",
      (.value.example | tojson),
      "```"
    else
      empty
    end),
    ""
  elif .value.enum? != null then
    "### " + .key + " (Enum)",
    "| Field / Type | Data Type | Allowed Values | Description |",
    "| :--- | :--- | :--- | :--- |",
    "| `\(.key)` | \((.value.type? // "string") | type_str) | \((.value.enum | map(tostring) | join(", "))) | \(((.value.description? // "") | gsub("[\r\n]+"; " ") | gsub("\\|"; "\\|"))) |",
    ""
  else
    empty
  end
'

case "$FILE" in
  *.[yY][aA][mM][lL]|*.[yY][mM][lL])
    if command -v yq >/dev/null 2>&1; then
      yq -o=json '.' "$FILE" | jq -r --argjson with_examples "$WITH_EXAMPLES" "$JQ_FILTER"
    elif python3 -c 'import yaml' >/dev/null 2>&1; then
      python3 -c 'import sys,json,yaml; json.dump(yaml.safe_load(sys.stdin), sys.stdout, default=str)' < "$FILE" | jq -r --argjson with_examples "$WITH_EXAMPLES" "$JQ_FILTER"
    elif command -v uv >/dev/null 2>&1; then
      uv run --quiet --with pyyaml python3 -c 'import sys,json,yaml; json.dump(yaml.safe_load(sys.stdin), sys.stdout, default=str)' < "$FILE" | jq -r --argjson with_examples "$WITH_EXAMPLES" "$JQ_FILTER"
    else
      echo "Error: YAML input requires yq, python3-pyyaml, or uv." >&2
      exit 1
    fi
    ;;
  *)
    jq -r --argjson with_examples "$WITH_EXAMPLES" "$JQ_FILTER" "$FILE"
    ;;
esac
