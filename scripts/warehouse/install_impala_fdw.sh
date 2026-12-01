#!/usr/bin/env bash
# Register Signals-built impala_fdw on this peer's Postgres (:5600).
# Impala, Kudu, and RustFS stay Signals services. This database is a client.
# The outbound principal is zcfg@, not signals@.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SIGNALS_ROOT="${SIGNALS_ROOT:-$HOME/local/src/wxs/signals}"
SO="${IMPALA_FDW_SO:-$SIGNALS_ROOT/components/impala_fdw/impala_fdw.so}"
if [[ ! -f "$SO" ]]; then
  SO="$SIGNALS_ROOT/.devenv/pg-ext/lib/impala_fdw.so"
fi
if [[ ! -f "$SO" ]]; then
  echo "impala_fdw.so not found. Set IMPALA_FDW_SO or SIGNALS_ROOT." >&2
  exit 1
fi

EXT_DIR="${ZCFG_PG_EXT_DIR:-$ROOT/.devenv/pg-ext}"
mkdir -p "$EXT_DIR/lib"
tmp="$EXT_DIR/lib/impala_fdw.so.new"
cp -f "$SO" "$tmp"
mv -f "$tmp" "$EXT_DIR/lib/impala_fdw.so"
FDW_SO="$EXT_DIR/lib/impala_fdw.so"

KEYTAB="${ZCFG_KRB_KEYTAB:-$SIGNALS_ROOT/.devenv/kdc/zcfg.keytab}"
if [[ ! -f "$KEYTAB" ]]; then
  echo "Kerberos keytab missing: $KEYTAB" >&2
  echo "Create zcfg@DEV.VISTA.ZNDX.ORG with scripts/kdc-init.sh in the Signals repo." >&2
  exit 1
fi

# The postmaster does not inherit this shell's library path. Stamp every
# directory the FDW and libkudu need onto the copy.
KUDU_LIB="$SIGNALS_ROOT/.devenv/impala/lib"
if command -v patchelf >/dev/null 2>&1; then
  RPATH="$KUDU_LIB"
  while IFS= read -r dir; do
    [[ -n "$dir" && -d "$dir" ]] || continue
    case ":$RPATH:" in
      *":$dir:"*) ;;
      *) RPATH="$RPATH:$dir" ;;
    esac
  done < <(ldd "$SO" "$KUDU_LIB/libkudu_client.so.0" 2>/dev/null | awk '/=> \// {print $3}' | xargs -r -n1 dirname | sort -u)
  patchelf --set-rpath "$RPATH" "$FDW_SO"
fi

HS2_HOST="${IMPALA_HS2_HOST:-tinybox.dev.vista.zndx.org}"
KUDU_MASTERS="${KUDU_MASTERS:-tinybox.dev.vista.zndx.org:7051}"
PRINCIPAL="${ZCFG_KRB_PRINCIPAL:-zcfg@DEV.VISTA.ZNDX.ORG}"
PGHOST="${PGHOST:-127.0.0.1}"
PGPORT="${PGPORT:-5600}"
PGDATABASE="${PGDATABASE:-signals_hardware}"
export KRB5_CONFIG="${KRB5_CONFIG:-$SIGNALS_ROOT/.devenv/kdc/krb5.conf}"

sed \
  -e "s|__FDW_SO__|$FDW_SO|g" \
  -e "s|__KEYTAB__|$KEYTAB|g" \
  -e "s|__HS2_HOST__|$HS2_HOST|g" \
  -e "s|__KUDU_MASTERS__|$KUDU_MASTERS|g" \
  -e "s|__PRINCIPAL__|$PRINCIPAL|g" \
  "$ROOT/scripts/warehouse/energy-fdw.sql" \
  | psql -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" -v ON_ERROR_STOP=1

echo "impala_fdw on $PGDATABASE:$PGPORT as $PRINCIPAL → HS2 $HS2_HOST:21050"
