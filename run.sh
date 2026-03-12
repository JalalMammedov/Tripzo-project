#!/bin/bash
echo "======================================"
echo "   🌍 Tripzo — Tələbə Səyahət App    "
echo "======================================"
cd "$(dirname "$0")"
pip install -r requirements.txt -q --break-system-packages
python -c "
from app import app, db, seed
with app.app_context():
    db.create_all()
    seed()
print('✅ Verilənlər bazası hazırdır')
"
echo ""
echo "✅ Tətbiq başladılır: http://localhost:5000"
echo ""
echo "Demo Hesablar:"
echo "  Tələbə : aysel@bdu.edu.az    / 123456"
echo "  Tələbə : rauf@unec.edu.az    / 123456"
echo "  Admin  : admin@tripzo.az     / admin123"
echo ""
python app.py
