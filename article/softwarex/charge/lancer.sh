#!/bin/bash
# Lance les paliers de charge (JMeter, mode non graphique). Chaque palier : montee 10 s, stabilisation 10 s, plateau.
# Compte de test a fournir : OLIVESMART_EMAIL et OLIVESMART_PASSWORD (compte cree par POST /api/auth/register).
JMETER=${JMETER:-jmeter}
: "${OLIVESMART_EMAIL:?definir OLIVESMART_EMAIL}" "${OLIVESMART_PASSWORD:?definir OLIVESMART_PASSWORD}"
run() { # plan users plateau
  $JMETER -n -t $1.jmx -Jusers=$2 -Jramp=10 -Jduration=$((20+$3)) -Jemail="$OLIVESMART_EMAIL" -Jpassword="$OLIVESMART_PASSWORD" \
    -l resultats/$1_$2.jtl -j resultats/$1_$2.log | grep "summary ="
  sleep 15
}
mkdir -p resultats
run lecture 10 120
run lecture 50 180
run lecture 100 180
run arbres 10 120
run arbres 50 120
