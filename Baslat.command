#!/bin/bash
# Çift tıklayınca bütün sistemi açar: ESP'yi bulur (takılı değilse söyler), tarayıcıyı açar.
# Kapatmak için bu pencerede Ctrl+C. İlk kez: python3 baslat.py --kur
cd "$(dirname "$0")" || exit 1
EK=""
[ -d goruntu_isleme/.venv ] && EK="--goruntu --kamera tarayici"
python3 baslat.py --esp-bul $EK
read -r -p "Pencereyi kapatmak için Enter'a basın…" _
