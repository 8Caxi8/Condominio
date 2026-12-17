#!/usr/bin/env bash
# Recria os ficheiros de teste do zero: db/teste.csv e db/teste.db
set -euo pipefail
cd "$(dirname "$0")/.."            # corre sempre a partir da raiz do projeto

F=db/teste.csv
D=db/teste.db
rm -f "$F" "$D"
c() { python3 -m condo --ficheiro "$F" --db "$D" "$@" > /dev/null; }

# 1) tabelas vazias (o programa cria-as a partir do schema.sql) + dados base
python3 -m condo --ficheiro "$F" --db "$D" status > /dev/null 2>&1
sqlite3 "$D" < db/dados.sql
sqlite3 "$D" "UPDATE pessoas SET email = username || '@exemplo.pt';"

# 2) movimentos: três meses com casos variados
c --data 2026-10-05 adiantamento daniel C 15 "Certidão permanente"
c --data 2026-10-12 adiantamento daniel C 49.94 "Impressão e registos das cartas"
c --data 2026-10-12 cobranca ADI-002
c --data 2026-10-14 pagamento A COB-001 12.49 --recebido-por daniel
c --data 2026-10-20 pagamento B COB-001 12.49
c --data 2026-10-24 adiantamento edgar C 7.19 "2.ª via Mellpinvest"
c --data 2026-11-01 quota 2026-11
c --data 2026-11-08 pagamento A QUO-2026-11 20
c --data 2026-11-09 pagamento B QUO-2026-11 20
c --data 2026-11-10 pagamento C QUO-2026-11 20
c --data 2026-12-01 quota 2026-12
c --data 2026-12-05 pagamento C QUO-2026-12 20 --recebido-por edgar
c --data 2026-12-10 pagamento A QUO-2026-12 10
c --data 2026-12-12 reembolso daniel ADI-001 15
c --data 2026-12-14 adiantamento muneerah D 10.01 "Lâmpadas da escada"
c --data 2026-12-14 cobranca ADI-004

# 3) duas contas para testar o login (uma admin, uma condómino)
python3 - <<'EOF'
from pathlib import Path
from condo.db import Database
db = Database(Path("db/teste.db"))
db.criar_conta(db.pessoa("daniel")["id"], "dguerreiro", "teste-admin-1", "admin")
db.criar_conta(db.pessoa("carla")["id"], "carla.sousa", "teste-carla-1")
db.close()
EOF

echo "Pronto: $F e $D"
python3 -m condo --ficheiro "$F" --db "$D" status