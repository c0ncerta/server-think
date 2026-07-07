#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  BACKUP_ENCRYPTION_PASSPHRASE=... scripts/ops/offsite_push_encrypted.sh [--file /path/backup.sql.gz] [--source-dir ./backups] [--dest-dir /offsite/path] [--keep 60]

Description:
  Encrypts a backup dump and copies it to an offsite directory.
  Encryption uses OpenSSL AES-256-CBC with PBKDF2.

Defaults:
  file       -> latest backup in --source-dir
  source-dir -> ./backups
  dest-dir   -> $BACKUP_OFFSITE_DIR (required if not passed)
  keep       -> 60 encrypted files in destination
EOF
}

source_dir="./backups"
dest_dir="${BACKUP_OFFSITE_DIR:-}"
input_file=""
keep="60"
passphrase_var="BACKUP_ENCRYPTION_PASSPHRASE"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      input_file="${2:-}"
      shift 2
      ;;
    --source-dir)
      source_dir="${2:-}"
      shift 2
      ;;
    --dest-dir)
      dest_dir="${2:-}"
      shift 2
      ;;
    --keep)
      keep="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v openssl >/dev/null 2>&1; then
  echo "openssl not found in PATH" >&2
  exit 1
fi

if ! [[ "$keep" =~ ^[0-9]+$ ]] || [[ "$keep" -lt 1 ]]; then
  echo "--keep must be an integer >= 1" >&2
  exit 1
fi

if [[ -z "$dest_dir" ]]; then
  echo "Destination dir missing. Use --dest-dir or BACKUP_OFFSITE_DIR." >&2
  exit 1
fi

if [[ -z "${!passphrase_var:-}" ]]; then
  echo "Missing ${passphrase_var} environment variable." >&2
  exit 1
fi

if [[ -z "$input_file" ]]; then
  latest="$(ls -1t "${source_dir}"/apuesta_*.sql.gz 2>/dev/null | head -n 1 || true)"
  if [[ -z "$latest" ]]; then
    echo "No backup file found in ${source_dir}. Run backup first." >&2
    exit 1
  fi
  input_file="$latest"
fi

if [[ ! -f "$input_file" ]]; then
  echo "Backup file does not exist: $input_file" >&2
  exit 1
fi

mkdir -p "$dest_dir"

base_name="$(basename "$input_file")"
enc_name="${base_name}.enc"
tmp_enc="$(mktemp)"
trap 'rm -f "$tmp_enc"' EXIT

echo "[offsite] input=${input_file}"
echo "[offsite] destination=${dest_dir}/${enc_name}"

openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt \
  -in "$input_file" \
  -out "$tmp_enc" \
  -pass "env:${passphrase_var}"

cp "$tmp_enc" "${dest_dir}/${enc_name}"

mapfile -t encrypted_files < <(ls -1t "${dest_dir}"/apuesta_*.sql.gz.enc 2>/dev/null || true)
if [[ "${#encrypted_files[@]}" -gt "$keep" ]]; then
  for old_file in "${encrypted_files[@]:$keep}"; do
    rm -f "$old_file"
    echo "[offsite] removed ${old_file}"
  done
fi

echo "[offsite] done"
