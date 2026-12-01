#!/usr/bin/env bash
# Ticket for the C++ Kudu client. Kudu itself already requires Kerberos.
# impala_fdw does not use this cache; it kinit's from the user-mapping keytab.
set -euo pipefail

SIGNALS_ROOT="${SIGNALS_ROOT:-$HOME/local/src/wxs/signals}"
KEYTAB="${ZCFG_KRB_KEYTAB:-$SIGNALS_ROOT/.devenv/kdc/zcfg.keytab}"
PRINCIPAL="${ZCFG_KRB_PRINCIPAL:-zcfg@DEV.VISTA.ZNDX.ORG}"
export KRB5_CONFIG="${KRB5_CONFIG:-$SIGNALS_ROOT/.devenv/kdc/krb5.conf}"
export KRB5_KDC_PROFILE="${KRB5_KDC_PROFILE:-$SIGNALS_ROOT/.devenv/kdc/kdc.conf}"

kinit -kt "$KEYTAB" "$PRINCIPAL"
klist | awk '/Default principal/ {print}'
