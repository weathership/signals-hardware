#!/usr/bin/env bash
# Inbound GSSAPI for the zcfg principal on this peer's Postgres.
# Kudu already requires Kerberos (--rpc_authentication=required). The FDW
# user mapping uses the zcfg keytab for that hop. Loopback trust for the
# local role stays, so the config app can connect without a ticket.
set -euo pipefail

SIGNALS_ROOT="${SIGNALS_ROOT:-$HOME/local/src/wxs/signals}"
PGDATA="${PGDATA:-$HOME/local/src/wxs/signals-hardware/.devenv/state/postgres}"
KEYFILE="${POSTGRES_KRB_KEYTAB:-$SIGNALS_ROOT/.devenv/kdc/postgres.keytab}"
REALM="${KRB5_REALM:-DEV.VISTA.ZNDX.ORG}"

if [[ ! -f "$KEYFILE" ]]; then
  echo "Postgres service keytab missing: $KEYFILE" >&2
  exit 1
fi
if [[ ! -f "$PGDATA/pg_hba.conf" ]]; then
  echo "pg_hba.conf missing under $PGDATA" >&2
  exit 1
fi

cat > "$PGDATA/pg_ident.conf" <<EOF
# Kerberos primary is the Postgres role. Realm ${REALM}.
krb_map   /^(.*)@${REALM//./\\.}$   \\1
EOF

if ! grep -q 'zcfg-gss' "$PGDATA/pg_hba.conf"; then
  python3 - "$PGDATA/pg_hba.conf" "$REALM" <<'PY'
import sys
path, realm = sys.argv[1], sys.argv[2]
lines = open(path).read().splitlines(keepends=True)
block = (
    "# zcfg-gss: inbound Kerberos for the warehouse principal.\n"
    f"host  signals_hardware  zcfg  127.0.0.1/32  gss  include_realm=1 krb_realm={realm} map=krb_map\n"
    f"host  signals_hardware  zcfg  ::1/128       gss  include_realm=1 krb_realm={realm} map=krb_map\n"
)
out = []
inserted = False
for line in lines:
    stripped = line.lstrip()
    if not inserted and stripped.startswith("local") and "trust" in stripped:
        out.append(block)
        inserted = True
    out.append(line)
if not inserted:
    out.append(block)
open(path, "w").write("".join(out))
PY
fi

if ! grep -q '^krb_server_keyfile' "$PGDATA/postgresql.conf"; then
  printf "\nkrb_server_keyfile = '%s'\n" "$KEYFILE" >> "$PGDATA/postgresql.conf"
fi

echo "GSSAPI hba for zcfg@$REALM. krb_server_keyfile=$KEYFILE"
echo "Clients must use host tinybox.dev.vista.zndx.org. The service principal is postgres/tinybox.dev.vista.zndx.org, not postgres/127.0.0.1."
echo "Restart Postgres so krb_server_keyfile is read. Keep KRB5_CONFIG=$SIGNALS_ROOT/.devenv/kdc/krb5.conf"
